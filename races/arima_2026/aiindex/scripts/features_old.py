"""古馬版の特徴量(README 2.4)。build_old(runs, ped) = features.build(C1・v2・血統)+ features_v3.v3_feats(L・P・W)+ A(古馬向け)。
すべて、その行の日付より前の走、または当日に分かる条件だけで作る。
python3 -I scripts/features_old.py → data/features_old.parquet(無ければ csv)
"""
import os, sys, re, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from features import build, per_run, load_runs, load_ped, cum_stat, FEATS, FEATS_V2, FEATS_PED, R
from features_v3 import v3_feats, FEATS_L, FEATS_P, FEATS_W

FEATS_A = ['a_age', 'a_gelding', 'a_age3_in_open', 'a_kinryo_rel', 'a_kinryo_diff', 'a_n365', 'a_long_rest',
           'a_long_top3', 'a_long_best_finpct', 'a_g1_n', 'a_g1_best_finpct', 'a_g12_top3', 'a_l_pace_front', 'a_n_hipace_top3']
# U: ユーザー指示(12/22)の要素の一覧のうち、まだ入っていないもの(README 2.10)
FEATS_U = ['u_wet_n', 'u_wet_top3rate', 'u_wet_best_finpct', 'u_samegoing_top3rate', 'u_nak_turf_n', 'u_nak_turf_top3rate',
           'u_d2400_top3', 'u_d2400_best_finpct', 'u_small_top3rate', 'u_slope_top3rate', 'u_big_n', 'u_big_top3rate',
           'u_runs_since_rest', 'u_winter_top3rate', 'u_bw_vs_top3', 'u_fastest_pace', 'u_hipace_best_finpct', 'u_slowfin_top3rate',
           'u_field_nfront', 'u_field_front_share', 'u_jk_course_rate', 'u_jk_dist_rate', 'u_jk_class_rate', 'u_tr_east_share', 'u_transport']
C2 = FEATS + FEATS_V2 + FEATS_PED
C4 = C2 + FEATS_L + FEATS_P + FEATS_W + FEATS_A
FSET = {'C1': FEATS, 'C2': C2, 'C3': C2 + FEATS_L + FEATS_P, 'C4': C4, 'C5': C4 + FEATS_U, 'C6': C4 + FEATS_U}
NAMES_A = {'a_age': '年齢', 'a_gelding': 'セン馬', 'a_age3_in_open': '古馬混合戦の3歳', 'a_kinryo_rel': '斤量(レース平均との差)',
           'a_kinryo_diff': '前走からの斤量差', 'a_n365': '過去1年の出走数', 'a_long_rest': '半年以上の休み明け',
           'a_long_top3': '芝2200m以上の3着内数', 'a_long_best_finpct': '芝2200m以上の最高着順率', 'a_g1_n': 'G1の出走数',
           'a_g1_best_finpct': 'G1の最高着順率', 'a_g12_top3': 'G1・G2の3着内数', 'a_l_pace_front': '前走が前傾ラップ',
           'a_n_hipace_top3': '前傾ラップでの3着内数',
           'u_wet_n': '道悪(稍重以上)の芝の出走数', 'u_wet_top3rate': '道悪の芝の3着内率', 'u_wet_best_finpct': '道悪の芝の最高着順率',
           'u_samegoing_top3rate': '今回と同じ馬場区分の3着内率', 'u_nak_turf_n': '中山芝の出走数', 'u_nak_turf_top3rate': '中山芝の3着内率',
           'u_d2400_top3': '芝2400m以上の3着内数', 'u_d2400_best_finpct': '芝2400m以上の最高着順率', 'u_small_top3rate': '小回り・内回りの芝の3着内率',
           'u_slope_top3rate': '急坂コース(中山・阪神)の芝の3着内率', 'u_big_n': '16頭以上のレースの出走数', 'u_big_top3rate': '16頭以上のレースの3着内率',
           'u_runs_since_rest': '休み明けから何戦目', 'u_winter_top3rate': '冬場(12〜2月)の3着内率', 'u_bw_vs_top3': '馬体重(好走時の平均との差)',
           'u_fastest_pace': '経験した最も前傾の流れ', 'u_hipace_best_finpct': '前傾ラップでの最高着順率', 'u_slowfin_top3rate': '上がりのかかるレースの3着内率',
           'u_field_nfront': '出走馬の先行馬の数', 'u_field_front_share': '出走馬の先行馬の割合', 'u_jk_course_rate': '騎手の同じ競馬場・芝ダの3着内率',
           'u_jk_dist_rate': '騎手の同じ距離区分の3着内率', 'u_jk_class_rate': '騎手の同じ格の3着内率', 'u_tr_east_share': '調教師の関東での出走割合',
           'u_transport': '輸送(調教師の主な地域と競馬場の違い)'}
EAST, WEST = {'東京', '中山'}, {'京都', '阪神'}
SMALL = {'中山', '福島', '小倉', '札幌', '函館'}


def east_share(x):
    """調教師ごとの、日付より前の東西4場の出走のうち東(東京・中山)の割合。行の順は x のまま。"""
    ok = x['調教師ID'].notna() & x['east'].notna()
    dl = x[ok].groupby(['調教師ID', 'date'])['east'].agg(['size', 'sum']).reset_index().sort_values(['調教師ID', 'date'])
    g = dl.groupby('調教師ID')
    dl['cn'] = g['size'].cumsum(); dl['cs'] = g['sum'].cumsum()
    q = x[['調教師ID', 'date']].reset_index().rename(columns={'index': '_i'})
    qq = q[q['調教師ID'].notna()].sort_values('date')
    m = pd.merge_asof(qq, dl[['調教師ID', 'date', 'cn', 'cs']].sort_values('date'), on='date', by='調教師ID', allow_exact_matches=False)
    r = pd.Series(np.nan, index=q['_i'])
    r.loc[m['_i'].values] = (m['cs'] / m['cn']).values
    return r.values


def u_feats(d):
    """d: per_run の出力。戻り値は race_key・horse_id と U の特徴量。すべて日付より前の走、または当日に分かる条件(出走馬の過去の脚質)から作る。"""
    d = d.sort_values(['horse_id', 'date', 'race_key']).reset_index(drop=True)
    g = d.groupby('horse_id')
    h = d['horse_id']
    out = pd.DataFrame({'race_key': d['race_key'], 'horse_id': h})
    turf = d['芝ダ'] == '芝'
    top3 = d['top3'].astype(float)

    def cnt(mask):
        x = mask.astype(float)
        return (x.groupby(h).cumsum() - x).values

    def rate(mask):
        n = cnt(mask)
        t = cnt(mask & (d['top3'] == 1))
        return np.where(n > 0, t / np.where(n > 0, n, 1), np.nan)

    def best(mask, col='finpct'):
        return d[col].where(mask).groupby(h).transform(lambda s: s.shift(1).cummin().ffill()).values

    wet = turf & (d['baba'] >= 1)
    out['u_wet_n'] = cnt(wet); out['u_wet_top3rate'] = rate(wet); out['u_wet_best_finpct'] = best(wet)
    # 今回と同じ馬場区分(良 / 稍重以上)・同じ芝ダでの3着内率: 区分ごとの累積から今回の区分の値を取る
    gw = (d['baba'] >= 1).astype(int)
    r0, r1 = rate(turf & (gw == 0)), rate(turf & (gw == 1))
    q0, q1 = rate(~turf & (gw == 0)), rate(~turf & (gw == 1))
    out['u_samegoing_top3rate'] = np.where(turf, np.where(gw == 1, r1, r0), np.where(gw == 1, q1, q0))
    nk = turf & (d['場'] == '中山')
    out['u_nak_turf_n'] = cnt(nk); out['u_nak_turf_top3rate'] = rate(nk)
    l24 = turf & (d['距離'] >= 2400)
    out['u_d2400_top3'] = cnt(l24 & (d['top3'] == 1)); out['u_d2400_best_finpct'] = best(l24)
    out['u_small_top3rate'] = rate(turf & (d['場'].isin(SMALL) | (d['内外'].astype(str) == '内')))
    out['u_slope_top3rate'] = rate(turf & d['場'].isin({'中山', '阪神'}))
    big = d['n'] >= 16
    out['u_big_n'] = cnt(big); out['u_big_top3rate'] = rate(big)
    iv = (d['date'] - g['date'].shift(1)).dt.days
    rs = np.zeros(len(d))
    ivv = iv.values
    for idx in g.indices.values():
        c = 0
        for k, i in enumerate(idx):
            if k == 0 or ivv[i] >= 90:
                c = 0
            else:
                c += 1
            rs[i] = c
    out['u_runs_since_rest'] = rs
    out['u_winter_top3rate'] = rate(d['date'].dt.month.isin([12, 1, 2]))
    bw = pd.to_numeric(d['馬体重'], errors='coerce')
    bwt = bw.where(d['top3'] == 1)
    s_ = (bwt.fillna(0).groupby(h).cumsum() - bwt.fillna(0)); n_ = (bwt.notna().astype(float).groupby(h).cumsum() - bwt.notna().astype(float))
    out['u_bw_vs_top3'] = (bw - s_ / n_.replace(0, np.nan)).values
    pc = d['pace'].where(turf)
    out['u_fastest_pace'] = pc.groupby(h).transform(lambda s: s.shift(1).cummin().ffill()).values
    out['u_hipace_best_finpct'] = best(turf & (d['pace'] < 0))
    # 上がりのかかるレース: ラップの最後の3区間の合計(後半3F)が 36.0 秒以上の芝のレース
    def l3(lap):
        try:
            v = [float(x) for x in str(lap).split('-')]
        except ValueError:
            return np.nan
        return sum(v[-3:]) if len(v) >= 4 else np.nan
    lmap = {k: l3(v) for k, v in d.drop_duplicates('race_key').set_index('race_key')['ラップ'].items()}
    out['u_slowfin_top3rate'] = rate(turf & (d['race_key'].map(lmap) >= 36.0))
    # 展開: 出走馬それぞれの過去3走の最初の通過位置率の平均(日付より前の走)が 0.2 以下の馬を先行馬とし、自分以外の数と割合
    c1 = pd.to_numeric(d['通過'].astype(str).str.split('-').str[0], errors='coerce') / d['n']
    m3c1 = c1.groupby(h).transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    fr = (m3c1 <= 0.2).astype(float)
    tot = fr.groupby(d['race_key']).transform('sum')
    out['u_field_nfront'] = (tot - fr).values
    out['u_field_front_share'] = ((tot - fr) / (d['n'] - 1).clip(lower=1)).values
    # 騎手の今回と同じ条件での成績(日付より前、全体平均へ縮小 k=30)
    x = d.copy()
    x['pl_sf'] = x['場'] + x['芝ダ']
    x['dband'] = x['芝ダ'] + np.where(x['距離'] >= 2200, 'L', np.where(x['距離'] >= 1700, 'M', 'S'))
    x['cgrp'] = np.where(x['clv'] >= 6, 'G1', np.where(x['clv'] >= 4, 'G', np.where(x['clv'] >= 3, 'OP', 'C')))
    for col, key in [('u_jk_course_rate', 'pl_sf'), ('u_jk_dist_rate', 'dband'), ('u_jk_class_rate', 'cgrp')]:
        out[col], _ = cum_stat(x, ['騎手ID', key], 'top3')
    # 調教師の関東(東京・中山)の出走割合(東京・中山・京都・阪神の出走のうち、日付より前)と輸送
    x['east'] = np.where(x['場'].isin(EAST), 1.0, np.where(x['場'].isin(WEST), 0.0, np.nan))
    # 修正(12/23 切り詰め点検で不一致): cum_stat は自分の行が東西4場でないと、同じ日に東西4場の出走がある時だけ値が入り、
    # 当日の他のレースの有無に依存していた。日付より前の累積を merge_asof で引き、自分の行の場に関係なく値を入れる。
    sh = east_share(x)
    out['u_tr_east_share'] = sh
    out['u_transport'] = np.where(x['場'].isin(EAST), 1 - sh, np.where(x['場'].isin(WEST), sh, np.nan))
    return out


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
    out['a_long_best_finpct'] = d['finpct'].where(lg).groupby(d['horse_id']).transform(lambda s: s.shift(1).cummin().ffill()).values
    isg1 = d['clv'] >= 6
    x = isg1.astype(float)
    out['a_g1_n'] = (x.groupby(d['horse_id']).cumsum() - x).values
    out['a_g1_best_finpct'] = d['finpct'].where(isg1).groupby(d['horse_id']).transform(lambda s: s.shift(1).cummin().ffill()).values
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
    u = u_feats(pr)
    n0 = len(f)
    f = f.merge(v, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    f = f.merge(a, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    f = f.merge(u, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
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
