"""有馬記念専用モデルの R3b 特徴量(README 9章)。すべて、その行の日付より前の走(当日の今回より前のレースを除く)だけで作る。
r3b_feats(per_run の出力, ped) → race_key・horse_id と R3b の特徴量。
python3 -I scripts/features_r3b.py → data/features_r3b.pkl
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from features import per_run, load_runs, load_ped, R
from features_r3 import asof_before

K_H, K_PED, K_PERSON, K_PAIR = 3, 50, 30, 3
DV_FAST, DV_SLOW = -0.246, 0.1649  # 馬場差の三分位(2017〜2022年の芝、README 9章)
REST = 90  # 休養明けとみなす間隔(日)
SMALL_ALL = {'中山', '福島', '小倉', '札幌', '函館'}
PREV_CAT = {'x_prev_tenno_aki': '天皇賞(秋)', 'x_prev_kikka': '菊花賞', 'x_prev_jc': 'ジャパンカップ', 'x_prev_eliza': 'エリザベス女王杯'}


def speed_table(rr):
    """レースごとの馬場差 dv と区分。cls_past: その日・同じ場の自分以外の芝のレース(2つ以上)の dv の平均の区分。
    cls_cur: その日・同じ場の、自分より前のレース番号の芝のレース(2つ以上)の dv の平均の区分(自分と後のレースは使わない)。"""
    rr = rr.copy()
    rr['dv'] = (rr['wintime'] - rr['base']) / rr['距離'] * 1000
    gg = rr.dropna(subset=['dv']).groupby(['日付', '場'])['dv']
    rr['s'] = gg.transform('sum'); rr['c'] = gg.transform('count')
    has = rr['dv'].notna()
    rr['dvx'] = np.where(has, (rr['s'] - rr['dv'].fillna(0)) / (rr['c'] - 1).replace(0, np.nan), rr['s'] / rr['c'])
    rr.loc[np.where(has, rr['c'] - 1, rr['c']) < 2, 'dvx'] = np.nan
    # 今回のレースの区分: その日・同じ場の、今回より前のレース番号の芝のレース(2つ以上)だけ
    pre = []
    for (_, _), x in rr.sort_values('R').groupby(['日付', '場']):
        v = x['dv'].values; rn = x['R'].values
        for i in range(len(x)):
            m = (rn < rn[i]) & ~np.isnan(v)
            pre.append(np.nanmean(v[m]) if m.sum() >= 2 else np.nan)
    rr = rr.sort_values(['日付', '場', 'R'])
    rr['dvpre'] = pre
    cls = lambda v: np.select([v <= DV_FAST, v >= DV_SLOW, ~np.isnan(v)], [0, 2, 1], np.nan)
    rr['cls_past'] = cls(rr['dvx'].astype(float).values)
    rr['cls_cur'] = cls(rr['dvpre'].astype(float).values)
    return rr


def r3b_feats(d, ped=None):
    d = d.sort_values(['horse_id', 'date', 'race_key']).reset_index(drop=True)
    if ped is not None:
        d = d.merge(ped, on='horse_id', how='left')
    for c in ['父', '母父']:
        if c not in d.columns:
            d[c] = np.nan
    h = d['horse_id']
    g = d.groupby('horse_id')
    out = pd.DataFrame({'race_key': d['race_key'], 'horse_id': h})
    turf = d['芝ダ'] == '芝'
    tk = d['tdiff'] / d['距離'] * 1000
    top3 = d['top3'].astype(float)
    fin_ok = d['fin'].notna()

    def csum(v):  # 馬ごとの、この行より前の合計(欠損は0)
        v = v.astype(float).fillna(0)
        return (v.groupby(h).cumsum() - v).values

    def cnt(mask):
        return csum(mask.astype(float))

    def pmean(val, mask):
        v = val.where(mask)
        n = csum(v.notna()); s = csum(v)
        return np.where(n > 0, s / np.where(n > 0, n, 1), np.nan), n, s

    def shrunk(val, mask, base_mask):
        """mask の過去走の平均を、base_mask(芝全体)の過去走の平均へ縮小(k=K_H)。base が無ければ欠損。"""
        b, nb, _ = pmean(val, base_mask)
        _, n, s = pmean(val, mask)
        return np.where(nb > 0, (s + K_H * b) / (n + K_H), np.nan), n

    def rate(mask):
        n = cnt(mask); t = cnt(mask & (d['top3'] == 1))
        return np.where(n > 0, t / np.where(n > 0, n, 1), np.nan)

    age = pd.to_numeric(d['性齢'].astype(str).str.extract(r'(\d+)')[0], errors='coerce')
    out['x_age3'] = (age == 3).astype(float).values
    out['x_g1_wins'] = cnt((d['clv'] >= 6) & (d['fin'] == 1))
    out['x_g1_top3'] = cnt((d['clv'] >= 6) & (d['top3'] == 1))
    nm = d['レース名'].astype(str)
    for col, key in PREV_CAT.items():
        out[col] = (nm.str.contains(key, regex=False)).astype(float).groupby(h).shift(1).values
    out['x_prev_fin'] = d['fin'].groupby(h).shift(1).values
    iv = (d['date'] - g['date'].shift(1)).dt.days
    out['x_int1'] = iv.values
    out['x_int2'] = (g['date'].shift(1) - g['date'].shift(2)).dt.days.values
    out['x_int_cat'] = np.select([iv <= 35, iv <= 63, iv <= 125, iv > 125], [0, 1, 2, 3], np.nan)
    out['x_c4pct_l3'] = d['c4pct'].groupby(h).transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean()).values
    out['x_agaripct_l3'] = d['agari_pct'].groupby(h).transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean()).values
    n25 = turf & (d['場'] == '中山') & (d['距離'] == 2500)
    out['x_nak2500_n'] = cnt(n25); out['x_nak2500_top3'] = cnt(n25 & (d['top3'] == 1))
    out['x_d2400_top3'] = cnt(turf & (d['距離'] >= 2400) & (d['top3'] == 1))
    small = turf & (d['場'].isin(SMALL_ALL) | (d['場'].isin({'阪神', '京都'}) & (d['内外'].astype(str) == '内')))
    out['x_small_top3rate'] = rate(small)
    wet, good = turf & (d['baba'] >= 1), turf & (d['baba'] == 0)
    out['x_wet_n'] = cnt(wet)
    fw, _ = shrunk(d['finpct'], wet, turf); fg, _ = shrunk(d['finpct'], good, turf)
    out['x_wet_finpct_s'] = fw; out['x_wet_minus_good_finpct'] = fw - fg
    tw, _ = shrunk(tk, wet, turf); tg, _ = shrunk(tk, good, turf)
    out['x_wet_minus_good_tdiff'] = tw - tg
    out['x_winter_top3rate'] = rate(d['date'].dt.month.isin([11, 12, 1]))
    out['x_hipace_top3rate'] = rate(turf & (d['pace'] < 0))
    ar = nm.str.contains('有馬記念', regex=False)
    out['x_arima_n'] = cnt(ar)
    out['x_arima_best_fin'] = d['fin'].where(ar).groupby(h).transform(lambda s: s.shift(1).cummin().ffill()).values
    yr = d['date'].dt.year
    out['x_year_n'] = (d.groupby(['horse_id', yr]).cumcount()).values
    aut = d['date'].dt.month >= 9
    an = pd.Series(0.0, index=d.index)
    an[aut] = d[aut].groupby(['horse_id', yr[aut]]).cumcount().astype(float)
    out['x_autumn_n'] = an.values  # その年の9月以降の、この行より前の出走数(1〜8月の行は0)
    rs = np.zeros(len(d)); ivv = iv.values
    for idx in g.indices.values():
        c = 0
        for k, i in enumerate(idx):
            c = 0 if (k == 0 or ivv[i] >= REST) else c + 1
            rs[i] = c
    out['x_runs_since_rest'] = rs
    # 時計の速さ別: 馬場差(勝ち時計 − 基準)/距離×1000。過去走は、その日・同じ場の自分以外の芝のレース(2つ以上)の平均で区分する
    rr = speed_table(d[turf].drop_duplicates('race_key')[['race_key', '日付', '場', 'R', '距離', 'base', 'wintime']])
    cp = d['race_key'].map(rr.set_index('race_key')['cls_past'])
    out['x_cur_speed_cls'] = d['race_key'].map(rr.set_index('race_key')['cls_cur']).values
    fast, slow = turf & (cp == 0), turf & (cp == 2)
    out['x_fast_n'] = cnt(fast); out['x_slow_n'] = cnt(slow)
    ff, _ = shrunk(d['finpct'], fast, turf); fs, _ = shrunk(d['finpct'], slow, turf)
    out['x_fast_finpct_s'] = ff; out['x_slow_finpct_s'] = fs; out['x_fast_minus_slow_finpct'] = ff - fs
    # 人・血統の集計(日付より前の累積を merge_asof で引く)
    gm_cache = {}

    def gstat(key, mask, k, excl_self=False):
        x = d[mask & d[key].notna()]
        dl = x.groupby([key, 'date'])['top3'].agg(['size', 'sum']).reset_index().sort_values([key, 'date'])
        gk = dl.groupby(key); dl['cn'] = gk['size'].cumsum(); dl['cs'] = gk['sum'].cumsum()
        v = asof_before(d, dl, key, ['cn', 'cs'])
        N, S = v['cn'].fillna(0).values, v['cs'].fillna(0).values
        if excl_self:
            N = N - cnt(mask & d[key].notna()); S = S - cnt(mask & d[key].notna() & (d['top3'] == 1))
        gd = x.groupby('date')['top3'].agg(['size', 'sum']).sort_index()
        gm = pd.DataFrame({'date': gd.index, 'gm': (gd['sum'].cumsum() / gd['size'].cumsum()).values, 'one': 1})
        m = asof_before(d[['date']].assign(one=1), gm, 'one', ['gm'])['gm'].values
        return np.where(N > 0, (S + k * m) / (N + k), np.nan)

    up3 = d['clv'] >= 2.67
    conds = {'a': turf & (d['距離'] >= 2400), 'b': turf & (d['場'] == '中山') & (d['距離'] >= 2200), 'c': d['clv'] >= 4, 'd': wet}
    for p, col in [('sire', '父'), ('bms', '母父')]:
        for ck, cm in conds.items():
            out[f'x_{p}_{ck}'] = gstat(col, up3 & cm, K_PED, excl_self=True)
        out[f'x_{p}_wet_minus_good'] = gstat(col, wet, K_PED, excl_self=True) - gstat(col, good, K_PED, excl_self=True)
    out['x_jk_nak_rate'] = gstat('騎手ID', turf & (d['場'] == '中山') & (d['距離'] >= 2200), K_PERSON)
    out['x_jk_g1_rate'] = gstat('騎手ID', d['clv'] >= 6, K_PERSON)
    out['x_tr_g1_rate'] = gstat('調教師ID', d['clv'] >= 6, K_PERSON)
    # その馬とその騎手の組み合わせ: この行より前の同じ組の3着内率を、その馬の過去の3着内率へ縮小(k=K_PAIR)
    pk = d['horse_id'].astype(str) + '|' + d['騎手ID'].astype(str)
    pn = (pd.Series(1.0, index=d.index).groupby(pk).cumsum() - 1).values
    pt = (top3.groupby(pk).cumsum() - top3).values
    hr = rate(pd.Series(True, index=d.index))
    out['x_pair_n'] = pn
    out['x_pair_top3rate'] = np.where(~np.isnan(hr), (pt + K_PAIR * np.nan_to_num(hr)) / (pn + K_PAIR), np.nan)
    return out


FEATS_R3B = None  # 下で r3b_feats の列から決める(race_key・horse_id 以外のすべて)


def feat_names(cols):
    return [c for c in cols if c.startswith('x_')]


def build_race_b(runs, ped=None):
    from features_r3 import build_race
    f = build_race(runs, ped)
    r = r3b_feats(per_run(runs), ped)
    n0 = len(f)
    f = f.merge(r, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    assert len(f) == n0
    return f


if __name__ == '__main__':
    t0 = time.time()
    r = r3b_feats(per_run(load_runs()), load_ped())
    r.to_pickle(R + 'data/features_r3b.pkl')
    fs = feat_names(r.columns)
    print(r.shape, len(fs), 'features', round(time.time() - t0), 's')
    print(r[fs].describe().T[['count', 'mean', 'min', 'max']].round(4).to_string())
