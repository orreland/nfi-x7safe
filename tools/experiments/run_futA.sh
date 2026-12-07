#!/usr/bin/env bash
# reports/FUTURES_A_2026-11-12.md: one backtest at a time, skips finished runs. usage: run_futA.sh smoke|main|s5|guard|guardsl|guardsh|guardre|guardt5|cost <arm>
cd "$(dirname "$0")/../.." || exit 1
export PYTHONUTF8=1 PYTHONPATH="$(cygpath -w "$PWD/pypatches")" FT_LOWMEM=1
export TEMP='D:\NostalgiaForInfinity\scratch\tmp' TMP='D:\NostalgiaForInfinity\scratch\tmp'
COMMON=(--user-data-dir=./user_data --config=configs/exampleconfig.json --config=configs/exampleconfig_secret.json --config=configs/local-overrides-safe.json --config=configs/blacklist-binance.json)
FUT=(--config=scratch/up_trading_mode-futures.json --config=configs/pairlist-futures-a-binance-usdt.json --config=configs/futures-a-ccxt-linear.json)
SPOT=(--config=configs/trading_mode-spot.json --config=configs/pairlist-futures-a-spot-equiv.json)
FAILED=""
run() { # name strategy mode(FUT|SPOT) range fee min_free_gb
  local dir="user_data/backtest_results/futA-$1" rc=1; local -n uni=$3
  ls "$dir"/backtest-result-*.zip >/dev/null 2>&1 && { echo "=== SKIP $1 already done"; return; }
  for attempt in 1 2; do
    i=0; while :; do F=$(powershell.exe -NoProfile -Command "[math]::Floor((Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory/1MB)" | tr -d '\r'); [ "${F:-0}" -ge "$6" ] && break
      [ $((i % 20)) = 0 ] && echo "... $1 waiting for ${6}GB free, now ${F}GB $(date +%T)"; i=$((i + 1)); sleep 30; done
    mkdir -p "$dir"; echo "=== START $1 try=$attempt free=${F}GB $(date +%T)"
    .venv/Scripts/python.exe scripts/ft_delisted.py backtesting --strategy="$2" --strategy-path=user_data/strategies --timerange="$4" --fee="$5" \
      "${COMMON[@]}" "${uni[@]}" --enable-protections --breakdown month --export trades --cache none --backtest-directory="$dir" > "logs_futA_$1.log" 2>&1
    rc=$?; echo "=== DONE $1 rc=$rc $(date +%T)"
    [ $rc = 0 ] && break
  done
  [ $rc = 0 ] || FAILED="$FAILED $1"
}
L=20250216-20261110; E=20241001-20250215; R=20260830-20261110
case "$1" in
  smoke) run smoke-S3 FutS3 FUT 20250301-20250308 0.0005 20; run smoke-O3 FutO3 FUT 20250301-20250308 0.0005 20 ;;
  main)
    for a in O3 S3 O1 S1 O2 S2 S3L:FutS3Long S3C:FutS3Cap; do n=${a%%:*}; s=${a#*:}; [ "$s" = "$a" ] && s=Fut$a; run $n-L $s FUT $L 0.0005 36; done
    run SPOT-L NostalgiaForInfinityX7Safe SPOT $L 0.001 36
    for a in O3 S3 O1 S1; do run $a-E Fut$a FUT $E 0.0005 25; run $a-R Fut$a FUT $R 0.0005 25; done
    run SPOT-E NostalgiaForInfinityX7Safe SPOT $E 0.001 25; run SPOT-R NostalgiaForInfinityX7Safe SPOT $R 0.001 25 ;;
  s5) run S5-L FutS5 FUT $L 0.0005 36; run S5-E FutS5 FUT $E 0.0005 25 ;;
  extra) run S3L-E FutS3Long FUT $E 0.0005 25; run S3L-R FutS3Long FUT $R 0.0005 25
         run S5-L FutS5 FUT $L 0.0005 36; run S5-E FutS5 FUT $E 0.0005 25; run S5-R FutS5 FUT $R 0.0005 25
         for a in S1Fix S2Fix S3Fix; do run $a-L Fut$a FUT $L 0.0005 36; done
         run S3Fix-E FutS3Fix FUT $E 0.0005 25; run S3Fix-R FutS3Fix FUT $R 0.0005 25 ;;
  guardsl) FUT+=(--config=configs/futures-a-stoploss-on-exchange.json); run S5GSL-L FutS5Guard FUT $L 0.0005 36; run S5GSL-E FutS5Guard FUT $E 0.0005 25 ;;  # no-op: backtesting forces stoploss_on_exchange off
  guardsh) run S5GSH-L FutS5GuardStopHonored FUT $L 0.0005 36; run S5GSH-E FutS5GuardStopHonored FUT $E 0.0005 25 ;;
  guard) run S5G-L FutS5Guard FUT $L 0.0005 36 ;;
  guardre) run S5G-R FutS5Guard FUT $R 0.0005 15; run S5G-E FutS5Guard FUT $E 0.0005 15 ;;
  guardt5) run S5G5-R FutS5GuardT5 FUT $R 0.0005 15 ;;
  cost) s=$2; run $s-L-cost $3 FUT $L 0.004 36; run $s-E-cost $3 FUT $E 0.004 25
        run SPOT-L-cost NostalgiaForInfinityX7Safe SPOT $L 0.0045 36; run SPOT-E-cost NostalgiaForInfinityX7Safe SPOT $E 0.0045 25 ;;
esac
echo "=== ALL DONE failed=[$FAILED ] $(date +%T)"
[ -z "$FAILED" ]
