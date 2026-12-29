#!/bin/bash
# コンテナ再起動後の再開用(取得済みのページはキャッシュで飛ばす)。1〜5月の一覧は取得済みなので省く。
cd "$(dirname "$0")/.."
python3 -I scripts/fetch_results_all.py 芝 2025 2024 2023 2022 2021 2020 2019 --odds
python3 -I scripts/fetch_results_all.py 芝 2018 2017 2016 2015
python3 -I scripts/fetch_results_all.py ダート 2026 2025 2024 2023 2022 2021 2020 2019 2018 2017 2016 2015
echo FETCHALLDONE
