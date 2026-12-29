"""v3 のデータ漏れの点検(切り詰め、v3/README.md 4.3・7章)。scripts/leak_check.py と同じ方法。
- 2023〜2025年の新馬以外のレースから、OP・重賞(格≥3)10レースと、残りから30レースを無作為に選ぶ(シード0)。
- 各日付 D について、D より前の全行と、対象レースの行(結果の列は空、取消・除外の印は残す)だけのデータで build_v3 を作り直し、
  全データで作った特徴量(v2ped + L + P + W)と一致するかを比べる。D の他のレースの行は残らない。
python3 -I v3/leak_check_v3.py → v3/out/leak_check_v3.csv
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import warnings; warnings.filterwarnings('ignore')
import numpy as np
import pandas as pd
from features import load_runs, load_ped, RESULT_COLS
from features_v3 import build_v3, FSET3

FE = FSET3['V3-all']
LAP = '--lap' in sys.argv  # 監査 中3: 対象レースのラップ・頭数・天候も消す
RCOLS = RESULT_COLS + (['ラップ', '頭数', '天候'] if LAP else [])
PED = load_ped()
runs = load_runs()
CACHE = HERE + '/out/features_v3.pkl'
full = pd.read_pickle(CACHE) if os.path.exists(CACHE) else build_v3(runs, PED)
full['date'] = pd.to_datetime(full['date'])
base = full[(full['season'].between(2023, 2025)) & (full['class'] != '新馬')].drop_duplicates('race_key')
rng = np.random.default_rng(0)
op = np.sort(base.loc[base['clv'] >= 3, 'race_key'].unique())
p1 = rng.choice(op, 10, replace=False)
rest = np.sort(np.setdiff1d(base['race_key'].unique(), p1))
p2 = rng.choice(rest, 30, replace=False)
pick = np.concatenate([p1, p2])
runs['d'] = pd.to_datetime(runs['日付'])
dates = runs.drop_duplicates('race_key').set_index('race_key').loc[pick, 'd']
rows = []
for D, keys in dates.groupby(dates).groups.items():
    tgt = runs[runs['race_key'].isin(keys)].copy()
    keep_scr = tgt['着順'].astype(str).str.contains('取消|除外')
    for c in RCOLS:
        if c in tgt.columns:
            tgt[c] = tgt[c].where(keep_scr, np.nan) if c == '着順' else np.nan
    tgt.loc[~keep_scr, '着順'] = ''
    trunc = pd.concat([runs[runs['d'] < D], tgt]).drop(columns='d')
    assert trunc['日付'].max() == str(D.date()) and (trunc[trunc['日付'] == str(D.date())]['race_key'].isin(keys)).all()
    fb = build_v3(trunc, PED)
    a = full[full['race_key'].isin(keys)].set_index(['race_key', 'horse_id'])[FE]
    b = fb[fb['race_key'].isin(keys)].set_index(['race_key', 'horse_id'])[FE].loc[a.index]
    for c in FE:
        x, y = a[c], b[c]
        if c == 'place':
            same = (x.astype(str) == y.astype(str))
        else:
            same = np.isclose(x.astype(float).values, y.astype(float).values, equal_nan=True, rtol=0, atol=1e-9)
        rows.append({'date': D.date(), 'n_races': len(keys), 'op': int(np.isin(list(keys), p1).sum()), 'feature': c, 'rows': len(a),
                     'mismatch': int((~np.asarray(same)).sum())})
    print(D.date(), len(keys), flush=True)
r = pd.DataFrame(rows)
r.to_csv(HERE + ('/out/leak_check_v3_lap.csv' if LAP else '/out/leak_check_v3.csv'), index=False, encoding='utf-8-sig')
s = r.groupby('feature')['mismatch'].sum()
print('races', len(pick), '(OP・重賞', len(p1), ') dates', r['date'].nunique(), 'rows', int(r.drop_duplicates('date')['rows'].sum()),
      'features', len(FE), 'total mismatches', int(s.sum()))
print(s[s > 0])
