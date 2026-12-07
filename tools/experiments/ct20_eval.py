"""reports/CT20_DONCHIAN_2026-11-19.md: run PAPER, MAIN and STRESS, then apply sections 1.8, 1.9 and 1.12.

Run tools/experiments/ct20_data.py and `ct20_check.py validate` first. From the repo root with PYTHONUTF8=1.
Output: scratch/ct20.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "tools/experiments")
sys.path.insert(0, "scripts")
import ct20_sim as s  # noqa: E402

OUT = Path("scratch/ct20")
PAPER_TABLE2 = {5: 292, 10: 156, 20: 78, 30: 49, 60: 28, 90: 20, 150: 15, 250: 9, 360: 5}  # BTC trades, 2015-01-01 to 2025-03-19
PAPER_YEARS = (pd.Timestamp("2025-03-19") - pd.Timestamp("2015-01-01")).days / 365


def line(st):
  return f"ret {st['ret']:+8.2f}%  dd {st['dd']:6.2f}%  ann {st['ann']:+7.2f}%  vol {st['vol']:5.1f}%  sharpe {st['sharpe']:5.2f}  ret/dd {st['ret_dd']:6.2f}"


def baseline():
  from export_baselines import load_stats
  from nfi_backtest_lib import USER_DATA, _rebuild_equity_curve

  e = _rebuild_equity_curve(load_stats("exp-OURS-S-comm-L"), USER_DATA / "data" / "binance")
  i = pd.DatetimeIndex(e.index)
  e.index = (i.tz_convert("UTC") if i.tz is not None else i.tz_localize("UTC")).tz_localize(None).normalize()
  return e.groupby(level=0).last()


if __name__ == "__main__":
  OUT.mkdir(parents=True, exist_ok=True)
  p = s.Panel(s.load_frames())
  runs = {arm.name: s.simulate(p, arm) for arm in (s.PAPER, s.MAIN, s.STRESS)}
  btc = pd.Series(p.close[:, p.ix["BTC"]], index=p.dates)
  S = {(a, w): s.stats(s.window(r["eq"], *ab)) for a, r in runs.items() for w, ab in s.WINDOWS.items()}
  B = {w: s.stats(s.window(btc, *ab)) for w, ab in s.WINDOWS.items()}
  for name, r in runs.items():
    r["eq"].to_csv(OUT / f"eq_{name}.csv", header=["equity"])

  print("=== windows")
  for w in s.WINDOWS:
    for a in runs:
      print(f"{a:7s} {w}  {line(S[a, w])}")
    print(f"{'BTC':7s} {w}  {line(B[w])}")

  main = runs["MAIN"]
  coin = main["pnl"]
  top3 = coin.nlargest(3)
  rest = float(coin.sum() - top3.sum())
  checks = [
    ("1 PAPER P sharpe >= 0.80", f"{S['PAPER', 'P']['sharpe']:.2f}", S["PAPER", "P"]["sharpe"] >= 0.80),
    ("2 MAIN O ret > 0", f"{S['MAIN', 'O']['ret']:+.2f}%", S["MAIN", "O"]["ret"] > 0),
    ("3 MAIN O sharpe >= 0.50", f"{S['MAIN', 'O']['sharpe']:.2f}", S["MAIN", "O"]["sharpe"] >= 0.50),
    ("4 MAIN O dd <= 15%", f"{S['MAIN', 'O']['dd']:.2f}%", S["MAIN", "O"]["dd"] <= 15),
    ("5 MAIN O sharpe >= BTC O", f"{S['MAIN', 'O']['sharpe']:.2f} vs {B['O']['sharpe']:.2f}", S["MAIN", "O"]["sharpe"] >= B["O"]["sharpe"]),
    ("6 MAIN A pnl without top 3 coins > 0", f"{rest:+.0f} (top 3: {', '.join(f'{k} {v:+.0f}' for k, v in top3.items())})", rest > 0),
    ("7 STRESS A sharpe >= 0.50", f"{S['STRESS', 'A']['sharpe']:.2f}", S["STRESS", "A"]["sharpe"] >= 0.50),
  ]
  print("\n=== 1.8 verdict:", "PASS" if all(c[2] for c in checks) else "FAIL", f"({sum(c[2] for c in checks)}/7)")
  for name, val, ok in checks:
    print(f"  {name:38s} {val:60s} {'ok' if ok else 'NO'}")

  print("\n=== 1.9 complement to X7Safe (exp-OURS-S-comm-L)")
  base = baseline()
  m = main["eq"]
  a, z = pd.Timestamp(s.WINDOWS["O"][0]) - pd.Timedelta(days=1), min(base.index[-1], m.index[-1])
  idx = base.loc[a:z].index.intersection(m.loc[a:z].index)
  ra, rb = base.loc[idx].pct_change().dropna(), m.loc[idx].pct_change().dropna()
  blend = pd.concat([pd.Series([1.0], index=idx[:1]), (1 + (ra + rb) / 2).cumprod()])
  sb, sm, sx = s.stats(base.loc[idx]), s.stats(m.loc[idx]), s.stats(blend)
  corr = float(ra.corr(rb))
  print(f"  overlap {idx[0].date()} .. {idx[-1].date()} ({len(idx) - 1} days)")
  print(f"  X7Safe   {line(sb)}")
  print(f"  CT20     {line(sm)}")
  print(f"  50/50    {line(sx)}")
  b1, b2 = corr < 0.5, sx["ret_dd"] >= 1.1 * sb["ret_dd"]
  print(f"  B1 corr {corr:.3f} < 0.5: {'ok' if b1 else 'NO'}")
  print(f"  B2 blend ret/dd {sx['ret_dd']:.2f} >= 1.1 x {sb['ret_dd']:.2f}: {'ok' if b2 else 'NO'}")
  print(f"  -> {'complements X7Safe' if b1 and b2 else 'no complement value'}")
  down = ra < 0
  print(f"  on X7Safe's losing days: X7Safe mean {ra[down].mean() * 100:+.3f}%, CT20 mean {rb[down].mean() * 100:+.3f}%")

  print("\n=== 1.12 information only")
  for name, r in runs.items():
    e, x = r["eq"], r["expo"].iloc[1:]
    years = (e.index[-1] - e.index[0]).days / 365
    yearly = " ".join(f"{y}:{(g.iloc[-1] / e[e.index < g.index[0]].iloc[-1] - 1) * 100:+.1f}%" for y, g in e.iloc[1:].groupby(e.index[1:].year))
    print(f"{name}: avg exposure {x.mean() * 100:.1f}% (max {x.max() * 100:.1f}%), turnover {r['turnover'].sum() / e.mean() / years:.1f}x per year, costs {r['costs'].sum():.0f} USDT, "
          f"cap days {r['stat']['cap_days']}, scaled buys {r['stat']['cash_scaled']}, min cash {r['stat']['min_cash']:.0f}")
    print(f"  by year {yearly}")
    print(f"  by year dd " + " ".join(f"{y}:{float(-(g / g.cummax() - 1).min()) * 100:.1f}%" for y, g in e.groupby(e.index.year)))
  print("MAIN sleeve gross pnl:", ", ".join(f"{n}d {v:+.0f}" for n, v in main["sleeve"].items()))
  print("MAIN sleeve entries:", ", ".join(f"{n}d {v}" for n, v in main["entries"].items()))
  print("MAIN best coins:", ", ".join(f"{k} {v:+.0f}" for k, v in coin.nlargest(8).items()))
  print("MAIN worst coins:", ", ".join(f"{k} {v:+.0f}" for k, v in coin.nsmallest(8).items()))
  print(f"MAIN coins traded {(coin != 0).sum()}")
  print("MAIN delisted while held:", main["stat"]["delisted"] or "none")
  uni = main["universes"]
  print(f"monthly lists: {len(uni)}; smallest {min(len(v) for v in uni.values())}; distinct coins {len({c for v in uni.values() for c in v})}")
  pd.DataFrame([{"month": d.date(), "coins": " ".join(v)} for d, v in uni.items()]).to_csv(OUT / "universe_main.csv", index=False)

  j = p.ix["BTC"]
  span = (pd.Timestamp("2025-03-19") - p.dates[p.first[j] + 360]).days / 365
  a0, a1 = p.first[j] + 360, p.dates.get_loc(pd.Timestamp("2025-03-19"))
  print(f"BTC trades per year by lookback, here {p.dates[a0].date()}..2025-03-19 vs the paper's table 2:")
  for m_, n in enumerate(s.LOOKBACKS):
    x = p.pos[a0:a1 + 1, j, m_]
    ours = int(((x[1:] == 1) & (x[:-1] == 0)).sum()) / span
    print(f"  {n:3d}d  ours {ours:5.1f}/yr  paper {PAPER_TABLE2[n] / PAPER_YEARS:5.1f}/yr")
