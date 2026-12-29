#!/bin/bash
# 当日(馬体重発表後)に、現行版(regression+v2+ped)と v3(V3-L、採用条件を満たさない参考)を同じ入力で出す(レース別チャットの依頼 12/19)。
# 使い方: bash scripts/run_raceday.sh <出馬表CSV(枠・馬番・馬名・騎手・馬体重)> <基準の出馬表CSV(--ref)> <版タグ 例 1220> [--scratch 馬名,..]
# - 入力は update_entries.py の全頭照合(--ref)を必ず通す(K-33・J-35)。不一致なら何も書き換えずに止まる。
# - 出力: out/ai_index_asahifs2026_<タグ>.csv(現行)、out/ai_index_asahifs2026_v3_<タグ>.csv(v3)、out/factors_asahifs2026_<タグ>.csv、
#         v3/out/factors_asahifs2026_v3_<タグ>.csv。既存のファイルは上書きしない(訂正版はタグに _fixed を付ける)。
set -euo pipefail
cd "$(dirname "$0")/.."
SRC="$1"; REF="$2"; TAG="$3"; shift 3
for f in "out/ai_index_asahifs2026_${TAG}.csv" "out/ai_index_asahifs2026_v3_${TAG}.csv"; do
  if [ -e "$f" ]; then echo "既にある(上書きしない): $f"; exit 1; fi
done
cp data/entries_asahifs2026.json "data/entries_asahifs2026_before_${TAG}.json"
python3 -I scripts/update_entries.py asahifs2026 "$SRC" --ref "$REF" "$@"
python3 -I - <<'PY'
import json
E = json.load(open('data/entries_asahifs2026.json', encoding='utf-8'))
print('馬番確定', E['馬番確定'], '頭数', len(E['出走馬']), '馬体重_由来', sorted({h['馬体重_由来'] for h in E['出走馬']}), '騎手_由来', sorted({h.get('騎手_由来', '') for h in E['出走馬']}))
PY
python3 -I v3/predict_v3.py asahifs2026 "$TAG" > "v3/out/predict_v3_${TAG}.log" 2>&1 &
PV3=$!
python3 -I scripts/predict_race.py asahifs2026 - regression+v2+ped > "out/predict_asahifs2026_${TAG}.log" 2>&1
for f in ai_index_asahifs2026_regression_v2_ped.csv ai_index_asahifs2026_regression_v2_ped_meta.json shap_asahifs2026_regression_v2_ped.csv; do
  cp "out/$f" "out/${f%.*}_${TAG}.${f##*.}"
done
python3 -I scripts/publish.py asahifs2026 "$TAG"
python3 -I scripts/factors.py asahifs2026 "$TAG" > /dev/null
wait $PV3
tail -n 1 "v3/out/predict_v3_${TAG}.log"
echo RACEDAY_DONE
