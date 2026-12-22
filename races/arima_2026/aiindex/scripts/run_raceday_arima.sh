#!/bin/bash
# 有馬記念 2026 の各段階(登録 → 出馬表 → 枠順確定 → 当日馬体重)で古馬版 AI 指数を出し直す(朝日杯FS の run_raceday.sh 相当)。
# 使い方: bash scripts/run_raceday_arima.sh <タグ 例 1224> [出馬表CSV(列: 馬名,枠,馬番,騎手,斤量,馬体重,増減)] [--baba 稍重]
# - 出馬表CSV は登録馬と全頭照合してから使う(build_entries_arima.py、K-33)。合わなければ何も書かずに止まる。
# - 既存の出力は上書きしない(訂正版はタグに _fixed を付ける)。
# - 出力: out/ai_index_arima2026_<タグ>.csv、out/factors_arima2026_<タグ>.csv、out/shap_arima2026_<タグ>.csv、out/facts_arima2026_*.csv
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="$1"; shift
if [ -e "out/ai_index_arima2026_${TAG}.csv" ]; then echo "既にある(上書きしない): out/ai_index_arima2026_${TAG}.csv"; exit 1; fi
SRC=""
if [ $# -gt 0 ] && [ "${1:0:2}" != "--" ]; then SRC="$1"; shift; fi
python3 -I scripts/build_entries_arima.py "$TAG" $SRC "$@"
python3 -I scripts/predict_arima.py "$TAG" > "out/predict_arima2026_${TAG}.log" 2>&1 || { tail -20 "out/predict_arima2026_${TAG}.log"; exit 1; }
tail -n 25 "out/predict_arima2026_${TAG}.log"
python3 -I scripts/facts_arima.py "$TAG" > "out/facts_arima2026_${TAG}.log" 2>&1
echo RACEDAY_DONE
