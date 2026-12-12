"""追加特徴量(F1・F2)のデータ漏れの点検(README 3.3)。AIモデル部の leak_check.py と同じ方法:
2023〜2025年の新馬以外から無作為に100レース(シード0)を選び、その日付以降の行を消し、対象レース自身の結果の列を空にしたデータで作り直して一致するか。
python3 -I scripts/leak_check_extra.py --ai <models/ai_index> → out/exp/leak_check_extra.csv
"""
import os, sys, argparse
import numpy as np, pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument('--ai', required=True)
ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '../out/exp/'))
a = ap.parse_args(); AI = os.path.abspath(a.ai) + '/'; OUT = os.path.abspath(a.out) + '/'
sys.path.insert(0, AI + 'scripts'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import per_run, load_runs, RESULT_COLS
from extra_features import build_extra, F1, F2
FE = F1 + F2
runs = load_runs()
full = build_extra(per_run(runs))
runs['d'] = pd.to_datetime(runs['日付'])
info = runs.drop_duplicates('race_key').set_index('race_key')
cand = info[(info['年'].between(2023, 2025)) & (info['クラス'] != '新馬')].index.unique()
pick = np.random.default_rng(0).choice(np.sort(cand), 100, replace=False)
dates = info.loc[pick, 'd']
rows = []
for D, keys in dates.groupby(dates).groups.items():
    tgt = runs[runs['race_key'].isin(keys)].copy()
    scr = tgt['着順'].astype(str).str.contains('取消|除外')
    for c in RESULT_COLS + ['ラップ']:
        if c in tgt.columns and c != '着順':
            tgt[c] = np.nan
    tgt.loc[~scr, '着順'] = ''
    trunc = pd.concat([runs[runs['d'] < D], tgt]).drop(columns='d')
    fb = build_extra(per_run(trunc))
    A = full[full['race_key'].isin(keys)].set_index(['race_key', '馬番'])[FE].sort_index()
    Bx = fb[fb['race_key'].isin(keys)].set_index(['race_key', '馬番'])[FE].loc[A.index]
    for c in FE:
        same = np.isclose(A[c].astype(float).values, Bx[c].astype(float).values, equal_nan=True, rtol=0, atol=1e-9)
        rows.append({'date': D.date(), 'n_races': len(keys), 'feature': c, 'rows': len(A), 'mismatch': int((~same).sum())})
    print(D.date(), len(keys), flush=True)
r = pd.DataFrame(rows); r.to_csv(OUT + 'leak_check_extra.csv', index=False, encoding='utf-8-sig')
s = r.groupby('feature')['mismatch'].sum()
print('races', len(pick), 'rows', int(r.drop_duplicates('date')['rows'].sum()), 'total mismatches', int(s.sum())); print(s[s > 0])
