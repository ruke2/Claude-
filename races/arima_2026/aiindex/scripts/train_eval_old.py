"""古馬版の調整・評価(README 2.2〜2.7 の事前登録どおり)。python3 -I scripts/train_eval_old.py
出力: out/tune_old.csv、out/model_choice_old.json、out/pred_old.csv(各年・各候補の3シード平均スコア)、out/eval_old_*.csv
"""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
import lightgbm as lgb
from scipy.stats import spearmanr
from features import R
from features_old import FSET
from common import softmax_by_race, harville_top3, pl_top3_nll, fit_temperature, logloss

OUT = R + 'out/'
os.makedirs(OUT, exist_ok=True)
PARAMS = dict(learning_rate=0.05, num_leaves=31, min_data_in_leaf=100, feature_fraction=0.8, bagging_fraction=0.8,
              bagging_freq=1, lambda_l2=1.0, verbose=-1, num_threads=4, deterministic=True, force_row_wise=True,
              objective='regression', metric='l2')
SEEDS = [0, 1, 2]
CANDS = ['C1', 'C2', 'C3', 'C4', 'C5', 'C6']
UPPER = {'3勝', 'OP', 'L', 'G3', 'G2', 'G1', '重賞'}
B = 2000


def load():
    f = pd.read_pickle(R + 'data/features_old.pkl')
    f = f[(f['turf_s'] == '芝') & (f['class'] != '新馬') & ~f['条件_年齢'].astype(str).str.contains('2歳')].copy()
    f['place'] = f['place'].astype('category')
    f['odds'] = pd.to_numeric(f['単勝オッズ'], errors='coerce')
    f['pop'] = pd.to_numeric(f['人気'], errors='coerce')
    f['main'] = f['class'].isin(UPPER) & f['dist'].between(1800, 3000) & (f['n'] >= 8)
    f['c6row'] = f['clv'] >= 2.33  # C6 の学習行(README 2.10)
    return f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)


def rows_for(f, cand):
    return f[f['c6row']] if cand == 'C6' else f


def fit(tr, feats, seed, rounds=None, va=None):
    p = dict(PARAMS, seed=seed)
    ds = lgb.Dataset(tr[feats], tr['y_reg'], categorical_feature=['place'])
    if va is not None:
        vs = lgb.Dataset(va[feats], va['y_reg'], reference=ds)
        m = lgb.train(p, ds, 2000, valid_sets=[vs], callbacks=[lgb.early_stopping(100, verbose=False)])
        return m, m.best_iteration
    return lgb.train(p, ds, rounds), rounds


def race_spearman(d, col):
    out = {}
    for rk, g in d.groupby('race_key', sort=False):
        if len(g) > 2:
            fin = g['fin'].fillna(len(g)).values
            out[rk] = spearmanr(g[col].values, -fin).statistic
    return pd.Series(out)


def rank_metrics(d, col):
    sp, nd, w1, t1, f1, t3 = [], [], [], [], [], []
    ideal = 7 + 3 / np.log2(3) + 1 / 2
    for _, g in d.groupby('race_key', sort=False):
        fin = g['fin'].fillna(len(g)).values
        sc = g[col].values
        if len(g) > 2:
            sp.append(spearmanr(sc, -fin).statistic)
        o = np.argsort(-sc, kind='stable')
        gain = np.where(fin[o] == 1, 7, np.where(fin[o] == 2, 3, np.where(fin[o] == 3, 1, 0)))
        nd.append((gain[:3] / np.log2(np.arange(2, 5))).sum() / ideal)
        w1.append(fin[o[0]] == 1); t1.append(fin[o[0]] <= 3); f1.append(fin[o[0]]); t3.append((fin[o[:3]] <= 3).sum())
    return {'レース数': d['race_key'].nunique(), 'Spearman': np.nanmean(sp), 'NDCG@3': np.mean(nd), '1位の勝率': np.mean(w1),
            '1位の3着内率': np.mean(t1), '1位の平均着順': np.mean(f1), '上位3頭の3着内数': np.mean(t3)}


def per_race_prob(d, p):
    """レースごとの PL 負対数尤度と3着内LL(合計)。"""
    rk = d['race_key'].values
    q = harville_top3(p, rk)
    ll = logloss(d['y_top3'].values, q)
    pl = {}
    for k, g in pd.DataFrame({'p': p, 'rk': rk, 'fin': d['fin'].values}).groupby('rk', sort=False):
        pl[k] = pl_top3_nll(g['p'].values, g['rk'].values, g['fin'].values)
    return pd.Series(pl), pd.Series(ll).groupby(rk).sum()


if __name__ == '__main__':
    t0 = time.time()
    f = load()
    print('rows', len(f), 'main rows', int(f['main'].sum()), 'main races by year', f[f['main']].groupby('season').race_key.nunique().to_dict(), flush=True)
    # ---- 調整(2.3)----
    tune, preds = [], []
    iters = {c: [] for c in CANDS}
    for v in [2020, 2021, 2022]:
        for c in CANDS:
            feats = FSET[c]
            rr = rows_for(f, c)
            tr, va = rr[rr['season'].between(2017, v - 1)], rr[rr['season'] == v]
            tg = f[(f['season'] == v)]
            ss = []
            for sd in SEEDS:
                m, it = fit(tr, feats, sd, va=va)
                iters[c].append(it)
                ss.append(m.predict(tg[feats]))
            s = np.mean(ss, axis=0)
            preds.append(pd.DataFrame({'race_key': tg['race_key'].values, 'horse_id': tg['horse_id'].values, 'season': v, 'cand': c, 's': s,
                                       **{f's_seed{sd}': x for sd, x in zip(SEEDS, ss)}}))
            x = tg.assign(s=s)
            sp = race_spearman(x[x['main']], 's').mean()
            tune.append({'検証年': v, '候補': c, '主対象Spearman': sp, '打ち切り回数': iters[c][-3:]})
            print(v, c, round(sp, 4), iters[c][-3:], round(time.time() - t0), 's', flush=True)
    tu = pd.DataFrame(tune)
    tu.to_csv(OUT + 'tune_old.csv', index=False, encoding='utf-8-sig')
    avg = tu.groupby('候補')['主対象Spearman'].mean()
    best = avg.idxmax()
    chosen = best if avg[best] - avg['C2'] >= 0.004 else 'C2'
    rounds = {c: int(round(np.mean(iters[c]))) for c in CANDS}
    choice = {'tune_mean_spearman': avg.to_dict(), 'best': best, 'chosen': chosen, 'rounds': rounds,
              'rule': '最大の候補と C2 の差が 0.004 未満なら C2(README 2.4)'}
    json.dump(choice, open(OUT + 'model_choice_old.json', 'w'), ensure_ascii=False, indent=1)
    print('CHOICE', choice, flush=True)
    # ---- 評価(前進)と確認 ----
    for y in [2023, 2024, 2025, 2026]:
        for c in CANDS:
            feats = FSET[c]
            rr = rows_for(f, c)
            tr = rr[rr['season'].between(2017, y - 1)]
            tg = f[f['season'] == y]
            ss = [fit(tr, feats, sd, rounds=rounds[c])[0].predict(tg[feats]) for sd in SEEDS]
            preds.append(pd.DataFrame({'race_key': tg['race_key'].values, 'horse_id': tg['horse_id'].values, 'season': y, 'cand': c, 's': np.mean(ss, axis=0),
                                       **{f's_seed{sd}': x for sd, x in zip(SEEDS, ss)}}))
            print('eval', y, c, round(time.time() - t0), 's', flush=True)
    P = pd.concat(preds, ignore_index=True)
    P.to_pickle(OUT + 'pred_old.pkl')
    print('TRAIN_EVAL_DONE', round(time.time() - t0), 's', flush=True)
