#!/bin/bash
# 結果ページの取得が終わってから血統を取る(同時に走らせない)
cd "$(dirname "$0")/.."
until grep -q ALLDONE data/fetch_run2.log; do sleep 60; done
python3 -I scripts/parse_results.py
python3 -I scripts/fetch_pedigree.py
