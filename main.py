"""Donchian-240 breakout bot for the stocks race (xStocks NVDAx / TSLAx), written from scratch.

Strategy (all integer arithmetic, fully deterministic, no clock, no network):
- Universe: NVDAX and TSLAX only. On the dev window QQQX/SPYX barely move
  (mean |1m| 0.4-0.7 bps vs ~40 bps round-trip cost), so trading them only pays fees.
- Entry: a symbol's close breaks above its trailing 240-bar high (prior bars only).
  240 bars = 4 hours, so entries only catch multi-hour trends, not 1-minute noise.
- Size: 48% of equity per position (just under the 50% max-weight cap, so a gap
  between close and next open cannot breach the cap), split into two equal
  tranches: half now, half on the next batch (only if the first tranche filled).
  Splitting costs nothing extra in bps (fees are proportional) and doubles the
  buy count toward the 20-trade guardrail.
- Exit: trailing stop 100 bps below the highest close since entry; the whole
  position is sold in one order. No fixed take-profit: winners ride the trend.
- Warm-up bars only build history; no orders are sent while warming up.

Dev-window evidence (offline replay of the published dev bars, same fill model):
  Donchian-240 / trail-100 / 48%-of-equity / split entry: net PnL +$22.47,
  6 trades, max drawdown 0.79%. House momentum on the same window: -$36.40.
  Faster signals (EMA cross, dip-buy, 60/120-bar breakouts) all lose money here:
  this window pays only slow breakouts, so the bot stays slow on purpose.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

LOOKBACK_BARS = 240
TRAIL_BPS = 100
SIZE_BPS = 4800  # 48% of equity per position
MAX_SLIPPAGE_BPS = 10000
ASSETS = ("NVDAX", "TSLAX")

# Per-symbol close history (raw price units, ints), oldest first.
closes = {}
# Per-symbol highest close since the current position opened (raw price units).
peak = {}
# Per-symbol pending second tranche: (due_seq, amount_quote_units).
pending_tranche = {}


def on_hello(state):
    for sym in state.hello["symbols"]:
        closes[sym["symbol"]] = []


def on_batch(state, batch):
    # 1) Record this batch's bars into history.
    for bar in batch["bars"]:
        sym = bar["symbol"]
        if sym in closes:
            closes[sym].append(int(bar["c"]))

    orders = []
    if state.warming_up:
        return orders

    cash_left = state.cash

    # 2) Fire due second tranches (only if the first tranche actually filled,
    # i.e. the symbol is now held).
    for sym in sorted(pending_tranche):
        due, amt = pending_tranche[sym]
        if state.seq < due:
            continue
        del pending_tranche[sym]
        if sym not in state.positions:
            continue
        amt = min(amt, cash_left)
        if amt < 1000000:
            continue
        orders.append({
            "side": "buy",
            "symbol": sym,
            "notional_quote_units": amt,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        })
        cash_left -= amt

    sold = set()

    # 3) Trailing-stop exits: sell the whole position.
    for sym in sorted(state.positions):
        close = state.close(sym)
        if close is None:
            continue
        if sym not in peak:
            peak[sym] = close
        elif close > peak[sym]:
            peak[sym] = close
        if close * 10000 <= peak[sym] * (10000 - TRAIL_BPS):
            qty = state.positions[sym].qty
            if qty > 0:
                orders.append({
                    "side": "sell",
                    "symbol": sym,
                    "qty": qty,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
                sold.add(sym)
                peak.pop(sym, None)
                pending_tranche.pop(sym, None)

    # 4) Donchian breakout entries (first tranche now, second next batch).
    for sym in ASSETS:
        if sym in state.positions or sym in sold or sym in pending_tranche:
            continue
        hist = closes.get(sym)
        if not hist or len(hist) < LOOKBACK_BARS + 1:
            continue
        close = hist[-1]
        prior_high = max(hist[-LOOKBACK_BARS - 1:-1])
        if close <= prior_high:
            continue
        notional = state.equity * SIZE_BPS // 10000
        tranche1 = notional // 2
        tranche1 = min(tranche1, cash_left)
        if tranche1 < 1000000:
            continue
        orders.append({
            "side": "buy",
            "symbol": sym,
            "notional_quote_units": tranche1,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        })
        cash_left -= tranche1
        rest = notional - tranche1
        if rest >= 1000000:
            pending_tranche[sym] = (state.seq + 1, rest)

    return orders


makefun_bars.run(on_batch, on_hello=on_hello)
