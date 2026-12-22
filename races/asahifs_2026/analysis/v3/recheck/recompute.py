"""分析担当の独立再計算: C0 と V3-L を 2015〜2022年で学習(打ち切り回数は model_choice_v3.json)、2023〜2025年・芝・オッズあり新馬以外で
Spearman・PL・3着内LL をレースごとに自前で計算し、ブートストラップ(2,000回、シード0)と年別の差を出す。あわせて C0 の再現の原因の切り分け。"""
import os, sys, json
AI = sys.argv[1]; sys.path.insert(0, AI + '/v3'); sys.path.insert(0, AI + '/scripts')
import numpy as np, pandas as pd
from scipy.stats import spearmanr
from features import load_runs, load_ped
from features_v3 import FSET3
from train_eval import train
CH = json.load(open(AI + '/v3/out/model_choice_v3.json'))
f = pd.read_pickle(sys.argv[2]) if os.path.exists(sys.argv[2]) else None
if f is None:
    from features_v3 import build_v3
    f = build_v3(load_runs(), load_ped()); f.to_pickle(sys.argv[2])
f = f[f['class'] != '新馬'].copy(); f['place'] = f['place'].astype('category')
f['odds'] = pd.to_numeric(f['単勝オッズ'], errors='coerce')
f = f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)
ho = f.groupby('race_key')['odds'].transform(lambda x: x.notna().all()).values
tr, te = f[f['season'] <= 2022], f[f['season'].between(2023, 2025) & ho & (f['turf'] == 1)].copy()
def softmax(s, rk):
    e = pd.Series(s).groupby(rk).transform(lambda x: np.exp(x - x.max())).values
    return e / pd.Series(e).groupby(rk).transform('sum').values
def harv(p):
    n = len(p); out = p.copy()
    for j in range(n):
        for i in range(n):
            if i == j: continue
            out[i] += p[j] * p[i] / (1 - p[j])
            for k in range(n):
                if k in (i, j): continue
                out[i] += p[j] * p[k] / (1 - p[j]) * p[i] / (1 - p[j] - p[k])
    return out
res = {}
for c in ['C0', 'V3-L']:
    m, _ = train(tr, 'regression', rounds=CH[c]['best_iter'], feats=FSET3[c])
    te['s_' + c] = m.predict(te[FSET3[c]], raw_score=True)
    te['p_' + c] = softmax(CH[c]['a'] * te['s_' + c].values, te['race_key'].values)
rows = []
for k, g in te.groupby('race_key', sort=False):
    fin = g['fin'].fillna(len(g)).values; y = (fin <= 3)
    r = {'rk': k, 'year': int(g['season'].iloc[0])}
    for c in ['C0', 'V3-L']:
        p = g['p_' + c].values; r['sp_' + c] = spearmanr(g['s_' + c], -fin).statistic
        o = np.argsort(fin, kind='stable')[:3]; used = 0; pl = 0
        for i in o: pl -= np.log(p[i] / (1 - used)); used += p[i]
        q = np.clip(harv(p), 1e-12, 1 - 1e-12); r['pl_' + c] = pl; r['ll_' + c] = float(-(y * np.log(q) + (~y) * np.log(1 - q)).sum())
    rows.append(r)
R = pd.DataFrame(rows); R.to_csv(sys.argv[3] + '/per_race.csv', index=False)
d = {m: R[m + '_V3-L'] - R[m + '_C0'] for m in ['sp', 'pl', 'll']}
rng = np.random.default_rng(0); n = len(R); bs = {m: [] for m in d}
for _ in range(2000):
    i = rng.integers(0, n, n)
    for m in d: bs[m].append(d[m].values[i].mean() if m == 'sp' else d[m].values[i].sum())
out = {'races': n, 'Spearman': {c: R['sp_' + c].mean() for c in ['C0', 'V3-L']}, 'PL': {c: R['pl_' + c].sum() for c in ['C0', 'V3-L']},
       'LL3': {c: R['ll_' + c].sum() for c in ['C0', 'V3-L']},
       'diff': {m: (float(d[m].mean() if m == 'sp' else d[m].sum()), float(np.percentile(bs[m], 2.5)), float(np.percentile(bs[m], 97.5)),
                    float(np.mean(np.array(bs[m]) > 0) if m == 'sp' else np.mean(np.array(bs[m]) < 0))) for m in d},
       'year_sp_diff': R.assign(dd=d['sp']).groupby('year')['dd'].mean().to_dict()}
json.dump(out, open(sys.argv[3] + '/recompute.json', 'w'), ensure_ascii=False, indent=1, default=float); print(json.dumps(out, ensure_ascii=False, indent=1, default=float))
