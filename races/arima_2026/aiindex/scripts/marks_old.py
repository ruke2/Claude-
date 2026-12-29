"""印のモデル(models/ai_index README 13章)の古馬版: C4 の特徴量で A0(C4 の回帰)・A2(二値)・A3(lambdarank)を前進検証する。
python3 -I scripts/marks_old.py → out/marks/rounds_old.json、out/marks/pred_marks_old.csv
"""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, lightgbm as lgb
from features import R
from features_old import FSET
from train_eval_old import load, PARAMS, SEEDS
OUT = R + 'out/marks/'
FE = FSET['C4']
ROUNDS_A0 = json.load(open(R + 'out/model_choice_old.json'))['rounds']['C4']  # 386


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
    f['rel'] = np.where(f['fin'] == 1, 3, np.where(f['fin'] == 2, 2, np.where(f['fin'] == 3, 1, 0)))
    print('rows', len(f), 'max date', f['date'].max(), flush=True)
    rp = OUT + 'rounds_old.json'
    if os.path.exists(rp):
        rounds = json.load(open(rp))
    else:
        rounds = {'A0': ROUNDS_A0}
        for c, obj in [('A2', 'binary'), ('A3', 'lambdarank')]:
            its = []
            for v in [2020, 2021, 2022]:
                for sd in SEEDS:
                    _, it = fit(f[f['season'].between(2017, v - 1)], obj, sd, valid=f[f['season'] == v]); its.append(it)
                    print(c, v, sd, it, round(time.time() - t0), flush=True)
            rounds[c] = int(round(np.mean(its))); rounds[c + '_iters'] = its
        json.dump(rounds, open(rp, 'w'), indent=1)
    print('rounds', rounds, flush=True)
    parts = []
    for y in range(2020, 2027):
        tr, te = f[f['season'].between(2017, y - 1)], f[f['season'] == y]
        x = te[['race_key', 'date', 'season', 'class', 'dist', 'n', '馬番', 'horse_id', 'fin', 'odds', 'pop', 'main']].copy()
        x['turf8'] = x['n'] >= 8
        for c, obj in [('A0', 'regression'), ('A2', 'binary'), ('A3', 'lambdarank')]:
            for sd in SEEDS:
                m, _ = fit(tr, obj, sd, rounds=rounds[c])
                x[f's_{c}_{sd}'] = m.predict(te[FE], raw_score=True)
            x[f's_{c}'] = x[[f's_{c}_{sd}' for sd in SEEDS]].mean(axis=1)
        parts.append(x); print('year', y, len(te), round(time.time() - t0), flush=True)
    pd.concat(parts).to_csv(OUT + 'pred_marks_old.csv', index=False, encoding='utf-8-sig')
    print('MARKS_OLD_DONE', round(time.time() - t0), flush=True)
