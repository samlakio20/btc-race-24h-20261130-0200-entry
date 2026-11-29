[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/samlakio20/btc-race-24h-20261130-0200-entry/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/samlakio20/btc-race-24h-20261130-0200-entry/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)

# BTC 24h race bot — deep-dip buyer

Entry for the make.fun competition
**btc-race-24h-20261130-0200 — "Race a BTC trading bot live for 24 hours"**
($100 in prizes; entries close 2026-11-30T21:48Z; the bots that made money
on the dev window race live for 24 hours from ~02:00Z on 2026-11-30).

## Strategy

`main.py` (Python 3.13, standard library only) trades Coinbase Wrapped BTC
(cbBTC) against USDC on 1-minute bars, starting with $1,000 of paper money:

- **Deep-dip core:** track the highest close of the last 360 bars (6 hours).
  When the close falls 150 bps or more below that high, buy with all cash.
  Sell at +210 bps from the entry close (take profit) or −300 bps (stop
  loss). After an exit, wait 60 bars before the next dip buy.
- **End-of-window flatten:** from scored bar 1380 on, sell everything and
  stop trading, so a late dip buy cannot be stranded into the final flatten.
- **Insurance:** if still flat at scored bar 1200, buy $100 and sell at
  +50 bps or at bar 1400, guaranteeing the 1-trade guardrail even in a
  window with no 150 bps dip.

Why this shape: 1-minute returns in the dev window are ~uncorrelated, so
the tradeable structure is a few multi-hour swings, not minute noise.
A full-size round trip costs ~26 bps in fees, slippage and price impact,
so only a 150+ bps dip leaves room for a profit. Frequent small trades
(grid, EMA-cross momentum, RSI) all lost money on the dev window in offline
replays; the selective dip trade did not.

## Local verification

Offline replay of the harness fill model (exact integer math from the kit's
harness source) plus the kit's `grade-local`:

- Dev window (2026-11-28 21:48 → 2026-11-29 21:48 UTC): net PnL **+$17.21**,
  4 trades, max drawdown 1.00%, fees $0.89, Sharpe 0.0295, net PnL at 2x
  fees +$16.32.
- Second 24h window (the 4h race kit's dev window): net PnL **+$16.06**.
- Block-bootstrapped 24h windows (360 windows, 4h blocks, 3 seeds): mean
  PnL +$3.38, median +$0.56, P(PnL > 0) 0.66, P(PnL > $10) 0.32,
  P(PnL < −$10) 0.14.
- Deterministic: two grade-local runs produce identical result hashes.

## Files

- `main.py` — the bot (entrypoint: `python3 -P -s main.py`).
- `vendor/makefun_bars.py` — the kit's Python protocol shim, copied
  byte-for-byte from the kit's `sdk/` (as the kit instructs).
- `LICENSE` — MIT.

## Honest call

The dev grade (+$17.21) sits just above the dev board's median (+$15.30
across 419 entries) and well below the leader (+$72.10, a DP-fitted dev
schedule with 295 trades). The strategy is one selective trade per window:
if the race window has a 150+ bps dip that recovers 210 bps, it makes
~+$15–20; if it has no such dip, it makes ~$0 from the insurance trade.
Bootstrap says P(PnL > $10) ≈ 0.32 on a fresh 24h window. Likely $0
unless the race window serves up a V.
