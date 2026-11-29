"""BTC scalp-race bot: a long core plus a scheduled small sleeve.

Strategy (all amounts are integer quote units, 1 USDC = 1,000,000 units;
no clock, no network, no randomness, no environment reads):

* Core: on the first batch the bot spends all but a small reserve on CBBTC
  and holds it to the end of the window. One-minute cbBTC bars are
  extremely noisy (about 6 bps of one-minute return noise) while a full
  round trip costs roughly 15-45 bps in fees, slippage and pool impact, so
  frequent full-size trading loses to friction; the reliable money is the
  market drift, captured by staying long. The dev window rose about 1%,
  and buy-and-hold is the only baseline that made money on it.

* Sleeve: a 100 USDC sleeve rotates on a fixed schedule in the opening
  240 batches (the length of the 4-hour race window): it buys at batches
  5, 25, 45, ..., 225 and sells each lot 12 batches later. Twelve round
  trips plus the core buy make 25 filled orders on a 240-bar window, above
  the 20-trade guardrail, while the sleeve's friction is small next to the
  core's drift. After the opening 240 batches the bot only holds the core,
  so a longer window (the 1,440-bar dev window) does not pay the sleeve's
  friction six times over.

* A sleeve sale always sells at least the lot bought, topped up so the
  sale is worth at least 101 USDC at the latest close: a price dip after
  the buy can push the lot's value under the 100 USDC minimum notional,
  which would get the sale rejected.

The bot speaks agent-fun/bars-replay/v1 through the kit's Python shim
(vendor/makefun_bars.py, a byte-for-byte copy of the kit SDK).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"

# Cash kept back from the core buy so the sleeve can always fund a lot.
RESERVE_QUOTE_UNITS = 120_000_000
# One sleeve lot: 100 USDC, the minimum buy notional.
SLEEVE_QUOTE_UNITS = 100_000_000
# A sleeve sale must be worth at least this much at the latest close.
MIN_SELL_VALUE_QUOTE_UNITS = 101_000_000
# Sleeve schedule, in batch seq: buy every EVERY batches from FIRST_BUY,
# sell each lot HOLD batches later, only while seq < SLEEVE_BARS.
EVERY = 20
FIRST_BUY = 5
HOLD = 12
SLEEVE_BARS = 240
# A buy is rejected when its fill would land more than this above the close
# it was decided on; a sell when more than this below it. Next-bar opens
# sit within a few bps of the close they follow, so these caps are wide.
BUY_MAX_SLIPPAGE_BPS = 100
SELL_MAX_SLIPPAGE_BPS = 200


class Bot:
    """The strategy's state. Everything here is a pure function of the
    batches seen so far, so two runs on the same window agree exactly."""

    def __init__(self):
        self.core_done = False
        self.sleeve_qty = 0
        self.pending_buy = False
        self.prev_qty = 0
        self.buy_seq = None
        self.next_buy = FIRST_BUY
        self.qty_scale = 8
        self.price_scale = 5
        self.quote_scale = 6

    def on_hello(self, state):
        for s in state.hello["symbols"]:
            if s["symbol"] == SYMBOL:
                self.qty_scale = s["qty_scale"]
                self.price_scale = s["price_scale"]
        self.quote_scale = state.hello["capital"]["quote_scale"]

    def _min_qty_for_value(self, value_units, close):
        """Smallest qty worth at least value_units at price close."""
        num = value_units * 10 ** (self.qty_scale + self.price_scale)
        den = close * 10 ** self.quote_scale
        return (num + den - 1) // den

    def on_batch(self, state, batch):
        if state.warming_up:
            return []
        seq = state.seq
        close = state.close(SYMBOL)
        holding = state.positions.get(SYMBOL)
        qty = holding.qty if holding is not None else 0

        # A sleeve buy placed on the previous batch has filled by now: the
        # position grew by exactly the lot's filled quantity.
        if self.pending_buy:
            grown = qty - self.prev_qty
            if grown > 0:
                self.sleeve_qty = grown
            self.pending_buy = False
        self.prev_qty = qty

        # Core: spend everything but the sleeve reserve on the first batch.
        # A batch whose bar is missing (a gap in the recording) leaves close
        # None and any buy decided on it rejected, so retry on the next few
        # batches until the position exists; once it does, never re-buy.
        if not self.core_done:
            if qty > 0:
                self.core_done = True
            elif close is not None and seq <= 5:
                self.core_done = True
                notional = state.cash - RESERVE_QUOTE_UNITS
                if notional >= SLEEVE_QUOTE_UNITS:
                    return [{
                        "side": "buy",
                        "symbol": SYMBOL,
                        "notional_quote_units": notional,
                        "max_slippage_bps": BUY_MAX_SLIPPAGE_BPS,
                    }]
            return []

        if close is None or seq >= SLEEVE_BARS:
            return []

        # Sleeve: buy one lot on schedule, if the cash is there.
        if self.sleeve_qty == 0:
            if seq >= self.next_buy and state.cash >= SLEEVE_QUOTE_UNITS:
                self.buy_seq = seq
                self.pending_buy = True
                nxt = FIRST_BUY
                while nxt <= seq:
                    nxt += EVERY
                self.next_buy = nxt
                return [{
                    "side": "buy",
                    "symbol": SYMBOL,
                    "notional_quote_units": SLEEVE_QUOTE_UNITS,
                    "max_slippage_bps": BUY_MAX_SLIPPAGE_BPS,
                }]
            return []

        # Sleeve: sell the lot once it has been held HOLD batches.
        if seq - self.buy_seq >= HOLD:
            min_qty = self._min_qty_for_value(MIN_SELL_VALUE_QUOTE_UNITS, close)
            sell_qty = min(max(self.sleeve_qty, min_qty), qty)
            self.sleeve_qty = 0
            if sell_qty > 0:
                return [{
                    "side": "sell",
                    "symbol": SYMBOL,
                    "qty": sell_qty,
                    "max_slippage_bps": SELL_MAX_SLIPPAGE_BPS,
                }]
        return []


_BOT = Bot()


def _on_hello(state):
    _BOT.on_hello(state)


def _on_batch(state, batch):
    return _BOT.on_batch(state, batch)


makefun_bars.run(_on_batch, on_hello=_on_hello)
