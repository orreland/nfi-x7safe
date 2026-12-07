"""reports/CT20_DONCHIAN_2026-11-19.md 1.2, 1.3 and 1.10: checks done before looking at any strategy result.

  python tools/experiments/ct20_check.py data      big price moves and the monthly coin lists
  python tools/experiments/ct20_check.py validate  V1 to V4 (prints pass or fail, never a return)

Run from the repo root with PYTHONUTF8=1. Output: scratch/ct20.
"""
import dataclasses
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "tools/experiments")
import ct20_sim as s  # noqa: E402

OUT = Path("scratch/ct20")
RESULTS = []


def check(name, ok, detail=""):
  RESULTS.append(bool(ok))
  print(f"  {'ok  ' if ok else 'FAIL'} {name}{'  ' + str(detail) if detail else ''}", flush=True)


def frame(closes, start="2021-01-01", opens=None, qv=1e9):
  c = np.asarray(closes, dtype=float)
  o = c if opens is None else np.asarray(opens, dtype=float)
  q = np.full(len(c), qv) if np.isscalar(qv) else np.asarray(qv, dtype=float)
  return pd.DataFrame({"open": o, "high": c, "low": c, "close": c, "quote_volume": q}, index=pd.date_range(start, periods=len(c), freq="D"))


def wave(n, base=100.0, seed=1):
  r = np.random.default_rng(seed).normal(0.002, 0.03, n)
  return base * np.cumprod(1 + r)


def fixed(name, fee=0.0, execution="close", cap=False, threshold=0.2, coins=("AAA",), exits=False):
  return s.Arm(name, fee, execution, cap, threshold, len(coins), tuple(coins), exits)


def v1():
  print("V1 hand-computed cases")
  path = lambda c, has=None: s.signal_path(np.asarray(c, dtype=float), np.ones(len(c), dtype=bool) if has is None else np.asarray(has), 5).tolist()
  check("entry, rising stop, exit, new entry", path([10, 11, 12, 13, 14, 15, 14, 13, 12, 16]) == [0, 0, 0, 0, 1, 1, 1, 0, 0, 1])
  check("stop never moves down", path([10, 10, 10, 10, 30, 29, 28, 27, 26, 29, 27.9]) == [0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 0])
  check("no signal on a day without a candle", path([10] * 6, [1, 1, 1, 1, 0, 1]) == [0, 0, 0, 0, 0, 1])
  check("short history stays flat", path([1, 2, 3]) == [0, 0, 0])

  x = wave(200)
  p = s.Panel({"AAA": frame(x)}, use_exclusions=False)
  r = x[1:] / x[:-1] - 1
  check("sigma is the 90-day sample stdev x sqrt(365)", abs(p.sigma[150, 0] - np.std(r[60:150], ddof=1) * np.sqrt(365)) < 1e-12)

  check("20% rule: 16.7% off keeps the position", not s.needs_rebalance(0.25, 0.30, 0.2))
  check("20% rule: 23.3% off rebalances", s.needs_rebalance(0.23, 0.30, 0.2))
  check("20% rule: flat target never rebalances", not s.needs_rebalance(0.23, 0.0, 0.2))

  check("hole of 3 days keeps one coin", len(s.split_segments("X", frame(wave(20)).drop(pd.date_range("2021-01-08", periods=2)))) == 1)
  check("hole over 3 days starts a new coin", list(s.split_segments("X", frame(wave(20)).drop(pd.date_range("2021-01-08", periods=4)))) == ["X", "X#2"])

  # cost and fill price
  n = 160
  flat = np.full(n, 100.0)
  p = s.Panel({"AAA": frame(flat)}, use_exclusions=False)
  p.sigma[:] = 0.5
  p.pos[:] = 0
  p.pos[:, 0, 0] = 1
  day = str(p.dates[120].date())
  a = s.simulate(p, fixed("a", fee=0.001), day, str(p.dates[130].date()))
  want = s.C0 - 0.001 * (0.5 * s.C0 / s.K)
  check("same-close fill pays the fee on the traded value", abs(a["eq"].iloc[0] - want) < 1e-6, a["eq"].iloc[0])

  o = flat.copy()
  o[120] = 102.0
  p2 = s.Panel({"AAA": frame(flat, opens=o)}, use_exclusions=False)
  p2.sigma[:] = 0.5
  p2.pos[:] = 0
  p2.pos[:, 0, 0] = 1
  b = s.simulate(p2, fixed("b", fee=0.001, execution="open"), day, str(p2.dates[120].date()))
  notional = 0.5 * s.C0 / s.K
  want = s.C0 - 0.001 * notional + notional / 102.0 * (100.0 - 102.0)
  check("next-open fill uses the next day's open", abs(b["eq"].iloc[-1] - want) < 1e-6, b["eq"].iloc[-1])

  # offsetting sleeves are netted
  p3 = s.Panel({"AAA": frame(flat)}, use_exclusions=False)
  p3.sigma[:] = 0.5
  p3.pos[:] = 0
  p3.pos[:125, 0, 0] = 1
  p3.pos[125:, 0, 1] = 1
  c = s.simulate(p3, fixed("c", fee=0.001), day, str(p3.dates[130].date()))
  check("a sale and a purchase on one day are netted", c["costs"].get(p3.dates[125], 0.0) < 0.001, c["costs"].get(p3.dates[125], 0.0))

  # 20% rule inside the simulator
  p4 = s.Panel({"AAA": frame(flat)}, use_exclusions=False)
  p4.pos[:] = 0
  p4.pos[:, 0, 0] = 1
  p4.sigma[:] = 0.5
  p4.sigma[124:] = 0.5 / 1.15
  p4.sigma[128:] = 0.5 / 1.30
  d = s.simulate(p4, fixed("d", fee=0.001), day, str(p4.dates[126].date()))
  e = s.simulate(p4, fixed("e", fee=0.001), day, str(p4.dates[130].date()))
  check("target 15% higher does not trade", p4.dates[124] not in d["turnover"].index)
  check("target 30% higher trades", p4.dates[128] in e["turnover"].index)

  # delisting
  p5 = s.Panel({"AAA": frame(flat[:125]), "BBB": frame(flat)}, use_exclusions=False)
  p5.sigma[:] = 0.5
  p5.pos[:] = 0
  p5.pos[:, :, 0] = 1
  f = s.simulate(p5, fixed("f", fee=0.001, coins=("AAA", "BBB")), day, str(p5.dates[130].date()))
  check("a delisted coin is sold at its last close", f["stat"]["delisted"] and f["stat"]["delisted"][0][1] == "AAA", f["stat"]["delisted"])

  # spot cap
  p6 = s.Panel({"AAA": frame(wave(160, seed=2)), "BBB": frame(wave(160, seed=3))}, use_exclusions=False)
  p6.sigma[:] = 0.05
  p6.pos[:] = 1
  g = s.simulate(p6, fixed("g", fee=0.001, execution="open", cap=True, coins=("AAA", "BBB")), day, str(p6.dates[150].date()))
  check("spot cap keeps exposure at or below 100%", g["expo"].max() <= 1 + 1e-9 and g["stat"]["min_cash"] >= -1e-9, round(float(g["expo"].max()), 6))

  # liquidity exit, no rebuy before the next monthly list
  qv = np.full(n, 1e9)
  qv[80:150] = 1e5
  p7 = s.Panel({"AAA": frame(flat, qv=qv, start="2021-01-01")}, use_exclusions=False)
  p7.sigma[:] = 0.5
  p7.pos[:] = 0
  p7.pos[:, 0, 0] = 1
  a0 = int(np.searchsorted(p7.dates, pd.Timestamp("2021-03-20")))
  p7.med_qv[:] = 1e9
  p7.med_qv[a0:] = 1e5
  p7.med_abs[:] = 0.01
  h = s.simulate(p7, fixed("h", exits=True), "2021-03-01", "2021-04-05")
  check("low-volume coin is sold mid-month", h["expo"].loc["2021-03-25":"2021-03-30"].max() == 0)
  check("it can return at the next monthly list", h["expo"].loc["2021-03-31"] > 0)

  # monthly list
  frames = {f"C{i:02d}": frame(flat[:1] .repeat(400), start="2020-01-01", qv=1e7 + i * 1e5) for i in range(22)}
  frames["USDC"] = frame(flat[:1].repeat(400), start="2020-01-01", qv=1e12)
  frames["BTCUP"] = frame(flat[:1].repeat(400), start="2020-01-01", qv=1e12)
  frames["YOUNG"] = frame(flat[:1].repeat(300), start="2020-04-05", qv=1e12)
  frames["THIN"] = frame(flat[:1].repeat(400), start="2020-01-01", qv=1e6)
  p8 = s.Panel(frames)
  t = 399
  got = {p8.names[c] for c in p8.select(t)}
  check("list: top 20 by volume, exclusions and age respected", got == {f"C{i:02d}" for i in range(2, 22)}, sorted(got)[:3])


def independent_btc(start, end):
  x = s.load_frames()["BTC"]
  idx = pd.date_range(x.index[0], x.index[-1], freq="D")
  has = pd.Series(idx.isin(x.index), index=idx)
  c = x["close"].reindex(idx).ffill()
  ret = c.pct_change()
  vol = ret.rolling(90).std() * np.sqrt(365)
  size = (0.25 / vol).clip(upper=2.0)
  total = pd.Series(0.0, index=idx)
  for n in s.LOOKBACKS:
    high, low = c.rolling(n).max(), c.rolling(n).min()
    long_, stop, state = [], None, False
    for day in idx:
      if has[day] and not np.isnan(high[day]):
        if state and c[day] <= stop:
          state, stop = False, None
        elif state:
          stop = max(stop, (high[day] + low[day]) / 2)
        elif c[day] >= high[day]:
          state, stop = True, (high[day] + low[day]) / 2
      long_.append(float(state))
    total += size.fillna(0.0) * pd.Series(long_, index=idx) / len(s.LOOKBACKS)
  r = (total.shift(1) * ret).loc[start:end]
  return s.C0 * (1 + r).cumprod()


def v2(p):
  print("V2 simulator against the paper's formula on BTC")
  arm = s.Arm("V2", 0.0, "close", False, 0.0, 1, ("BTC",), False)
  a = s.simulate(p, arm, "2019-01-01", s.END)["eq"].iloc[1:]
  b = independent_btc("2019-01-01", s.END)
  gap = abs(a.iloc[-1] / b.iloc[-1] - 1) * 100
  check("final equity differs by at most 0.01%", gap <= 0.01, f"gap {gap:.6f}%")
  check("largest daily gap at most 0.01%", float((a / b - 1).abs().max()) * 100 <= 0.01)


def v3(frames, p):
  print("V3 changing later data cannot change earlier decisions")
  cut = pd.Timestamp("2023-06-15")
  rng = np.random.default_rng(7)
  changed = {}
  for name, x in frames.items():
    y = x.copy()
    later = y.index > cut
    if later.any():
      f = rng.uniform(0.7, 1.3, int(later.sum()))
      for col in ("open", "high", "low", "close"):
        y.loc[later, col] = y.loc[later, col].values * f
      y.loc[later, "quote_volume"] = y.loc[later, "quote_volume"].values * rng.uniform(0.1, 3.0, int(later.sum()))
    changed[name] = y
  q = s.Panel(changed)
  arm = dataclasses.replace(s.MAIN, trace=True)
  a, b = s.simulate(p, arm, s.START, "2023-12-31"), s.simulate(q, arm, s.START, "2023-12-31")
  i = p.dates.get_loc(cut)
  check("signals up to the cut are identical", np.array_equal(p.pos[:i + 1], q.pos[:i + 1]))
  check("monthly lists up to the cut are identical", all(a["universes"][d] == b["universes"][d] for d in a["universes"] if d <= cut))
  check("holdings up to the cut are identical", all(a["trace"][d] == b["trace"][d] for d in a["trace"] if d <= cut))
  check("equity up to the cut is identical", a["eq"].loc[:cut].equals(b["eq"].loc[:cut]))
  check("the changed data does matter afterwards", not a["eq"].loc[cut:].equals(b["eq"].loc[cut:]))


def v4(p):
  print("V4 account invariants")
  for arm in (s.PAPER, s.MAIN, s.STRESS):
    r = s.simulate(p, arm)
    st = r["stat"]
    balance = abs(float(r["pnl"].sum()) - (float(r["eq"].iloc[-1]) - s.C0))
    check(f"{arm.name}: coin P&L adds up to the equity change", balance < 1e-5, f"gap {balance:.8f}")
    check(f"{arm.name}: at most 20 coins held", st["max_coins"] <= 20, st["max_coins"])
    check(f"{arm.name}: every monthly list has at most 20 coins", max(len(v) for v in r["universes"].values()) <= 20)
    if arm.cap:
      check(f"{arm.name}: cash never negative", st["min_cash"] >= -1e-6, round(st["min_cash"], 6))
      check(f"{arm.name}: exposure at most 100%", float(r["expo"].max()) <= 1 + 1e-9)


def data_report():
  OUT.mkdir(parents=True, exist_ok=True)
  frames = s.load_frames()
  p = s.Panel(frames)
  ends = [t for t in range(p.T) if p.dates[t].is_month_end and pd.Timestamp("2019-12-31") <= p.dates[t] <= pd.Timestamp(s.END)]
  lists = {p.dates[t]: p.select(t) for t in ends}
  rows = pd.DataFrame([{"month": d.date(), "rank": i + 1, "coin": p.names[c], "median_volume_musd": round(p.med_qv[p.dates.get_loc(d), c] / 1e6, 1)} for d, cs in lists.items() for i, c in enumerate(cs)])
  rows.to_csv(OUT / "universe.csv", index=False)
  used = sorted(set(rows.coin))
  print(f"segments {p.N}; months {len(lists)}; coins ever listed {len(used)}; smallest list {rows.groupby('month').size().min()} coins ({rows.groupby('month').size().idxmin()})")
  print("coins ever in a list:", " ".join(used))

  print("\nnames blocked only by the leveraged-token rule that would meet the volume test:")
  lev = [n for j, n in enumerate(p.names) if p.blocked[j] and n.split('#')[0] not in s.STABLE | s.WRAPPED and np.nanmax(p.med_qv[:, j]) >= 2e6]
  print(" ", " ".join(lev))

  print("\nlisted coins that look pegged (price within 10% of its median for the whole listed time):")
  for n in used:
    x = frames[n]["close"]
    if float((x / x.median() - 1).abs().max()) < 0.10:
      print("  ", n)

  moves = []
  listed = {(d, c) for d, cs in lists.items() for c in cs}
  in_list = {c: [d for d, k in listed if k == c] for c in {k for _, k in listed}}
  for j, n in enumerate(p.names):
    x = frames[n]
    r, gap = x["close"].pct_change(), x["open"] / x["close"].shift(1) - 1
    for day in r.index[(r.abs() >= 0.5) | (gap.abs() >= 0.3)]:
      near = any(pd.Timedelta(days=-400) <= day - d <= pd.Timedelta(days=62) for d in in_list.get(j, []))
      moves.append({"coin": n, "date": day.date(), "close_ret_pct": round(r[day] * 100, 1), "open_gap_pct": round(gap[day] * 100, 1),
                    "prev_close": x["close"].shift(1)[day], "open": x["open"][day], "close": x["close"][day], "volume_musd": round(x["quote_volume"][day] / 1e6, 2), "near_list": near})
  m = pd.DataFrame(moves).sort_values(["near_list", "coin", "date"], ascending=[False, True, True])
  m.to_csv(OUT / "big_moves.csv", index=False)
  print(f"\nmoves of 50% or more, or an opening gap of 30% or more: {len(m)}; on coins near a monthly list: {int(m.near_list.sum())}")
  print(m[m.near_list].to_string(index=False))


if __name__ == "__main__":
  mode = sys.argv[1] if len(sys.argv) > 1 else ""
  if mode == "data":
    data_report()
  elif mode == "validate":
    v1()
    frames = s.load_frames()
    panel = s.Panel(frames)
    v2(panel)
    v3(frames, panel)
    v4(panel)
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} checks passed")
    sys.exit(0 if all(RESULTS) else 1)
  else:
    sys.exit(__doc__)
