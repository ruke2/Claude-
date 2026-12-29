"""B2 条件別の特徴量(README 15.2)。2歳版・古馬版で共通。pr は各版の per_run(runs) の出力(父・母父を足したもの)。
どれもその行の日付より前の走だけで作る(同じ日を含めない)。
"""
import numpy as np
import pandas as pd


def band_of(dist, kind):
    edges = [0, 1400, 1800, 2200, 10000] if kind == 'old' else [0, 1400, 1800, 10000]
    return pd.cut(dist, edges, labels=False).astype(float)


def prior(d, keys, val, how='mean'):
    """keys ごとの、その日より前の val の集計(縮小なし)と件数。同じ日の分は含めない。値が欠損の走は数えない(その行自身の値が欠損でも、過去の集計は付く)。"""
    x = d[keys + ['date', val]].copy()
    x['_i'] = np.arange(len(x))
    keyok = x[keys].notna().all(axis=1)
    ok = keyok & x[val].notna()
    g = x[ok].groupby(keys + ['date'])[val]
    daily = g.agg(['size', 'sum', 'max']).reset_index().sort_values(keys + ['date'])
    gk = daily.groupby(keys, sort=False)
    daily['cn'] = gk['size'].cumsum(); daily['cs'] = gk['sum'].cumsum(); daily['cm'] = gk['max'].cummax()
    t = x[keyok][keys + ['date', '_i']].sort_values('date')
    m = pd.merge_asof(t, daily.sort_values('date')[keys + ['date', 'cn', 'cs', 'cm']], on='date', by=keys, allow_exact_matches=False)
    cn = np.full(len(x), np.nan); v = np.full(len(x), np.nan)
    c = m['cn'].fillna(0).values
    cn[m['_i'].values] = c
    v[m['_i'].values] = (m['cs'] / m['cn']).values if how == 'mean' else m['cm'].values
    return v, cn


def b2_feats(pr, cum_stat, kind):
    d = pr.copy()
    d['band'] = band_of(d['距離'], kind)
    d['course'] = d['場'].astype(str) + '_' + d['芝ダ'].astype(str) + '_' + d['距離'].astype(str)
    d['jk'] = d['騎手ID'].where(d['騎手ID'].astype(str).str.len() > 0)
    o = pd.DataFrame({'race_key': d['race_key'].values, 'horse_id': d['horse_id'].values})
    # 騎手(縮小 k=50。cum_stat はキーの過去の走が無いと欠損)
    o['b2_jk_band_rate'], o['b2_jk_band_n'] = cum_stat(d, ['jk', '芝ダ', 'band'], 'top3', k=50)
    o['b2_jk_course_rate'], o['b2_jk_course_n'] = cum_stat(d, ['jk', 'course'], 'top3', k=50)
    # 血統(縮小 k=30)
    for col, pf in [('父', 'sire'), ('母父', 'bms')]:
        o[f'b2_{pf}_band_top3'], o[f'b2_{pf}_band_n'] = cum_stat(d, [col, '芝ダ', 'band'], 'top3', k=30)
        o[f'b2_{pf}_place_top3'], _ = cum_stat(d, [col, '場', '芝ダ'], 'top3', k=30)
    # 本人(縮小なし)
    o['b2_self_band_top3'], o['b2_self_band_n'] = prior(d, ['horse_id', '芝ダ', 'band'], 'top3')
    o['b2_self_band_finpct'], _ = prior(d, ['horse_id', '芝ダ', 'band'], 'finpct')
    o['b2_self_band_bestfig'], _ = prior(d, ['horse_id', '芝ダ', 'band'], 'figadj', how='max')
    o['b2_self_course_top3'], o['b2_self_course_n'] = prior(d, ['horse_id', 'course'], 'top3')
    return o


FEATS_B2 = ['b2_jk_band_rate', 'b2_jk_band_n', 'b2_jk_course_rate', 'b2_jk_course_n', 'b2_sire_band_top3', 'b2_sire_band_n', 'b2_sire_place_top3',
            'b2_bms_band_top3', 'b2_bms_band_n', 'b2_bms_place_top3', 'b2_self_band_top3', 'b2_self_band_n', 'b2_self_band_finpct',
            'b2_self_band_bestfig', 'b2_self_course_top3', 'b2_self_course_n']
