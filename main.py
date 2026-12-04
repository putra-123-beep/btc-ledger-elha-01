#!/usr/bin/env python3
"""BTC Ledger bot — "Patient Basket" (ETH/RAY 65/35).

Competition: u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4
("BTC Ledger: Trade 14 Assets, Keep the Most BTC").

Reads JSON candle lines on stdin (one per asset per 15-min step) and answers
each with exactly one JSON object: {"action":"hold"} | {"action":"buy","pct":N}
| {"action":"sell","pct":N}.

Strategy (see STRATEGY.md for the full write-up):
  * Buy a diversified basket once, early: 65% ETH + 35% RAY, each leg bought at
    its own shallow dip (close < 24-candle MA x 0.995) or at step 48 at the
    latest. Hold both legs to the end of the window.
  * Crash exit: if simulated equity falls more than 4% below its peak, sell
    everything to BTC and stay in BTC.
  * Otherwise hold. Two trades total on the practice window.

The bot simulates its own portfolio in integer pBTC (1 BTC = 10**12 pBTC),
mirroring the house engine's fill math exactly: orders decided on step k fill
at step k+1's open, a 0.3% fee is taken on each fill, and a buy of P% spends
P% of total equity. Pending fills are applied when the asset's next candle
line arrives (its open is the fill price). No network, no randomness, fully
deterministic: the same input always produces the same answers.
"""
import json
import sys

PBTC = 10 ** 12
FEE_NUM = 9970
FEE_DEN = 10000

UNIVERSE = ("ETH", "SOL", "RAY")

# --- strategy parameters (validated on the practice window, 1-4 Dec 2026) ---
MA_N = 24            # dip is measured against this moving average
DIP_NUM = 995        # buy when close < MA * 995/1000  (0.5% dip)
DIP_DEN = 1000
FORCE_BY = 48        # buy a leg at the latest on this step (0-based)
WEIGHTS = {"ETH": 65, "RAY": 35}   # % of total equity per leg
GUARD_NUM = 96       # crash exit when equity < peak * 96/100
GUARD_DEN = 100
MIN_PCT = 20         # smallest buy the protocol accepts


def after_fee(x):
    return (x * FEE_NUM) // FEE_DEN


def value(qty, price):
    return (qty * price) // PBTC


class Portfolio:
    """Simulated holdings, kept in exact integer pBTC. Mirrors the engine:
    a buy spends pct% of equity and fills at the next candle's open (minus the
    0.3% fee); a sell converts the quantity at the next open (minus the fee).
    Pending orders are applied when the asset's next line arrives."""

    def __init__(self):
        self.btc = PBTC
        self.qty = {a: 0 for a in UNIVERSE}
        self.pending = {}   # asset -> ("buy", spend_pbtc) | ("sell", qty)

    def equity(self, latest):
        e = self.btc
        for a, q in self.qty.items():
            if q > 0 and a in latest:
                e += value(q, latest[a])
        return e

    def pending_buy_spend(self):
        return sum(w for s, w in self.pending.values() if s == "buy")

    def apply_fill(self, asset, open_price):
        p = self.pending.pop(asset, None)
        if p is None:
            return
        side, amount = p
        if side == "buy":
            q = (after_fee(amount) * PBTC) // open_price
            if q > 0:
                self.btc -= amount
                self.qty[asset] += q
        else:
            self.btc += after_fee(value(amount, open_price))
            self.qty[asset] -= amount

    def open_buy(self, asset, spend):
        self.pending[asset] = ("buy", spend)

    def open_sell_all(self, asset):
        self.pending[asset] = ("sell", self.qty[asset])


class Bot:
    def __init__(self):
        self.book = Portfolio()
        self.hist = {a: [] for a in UNIVERSE}   # closes of steps already seen
        self.latest = {}                        # most recent close per asset
        self.bought = {a: False for a in UNIVERSE}
        self.exited = False
        self.peak = PBTC                        # peak simulated equity
        self.step = -1                          # current step index (0-based)
        self.cur_t = None                       # timestamp of the current step

    # -- strategy helpers -------------------------------------------------
    def _ma(self, asset):
        h = self.hist[asset]
        if len(h) < MA_N:
            return None
        return sum(h[-MA_N:]) // MA_N

    def _entry_signal(self, asset, close):
        """True when this leg should be bought now: a shallow dip below its
        own moving average, or the forced-entry step has arrived."""
        m = self._ma(asset)
        if m is None:
            return False
        return close * DIP_DEN < m * DIP_NUM or self.step >= FORCE_BY

    def _crash_exit(self, equity):
        return equity * GUARD_DEN < self.peak * GUARD_NUM

    def _buy_pct(self, asset, equity):
        """Largest whole percent for this leg that the engine cannot reject
        for insufficient BTC: the spend is pct% of equity, but the cash on
        hand is the BTC balance less buys still waiting to fill. A 1-point
        margin applies while another leg's fill is still pending, because its
        value in the engine's equity is not yet visible to us."""
        avail = self.book.btc - self.book.pending_buy_spend()
        max_pct = (avail * 100) // equity
        if self.book.pending:
            max_pct -= 1
        return min(WEIGHTS[asset], max_pct)

    # -- main loop ---------------------------------------------------------
    def decide(self, cd):
        asset = cd["asset"]
        t = cd["t"]
        if t != self.cur_t:
            self.cur_t = t
            self.step += 1
        c = cd["c"]
        # 1) apply this asset's pending fill (decided last step, fills at
        #    this line's open) and record the new close.
        self.book.apply_fill(asset, cd["o"])
        self.latest[asset] = c
        # 2) update the equity peak with the post-fill state.
        e = self.book.equity(self.latest)
        if e > self.peak:
            self.peak = e
        # 3) decide for this asset.
        if asset not in WEIGHTS:
            return {"action": "hold"}
        if self.book.qty.get(asset, 0) > 0:
            if self._crash_exit(e):
                self.exited = True
                self.book.open_sell_all(asset)
                return {"action": "sell", "pct": 100}
            return {"action": "hold"}
        if self.bought[asset] or self.exited:
            return {"action": "hold"}
        if not self._entry_signal(asset, c):
            return {"action": "hold"}
        pct = self._buy_pct(asset, e)
        if pct < MIN_PCT:
            return {"action": "hold"}
        self.bought[asset] = True
        self.book.open_buy(asset, (e * pct) // 100)
        return {"action": "buy", "pct": pct}

    def note_close(self, cd):
        self.hist[cd["asset"]].append(cd["c"])


HOLD = '{"action":"hold"}\n'


def parse_line(line):
    """Parse one protocol line into the bot's short-key dict, or None when the
    line is not a readable candle (any unreadable line is answered hold, so
    the bot stays in lockstep whatever comes). Prices are decimal integer
    strings in pBTC; the bot's internals use short keys o/c."""
    try:
        cd = json.loads(line)
    except Exception:
        return None
    if not isinstance(cd, dict) or "asset" not in cd or "close" not in cd \
            or "open" not in cd or "t" not in cd:
        return None
    try:
        return {"asset": cd["asset"], "t": int(cd["t"]),
                "o": int(cd["open"]), "c": int(cd["close"])}
    except (TypeError, ValueError):
        return None


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        cd = parse_line(line)
        if cd is None:
            out.write(HOLD)
            out.flush()
            continue
        d = bot.decide(cd)
        bot.note_close(cd)
        out.write(json.dumps(d, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
