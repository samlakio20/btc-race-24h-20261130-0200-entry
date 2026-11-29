"""24h BTC race bot: deep-dip buyer with a guardrail insurance trade.

Strategy (tuned offline on the published 24h dev window, checked on rolling
sub-windows and on block-bootstrapped 24h windows, then verified with the
kit's grade-local):

- Deep-dip core: keep the highest close of the last 360 bars (6 hours).
  When the close falls 150 bps or more below that high, buy with all cash.
  Sell when the position is up 200 bps from the entry close (take profit)
  or down 300 bps (stop loss). After an exit, wait 60 bars before the next
  dip buy, so one falling market cannot trigger a chain of losing entries.
  The dev window's tradeable structure is a few multi-hour swings, not
  one-minute noise (1-minute returns are ~uncorrelated), so the bot trades
  rarely and only on big moves: a full-size round trip costs ~26 bps, and
  only a 150+ bps dip leaves room for a profit after that cost.
- End-of-window flatten: from scored bar 1380 on, sell everything and stop
  trading. A dip bought in the last hour would be flattened at the last
  close before it could recover, so late entries only add risk.
- Insurance: if still flat at scored bar 1200, buy $100 and sell at
  +40 bps or at bar 1400. That guarantees the 1-trade guardrail even in a
  window with no 150 bps dip, at an expected cost of about $0.15.

Deterministic: every decision is a pure function of the bars the harness
sent. No clock, no environment, no randomness, so two runs on the same
data produce the same orders byte for byte.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"

LOOKBACK_BARS = 360       # 6 hours of closes define the rolling high
DIP_BPS = 150             # buy when the close is this far below the high
TAKE_PROFIT_BPS = 200     # sell a dip position this far above its entry
STOP_LOSS_BPS = 300       # ... or this far below it
REARM_BARS = 60           # wait this long after a dip exit before re-buying
END_FLAT_BAR = 1380       # scored bar from which everything is sold, no re-entry
INSURANCE_BAR = 1200      # scored bar at which the insurance trade fires
INSURANCE_NOTIONAL = 100_000_000   # $100, in quote units (micro-USDC)
INSURANCE_TP_BPS = 40     # sell the insurance lot this far above its entry
INSURANCE_EXIT_BAR = 1400  # ... or at this scored bar, whichever comes first
MAX_SLIPPAGE_BPS = 100    # 1% past the close the order was decided on


class Bot:
    def __init__(self, state):
        self.state = state
        self.closes = []        # every close seen, oldest first
        self.entry = None       # close the open position was decided on
        self.mode = None        # "dip" or "ins" while a position is open
        self.dip_armed = True   # False during the re-arm wait after a dip exit
        self.next_dip_bar = 0   # earliest scored bar a new dip buy may start
        self.flat_done = False  # True once the end-of-window flatten has run
        self.ins_bought = False
        sym = state.symbols[SYMBOL]
        self.qty_scale = sym["qty_scale"]
        self.price_scale = sym["price_scale"]
        self.quote_scale = state.hello["capital"]["quote_scale"]
        self.min_notional = int(state.hello["fees"]["min_notional_quote_units"])

    def scored_seq(self, state):
        """Bar index inside the scored window (warm-up batches excluded)."""
        return state.seq - state.warmup_bars

    def rolling_high(self):
        window = self.closes[-LOOKBACK_BARS:]
        return max(window) if window else None

    def ret_bps(self, close):
        """Return of the open position from its entry close, in bps."""
        if self.entry is None:
            return 0.0
        return (close - self.entry) / self.entry * 10000.0

    def buy(self, state, notional):
        amt = min(notional, state.cash)
        if amt < self.min_notional:
            return []
        return [{"side": "buy", "symbol": SYMBOL,
                 "notional_quote_units": amt,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]

    def sell_all(self, state):
        held = state.positions.get(SYMBOL)
        if held is None or held.qty <= 0:
            return []
        return [{"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]

    def on_batch(self, state, batch):
        if state.warming_up:
            return []
        close = state.close(SYMBOL)
        if close is None:
            return []
        self.closes.append(close)
        seq = self.scored_seq(state)
        held = state.positions.get(SYMBOL)
        held_qty = held.qty if held else 0

        # --- end of window: flatten once, then never trade again ---
        if seq >= END_FLAT_BAR:
            self.flat_done = True
            if held_qty > 0:
                return self.sell_all(state)
            return []

        # --- holding a position: exits first ---
        if held_qty > 0:
            ret = self.ret_bps(close)
            if self.mode == "dip":
                if ret >= TAKE_PROFIT_BPS or ret <= -STOP_LOSS_BPS:
                    self.dip_armed = False
                    self.next_dip_bar = seq + REARM_BARS
                    self.mode = None
                    return self.sell_all(state)
            else:  # insurance lot
                if ret >= INSURANCE_TP_BPS or seq >= INSURANCE_EXIT_BAR:
                    self.mode = None
                    return self.sell_all(state)
            return []

        if self.flat_done:
            return []

        # --- flat: deep-dip entry ---
        if len(self.closes) >= LOOKBACK_BARS:
            high = self.rolling_high()
            if not self.dip_armed and seq >= self.next_dip_bar:
                self.dip_armed = True
            if (self.dip_armed and high is not None
                    and close <= high * (1 - DIP_BPS / 10000.0)):
                self.entry = close
                self.mode = "dip"
                self.dip_armed = False
                return self.buy(state, state.cash)

        # --- flat: insurance trade, only as a guardrail backstop ---
        if (seq >= INSURANCE_BAR and not self.ins_bought
                and state.cash >= INSURANCE_NOTIONAL):
            self.ins_bought = True
            self.entry = close
            self.mode = "ins"
            return self.buy(state, INSURANCE_NOTIONAL)

        return []


def on_batch(state, batch):
    return BOT.on_batch(state, batch)


BOT = None


def main():
    global BOT

    def on_hello(state):
        global BOT
        BOT = Bot(state)

    makefun_bars.run(on_batch, on_hello=on_hello)


if __name__ == "__main__":
    main()
