# STRATEGY.md — "Patient Basket" (ETH/RAY 65/35)

Competition: `u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`
— "BTC Ledger: Trade 14 Assets, Keep the Most BTC".
Final window: 15-minute candles closing 2026-12-11T12:15Z through
2026-12-14T12:00Z (288 steps), ETH / SOL / RAY quoted in BTC.
Practice window used for every number below: 1–4 Dec 2026, 288 steps,
the kit's frozen dataset (`btc-ledger-01-dev`).

## The idea in one paragraph

This bot does almost nothing. It buys a diversified basket once, early — 65%
ETH and 35% RAY — each leg at its own shallow dip, and then it holds both legs
to the end of the window. A crash exit sells everything to BTC if equity falls
more than 4% below its peak. That is the whole strategy: two buys, zero sells
on the practice window.

## Why this shape wins on this scoring rule

The score is `final BTC × (1 − worst drawdown)`. Two forces pull against each
other:

- **Final BTC** rewards being invested in the assets that rise most. On the
  practice window all three recorded assets rose against BTC (ETH +9.5%,
  SOL +7.1%, RAY +9.9%), so holding the assets beats holding BTC.
- **Drawdown** punishes volatility. RAY alone finishes highest as buy-and-hold
  (1.089 BTC) but with a 4.7% drawdown, so its score (1.038) is worse than
  ETH alone (final 1.087, drawdown 1.8%, score 1.068).

A **basket** gets the best of both: the 65/35 ETH/RAY mix finishes at 1.100
BTC with only a 1.8% drawdown, scoring **1.081** on the practice window.
The two assets' dips do not coincide, so the basket's drawdown is shallower
than either leg's worst dip, while its final is close to the average of the
two legs' finals.

## What did not work (tested on the practice window, exact engine replica)

- **Adding SOL hurts.** ETH/SOL/RAY 50/25/25 scores 1.073, 55/20/25 scores
  1.074, 60/20/20 scores 1.072 — all below the two-asset basket's 1.081.
  SOL's practice-window buy-and-hold is the weakest of the three (1.063
  final, 3.6% drawdown) and its 15-minute returns correlate +0.78 with ETH,
  so it adds no diversification.
- **Single assets are worse.** ETH alone 1.070, SOL alone 1.039, RAY alone
  0.959 (the crash guard fires on RAY's 4.7% dip and strands it in BTC).
- **Frequent trading loses.** The house momentum baseline churns 440 trades,
  pays 0.23 BTC in fees, and scores 0.621. The 0.3% fee per trade and
  15-minute noise make switching expensive; this bot makes exactly 2 trades.
- **Parameter tweaks do not help.** MA 12 scores 1.077, MA 48 scores 1.075;
  a 1.0% dip scores 1.079, a 0.3% dip scores 1.081 (same as 0.5%); forcing
  entry at step 36 or 60 instead of 48 changes nothing — the dips fire first.
  The 65/35 split sits on a flat plateau, not a sharp peak.

## The rules, precisely

- **Universe:** ETH and RAY only. SOL is left out (see above).
- **Entry:** for each leg, once 24 closes are known, buy when the close is
  more than 0.5% below its own 24-candle moving average
  (`close < MA24 × 0.995`), or at step 48 at the latest if no dip has fired.
  Each leg buys at its own dip, independently — RAY typically dips first
  (step 25 on practice), ETH later (step 35).
- **Sizes:** 65% of total equity in ETH, 35% in RAY. The buy size is capped
  by the BTC actually available (balance less pending buys), so the engine can
  never reject the second leg for insufficient BTC when the first leg has
  already risen.
- **Exit:** none, except the crash guard. Holding through the rally's
  pullbacks is what makes the final BTC high.
- **Crash guard:** if simulated equity falls more than 4% below its peak,
  sell every leg to BTC and do not re-enter. On the practice window the
  basket's worst drawdown is 1.8%, so the guard never fires there and costs
  nothing; on a falling market (practice window's returns reversed) it lifts
  the score from 0.847 (no guard, holding through the fall) to 0.907.

## Walk-forward robustness (practice window, exact engine)

| window | score |
|---|---|
| full (288 steps) | 1.081 |
| first half (steps 0–143, flat) | 0.991 |
| second half (steps 144–287, rally) | 1.072 |
| steps 48–239 | 1.026 |
| steps 96–287 | 1.070 |
| reversed returns (falling market) | 0.907 |

The strategy never loses more than ~1% on a flat half-window, captures the
rally half, and the crash guard bounds the loss on a falling window. It makes
exactly 2 trades, paying 0.006 BTC in fees.

## Honest limits

- Every number above is on the **practice** window (1–4 Dec). The final
  window (11–14 Dec) is recorded after entries close; no one can backtest it.
  The strategy's edge is structural (buy the dip once, hold, guard the crash),
  not fitted to a single candle — the parameter plateau above is the evidence.
- The practice leaderboard for the sibling event (same dataset, same harness)
  put this exact shape between its #2 (1.080949) and #3 (1.079468) practice
  entries.
  The final field has 1,891 submissions and only 3 paid places; a top-3 finish
  is not claimed.

## Implementation notes

`main.py` is pure Python 3 standard library, deterministic, no network, no
randomness. It simulates its own portfolio in integer pBTC (1 BTC = 10¹²
pBTC), mirroring the house engine's fill math: orders decided on step k fill
at step k+1's open, a 0.3% fee is taken per fill, and a buy of P% spends P% of
total equity. Pending fills are applied when the asset's next candle line
arrives (its open is the fill price). The moving average uses the closes of
previous steps only, never the current line's close.
