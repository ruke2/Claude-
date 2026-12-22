"""古馬版の特徴量(README 2.4)。build_old(runs, ped) = features.build(C1・v2・血統)+ features_v3.v3_feats(L・P・W)+ A(古馬向け)。
すべて、その行の日付より前の走、または当日に分かる条件だけで作る。
python3 -I scripts/features_old.py → data/features_old.parquet(無ければ csv)
"""
import os, sys, re, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from features import build, per_run, load_runs, load_ped, FEATS, FEATS_V2, FEATS_PED, R
from features_v3 import v3_feats, FEATS_L, FEATS_P, FEATS_W

FEATS_A = ['a_age', 'a_gelding', 'a_age3_in_open', 'a_kinryo_rel', 'a_kinryo_diff', 'a_n365', 'a_long_rest',
           'a_long_top3', 'a_long_best_finpct', 'a_g1_n', 'a_g1_best_finpct', 'a_g12_top3', 'a_l_pace_front', 'a_n_hipace_top3']
C2 = FEATS + FEATS_V2 + FEATS_PED
FSET = {'C1': FEATS, 'C2': C2, 'C3': C2 + FEATS_L + FEATS_P, 'C4': C2 + FEATS_L + FEATS_P + FEATS_W + FEATS_A,
        'C5': C2 + FEATS_L + FEATS_P + FEATS_W + FEATS_A}
NAMES_A = {'a_age': '年齢', 'a_gelding': 'セン馬', 'a_age3_in_open': '古馬混合戦の3歳', 'a_kinryo_rel': '斤量(レース平均との差)',
           'a_kinryo_diff': '前走からの斤量差', 'a_n365': '過去1年の出走数', 'a_long_rest': '半年以上の休み明け',
           'a_long_top3': '芝2200m以上の3着内数', 'a_long_best_finpct': '芝2200m以上の最高着順率', 'a_g1_n': 'G1の出走数',
           'a_g1_best_finpct': 'G1の最高着順率', 'a_g12_top3': 'G1・G2の3着内数', 'a_l_pace_front': '前走が前傾ラップ',
           'a_n_hipace_top3': '前傾ラップでの3着内数'}


def a_feats(d):
    """d: per_run の出力。戻り値は race_key・horse_id と A の特徴量。"""
    d = d.sort_values(['horse_id', 'date', 'race_key']).reset_index(drop=True)
    g = d.groupby('horse_id')
    out = pd.DataFrame({'race_key': d['race_key'], 'horse_id': d['horse_id']})
    sa = d['性齢'].astype(str)
    out['a_age'] = pd.to_numeric(sa.str.extract(r'(\d+)')[0], errors='coerce')
    out['a_gelding'] = sa.str.contains('セ|せん').astype(int)
    out['a_age3_in_open'] = ((out['a_age'] == 3) & d['条件_年齢'].astype(str).str.contains('以上')).astype(int)
    kin = pd.to_numeric(d['斤量'], errors='coerce')
    out['a_kinryo_rel'] = kin - kin.groupby(d['race_key']).transform('mean')
    out['a_kinryo_diff'] = kin - kin.groupby(d['horse_id']).shift(1)
    day = (d['date'] - pd.Timestamp('2000-01-01')).dt.days.values
    n365 = np.zeros(len(d))
    for idx in g.indices.values():
        dd = day[idx]
        n365[idx] = np.arange(len(idx)) - np.searchsorted(dd, dd - 365, side='left')
    out['a_n365'] = n365
    iv = d['date'] - g['date'].shift(1)
    out['a_long_rest'] = (iv.dt.days >= 180).astype(float).where(iv.notna())
    lg = ((d['芝ダ'] == '芝') & (d['距離'] >= 2200))
    x = (lg & (d['top3'] == 1)).astype(float)
    out['a_long_top3'] = (x.groupby(d['horse_id']).cumsum() - x).values
    out['a_long_best_finpct'] = d['finpct'].where(lg).groupby(d['horse_id']).transform(lambda s: s.shift(1).cummin()).values
    isg1 = d['clv'] >= 6
    x = isg1.astype(float)
    out['a_g1_n'] = (x.groupby(d['horse_id']).cumsum() - x).values
    out['a_g1_best_finpct'] = d['finpct'].where(isg1).groupby(d['horse_id']).transform(lambda s: s.shift(1).cummin()).values
    x = ((d['clv'] >= 5) & (d['top3'] == 1)).astype(float)
    out['a_g12_top3'] = (x.groupby(d['horse_id']).cumsum() - x).values
    fr = (d['pace'] < 0).astype(float).where(d['pace'].notna())
    out['a_l_pace_front'] = fr.groupby(d['horse_id']).shift(1).values
    x = ((d['pace'] < 0) & (d['top3'] == 1)).astype(float)
    out['a_n_hipace_top3'] = (x.groupby(d['horse_id']).cumsum() - x).values
    return out


def build_old(runs, ped=None):
    t0 = time.time()
    f = build(runs, ped)
    print('build', round(time.time() - t0), 's', flush=True)
    pr = per_run(runs)
    v = v3_feats(pr)
    print('v3', round(time.time() - t0), 's', flush=True)
    a = a_feats(pr)
    n0 = len(f)
    f = f.merge(v, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    f = f.merge(a, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    assert len(f) == n0
    # 評価・対象の判定用(特徴量ではない)
    meta = pr[['race_key', 'horse_id', '条件_年齢', '場', '芝ダ', '距離']].rename(columns={'場': 'm_place', '芝ダ': 'm_surf', '距離': 'm_dist'})
    f = f.merge(meta, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    print('all', round(time.time() - t0), 's', flush=True)
    return f


if __name__ == '__main__':
    f = build_old(load_runs(), load_ped())
    f.to_pickle(R + 'data/features_old.pkl')
    print(f.shape, f.groupby('season').race_key.nunique().to_dict())
