#!/bin/bash
# 古馬版の取得(README 1章)。順番: 1〜5月の一覧 → 芝の結果(新しい年から、2019年以降は上位クラスのオッズも)→ ダートの結果。
cd "$(dirname "$0")/.."
for y in $(seq 2026 -1 2015); do python3 -I scripts/fetch_index_all.py $y 1 5; done
python3 -I scripts/fetch_results_all.py 芝 2026 2025 2024 2023 2022 2021 2020 2019 --odds
python3 -I scripts/fetch_results_all.py 芝 2018 2017 2016 2015
python3 -I scripts/fetch_results_all.py ダート 2026 2025 2024 2023 2022 2021 2020 2019 2018 2017 2016 2015
echo FETCHALLDONE
