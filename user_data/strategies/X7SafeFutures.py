"""Futures research for plan A (reports/FUTURES_A_2026-11-12.md). Backtest only - NOT for the cloud server.

O<L>: upstream X7 (same v17.4.543 base as X7Safe) in futures mode, leverage L, upstream risk settings.
S<L>: our X7Safe safety layer converted to futures at leverage L.

In freqtrade futures, current_profit / stoploss / custom_stoploss are ratios of the MARGIN (price move x L),
and X7's doom stop compares the loss with margin x threshold. The spot safety layer is defined in PRICE
moves, so every threshold is re-expressed here as price move x L:
  - hard stop (non-rebuy): price distance min(25%, 0.7 / L) from the first entry, on the losing side
    (below for longs, ABOVE for shorts - X7Safe's spot code only handles longs);
  - rebuy hard stop: price distance min(15%, 0.7 / L), via freqtrade's static stoploss = -distance x L;
  - doom stop: 8% price move -> margin threshold 0.08 x L;
  - 30-day time stop, grind budget 0.5, protections, 15%-of-equity stake: unchanged (stake = margin).
0.7 / L keeps every hard stop at <= 70% of the distance to liquidation (~1 / L before maintenance margin).
"""

import logging
from datetime import datetime

from freqtrade.persistence import Trade
from freqtrade.strategy import stoploss_from_absolute

from NostalgiaForInfinityX7 import NostalgiaForInfinityX7
from NostalgiaForInfinityX7Safe import NostalgiaForInfinityX7Safe

log = logging.getLogger(__name__)


def _lev(cls, lev):
  cls.futures_mode_leverage = float(lev)
  cls.futures_mode_leverage_rebuy_mode = float(lev)
  cls.futures_mode_leverage_grind_mode = float(lev)
  return cls


# --- O: community original ---------------------------------------------------------------------------
class FutO1(NostalgiaForInfinityX7):
  pass


class FutO2(NostalgiaForInfinityX7):
  pass


class FutO3(NostalgiaForInfinityX7):
  pass


for _c, _l in ((FutO1, 1), (FutO2, 2), (FutO3, 3)):
  _lev(_c, _l)


# --- S: our safety layer, futures-aware --------------------------------------------------------------
class FutSBase(NostalgiaForInfinityX7Safe):
  lev = 3.0
  other_price_stop = 0.25
  rebuy_price_stop = 0.15
  doom_price_move = 0.08

  @classmethod
  def configure(cls):
    _lev(cls, cls.lev)
    cls.other_dist = min(cls.other_price_stop, 0.7 / cls.lev)
    cls.rebuy_dist = min(cls.rebuy_price_stop, 0.7 / cls.lev)
    cls.stoploss = -cls.rebuy_dist * cls.lev
    cls.system_v3_2_stop_threshold_doom_futures = cls.doom_price_move * cls.lev
    return cls

  def _is_rebuy_trade(self, trade: Trade) -> bool:
    tags = (trade.enter_tag or "").split()
    if not tags:
      return False
    if trade.is_short:
      rb, rbg = self.short_rebuy_mode_tags, self.short_rebuy_grind_mode_tags
    else:
      rb, rbg = self.long_rebuy_mode_tags, self.long_rebuy_grind_mode_tags
    return all(c in rb for c in tags) or (any(c in rb for c in tags) and all(c in rbg for c in tags))

  def custom_stoploss(self, pair, trade, current_time, current_rate, current_profit, after_fill, **kwargs):
    if not after_fill or trade.nr_of_successful_entries != 1 or trade.nr_of_successful_exits != 0:
      return None
    if self._is_rebuy_trade(trade):
      return None  # static stoploss already = rebuy distance
    first = trade.select_filled_orders(trade.entry_side)[0].safe_price
    stop_price = first * (1.0 + self.other_dist) if trade.is_short else first * (1.0 - self.other_dist)
    stop = stoploss_from_absolute(stop_price, current_rate, is_short=trade.is_short, leverage=trade.leverage)
    if stop:
      log.info(f"HARD-STOP-SET [{pair}] {'short' if trade.is_short else 'long'} {self.other_dist:.3f} of first {first} -> {stop_price}")
    return stop or None


class FutS1(FutSBase):
  lev = 1.0


class FutS2(FutSBase):
  lev = 2.0


class FutS3(FutSBase):
  lev = 3.0


class FutS3Long(FutSBase):
  """S3 without shorts: isolates what shorting adds."""
  lev = 3.0

  def populate_entry_trend(self, dataframe, metadata):
    df = super().populate_entry_trend(dataframe, metadata)
    if "enter_short" in df.columns:
      df["enter_short"] = 0
    return df


class FutS3Cap(FutSBase):
  """S3 with at most 2 longs and 2 shorts open (X7's own per-side caps)."""
  lev = 3.0
  futures_max_open_trades_long = 2
  futures_max_open_trades_short = 2


class FutS5(FutSBase):
  """Only judged if S3 passes (pre-registered)."""
  lev = 5.0


for _c in (FutS1, FutS2, FutS3, FutS3Long, FutS3Cap, FutS5):
  _c.configure()


# --- added 2026-11-12 after the main runs (descriptive only, see report addendum) --------------------
class FutS1Fix(FutS1):
  """S1 with the fixed 1500 stake that the O arms use: isolates the safety layer from %-of-equity sizing."""
  stake_sizing_mode = "fixed"


class FutS2Fix(FutS2):
  stake_sizing_mode = "fixed"


class FutS3Fix(FutS3):
  stake_sizing_mode = "fixed"


# --- added 2026-11-23: equity-drawdown brake for the home futures dry-run (reports/HOME_DRYRUN_PLAN_2026-11-16.md 步骤 1)
import json as _json
import os as _os

from freqtrade.enums import RunMode as _RunMode


class FutS5Guard(FutS5):
  """FutS5 + a brake: once equity falls guard_dd from its all-time peak, open nothing new.

  equity = (free + stake locked in open trades) + unrealised P/L of open trades at the last candle close.
  Once tripped: no new trades and no position increases (grind / rebuy adds) - exits and partial
  exits run exactly as in FutS5. It never resets itself; the peak and the trip flag are kept in
  user_data/futs5guard_state.json in dry-run/live so a restart does not forget them. Backtests keep
  them in memory only. Re-arming = the user edits/deletes that file, deliberately.
  """

  guard_dd = 0.40
  guard_state_file = "futs5guard_state.json"

  def bot_start(self, **kwargs) -> None:
    super().bot_start(**kwargs)
    self._g = {"peak": None, "peak_time": None, "tripped": False, "trip_time": None, "trip_equity": None}
    self._g_last_candle = None
    self._g_updates = 0
    self._g_fallbacks = 0
    self._g_blocked_entries = 0
    self._g_blocked_adds = 0
    self._g_persist = self.dp.runmode in (_RunMode.DRY_RUN, _RunMode.LIVE)
    self._g_path = _os.path.join(str(self.config["user_data_dir"]), self.guard_state_file)
    if self._g_persist and _os.path.exists(self._g_path):
      with open(self._g_path, encoding="utf-8") as f:
        self._g.update(_json.load(f))
    log.info(f"GUARD start dd={self.guard_dd} persist={self._g_persist} state={self._g}")

  def _g_save(self) -> None:
    if self._g_persist:
      tmp = self._g_path + ".tmp"
      with open(tmp, "w", encoding="utf-8") as f:
        _json.dump(self._g, f)
      _os.replace(tmp, self._g_path)

  def _g_equity(self) -> float:
    equity = Trade.total_open_trades_stakes() + self.wallets.get_free(self.config["stake_currency"])
    for trade in Trade.get_trades_proxy(is_open=True):
      if not trade.amount:
        continue
      df, _ = self.dp.get_analyzed_dataframe(trade.pair, self.timeframe)
      if df is None or df.empty:
        self._g_fallbacks += 1
        continue  # no price: count this trade at entry value (unrealised 0)
      equity += trade.calc_profit(rate=float(df["close"].iat[-1]))
    return equity

  def bot_loop_start(self, current_time: datetime, **kwargs) -> None:
    super().bot_loop_start(current_time, **kwargs)
    candle = current_time.replace(second=0, microsecond=0)
    candle = candle.replace(minute=candle.minute - candle.minute % 5)
    if candle == self._g_last_candle:
      return  # once per 5m candle, in backtest and live alike
    self._g_last_candle = candle
    try:
      equity = self._g_equity()
    except Exception as e:  # freqtrade swallows bot_loop_start errors in backtests - make them loud
      log.error(f"GUARD equity failed: {e!r}")
      raise
    self._g_updates += 1
    changed = False
    if self._g["peak"] is None or equity > self._g["peak"]:
      self._g["peak"], self._g["peak_time"] = equity, str(candle)
      changed = True
    dd = 1.0 - equity / self._g["peak"]
    if not self._g["tripped"] and dd >= self.guard_dd:
      self._g.update(tripped=True, trip_time=str(candle), trip_equity=equity)
      changed = True
      log.warning(f"GUARD TRIPPED [{candle}] equity={equity:.2f} peak={self._g['peak']:.2f} dd={dd:.4f} - no new entries from now")
    if changed:
      self._g_save()
    if self._g_updates % 288 == 0:  # daily heartbeat
      log.info(
        f"GUARD [{candle}] equity={equity:.2f} peak={self._g['peak']:.2f} dd={dd:.4f} tripped={self._g['tripped']} "
        f"updates={self._g_updates} fallbacks={self._g_fallbacks} blocked_entries={self._g_blocked_entries} blocked_adds={self._g_blocked_adds}"
      )

  def confirm_trade_entry(self, pair, order_type, amount, rate, time_in_force, current_time, entry_tag, side, **kwargs) -> bool:
    if self._g["tripped"]:
      self._g_blocked_entries += 1
      log.info(f"GUARD blocked entry [{current_time}] [{pair}] {side} {entry_tag}")
      return False
    return super().confirm_trade_entry(pair, order_type, amount, rate, time_in_force, current_time, entry_tag, side, **kwargs)

  def adjust_trade_position(self, trade: Trade, current_time: datetime, *args, **kwargs):
    result = super().adjust_trade_position(trade, current_time, *args, **kwargs)
    if self._g["tripped"] and result is not None:
      amount = result[0] if isinstance(result, tuple) else result
      if amount is not None and amount > 0:
        self._g_blocked_adds += 1
        log.info(f"GUARD blocked add [{current_time}] [{trade.pair}] stake={amount:.2f}")
        return None
    return result


class FutS5GuardT5(FutS5Guard):
  """Verification only (check 2): same brake at 5%, must trip inside a short window."""
  guard_dd = 0.05


class FutS5GuardStopHonored(FutS5Guard):
  """BACKTEST ONLY (2026-11-23): what FutS5Guard does in dry-run with stoploss_on_exchange=true.
  freqtrade forces order_types["stoploss_on_exchange"]=False in backtesting, so X7Safe's honour-the-stop
  branch never runs there; let stop_loss / trailing_stop_loss through unconditionally instead
  (same approach as X7SafeStopVariants.X7SafeStopHonored for the spot bot)."""

  def confirm_trade_exit(self, pair, trade, order_type, amount, rate, time_in_force, exit_reason, current_time, **kwargs) -> bool:
    if exit_reason in ("stop_loss", "trailing_stop_loss"):
      self._record_trigger("hard_stop", pair, current_time, f"reason={exit_reason}")
      return True
    return super().confirm_trade_exit(pair, trade, order_type, amount, rate, time_in_force, exit_reason, current_time, **kwargs)
