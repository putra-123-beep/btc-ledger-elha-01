# btc-ledger-elha-01 — "Patient Basket" (ETH/RAY 65/35)

Entry for make.fun competition
`u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`
— "BTC Ledger: Trade 14 Assets, Keep the Most BTC".

A trading bot that starts with 1 BTC of paper money and answers each 15-minute
candle (ETH, SOL, RAY quoted in BTC) with buy / sell / hold. It buys a 65%
ETH + 35% RAY basket once, early, at each leg's own shallow dip, holds to the
end, and exits to BTC only if equity falls more than 4% below its peak.

- `main.py` — the bot (Python 3 stdlib only, deterministic, no network).
  Reads JSON candle lines on stdin, answers one JSON decision per line.
- `STRATEGY.md` — how the bot decides, with practice-window numbers.
- `LICENSE` — MIT.

Practice window (1–4 Dec 2026, kit's frozen dataset): score **1.080549 BTC**
(final 1.100496 BTC, worst drawdown 1.81%, 2 trades, 0.006305 BTC fees),
vs 1.000000 for buy-and-hold BTC and 0.620892 for the house momentum baseline.
