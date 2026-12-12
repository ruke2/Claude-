#!/usr/bin/env bash
# 外れの分析 → 改善案 → 検証 のサイクル(README 4章)。
# 使い方:
#   bash scripts/run_cycle.sh setup                 # AIモデル部のコード・データを取得して特徴量を作る
#   bash scripts/run_cycle.sh analyze [年-年]       # 評価期間の外れの分析と台帳の根拠を作り直す(既定 2023-2025)
#   bash scripts/run_cycle.sh post <post_race.py の引数...>   # 1レースの外れの分析(--append で台帳に追記)
#   bash scripts/run_cycle.sh verify                # README 3章(または新しい事前登録)の候補を1年除外で検証
#   bash scripts/run_cycle.sh final <候補名>        # 選んだ候補の最終確認(選択に使っていない年)
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
AI="${AI_DIR:-$HERE/work/ai_index}"
cmd="${1:-}"; shift || true
case "$cmd" in
  setup)
    mkdir -p "$HERE/work"
    git -C "$HERE/../.." fetch origin claude/model-ai-index
    rm -rf "$HERE/work/models"
    git -C "$HERE/../.." archive origin/claude/model-ai-index models/ai_index | tar -x -C "$HERE/work"
    rm -rf "$AI"; mv "$HERE/work/models/ai_index" "$AI"; rmdir "$HERE/work/models"
    (cd "$AI" && python3 -I scripts/features.py)
    ;;
  analyze)
    yrs="${1:-2023-2025}"
    python3 -I "$HERE/scripts/analyze_errors.py" --ai "$AI" --years "$yrs"
    python3 -I "$HERE/scripts/diag_extra.py" --ai "$AI"
    python3 -I "$HERE/scripts/ledger_evidence.py"
    ;;
  post)
    python3 -I "$HERE/scripts/post_race.py" --ai "$AI" "$@"
    ;;
  verify)
    python3 -I "$HERE/scripts/experiment.py" --ai "$AI" --stage extra
    python3 -I "$HERE/scripts/leak_check_extra.py" --ai "$AI"
    python3 -I "$HERE/scripts/experiment.py" --ai "$AI" --stage loyo
    ;;
  final)
    python3 -I "$HERE/scripts/experiment.py" --ai "$AI" --stage final --cand "$1"
    ;;
  *)
    sed -n '2,9p' "$0"; exit 1;;
esac
