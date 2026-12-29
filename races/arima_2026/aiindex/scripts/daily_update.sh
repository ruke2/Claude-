#!/bin/bash
# 開催日の夜に、その日までの2026年の2歳戦の結果(とオッズ・新しい馬の血統)を JRA から取って data/runs_2yo.csv に足す(統括室の指示 12/13)。
# 分析部の最終確認用のデータなので、ここでは予測・評価はしない(件数の確認だけ)。
cd "$(dirname "$0")/.."
python3 -I scripts/fetch_index.py 2026 --through-today
python3 -I scripts/fetch_results.py 2026 --odds 2026
python3 -I scripts/parse_results.py
python3 -I scripts/fetch_pedigree.py
python3 -I - <<'PY'
import pandas as pd
ix = pd.read_csv('data/race_index_2026.csv'); r = pd.read_csv('data/runs_2yo.csv', low_memory=False)
ix2 = ix[ix['区分'] == '2歳']; r26 = r[r['年'] == 2026]
a = ix2.groupby('日付').size(); b = r26.groupby('日付')['race_key'].nunique()
c = r26.groupby('日付')['単勝オッズ'].apply(lambda x: x.notna().mean())
t = pd.DataFrame({'一覧の2歳戦': a, '結果のレース数': b, 'オッズのある行の割合': c.round(3)}).fillna(0)
print(t[t.index >= '2026-12-01'].to_string())
print('全体', len(r), '行', r['race_key'].nunique(), 'レース。2026年の一覧と結果のレース数の不一致:', int((t['一覧の2歳戦'] != t['結果のレース数']).sum()))
ped = pd.read_csv('data/pedigree.csv', dtype={'horse_id': str})
print('血統の未取得', int((~r['horse_id'].astype(str).isin(ped['horse_id'])).sum()), '行')
PY
echo DAILYDONE
