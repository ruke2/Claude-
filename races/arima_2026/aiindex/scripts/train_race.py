"""有馬記念専用モデル R1〜R4 の学習(README 7章の事前登録どおり)。python3 -I scripts/train_race.py
出力: out/race/rounds_race.json(打ち切り回数)、out/race/pred_race.pkl(2018〜2026年、C4・R1〜R4 の3 seed の予測)
"""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
import lightgbm as lgb
from features import R
from features_old import FSET
from features_r3 import FEATS_R3
from features_r3b import feat_names
from train_eval_old import load, PARAMS, SEEDS

OUT = R + 'out/race/'
os.makedirs(OUT, exist_ok=True)
UP = {'OP', 'L', 'G3', '重賞', 'G2', 'G1'}
CANDS = ['C4', 'R1', 'R2', 'R3', 'R4', 'R3b', 'R4b', 'R1b', 'R5']
_R3B = R + 'data/features_r3b.pkl'
FEATS_R3B = feat_names(pd.read_pickle(_R3B).columns) if os.path.exists(_R3B) else []
FEATS = {'C4': FSET['C4'], 'R1': FSET['C4'], 'R2': FSET['C4'], 'R3': FSET['C4'] + FEATS_R3, 'R4': FSET['C4'] + FEATS_R3,
         'R1b': FSET['C4'], 'R5': FSET['C4']}
FEATS['R3b'] = FEATS['R4b'] = FSET['C4'] + FEATS_R3 + [c for c in FEATS_R3B if c != 'x_cur_speed_cls'] + ['u_tr_east_share', 'u_transport']  # README 9.1・9.2、9.5 で x_cur_speed_cls を外す
R5_PARAMS = dict(num_leaves=7, min_data_in_leaf=20, learning_rate=0.05)
R5_ROUNDS = 200
C4_ROUNDS = 386  # 3回目(out/model_choice_old.json)


def load_race():
    f = load()
    r = pd.read_pickle(R + 'data/features_r3.pkl')
    n0 = len(f)
    f = f.merge(r, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    if os.path.exists(_R3B):
        f = f.merge(pd.read_pickle(_R3B), on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    assert len(f) == n0
    f['w_r1'] = weight(f)
    f['w_r1b'] = f['w_r1'] * np.where((f['place'].astype(str) == '中山') & (f['dist'] == 2500), 2.0, 1.0)
    f['r5row'] = (f['place'].astype(str) == '中山') & (f['dist'] == 2500)
    f['r2row'] = (f['class'].isin(UP) & f['dist'].between(2000, 3000)) | ((f['place'].astype(str) == '中山') & (f['dist'] >= 2200))
    f['tgt'] = (f['n'] >= 8) & ((f['class'].isin(['G1', 'G2']) & f['dist'].between(2200, 2600))
                                | ((f['place'].astype(str) == '中山') & (f['dist'] >= 2200) & f['class'].isin(UP)))
    f['arima'] = f['race_name'].astype(str).str.contains('有馬記念')
    return f


def weight(f):
    """R1 の重み(README 7.1)。"""
    cl = f['class']
    wc = np.select([cl == 'G1', cl == 'G2', cl.isin(['G3', '重賞']), cl.isin(['OP', 'L'])], [3.0, 2.0, 1.5, 1.2], 1.0)
    d = f['dist']
    wd = np.where(d.between(2200, 2600), 2.0, np.where(d.between(1800, 2199) | d.between(2601, 3600), 1.3, 1.0))
    wn = np.where(f['place'].astype(str) == '中山', 1.5, 1.0)
    wt = np.where(f['m_turn'].astype(str).str.contains('右'), 1.2, 1.0)
    mo = f['date'].dt.month
    wm = np.where(mo == 12, 1.5, np.where(mo.isin([11, 1]), 1.2, 1.0))
    wa = np.where(f['条件_年齢'].astype(str).str.contains('以上'), 1.3, 1.0)
    return wc * wd * wn * wt * wm * wa


def rows_w(f, c):
    """候補の学習行と重み。"""
    x = f[f['r2row']] if c == 'R2' else f[f['r5row']] if c == 'R5' else f
    w = x['w_r1'].values if c in ('R1', 'R4') else x['w_r1b'].values if c in ('R1b', 'R4b') else None
    return x, w


def fit(tr, w, feats, seed, rounds=None, va=None, wv=None, extra=None):
    p = dict(PARAMS, seed=seed, **(extra or {}))
    ds = lgb.Dataset(tr[feats], tr['y_reg'], weight=w, categorical_feature=['place'])
    if va is not None:
        vs = lgb.Dataset(va[feats], va['y_reg'], weight=wv, reference=ds)
        m = lgb.train(p, ds, 2000, valid_sets=[vs], callbacks=[lgb.early_stopping(100, verbose=False)])
        return m, m.best_iteration
    return lgb.train(p, ds, rounds), rounds


if __name__ == '__main__':
    t0 = time.time()
    f = load_race()
    print('rows', len(f), 'tgt races', f[f['tgt']].groupby('season').race_key.nunique().to_dict(), 'w max', f['w_r1'].max(), flush=True)
    only = [c for c in sys.argv[1:] if c in CANDS] or CANDS
    rp = OUT + 'rounds_race.json'
    rounds = json.load(open(rp)) if os.path.exists(rp) else {'C4': C4_ROUNDS}
    rounds.setdefault('R5', R5_ROUNDS)  # README 9.1: R5 は 200 回で固定(早期打ち切りなし)
    for c in only:
        if c in rounds:
            continue
        its = []
        for v in [2020, 2021, 2022]:
            x, w = rows_w(f, c)
            m_tr = x['season'].between(2017, v - 1).values; m_va = (x['season'] == v).values
            for sd in SEEDS:
                _, it = fit(x[m_tr], None if w is None else w[m_tr], FEATS[c], sd, va=x[m_va], wv=None if w is None else w[m_va])
                its.append(it)
        rounds[c] = int(round(np.mean(its)))
        print('rounds', c, its, rounds[c], round(time.time() - t0), 's', flush=True)
        json.dump(rounds, open(rp, 'w'), ensure_ascii=False, indent=1)
    pp = OUT + 'pred_race.pkl'
    P = pd.read_pickle(pp) if os.path.exists(pp) else pd.DataFrame()
    for c in only:
        if len(P) and (P['cand'] == c).any():
            continue
        parts = []
        for y in range(2018, 2027):
            x, w = rows_w(f, c)
            m_tr = x['season'].between(2017, y - 1).values
            tg = f[f['season'] == y].copy()
            if 'x_cur_speed_cls' in FEATS[c]:  # README 9.4 案(b): 当日と同じ条件にするため、予測では欠損にする(学習では値を使う)
                tg['x_cur_speed_cls'] = np.nan
            ss = [fit(x[m_tr], None if w is None else w[m_tr], FEATS[c], sd, rounds=rounds[c], extra=R5_PARAMS if c == 'R5' else None)[0].predict(tg[FEATS[c]]) for sd in SEEDS]
            parts.append(pd.DataFrame({'race_key': tg['race_key'].values, 'horse_id': tg['horse_id'].values, 'season': y, 'cand': c,
                                       'fin': tg['fin'].values, '主対象': tg['tgt'].values, '有馬記念': tg['arima'].values,
                                       's': np.mean(ss, axis=0), **{f's_seed{sd}': s for sd, s in zip(SEEDS, ss)}}))
            print('pred', c, y, round(time.time() - t0), 's', flush=True)
        P = pd.concat([P] + parts, ignore_index=True)
        P.to_pickle(pp)
    print('TRAIN_RACE_DONE', round(time.time() - t0), 's', flush=True)
