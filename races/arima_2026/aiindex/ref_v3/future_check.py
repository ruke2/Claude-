"""未来のデータで過去の特徴量が変わらないかの点検(分析担当の依頼 12/19)。
runs を 2022-12-31 までに切って build_v3 した特徴量と、全データ(〜2026-12-13)の特徴量を、2015〜2022年の行(race_key・horse_id)で比べる。
python3 -I v3/future_check.py → v3/out/future_check.csv(列ごとの不一致の行数)
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import warnings; warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
from features import load_runs, load_ped
from features_v3 import build_v3, FSET3
FE = FSET3['V3-all']
runs = load_runs(); ped = load_ped()
full = pd.read_pickle(HERE + '/out/features_v3.pkl')
cut = build_v3(runs[runs['日付'] <= '2022-12-31'].copy(), ped)
a = full[full['season'] <= 2022].set_index(['race_key', 'horse_id'])
b = cut.set_index(['race_key', 'horse_id'])
assert len(a) == len(b) and a.index.sort_values().equals(b.index.sort_values())
b = b.loc[a.index]
rows = []
for c in FE + ['y_reg', 'fin']:
    if c == 'place':
        bad = (a[c].astype(str) != b[c].astype(str)).values
    else:
        bad = ~np.isclose(a[c].astype(float).values, b[c].astype(float).values, equal_nan=True, rtol=0, atol=1e-9)
    rows.append({'feature': c, 'rows': len(a), 'mismatch': int(bad.sum()), 'max_abs_diff': float(np.nanmax(np.abs(a[c].astype(float).values - b[c].astype(float).values))) if c != 'place' and bad.any() else 0.0})
r = pd.DataFrame(rows); r.to_csv(HERE + '/out/future_check.csv', index=False, encoding='utf-8-sig')
print('rows', len(a), 'features', len(rows), 'total mismatches', int(r['mismatch'].sum())); print(r[r['mismatch'] > 0].to_string())
