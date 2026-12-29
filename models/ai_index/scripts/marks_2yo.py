"""印のモデル(README 13章)の2歳版: 回数の調整と前進検証。python3 -I scripts/marks_2yo.py
出力: out/marks/rounds_2yo.json、out/marks/pred_marks_2yo.csv(年・レース・馬ごとの各候補の点数、シード別も)
"""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, lightgbm as lgb
from train_eval import load, PARAMS, FSET
from features import R
OUT = R + 'out/marks/'
FE = FSET['v2ped']
SEEDS = [0, 1, 2]
ROUNDS_A0 = 227
A_PROD = 3.289


def fit(df, obj, seed, rounds=None, valid=None):
    p = dict(PARAMS, seed=seed)
    if obj == 'regression':
        p.update(objective='regression', metric='l2'); lab = 'y_reg'
    elif obj == 'binary':
        p.update(objective='binary', metric='binary_logloss'); lab = 'y_top3'
    else:
        p.update(objective='lambdarank', metric='ndcg', ndcg_eval_at=[3], label_gain=[0, 1, 3, 7]); lab = 'rel'
    grp = (lambda x: x.groupby('race_key', sort=False).size().values) if obj == 'lambdarank' else (lambda x: None)
    ds = lgb.Dataset(df[FE], df[lab], group=grp(df), categorical_feature=['place'])
    if valid is not None:
        vs = lgb.Dataset(valid[FE], valid[lab], group=grp(valid), reference=ds)
        m = lgb.train(p, ds, 2000, valid_sets=[vs], callbacks=[lgb.early_stopping(100, verbose=False)])
        return m, m.best_iteration
    return lgb.train(p, ds, rounds), rounds


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    f = load()
    f = f[f['season'] >= 2015]
    # 回数の調整(A2・A3)
    rp = OUT + 'rounds_2yo.json'
    if os.path.exists(rp):
        rounds = json.load(open(rp))
    else:
        rounds = {'A0': ROUNDS_A0}
        for c, obj in [('A2', 'binary'), ('A3', 'lambdarank')]:
            its = []
            for v in [2020, 2021, 2022]:
                for sd in SEEDS:
                    _, it = fit(f[f['season'] <= v - 1], obj, sd, valid=f[f['season'] == v]); its.append(it)
                    print(c, v, sd, it, round(time.time() - t0), flush=True)
            rounds[c] = int(round(np.mean(its))); rounds[c + '_iters'] = its
        json.dump(rounds, open(rp, 'w'), indent=1)
    print('rounds', rounds, flush=True)
    # 前進検証
    parts = []
    for y in range(2020, 2027):
        tr, te = f[f['season'] <= y - 1], f[f['season'] == y]
        x = te[['race_key', 'date', 'season', 'class', 'turf', 'n', '馬番', '馬名', 'horse_id', 'fin', 'odds', '人気']].copy()
        for c, obj in [('A0', 'regression'), ('A2', 'binary'), ('A3', 'lambdarank')]:
            for sd in SEEDS:
                m, _ = fit(tr, obj, sd, rounds=rounds[c])
                x[f's_{c}_{sd}'] = m.predict(te[FE], raw_score=True)
            x[f's_{c}'] = x[[f's_{c}_{sd}' for sd in SEEDS]].mean(axis=1)
        parts.append(x); print('year', y, len(te), round(time.time() - t0), flush=True)
    pd.concat(parts).to_csv(OUT + 'pred_marks_2yo.csv', index=False, encoding='utf-8-sig')
    print('done', round(time.time() - t0))
