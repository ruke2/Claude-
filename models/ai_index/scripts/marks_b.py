"""距離帯別モデル(B1)・条件別の特徴量(B2)の学習と前進検証(README 15章)。
python3 -I scripts/marks_b.py 2yo|old → out/marks_b/(2歳)、races/arima_2026/aiindex/out/marks_b/(古馬)
"""
import os, sys, json, time
import numpy as np, pandas as pd, lightgbm as lgb
which = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
if which == '2yo':
    BASE = os.path.join(HERE, '..') + '/'
    sys.path.insert(0, BASE + 'scripts')
    from train_eval import load, PARAMS, FSET
    import features as F
    FE = FSET['v2ped']; START = 2015
    def frame():
        f = load(); return f[f['season'] >= START].copy()
else:
    BASE = '/home/user/Claude-/races/arima_2026/aiindex/'
    sys.path.insert(0, BASE + 'scripts')
    from train_eval_old import load, PARAMS
    from features_old import FSET
    import features as F
    FE = FSET['C4']; START = 2017
    def frame():
        return load()
sys.path.insert(1, HERE)
from marks_b2feats import b2_feats, FEATS_B2, band_of
OUT = BASE + 'out/marks_b/'
SEEDS = [0, 1, 2]


def fit(df, feats, seed, rounds=None, valid=None):
    p = dict(PARAMS, seed=seed, objective='regression', metric='l2')
    ds = lgb.Dataset(df[feats], df['y_reg'], categorical_feature=['place'])
    if valid is not None:
        vs = lgb.Dataset(valid[feats], valid['y_reg'], reference=ds)
        m = lgb.train(p, ds, 2000, valid_sets=[vs], callbacks=[lgb.early_stopping(100, verbose=False)])
        return m, m.best_iteration
    return lgb.train(p, ds, rounds), rounds


def tune(f, feats):
    its = []
    for v in [2020, 2021, 2022]:
        for sd in SEEDS:
            _, it = fit(f[f['season'].between(START, v - 1)], feats, sd, valid=f[f['season'] == v]); its.append(it)
    return int(round(np.mean(its))), its


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    f = frame()
    f['band'] = band_of(f['dist'], which)
    # B2 の特徴量: 各版の per_run に血統を足して作る
    runs = F.load_runs(); pr = F.per_run(runs)
    ped = F.load_ped()
    if ped is not None:
        pr = pr.merge(ped, on='horse_id', how='left')
    b2 = b2_feats(pr, F.cum_stat, which)
    n0 = len(f)
    f = f.merge(b2, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    assert len(f) == n0
    print('b2 feats', round(time.time() - t0), 's', 'nonnull', {c: round(float(f[c].notna().mean()), 3) for c in FEATS_B2[:4]}, flush=True)
    FE2 = FE + FEATS_B2
    rp = OUT + 'rounds.json'
    if os.path.exists(rp):
        rounds = json.load(open(rp))
    else:
        rounds = {}
        for b in sorted(f['band'].dropna().unique()):
            rounds[f'B1_{int(b)}'] = tune(f[f['band'] == b], FE); print('B1', b, rounds[f'B1_{int(b)}'], round(time.time() - t0), flush=True)
        rounds['B2'] = tune(f, FE2); print('B2', rounds['B2'], round(time.time() - t0), flush=True)
        json.dump(rounds, open(rp, 'w'), indent=1)
    parts = []
    keep = ['race_key', 'date', 'season', 'dist', 'band', 'n', '馬番', 'horse_id', 'fin', 'odds']
    for y in range(2020, 2027):
        tr, te = f[f['season'].between(START, y - 1)], f[f['season'] == y]
        x = te[[c for c in keep if c in te.columns]].copy()
        for sd in SEEDS:
            s1 = np.full(len(te), np.nan)
            for b in sorted(f['band'].dropna().unique()):
                mb = (te['band'] == b).values
                if mb.sum() == 0: continue
                m, _ = fit(tr[tr['band'] == b], FE, sd, rounds=rounds[f'B1_{int(b)}'][0])
                s1[mb] = m.predict(te.loc[mb, FE], raw_score=True)
            x[f's_B1_{sd}'] = s1
            m, _ = fit(tr, FE2, sd, rounds=rounds['B2'][0]); x[f's_B2_{sd}'] = m.predict(te[FE2], raw_score=True)
        for c in ['B1', 'B2']:
            x[f's_{c}'] = x[[f's_{c}_{sd}' for sd in SEEDS]].mean(axis=1)
        parts.append(x); print('year', y, len(te), round(time.time() - t0), flush=True)
    pd.concat(parts).to_csv(OUT + f'pred_marks_b_{which}.csv', index=False, encoding='utf-8-sig')
    print('MARKS_B_DONE', round(time.time() - t0), flush=True)
