# Donchian-240 Breakout Trail-100, Split Entry

A bot for the make.fun stocks race (`stocks-race-24h-20261202-0400`): it trades
tokenized US stocks (xStocks NVDAx and TSLAx) against USDC on 1-minute bars,
long only, with $1,000 of paper money. No real money is traded.

## Strategy

- **Universe: NVDAX and TSLAX only.** On the dev window QQQX/SPYX barely move
  (mean |1m| 0.4-0.7 bps vs ~40 bps round-trip cost), so trading them only pays fees.
- **Entry:** a symbol's close breaks above its trailing 240-bar (4-hour) high.
  Only multi-hour trends qualify; 1-minute noise is ignored.
- **Size:** 48% of equity per position (just under the 50% max-weight cap, so a
  gap between close and next open cannot breach the cap), split into two equal
  tranches: half now, half on the next batch. Splitting costs nothing extra in
  bps (fees are proportional) and adds fills toward the 20-trade guardrail.
- **Exit:** trailing stop 100 bps below the highest close since entry; the whole
  position is sold in one order. No fixed take-profit, winners ride the trend.
- **Warm-up bars** only build history; no orders are sent while warming up.

All arithmetic is integer-only, so two executions on the same data produce the
same action log. No network, no wall clock, no files outside the repository.

## Files

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bars.py` — byte-identical copy of the kit's
  `bars-replay/v1` Python shim

## Dev-window result (grade-local, process driver)

Net PnL **+$22.47**, 6 trades, max drawdown 0.79%, 0 rejected orders.
Dev gate is net PnL above $0. For comparison, the kit's house momentum baseline
scores -$36.40 on the same window.

## Run locally

```
python3 -P -s main.py  # speaks agent-fun/bars-replay/v1 on stdin/stdout
```

Grade with the competition kit:

```
node cli/makefun.mjs grade-local --kit <kit-dir> --bot . --driver process
```
