"""監査用: (1) C0 メモリ上 255回の Spearman (2) 人気(確定単勝オッズ)の PL・3着内LL (3) 2022年の選択のシード 1・2 での再現"""
import sys, json, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
AI = sys.argv[1]; OUTD = sys.argv[2]
sys.path.insert(0, AI + '/v3'); sys.path.insert(0, AI + '/scripts')
from features_v3 import FSET3
import train_eval as TE
from train_eval import train, rank_metrics
from common import softmax_by_race, harville_top3, pl_top3_nll, logloss
full = pd.read_pickle(OUTD + '/f.pkl')
f = full[full['class'] != '新馬'].copy(); f['place'] = f['place'].astype('category')
f['odds'] = pd.to_numeric(f['単勝オッズ'], errors='coerce')
f = f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)
ho = f.groupby('race_key')['odds'].transform(lambda x: x.notna().all()).values
res = {}
tr, te = f[f['season'] <= 2022], f[f['season'].between(2023, 2025)]
m, _ = train(tr, 'regression', rounds=255, feats=FSET3['C0'])
x = te.assign(s=m.predict(te[FSET3['C0']], raw_score=True))[(te['turf'] == 1).values & ho[te.index]]
res['C0_mem_255_sp'] = float(rank_metrics(x, 's')['Spearman'])
for per, d in [('2023-2025', te), ('2026', f[f['season'] == 2026])]:
    x = d[(d['turf'] == 1).values & ho[d.index]]
    rk = x['race_key'].values
    inv = 1 / x['odds']; p = (inv / inv.groupby(rk).transform('sum')).values
    q = harville_top3(p, rk)
    pl = sum(pl_top3_nll(g['p'].values, np.zeros(len(g)), g['fin'].values) for _, g in pd.DataFrame({'rk': rk, 'p': p, 'fin': x['fin'].values}).groupby('rk', sort=False))
    res['pop_' + per] = {'races': int(x['race_key'].nunique()), 'PL': float(pl), 'LL3': float(logloss(x['y_top3'].values, q).sum())}
    print(per, res['pop_' + per], flush=True)
tr1, va = f[f['season'] <= 2021], f[f['season'] == 2022]
sel = {}
for sd in [1, 2]:
    TE.PARAMS['seed'] = sd
    sel[sd] = {}
    for c, feats in FSET3.items():
        m1, it = train(tr1, 'regression', valid=va, feats=feats)
        sel[sd][c] = (int(it), float(rank_metrics(va.assign(s=m1.predict(va[feats], raw_score=True)), 's')['Spearman']))
    print(sd, sel[sd], 'chosen', max(sel[sd], key=lambda k: sel[sd][k][1]), flush=True)
res['select_seeds'] = sel
print(res)
json.dump(res, open(OUTD + '/a2.json', 'w'), ensure_ascii=False, indent=1)
