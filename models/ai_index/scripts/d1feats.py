"""D1: 海外の走を含めて作り直す特徴量(README 17.2)。古馬版の per_run(pr)と海外の走(o)から作る。
戻り値は JRA の行(race_key・horse_id)ごとの、作り直した特徴量と o_ の特徴量。定義は古馬版 features.py・features_old.py の a_feats と同じ。
"""
import numpy as np
import pandas as pd

REDO = ['nrun', 'nwin', 'ntop3', 'top3rate', 'l_finpct', 'm3_finpct', 'best_fin', 'l_dist', 'distdiff', 'l_sameturf', 'interval', 'l_clv',
        'best_clv_top3', 'best_clv_win', 'op_best_finpct', 'n_graded', 'placechange', 'n_sameturf', 'r_sameturf', 'n_distband', 'r_distband',
        'n_sameplace', 'r_samedir', 'a_kinryo_diff', 'a_n365', 'a_long_rest', 'a_long_top3', 'a_long_best_finpct', 'a_g1_n', 'a_g1_best_finpct', 'a_g12_top3']
REDO_REL = ['top3rate_z', 'top3rate_rk']
FEATS_O = ['o_n', 'o_last', 'o_days', 'o_best_finpct', 'o_g1_n']
CLV_OS = {'G1': 6, 'G2': 5, 'G3': 4, 'L': 3.5}


def career(pr, o):
    a = pd.DataFrame({'race_key': pr['race_key'].values, 'horse_id': pr['horse_id'].values, 'date': pr['date'].values, 'fin': pr['fin'].values,
                      'finpct': pr['finpct'].values, 'top3': pr['top3'].values, 'win': pr['win'].values, '芝ダ': pr['芝ダ'].values, '距離': pr['距離'].values,
                      '場': pr['場'].values, '回り': pr['回り'].astype(str).values, 'clv': pr['clv'].values, 'kin': pd.to_numeric(pr['斤量'], errors='coerce').values, 'os': 0})
    if o is not None and len(o):
        fin = o['着順']; n = o['頭数']
        b = pd.DataFrame({'race_key': 'OS_' + o['horse_id'] + '_' + o['日付'] + '_' + o.groupby(['horse_id', '日付']).cumcount().astype(str),
                          'horse_id': o['horse_id'].values, 'date': pd.to_datetime(o['日付']).values, 'fin': fin.values,
                          'finpct': np.where(fin.notna(), (fin - 1) / (n - 1).clip(lower=1), 1.0), 'top3': (fin <= 3).astype(int).values,
                          'win': (fin == 1).astype(int).values, '芝ダ': o['芝ダ'].values, '距離': o['距離'].values, '場': o['国'].values, '回り': 'OS',
                          'clv': o['格'].map(CLV_OS).fillna(3.0).values, 'kin': o['斤量'].values, 'os': 1})
        a = pd.concat([a, b], ignore_index=True)
    return a.sort_values(['horse_id', 'date', 'race_key']).reset_index(drop=True)


def d1_feats(pr, o):
    d = career(pr, o)
    g = d.groupby('horse_id')
    f = pd.DataFrame({'race_key': d['race_key'], 'horse_id': d['horse_id'], 'os': d['os']})
    f['nrun'] = g.cumcount()
    f['nwin'] = g['win'].cumsum() - d['win']
    f['ntop3'] = g['top3'].cumsum() - d['top3']
    f['top3rate'] = f['ntop3'] / f['nrun'].replace(0, np.nan)
    sh = lambda c: g[c].shift(1)
    f['l_finpct'] = sh('finpct'); f['l_dist'] = sh('距離'); f['l_clv'] = sh('clv')
    f['distdiff'] = d['距離'] - f['l_dist']
    f['l_sameturf'] = (sh('芝ダ') == d['芝ダ']).astype(float).where(f['nrun'] > 0)
    f['interval'] = (d['date'] - sh('date')).dt.days
    f['m3_finpct'] = g['finpct'].transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    f['best_fin'] = g['fin'].transform(lambda s: s.shift(1).cummin().ffill())
    f['best_clv_top3'] = d['clv'].where(d['top3'] == 1).groupby(d['horse_id']).transform(lambda s: s.shift(1).cummax().ffill())
    f['best_clv_win'] = d['clv'].where(d['win'] == 1).groupby(d['horse_id']).transform(lambda s: s.shift(1).cummax().ffill())
    f['op_best_finpct'] = d['finpct'].where(d['clv'] >= 3).groupby(d['horse_id']).transform(lambda s: s.shift(1).cummin().ffill())
    gr = (d['clv'] >= 4).astype(int); f['n_graded'] = gr.groupby(d['horse_id']).cumsum() - gr
    f['placechange'] = (sh('場') != d['場']).astype(float).where(f['nrun'] > 0)
    cols = {k: np.full(len(d), np.nan) for k in ['n_sameturf', 'r_sameturf', 'n_distband', 'r_distband', 'n_sameplace', 'r_samedir']}
    turf, dist, place, dire, top3 = d['芝ダ'].values, d['距離'].values, d['場'].values, d['回り'].values, d['top3'].values
    for _, idx in g.indices.items():
        for k, i in enumerate(idx):
            if k == 0:
                for c in cols: cols[c][i] = 0 if c.startswith('n_') else np.nan
                continue
            p = idx[:k]
            m1 = turf[p] == turf[i]; m2 = np.abs(dist[p] - dist[i]) <= 200; m3 = place[p] == place[i]; m4 = dire[p] == dire[i]
            cols['n_sameturf'][i] = m1.sum(); cols['r_sameturf'][i] = top3[p][m1].mean() if m1.any() else np.nan
            cols['n_distband'][i] = m2.sum(); cols['r_distband'][i] = top3[p][m2].mean() if m2.any() else np.nan
            cols['n_sameplace'][i] = m3.sum(); cols['r_samedir'][i] = top3[p][m4].mean() if m4.any() else np.nan
    for c, v in cols.items(): f[c] = v
    f['a_kinryo_diff'] = d['kin'] - d.groupby('horse_id')['kin'].shift(1)
    day = (d['date'] - pd.Timestamp('2000-01-01')).dt.days.values; n365 = np.zeros(len(d))
    for idx in g.indices.values():
        dd = day[idx]; n365[idx] = np.arange(len(idx)) - np.searchsorted(dd, dd - 365, side='left')
    f['a_n365'] = n365
    iv = d['date'] - g['date'].shift(1); f['a_long_rest'] = (iv.dt.days >= 180).astype(float).where(iv.notna())
    lg = (d['芝ダ'] == '芝') & (d['距離'] >= 2200)
    x = (lg & (d['top3'] == 1)).astype(float); f['a_long_top3'] = (x.groupby(d['horse_id']).cumsum() - x).values
    f['a_long_best_finpct'] = d['finpct'].where(lg).groupby(d['horse_id']).transform(lambda s: s.shift(1).cummin().ffill()).values
    isg1 = d['clv'] >= 6; x = isg1.astype(float); f['a_g1_n'] = (x.groupby(d['horse_id']).cumsum() - x).values
    f['a_g1_best_finpct'] = d['finpct'].where(isg1).groupby(d['horse_id']).transform(lambda s: s.shift(1).cummin().ffill()).values
    x = ((d['clv'] >= 5) & (d['top3'] == 1)).astype(float); f['a_g12_top3'] = (x.groupby(d['horse_id']).cumsum() - x).values
    # o_ の特徴量
    osf = d['os'].astype(float)
    f['o_n'] = osf.groupby(d['horse_id']).cumsum() - osf
    f['o_last'] = g['os'].shift(1).astype(float)
    od = d['date'].where(d['os'] == 1)
    lastod = od.groupby(d['horse_id']).transform(lambda s: s.shift(1).ffill())
    f['o_days'] = (d['date'] - lastod).dt.days
    f['o_best_finpct'] = d['finpct'].where(d['os'] == 1).groupby(d['horse_id']).transform(lambda s: s.shift(1).cummin().ffill())
    x = ((d['os'] == 1) & isg1).astype(float); f['o_g1_n'] = (x.groupby(d['horse_id']).cumsum() - x).values
    return f[f['os'] == 0].drop(columns='os').reset_index(drop=True)


def apply_d1(feat, pr, o):
    """C4 の特徴量の表 feat の REDO 列を置き換え、o_ を足し、top3rate の出走馬内 z・順位率を作り直す。"""
    x = d1_feats(pr, o)
    f = feat.drop(columns=[c for c in REDO if c in feat.columns]).merge(x, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    gr = f.groupby('race_key')['top3rate']
    f['top3rate_z'] = (f['top3rate'] - gr.transform('mean')) / gr.transform('std').replace(0, np.nan)
    f['top3rate_rk'] = gr.rank(pct=True)
    return f
