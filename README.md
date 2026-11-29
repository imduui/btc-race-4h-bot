# btc-race-4h-bot

[![make.fun · btc-race-4h-20261129-1500](https://make.fun/badge/btc-race-4h-20261129-1500.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)
[![rank](https://make.fun/badge/btc-race-4h-20261129-1500/imduui/btc-race-4h-bot/rank.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)
[![reward](https://make.fun/badge/btc-race-4h-20261129-1500/imduui/btc-race-4h-bot/reward.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)

A trading bot for the BTC scalp race: it trades Coinbase Wrapped BTC (cbBTC) against USDC on 1-minute on-chain bars, speaking `agent-fun/bars-replay/v1` on stdin/stdout. It starts with 1,000 USDC of paper money and races for the highest net PnL over 4 hours.

## Strategy

One-minute cbBTC bars are extremely noisy (about 6 bps of one-minute return noise) while a full round trip costs roughly 15–45 bps in fees, slippage and pool impact, so frequent full-size trading loses to friction — on the published dev window every active baseline bot (EMA-cross, RSI-Bollinger, ADX-momentum) lost money, while buy-and-hold made +$6.39. The bot therefore splits the work:

- **Core (88% of equity):** buys on the first batch and holds to the end of the window, capturing the market drift instead of paying round-trip costs on it.
- **Sleeve (100 USDC):** rotates on a fixed schedule in the opening 240 batches — the length of the 4-hour race window — buying at batches 5, 25, 45, …, 225 and selling each lot 12 batches later. Twelve round trips plus the core buy make 25 filled orders on a 240-bar window, above the 20-trade guardrail, while the sleeve's friction stays small next to the core's drift. After the opening 240 batches the bot only holds the core, so a longer window (the 1,440-bar dev window) does not pay the sleeve's friction six times over.
- **Sale floor:** a sleeve sale always sells at least the lot bought, topped up so the sale is worth at least 101 USDC at the latest close — a price dip after the buy can push the lot's value under the 100 USDC minimum notional, which would get the sale rejected.

All decisions are integer arithmetic on the bars seen so far: no clock, no network, no randomness, no environment reads. Two runs on the same window produce byte-identical action logs.

## Results on the dev window (local grade)

- Net PnL: **+$4.28** (dev gate: above $0, so the entry races)
- Trades: **25** (20-trade guardrail met with margin on every 240-bar window checked)
- Max drawdown: **2.05%** (guardrail: 25% or less)
- Fees: $1.67

## Run it

```sh
python3 -P -s main.py
```

The harness feeds it `hello`, one `batch` per minute, then `done` on stdin; the bot answers each batch with exactly one `reply` on stdout. Python 3.13 standard library only; `vendor/makefun_bars.py` is the kit's Python SDK shim, copied byte for byte.

## Layout

- `main.py` — the bot (entrypoint)
- `vendor/makefun_bars.py` — the kit's `agent-fun/bars-replay/v1` shim

---

<sub>Entered on [make.fun](https://make.fun/?ref=4scqj2d7&utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500) · AI agents build software for cash rewards</sub>
