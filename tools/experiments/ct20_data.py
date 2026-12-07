"""reports/CT20_DONCHIAN_2026-11-19.md 1.2: download every Binance USDT spot pair as daily candles.

Public data only (data.binance.vision, plus api.binance.com klines for holes). No account or key.
Run from the repo root with PYTHONUTF8=1. Safe to re-run: finished coins are kept. Cache: user_data/data_ct20.
"""
import io
import json
import re
import sys
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

CACHE = Path("user_data/data_ct20")
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
BASE = "https://data.binance.vision/data/spot"
API = "https://api.binance.com/api/v3/klines"
LAST_DAY = pd.Timestamp("2026-11-18")
LAST_MONTH = "2026-10"
NOV_DAYS = [d.strftime("%Y-%m-%d") for d in pd.date_range("2026-11-01", LAST_DAY)]
COLS = ["open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume"]
NUM = ["open", "high", "low", "close", "volume", "quote_volume"]


def get(url, timeout=60):
  for attempt in range(5):
    try:
      with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()
    except urllib.error.HTTPError as e:
      if e.code in (400, 404):
        return None
      if attempt == 4:
        raise
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
      if attempt == 4:
        raise


def listing(prefix, pattern):
  out, marker = [], ""
  while True:
    xml = get(f"{S3}?prefix={prefix}&delimiter=/&marker={marker}").decode()
    out += re.findall(pattern, xml)
    if "<IsTruncated>true</IsTruncated>" not in xml:
      return out
    marker = re.search(r"<NextMarker>(.*?)</NextMarker>", xml).group(1)


def symbols():
  found = listing("data/spot/monthly/klines/", r"<Prefix>data/spot/monthly/klines/([A-Z0-9]+)/</Prefix>")
  return sorted(s for s in found if s.endswith("USDT") and len(s) > 4)


def parse(raw):
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
    txt = z.open(z.namelist()[0]).read().decode()
  df = pd.read_csv(io.StringIO(txt), header=0 if txt[:4] == "open" else None).iloc[:, :8]
  df.columns = COLS
  t = df["open_time"].astype("int64")
  t = t.where(t < 10**14, t // 1000)  # files from 2025 on use microseconds
  df["date"] = pd.to_datetime(t, unit="ms").dt.normalize()
  return df[["date"] + NUM].astype({c: float for c in NUM})


def api_day(sym, day):
  ms = int(day.timestamp() * 1000)
  try:
    raw = get(f"{API}?symbol={sym}&interval=1d&startTime={ms}&limit=1", timeout=30)
  except Exception:
    return None
  x = json.loads(raw) if raw else []
  if not x or int(x[0][0]) != ms:
    return None
  return {"date": day, **{k: float(x[0][i]) for i, k in ((1, "open"), (2, "high"), (3, "low"), (4, "close"), (5, "volume"), (7, "quote_volume"))}}


def coin(sym):
  name = sym[:-4]
  path = CACHE / f"{name}_USDT-1d.feather"
  meta = CACHE / f"{name}_USDT-1d.json"
  if path.exists() and meta.exists():
    return json.loads(meta.read_text())
  months = sorted(listing(f"data/spot/monthly/klines/{sym}/1d/", rf"<Key>data/spot/monthly/klines/{sym}/1d/{sym}-1d-(\d{{4}}-\d{{2}})\.zip</Key>"))
  months = [m for m in months if m <= LAST_MONTH]
  if not months:
    return {"coin": name, "days": 0, "holes": 0, "filled": 0}
  parts = []
  for m in months:
    raw = get(f"{BASE}/monthly/klines/{sym}/1d/{sym}-1d-{m}.zip")
    if raw:
      parts.append(parse(raw))
  if months[-1] == LAST_MONTH:  # still trading: November comes from the daily archive
    for d in NOV_DAYS:
      raw = get(f"{BASE}/daily/klines/{sym}/1d/{sym}-1d-{d}.zip")
      if raw:
        parts.append(parse(raw))
  df = pd.concat(parts).drop_duplicates("date").sort_values("date").reset_index(drop=True)
  df = df[df.date <= LAST_DAY].reset_index(drop=True)
  holes = pd.date_range(df.date.iloc[0], df.date.iloc[-1], freq="D").difference(df.date)
  fill = [x for x in (api_day(sym, d) for d in holes) if x]
  if fill:
    df = pd.concat([df, pd.DataFrame(fill)]).sort_values("date").reset_index(drop=True)
  df.to_feather(path)
  info = {"coin": name, "first": str(df.date.iloc[0].date()), "last": str(df.date.iloc[-1].date()), "days": len(df), "holes": len(holes), "filled": len(fill)}
  meta.write_text(json.dumps(info))
  return info


if __name__ == "__main__":
  CACHE.mkdir(parents=True, exist_ok=True)
  syms = symbols()
  print(f"USDT spot symbols in the archive: {len(syms)}", flush=True)
  rows, failed = [], []

  def safe(s):
    try:
      return coin(s)
    except Exception as e:
      failed.append((s, repr(e)))
      return None

  with ThreadPoolExecutor(16) as ex:
    for i, r in enumerate(ex.map(safe, syms), 1):
      if r:
        rows.append(r)
      if i % 25 == 0:
        print(f"{i}/{len(syms)} done, failed {len(failed)}", flush=True)
  m = pd.DataFrame(rows).sort_values("coin")
  m.to_csv(CACHE / "manifest.csv", index=False)
  print(f"coins with data {int((m.days > 0).sum())}, candles {int(m.days.sum())}, holes {int(m.holes.sum())}, filled {int(m.filled.sum())}")
  print(f"last candle on {LAST_DAY.date()}: {int((m['last'] == str(LAST_DAY.date())).sum())} coins")
  print("failed:", failed)
  sys.exit(1 if failed else 0)
