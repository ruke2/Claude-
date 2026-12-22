#!/bin/bash
# 503 で止まった年の取り直し(一時的な失敗は jra_get が取り直す)→ 失敗したオッズの取り直し → 結果の読み込み → 血統
cd "$(dirname "$0")/.."
for y in 2019 2018 2016 2015; do python3 -I scripts/fetch_index.py $y && python3 -I scripts/fetch_results.py $y; done
for y in 2025 2024 2023 2022 2021; do python3 -I scripts/fetch_results.py $y --odds $y; done
echo FETCHDONE
python3 -I scripts/parse_results.py
echo PARSEDONE
python3 -I scripts/fetch_pedigree.py
