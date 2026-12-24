"""有馬記念専用モデルの R3b 特徴量(README 9.3)。leak_check_race.py の R3b 版。\n元: R3 特徴量の漏れの点検(README 7.1)。leak_check_old.py と同じ手順で、build_race(build_old + R3)を作り直し、C4 と R3 の全特徴量を比べる。
元の説明:
(1) 切り詰め: 2023〜2025年の主対象の開催日から無作為に12日(シード0)、その日の主対象のレースすべて。D より前の全行と対象レースの行だけ
    (結果の列・ラップ・天候は空、取消・除外の印は残す)で build_old を作り直し、C6 の全特徴量を元と比べる。
(2) 年をまたぐ点検(--future): 2022-12-31 までに切ったデータの特徴量と全データの特徴量を 2015〜2022年の行で比べる。
python3 -I scripts/leak_check_old.py [--future]  → out/race/leak_check_race_b.csv / out/race/future_check_race_b.csv
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import warnings; warnings.filterwarnings('ignore')
import numpy as np
import pandas as pd
from features import load_runs, load_ped, RESULT_COLS, R
from features_old import FSET
from features_r3 import FEATS_R3
from features_r3b import build_race_b as build_race
from train_race import FEATS

FE = [c for c in FEATS['R3b'] if c != 'x_cur_speed_cls']  # README 9.3: x_cur_speed_cls は別の点検
PED = load_ped()
runs = load_runs()
full = pd.read_pickle(R + 'data/features_old.pkl').merge(pd.read_pickle(R + 'data/features_r3.pkl'), on=['race_key', 'horse_id'], how='left', validate='one_to_one').merge(pd.read_pickle(R + 'data/features_r3b.pkl'), on=['race_key', 'horse_id'], how='left', validate='one_to_one')
UPPER = {'3勝', 'OP', 'L', 'G3', 'G2', 'G1', '重賞'}


def compare(a, b, extra=None):
    rows = []
    for c in FE:
        x, y = a[c], b[c]
        if c == 'place':
            bad = (x.astype(str) != y.astype(str)).values
        else:
            bad = ~np.isclose(x.astype(float).values, y.astype(float).values, equal_nan=True, rtol=0, atol=1e-9)
        nz = int(((x.astype(str) if c == 'place' else x.astype(float)).fillna(0) != 0).sum()) if c != 'place' else len(x)
        rows.append({**(extra or {}), 'feature': c, 'rows': len(a), 'nonzero_rows': nz, 'mismatch': int(bad.sum())})
    return rows


if '--future' in sys.argv:
    cut = build_race(runs[runs['日付'] <= '2022-12-31'].copy(), PED)
    a = full[full['season'] <= 2022].set_index(['race_key', 'horse_id'])
    b = cut.set_index(['race_key', 'horse_id'])
    assert len(a) == len(b) and a.index.sort_values().equals(b.index.sort_values())
    r = pd.DataFrame(compare(a, b.loc[a.index]))
    r.to_csv(R + 'out/race/future_check_race_b.csv', index=False, encoding='utf-8-sig')
    print('rows', len(a), 'total mismatches', int(r['mismatch'].sum())); print(r[r['mismatch'] > 0].to_string())
    sys.exit()
m = full[full['season'].between(2023, 2025) & (full['turf_s'] == '芝') & full['class'].isin(UPPER) & full['dist'].between(1800, 3000)
         & (full['n'] >= 8) & ~full['条件_年齢'].astype(str).str.contains('2歳')]
days = np.sort(m['date'].astype(str).unique())
rng = np.random.default_rng(0)
perm = rng.permutation(days)
nr = m.drop_duplicates('race_key').groupby(m.drop_duplicates('race_key')['date'].astype(str)).size()
k = 12
while nr.loc[perm[:k]].sum() < 20 and k < len(perm):
    k += 1  # README 2.11 補足: 20レース未満なら同じ乱数列で日を足す
pick = perm[:k]
RC = RESULT_COLS + ['ラップ', '天候']
out = []
for D in sorted(pick):
    keys = m.loc[m['date'].astype(str) == D, 'race_key'].unique()
    tgt = runs[runs['race_key'].isin(keys)].copy()
    scr = tgt['着順'].astype(str).str.contains('取消|除外')
    for c in RC:
        if c in tgt.columns and c != '着順':
            tgt[c] = np.nan
    tgt.loc[~scr, '着順'] = ''
    trunc = pd.concat([runs[runs['日付'] < D[:10]], tgt])
    fb = build_race(trunc, PED)
    a = full[full['race_key'].isin(keys)].set_index(['race_key', 'horse_id'])
    b = fb[fb['race_key'].isin(keys)].set_index(['race_key', 'horse_id']).loc[a.index]
    out += compare(a, b, {'date': D[:10], 'n_races': len(keys)})
    print(D[:10], len(keys), int(pd.DataFrame(out)['mismatch'].sum()), flush=True)
r = pd.DataFrame(out)
r.to_csv(R + 'out/race/leak_check_race_b.csv', index=False, encoding='utf-8-sig')
s = r.groupby('feature')[['mismatch', 'nonzero_rows']].sum()
print('days', len(pick), 'races', int(r.drop_duplicates('date')['n_races'].sum()), 'rows', int(r.drop_duplicates('date')['rows'].sum()),
      'features', len(FE), 'total mismatches', int(s['mismatch'].sum()))
print(s[s['mismatch'] > 0]); print('非0行が0の特徴量:', list(s.index[s['nonzero_rows'] == 0]))
