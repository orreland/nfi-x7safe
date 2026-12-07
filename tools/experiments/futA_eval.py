"""Plan A futures evaluation (reports/FUTURES_A_2026-11-12.md 1.1, 1.5). Read-only on backtest results.

Drawdown = max drawdown of the HOURLY mark-to-market equity curve, rebuilt from every fill
(buy +qty / sell -qty, so shorts work the same way) and marked at the pair's 1h close
(futures data for futures runs, spot data for SPOT). Funding fees and fees are booked at trade close,
so the rebuilt final equity must match freqtrade's final balance (recon_err is printed).
Also printed: freqtrade's own realized-only max_drawdown_account, for reference.
usage: python -I tools/experiments/futA_eval.py RUN [RUN ...]   (RUN = futA-<name>)
"""

import glob
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(r"D:\NostalgiaForInfinity")
BT = ROOT / "user_data" / "backtest_results"
DATA = ROOT / "user_data" / "data" / "binance"


def load(run):
  d = BT / run
  z = sorted(glob.glob(str(d / "backtest-result-*.zip")))
  if not z:
    return None
  with zipfile.ZipFile(z[-1]) as zf:
    name = [n for n in zf.namelist() if n.endswith(".json") and "_config" not in n and "meta" not in n][0]
    return next(iter(json.loads(zf.read(name))["strategy"].values()))


_px = {}


def closes(pair, futures):
  key = (pair, futures)
  if key not in _px:
    if futures:
      f = DATA / "futures" / f"{pair.replace('/', '_').replace(':', '_')}-1h-futures.feather"
    else:
      f = DATA / f"{pair.replace('/', '_')}-1h.feather"
    _px[key] = pd.read_feather(f, columns=["date", "close"]).set_index("date")["close"] if f.exists() else None
  return _px[key]


def equity(s):
  trades = s["trades"]
  futures = s.get("trading_mode", "spot") == "futures" or any(":" in t["pair"] for t in trades)
  start = pd.Timestamp(s["backtest_start"], tz="UTC").floor("h")
  end = pd.Timestamp(s["backtest_end"], tz="UTC").ceil("h")
  idx = pd.date_range(start, end, freq="1h")
  cash = pd.Series(0.0, index=idx)
  qty = {}
  for t in trades:
    for o in t.get("orders") or []:
      ts = o.get("order_filled_timestamp")
      if ts is None:
        continue
      ts = pd.to_datetime(ts, unit="ms", utc=True).ceil("h")
      amt = o.get("amount") or 0.0
      cost = o.get("cost") or amt * (o.get("safe_price") or 0.0)
      buy = o.get("ft_order_side") == "buy"
      q = qty.setdefault(t["pair"], pd.Series(0.0, index=idx))
      if ts in q.index:
        q.loc[ts:] += amt if buy else -amt
        cash.loc[ts:] += -cost if buy else cost
    # fees + funding: whatever the order flow does not explain, booked at close
    flow = sum(((-1 if o.get("ft_order_side") == "buy" else 1) * (o.get("cost") or 0.0)) for o in t.get("orders") or [] if o.get("order_filled_timestamp"))
    close_ts = pd.Timestamp(t["close_date"]).tz_convert("UTC").ceil("h") if t.get("close_date") else end
    if close_ts in cash.index:
      cash.loc[close_ts:] += t["profit_abs"] - flow
  eq = pd.Series(s["starting_balance"], index=idx) + cash
  for p, q in qty.items():
    px = closes(p, futures)
    if px is None:
      continue
    eq += q * px.reindex(idx).ffill().fillna(0.0)
  return eq


def dd(curve):
  return float(-(curve / curve.cummax() - 1).min() * 100)


def summary(run):
  s = load(run)
  if s is None:
    return None
  tr = s["trades"]
  eq = equity(s)
  ret = s["profit_total"] * 100
  mdd = dd(eq)
  top3 = sorted((t["profit_abs"] for t in tr), reverse=True)[:3]
  longs = [t for t in tr if not t.get("is_short")]
  shorts = [t for t in tr if t.get("is_short")]
  return {
    "run": run, "ret": ret, "dd": mdd, "ratio": ret / mdd if mdd else float("nan"),
    "dd_realized": s.get("max_drawdown_account", 0) * 100,
    "recon_err": abs(eq.iloc[-1] - s["final_balance"]) / s["final_balance"] * 100,
    "n": len(tr), "liq": sum(1 for t in tr if t["exit_reason"] == "liquidation"),
    "ex_top3": sum(t["profit_abs"] for t in tr) - sum(top3),
    "long_n": len(longs), "long_abs": sum(t["profit_abs"] for t in longs),
    "short_n": len(shorts), "short_abs": sum(t["profit_abs"] for t in shorts),
    "funding": sum(t.get("funding_fees") or 0.0 for t in tr),
    "lev": sorted({t.get("leverage", 1) for t in tr}),
    "exits": Counter(classify(t["exit_reason"]) for t in tr),
    "worst": sorted(((round(t["profit_abs"], 1), t["pair"].split("/")[0], "S" if t.get("is_short") else "L", t["exit_reason"][:24]) for t in tr))[:5],
    "open_end": sum(1 for t in tr if t["exit_reason"] == "force_exit"),
  }


def classify(r):
  r = str(r)
  for k in ("liquidation", "stop_loss", "doom", "time_stop", "force_exit", "derisk", "stoploss"):
    if k in r:
      return k
  return "strategy"


if __name__ == "__main__":
  for run in sys.argv[1:]:
    m = summary(run)
    if m is None:
      print(f"{run}: no result")
      continue
    print(f"{m['run']:16s} ret {m['ret']:8.2f}%  ddMTM {m['dd']:6.2f}%  ratio {m['ratio']:6.2f}  ddRealized {m['dd_realized']:5.2f}%  recon {m['recon_err']:.3f}%"
          f"  n {m['n']}  liq {m['liq']}  exTop3 {m['ex_top3']:9.1f}  L {m['long_n']}/{m['long_abs']:.0f}  S {m['short_n']}/{m['short_abs']:.0f}"
          f"  funding {m['funding']:.1f}  lev {m['lev']}  forceExit {m['open_end']}")
    print(f"{'':16s} exits {dict(m['exits'])}  worst {m['worst']}")
