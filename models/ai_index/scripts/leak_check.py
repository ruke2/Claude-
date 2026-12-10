"""データ漏れの点検 (i)(README 2.7-4): 評価期間から無作為に200レース(シード0)を選び、
そのレースの日付以降の行をすべて消し、対象レース自身の結果の列も空にしたデータで特徴量を作り直して、元と一致するか。
python3 -I scripts/leak_check.py → out/leak_check.csv
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from features import build, load_runs, load_ped, FEATS, FEATS_V2, FEATS_PED, RESULT_COLS, R
FEATS = FEATS + FEATS_V2 + FEATS_PED  # README 2.10: 追加の特徴量と血統も含めて点検する
PED = load_ped()

runs = load_runs()
full = build(runs, PED)
full['date'] = pd.to_datetime(full['date'])
cand = full[(full['season'].between(2023, 2025)) & (full['class'] != '新馬')]['race_key'].unique()
rng = np.random.default_rng(0)
pick = rng.choice(np.sort(cand), 200, replace=False)
runs['d'] = pd.to_datetime(runs['日付'])
rows = []
PART = R + 'out/leak_check_part.csv'  # 日付ごとに追記し、途中で止まっても続きから再開する
done = set(pd.read_csv(PART)['date'].astype(str)) if os.path.exists(PART) else set()
pk = pd.Series(pick)
dates = runs.drop_duplicates('race_key').set_index('race_key').loc[pick, 'd']
for D, keys in dates.groupby(dates).groups.items():
    if str(D.date()) in done:
        continue
    tgt = runs[runs['race_key'].isin(keys)].copy()
    keep_scr = tgt['着順'].astype(str).str.contains('取消|除外')
    for c in RESULT_COLS:
        if c in tgt.columns:
            tgt[c] = tgt[c].where(keep_scr, np.nan) if c == '着順' else np.nan
    tgt.loc[~keep_scr, '着順'] = ''
    trunc = pd.concat([runs[runs['d'] < D], tgt]).drop(columns='d')
    fb = build(trunc, PED)
    a = full[full['race_key'].isin(keys)].set_index(['race_key', 'horse_id'])[FEATS]
    b = fb[fb['race_key'].isin(keys)].set_index(['race_key', 'horse_id'])[FEATS].loc[a.index]
    for c in FEATS:
        x, y = a[c], b[c]
        if c == 'place':
            same = (x.astype(str) == y.astype(str))
        else:
            x, y = x.astype(float).values, y.astype(float).values
            same = np.isclose(x, y, equal_nan=True, rtol=0, atol=1e-9)
        rows.append({'date': D.date(), 'n_races': len(keys), 'feature': c, 'rows': len(a), 'mismatch': int((~np.asarray(same)).sum())})
    pd.DataFrame(rows).to_csv(PART, mode='a', header=not os.path.exists(PART), index=False)
    rows = []
    print(D.date(), len(keys), flush=True)
r = pd.read_csv(PART)
r.to_csv(R + 'out/leak_check.csv', index=False, encoding='utf-8-sig')
s = r.groupby('feature')['mismatch'].sum()
print('races', len(pick), 'rows', int(r.drop_duplicates('date')['rows'].sum()), 'total mismatches', int(s.sum()))
print(s[s > 0])
