"""reports/CT20_DONCHIAN_2026-11-19.md: the daily simulator. Rules are section 1.2 to 1.7 of that report.

Import only. tools/experiments/ct20_check.py validates it, tools/experiments/ct20_eval.py runs the arms.
"""
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "tools/experiments")
from t3_data import STABLE, WRAPPED  # noqa: E402

CACHE = Path("user_data/data_ct20")
LOOKBACKS = (5, 10, 20, 30, 60, 90, 150, 250, 360)
K = len(LOOKBACKS)
C0 = 10_000.0
START, END = "2020-01-01", "2026-11-18"
WINDOWS = {
  "A": ("2020-01-01", "2026-11-18"), "P": ("2020-01-01", "2025-03-19"), "O": ("2025-03-20", "2026-11-18"),
  "L": ("2025-02-16", "2026-11-02"), "R": ("2026-08-30", "2026-11-02"),
}
FIXES = json.loads((CACHE / "fixes.json").read_text()) if (CACHE / "fixes.json").exists() else {}


def excluded(base):
  if base in STABLE or base in WRAPPED:
    return True
  return len(base) > 4 and base.endswith(("UP", "DOWN", "BULL", "BEAR"))


def split_segments(coin, x, cuts=()):
  """A hole over 3 days, or a recorded migration date, ends the coin; what follows is a new coin."""
  gaps = x.index.to_series().diff().dt.days
  at = [i for i, g in enumerate(gaps) if g > 3] + [int(x.index.searchsorted(pd.Timestamp(d))) for d in cuts]
  cut = [0] + sorted(set(at)) + [len(x)]
  return {coin if k == 0 else f"{coin}#{k + 1}": x.iloc[cut[k]:cut[k + 1]] for k in range(len(cut) - 1)}


def load_frames(cache=CACHE):
  out = {}
  for f in sorted(cache.glob("*_USDT-1d.feather")):
    coin = f.name.split("_USDT")[0]
    x = pd.read_feather(f).set_index("date").sort_index()
    x.index = pd.DatetimeIndex(x.index).normalize()
    out.update(split_segments(coin, x[["open", "high", "low", "close", "quote_volume"]].astype(float), FIXES.get(coin, ())))
  return out


def signal_path(c, has, n):
  """Section 1.4: 1 while the n-day model is long."""
  out = np.zeros(len(c), dtype=np.int8)
  if len(c) < n:
    return out
  w = np.lib.stride_tricks.sliding_window_view(c, n)
  up, dn = w.max(axis=1).tolist(), w.min(axis=1).tolist()
  px, live = c.tolist(), has.tolist()
  state, trail = 0, 0.0
  for k in range(n - 1, len(px)):
    if live[k]:
      u, x = up[k - n + 1], px[k]
      mid = 0.5 * (u + dn[k - n + 1])
      if state == 0:
        if x == u:
          state, trail = 1, mid
      elif x <= trail:
        state = 0
      else:
        trail = max(trail, mid)
    out[k] = state
  return out


def needs_rebalance(current, target, threshold):
  return target > 0 and abs(current - target) / target > threshold


class Panel:
  def __init__(self, frames, use_exclusions=True):
    self.names = sorted(frames)
    self.ix = {n: j for j, n in enumerate(self.names)}
    self.dates = pd.date_range(min(x.index[0] for x in frames.values()), max(x.index[-1] for x in frames.values()), freq="D")
    T, N = len(self.dates), len(self.names)
    self.T, self.N = T, N
    self.close, self.open, self.qv = np.full((T, N), np.nan), np.full((T, N), np.nan), np.full((T, N), np.nan)
    self.has = np.zeros((T, N), dtype=bool)
    self.first, self.last = np.zeros(N, dtype=int), np.zeros(N, dtype=int)
    self.pos = np.zeros((T, N, K), dtype=np.int8)
    for j, name in enumerate(self.names):
      x = frames[name]
      i = self.dates.get_indexer(x.index)
      a, z = int(i[0]), int(i[-1])
      self.first[j], self.last[j] = a, z
      self.has[i, j] = True
      self.open[i, j], self.qv[i, j] = x["open"].values, x["quote_volume"].values
      self.close[a:z + 1, j] = pd.Series(x["close"].values, index=i).reindex(range(a, z + 1)).ffill().values
      for m, n in enumerate(LOOKBACKS):
        self.pos[a:z + 1, j, m] = signal_path(self.close[a:z + 1, j], self.has[a:z + 1, j], n)
    ret = np.full((T, N), np.nan)
    ret[1:] = self.close[1:] / self.close[:-1] - 1
    self.ret = ret
    self.sigma = pd.DataFrame(ret).rolling(90, min_periods=90).std(ddof=1).values * np.sqrt(365)
    self.med_qv = pd.DataFrame(self.qv).rolling(30, min_periods=1).median().values
    self.med_abs = pd.DataFrame(np.where(self.has, np.abs(ret), np.nan)).rolling(30, min_periods=1).median().values
    self.blocked = np.array([use_exclusions and excluded(n.split("#")[0]) for n in self.names])

  def select(self, t, slots=20):
    """Section 1.3, using nothing after day t."""
    ok = (self.first <= t) & (t <= self.last) & ((t < self.last) | (self.last == self.T - 1)) & (t - self.first >= 365) & ~self.blocked
    with np.errstate(invalid="ignore"):
      ok &= self.med_qv[t] >= 2e6
    return sorted(np.flatnonzero(ok).tolist(), key=lambda c: (-self.med_qv[t, c], self.names[c]))[:slots]


@dataclass
class Arm:
  name: str
  fee: float
  execution: str  # "close" = same close, "open" = next open
  cap: bool  # True = spot: total position at most 100% of equity
  threshold: float = 0.20
  slots: int = 20
  universe: tuple = ()  # fixed coin names, for the checks only
  exit_rules: bool = True
  trace: bool = False


PAPER = Arm("PAPER", 0.0010, "close", False)
MAIN = Arm("MAIN", 0.0025, "open", True)
STRESS = Arm("STRESS", 0.0050, "open", True)


class Book:
  __slots__ = ("q", "sig", "acct", "last")

  def __init__(self, px):
    self.q, self.sig, self.acct, self.last = np.zeros(K), np.zeros(K, dtype=np.int8), 0.0, px


def simulate(p, arm, start=START, end=END):
  i0, iz = p.dates.get_loc(pd.Timestamp(start)) - 1, p.dates.get_loc(pd.Timestamp(end))
  cash = C0
  held, removed, pending = {}, set(), {}
  pnl, sleeve = np.zeros(p.N), np.zeros(K)
  entries = np.zeros(K, dtype=int)
  turnover, costs = {}, {}
  eq, expo, trace, universes = {}, {}, {}, {}
  stat = {"min_cash": C0, "cap_days": 0, "cash_scaled": 0, "max_coins": 0, "delisted": []}
  fixed = [p.ix[n] for n in arm.universe]

  def mark(c, px):
    b = held[c]
    d = b.q * (px - b.last)
    pnl[c] += d.sum()
    sleeve[:] += d
    b.last = px

  def apply(t, c, px, delta, targets, scale):
    nonlocal cash
    b = held[c]
    net = float(delta.sum()) * scale
    notional = abs(net) * px
    cost = arm.fee * notional
    flow = -net * px - cost
    b.q += delta * scale
    cash += flow
    b.acct += flow
    pnl[c] -= cost
    turnover[t] = turnover.get(t, 0.0) + notional
    costs[t] = costs.get(t, 0.0) + cost
    for n, value in targets.items():
      on = int(value > 0)
      entries[n] += int(on and not b.sig[n])
      b.sig[n] = on

  def execute(t, orders, prices):
    sells, buys = [], []
    for c, targets in orders.items():
      if c not in held or not p.has[t, c] or not prices[t, c] > 0:
        continue
      px = float(prices[t, c])
      if arm.execution == "open":
        mark(c, px)
      delta = np.zeros(K)
      for n, value in targets.items():
        delta[n] = value / px - held[c].q[n]
      (sells if delta.sum() < 0 else buys).append((c, px, delta, targets))
    for r in sells:
      apply(t, r[0], r[1], r[2], r[3], 1.0)
    need = sum(float(r[2].sum()) * r[1] * (1 + arm.fee) for r in buys)
    scale = 1.0
    if arm.cap and need > cash:
      scale = max(cash, 0.0) / need
      stat["cash_scaled"] += 1
    for r in buys:
      apply(t, r[0], r[1], r[2], r[3], scale)

  for t in range(i0, iz + 1):
    if t > i0 and pending:
      execute(t, pending, p.open)
      pending = {}
    for c in held:
      mark(c, float(p.close[t, c]))
    for c in [c for c in held if t == p.last[c] and t < p.T - 1]:
      px, units = float(p.close[t, c]), float(held[c].q.sum())
      cost = arm.fee * units * px
      cash += units * px - cost
      pnl[c] -= cost
      if units > 0:
        stat["delisted"].append((str(p.dates[t].date()), p.names[c], round(units * px, 2)))
        turnover[t] = turnover.get(t, 0.0) + units * px
        costs[t] = costs.get(t, 0.0) + cost
      del held[c]
      removed.discard(c)
    equity = cash + sum(float(b.q.sum()) * float(p.close[t, c]) for c, b in held.items())

    if p.dates[t].is_month_end or t == i0:
      chosen = fixed if fixed else p.select(t, arm.slots)
      universes[p.dates[t]] = [p.names[c] for c in chosen]
      removed.update(c for c in held if c not in chosen)
      for c in chosen:
        removed.discard(c)
        held.setdefault(c, Book(float(p.close[t, c])))
        held[c].acct = equity / arm.slots - float(held[c].q.sum()) * float(p.close[t, c])
    elif arm.exit_rules:
      removed.update(c for c in held if c not in removed and (p.med_qv[t, c] < 1e6 or p.med_abs[t, c] < 0.005))

    weights, total = {}, 0.0
    for c, b in held.items():
      if c in removed:
        continue
      s = p.sigma[t, c]
      base = min(0.25 / s, 2.0) if np.isfinite(s) and s > 0 else 0.0
      w = base * p.pos[t, c].astype(float)
      capital = b.acct + float(b.q.sum()) * float(p.close[t, c])
      weights[c] = (w, capital)
      total += float(w.sum()) / K * capital
    shrink = 1.0
    if arm.cap and total > equity:
      shrink = equity / total
      stat["cap_days"] += 1

    orders = {}
    for c in removed:
      if c in held:
        targets = {n: 0.0 for n in range(K) if held[c].q[n] != 0 or held[c].sig[n]}
        if targets:
          orders[c] = targets
    for c, (w, capital) in weights.items():
      b, unit, targets = held[c], capital / K, {}
      for n in range(K):
        on, goal = int(p.pos[t, c, n]), float(w[n]) * shrink
        if on != b.sig[n]:
          targets[n] = goal * unit if on else 0.0
        elif on and unit > 0 and needs_rebalance(float(b.q[n]) * float(p.close[t, c]) / unit, goal, arm.threshold):
          targets[n] = goal * unit
      if targets:
        orders[c] = targets
    if arm.execution == "close":
      execute(t, orders, p.close)
    else:
      pending = orders

    for c in [c for c in removed if c in held and not held[c].q.any() and c not in pending]:
      del held[c]
      removed.discard(c)
    value = sum(float(b.q.sum()) * float(p.close[t, c]) for c, b in held.items())
    eq[p.dates[t]], expo[p.dates[t]] = cash + value, value / (cash + value)
    stat["min_cash"] = min(stat["min_cash"], cash)
    stat["max_coins"] = max(stat["max_coins"], sum(1 for b in held.values() if b.q.any()))
    if arm.trace:
      trace[p.dates[t]] = sorted((p.names[c], tuple(np.round(b.q, 10).tolist())) for c, b in held.items())

  return {
    "eq": pd.Series(eq), "expo": pd.Series(expo), "pnl": pd.Series(pnl, index=p.names), "sleeve": pd.Series(sleeve, index=LOOKBACKS),
    "entries": pd.Series(entries, index=LOOKBACKS), "turnover": pd.Series({p.dates[t]: v for t, v in turnover.items()}, dtype=float),
    "costs": pd.Series({p.dates[t]: v for t, v in costs.items()}, dtype=float), "universes": universes, "stat": stat, "trace": trace,
  }


def window(eq, a, z):
  """Equity from the close before day a through day z."""
  return eq.loc[pd.Timestamp(a) - pd.Timedelta(days=1):pd.Timestamp(z)]


def stats(e):
  r = e.pct_change().dropna()
  days = len(r)
  ret = e.iloc[-1] / e.iloc[0] - 1
  dd = float(-(e / e.cummax() - 1).min())
  ann = (1 + ret) ** (365 / days) - 1 if ret > -1 else -1.0
  sharpe = float(r.mean() / r.std() * np.sqrt(365)) if r.std() > 0 else float("nan")
  return {"ret": ret * 100, "dd": dd * 100, "ann": ann * 100, "vol": float(r.std() * np.sqrt(365) * 100), "sharpe": sharpe, "ret_dd": ret / dd if dd else float("nan"), "days": days}
