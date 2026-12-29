"""B2 の追加の特徴量のデータ漏れ点検(README 15.7 Q1)。python3 -I scripts/marks_b2_leak.py 2yo|old
各対象日 D: D より前の全走 + 対象レースの行(結果の列を空に、取消・除外の印は残す)で B2 を作り直し、元と比べる。
"""
import os, sys, time
import numpy as np, pandas as pd
which = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
if which == '2yo':
    BASE = os.path.join(HERE, '..') + '/'
else:
    BASE = '/home/user/Claude-/races/arima_2026/aiindex/'
sys.path.insert(0, BASE + 'scripts')
import features as F
sys.path.insert(1, HERE)
from marks_b2feats import b2_feats, FEATS_B2
BLANK = ['着順', 'タイム', '着差', '通過', '上がり3F', '単勝払戻', '複勝払戻', '人気', '単勝オッズ', '複勝オッズ', 'ラップ']
t0 = time.time()
runs = F.load_runs(); ped = F.load_ped()
def b2_of(r):
    pr = F.per_run(r)
    if ped is not None:
        pr = pr.merge(ped, on='horse_id', how='left')
    return b2_feats(pr, F.cum_stat, which).set_index(['race_key', 'horse_id'])
full = b2_of(runs)
runs['d'] = pd.to_datetime(runs['日付'])
rng = np.random.default_rng(0)
if which == '2yo':
    pr = F.per_run(runs.drop(columns='d'))
    cand = pr[pr['年'].between(2023, 2025) & (pr['クラス'] != '新馬')]['race_key'].unique()
    pick = rng.choice(np.sort(cand), 200, replace=False)
    dates = runs.drop_duplicates('race_key').set_index('race_key').loc[pick, 'd']
    groups = dates.groupby(dates).groups
else:
    from train_eval_old import load
    f = load(); m = f[f['main'] & f['season'].between(2023, 2025)]
    ds = np.sort(m['date'].unique()); pickd = rng.choice(ds, 12, replace=False)
    groups = {pd.Timestamp(D): m[m['date'] == D]['race_key'].unique() for D in np.sort(pickd)}
rows = []
for D, keys in groups.items():
    tgt = runs[runs['race_key'].isin(keys)].copy()
    keep_scr = tgt['着順'].astype(str).str.contains('取消|除外')
    for c in BLANK:
        if c in tgt.columns:
            tgt[c] = tgt[c].where(keep_scr, np.nan) if c == '着順' else np.nan
    tgt.loc[~keep_scr, '着順'] = ''
    trunc = pd.concat([runs[runs['d'] < D], tgt]).drop(columns='d')
    b = b2_of(trunc)
    idx = [k for k in b.index if k[0] in set(keys)]
    a = full.loc[idx, FEATS_B2]; bb = b.loc[idx, FEATS_B2]
    for c in FEATS_B2:
        same = np.isclose(a[c].astype(float).values, bb[c].astype(float).values, equal_nan=True, rtol=0, atol=1e-9)
        rows.append({'date': D.date(), 'n_races': len(keys), 'feature': c, 'rows': len(idx), 'nonnull': int(a[c].notna().sum()), 'mismatch': int((~same).sum())})
    print(D.date(), len(keys), len(idx), round(time.time() - t0), flush=True)
r = pd.DataFrame(rows)
out = BASE + 'out/marks_b/'; os.makedirs(out, exist_ok=True)
r.to_csv(out + f'b2_leak_{which}.csv', index=False, encoding='utf-8-sig')
s = r.groupby('feature')[['mismatch', 'nonnull']].sum()
print('races', int(r.drop_duplicates('date')['n_races'].sum()), 'rows', int(r.drop_duplicates('date')['rows'].sum()), 'total mismatches', int(s['mismatch'].sum()))
print(s.to_string())
