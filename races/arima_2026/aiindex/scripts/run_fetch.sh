#!/bin/bash
# 取得の順番: 2026 → 評価年(オッズ付き)→ 学習年。キャッシュ済みのページは取り直さない
cd "$(dirname "$0")/.."
python3 -I scripts/fetch_results.py 2026
for y in 2025 2024 2023 2022 2021; do python3 -I scripts/fetch_index.py $y && python3 -I scripts/fetch_results.py $y --odds $y; done
for y in 2020 2019 2018 2017 2016 2015; do python3 -I scripts/fetch_index.py $y && python3 -I scripts/fetch_results.py $y; done
echo ALLDONE
