"""特徴量(README 2.4)。オッズ・人気(過去の走の人気も)は使わない。
build(runs) は、各行について、その行の日付より前の走だけから特徴量を作る(同じ日の走は使わない)。
対象行自身の結果の列(着順・タイム・上がり・通過など)は、その行の特徴量に使わない(leak_check.py で確認)。
python3 -I scripts/features.py  → data/features.csv
"""
import os, sys, re
import numpy as np
import pandas as pd

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
# 古馬版: 2勝・3勝を 1勝と OP の間に入れる(OP 以上=3、重賞以上=4 のしきい値は2歳版と同じ)
CLASS_LV = {'新馬': 0, '未勝利': 1, '1勝': 2, '2勝': 2.33, '3勝': 2.67, 'OP': 3, 'L': 3.5, '重賞': 4, 'G3': 4, 'G2': 5, 'G1': 6}
BABA = {'良': 0, '稍重': 1, '重': 2, '不良': 3}
RESULT_COLS = ['着順', 'タイム', '着差', '通過', '上がり3F', '単勝払戻', '複勝払戻', '人気', '単勝オッズ', '複勝オッズ']
K_SHRINK = 50


def tsec(x):
    m = re.match(r'(\d+):(\d+\.\d)', str(x))
    if m:
        return int(m.group(1)) * 60 + float(m.group(2))
    try:
        return float(x)
    except ValueError:
        return np.nan


def load_runs():
    # 古馬版: 2歳戦(runs_2yo.csv)と 3歳・3歳以上の平地戦(runs_old.csv)を合わせる
    dt = {'race_key': str, 'horse_id': str, '騎手ID': str, '調教師ID': str}
    a = pd.read_csv(R + 'data/runs_2yo.csv', dtype=dt, low_memory=False)
    ps = [a]
    src = R + 'data/runs_old.csv' if os.path.exists(R + 'data/runs_old.csv') else R + 'data/runs_old.csv.gz'  # gz はコミット済みの控え(容器の入れ替え対策)
    if os.path.exists(src):
        b = pd.read_csv(src, dtype=dt, low_memory=False)
        b = b[~b['race_key'].isin(set(a['race_key']))]
        ps.append(b)
    d = pd.concat(ps, ignore_index=True)
    return fill_ids(d)


def fill_ids(d):
    # 結果ページに騎手・調教師のリンクが無い行(短期免許の外国人騎手・地方の騎手など)は、名前(空白を除く)を ID の代わりにする(README 状況欄 12/11)
    for idc, nc in [('騎手ID', '騎手'), ('調教師ID', '調教師')]:
        miss = d[idc].isna() | (d[idc].astype(str).isin(['', 'nan']))
        d.loc[miss & d[nc].notna(), idc] = 'N:' + d.loc[miss & d[nc].notna(), nc].astype(str).str.replace(r'\s+', '', regex=True)
    return d


def per_run(d):
    """各走の結果から、後の走の特徴量に使う量を作る(その走自身の特徴量には使わない)。"""
    d = d.copy()
    d['umamax'] = d.groupby('race_key')['馬番'].transform('max')  # 取消・除外を含む最大の馬番(発走前に分かる)
    d['取消除外'] = d['着順'].astype(str).str.contains('取消|除外')
    d = d[~d['取消除外']].copy()
    d['fin'] = pd.to_numeric(d['着順'], errors='coerce')
    d['n'] = d.groupby('race_key')['馬番'].transform('size')  # 出走頭数(取消・除外を除く)
    d['finpct'] = np.where(d['fin'].notna(), (d['fin'] - 1) / (d['n'] - 1).clip(lower=1), 1.0)
    d['top3'] = (d['fin'] <= 3).astype(int)
    d['win'] = (d['fin'] == 1).astype(int)
    d['tsec'] = d['タイム'].map(tsec)
    wt = d[d['fin'] == 1].groupby('race_key')['tsec'].min()
    d['wintime'] = d['race_key'].map(wt)
    d['tdiff'] = np.where(d['fin'].notna(), (d['tsec'] - d['wintime']).clip(0, 3), 3.0)
    d['agari'] = pd.to_numeric(d['上がり3F'], errors='coerce')
    d.loc[d['fin'].isna(), 'agari'] = np.nan
    g = d.groupby('race_key')['agari']
    cnt = g.transform('count')
    d['agari_pct'] = (g.rank(method='min') - 1) / (cnt - 1).clip(lower=1)
    d['agari_rel'] = d['agari'] - g.transform('mean')
    c4 = d['通過'].astype(str).str.split('-').str[-1]
    d['c4pct'] = pd.to_numeric(c4, errors='coerce') / d['n']
    d['clv'] = d['クラス'].map(CLASS_LV)
    d['baba'] = d['馬場'].map(BABA)
    d['date'] = pd.to_datetime(d['日付'])
    d['season'] = d['年']
    # スピード指数: 基準 = その年より前のシーズンの同じ 場・芝ダ・距離・馬場 の勝ち時計の中央値(5レース以上)
    w = d[d['fin'] == 1].drop_duplicates('race_key')[['season', '場', '芝ダ', '距離', '馬場', 'tsec']]
    d['base'] = np.nan
    for y in sorted(d['season'].unique()):
        prev = w[w['season'] < y].groupby(['場', '芝ダ', '距離', '馬場'])['tsec'].agg(['median', 'count'])
        prev = prev[prev['count'] >= 5]['median']
        idx = d['season'] == y
        keys = list(zip(d.loc[idx, '場'], d.loc[idx, '芝ダ'], d.loc[idx, '距離'], d.loc[idx, '馬場']))
        d.loc[idx, 'base'] = [prev.get(k, np.nan) for k in keys]
    d['fig'] = np.where(d['fin'].notna(), (d['base'] - (d['wintime'] + d['tdiff'])) / d['距離'] * 1000, np.nan)
    # README 2.10: 馬場差(同じ日・場・芝ダの、基準のあるレース3つ以上の (勝ち時計−基準)/距離×1000 の平均。3未満は0)
    rr = d.drop_duplicates('race_key')[['race_key', '日付', '場', '芝ダ', '距離', 'base', 'wintime']].copy()
    rr['dv'] = (rr['wintime'] - rr['base']) / rr['距離'] * 1000
    gv = rr.dropna(subset=['dv']).groupby(['日付', '場', '芝ダ'])['dv'].agg(['mean', 'count'])
    gv = gv['mean'].where(gv['count'] >= 3, 0.0)
    rr['var'] = [gv.get(k, 0.0) for k in zip(rr['日付'], rr['場'], rr['芝ダ'])]
    # ペース: 前半3F(600m 通過、最初の区間は 距離−200×(区間数−1) m で按分)− 後半3F
    def pace(lap, dist):
        try:
            v = [float(x) for x in str(lap).split('-')]
        except ValueError:
            return np.nan, np.nan
        if len(v) < 4:
            return np.nan, np.nan
        seg = [dist - 200 * (len(v) - 1)] + [200] * (len(v) - 1)
        cd, ct, f3 = 0, 0.0, np.nan
        for L, t in zip(seg, v):
            if cd + L >= 600:
                f3 = ct + t * (600 - cd) / L
                break
            cd += L; ct += t
        return f3 - sum(v[-3:]), sum(v[-3:])
    lp = d.drop_duplicates('race_key').set_index('race_key')
    pc = {k: pace(a, b) for k, a, b in zip(lp.index, lp['ラップ'], lp['距離'])}
    d['var'] = d['race_key'].map(rr.set_index('race_key')['var'])
    d['figadj'] = d['fig'] + d['var']
    d['pace'] = d['race_key'].map({k: v[0] for k, v in pc.items()})
    d['gain'] = np.where(d['fin'].notna(), d['c4pct'] - d['finpct'], np.nan)
    t2 = d[d['fin'] == 2].groupby('race_key')['tsec'].min()
    d['winmargin'] = np.where(d['win'] == 1, (d['race_key'].map(t2) - d['tsec']).clip(0, 3), np.nan)
    return d


def person_rate(d, col):
    """騎手・調教師の、その日より前の2歳戦での3着内率(縮小)と騎乗数。"""
    x = d[d[col].notna() & (d[col].astype(str) != '')]
    daily = x.groupby([col, 'date']).agg(n=('top3', 'size'), t=('top3', 'sum')).reset_index().sort_values([col, 'date'])
    daily['cn'] = daily.groupby(col)['n'].cumsum() - daily['n']
    daily['ct'] = daily.groupby(col)['t'].cumsum() - daily['t']
    gd = d.groupby('date').agg(n=('top3', 'size'), t=('top3', 'sum')).sort_index()
    gm = ((gd['t'].cumsum() - gd['t']) / (gd['n'].cumsum() - gd['n']).replace(0, np.nan)).fillna(0.25)
    daily['m'] = daily['date'].map(gm)
    daily['rate'] = (daily['ct'] + K_SHRINK * daily['m']) / (daily['cn'] + K_SHRINK)
    m = d[[col, 'date']].merge(daily[[col, 'date', 'rate', 'cn']], on=[col, 'date'], how='left')
    return m['rate'].values, m['cn'].values


def cum_stat(d, keys, val, k=30):
    """keys ごとの、その日より前の val の平均(全体平均へ縮小 k)と件数。キーが欠損の行は欠損。"""
    x = d[keys + ['date', val]].copy()
    ok = x[keys].notna().all(axis=1) & x[val].notna()
    daily = x[ok].groupby(keys + ['date'])[val].agg(['size', 'sum']).reset_index().sort_values(keys + ['date'])
    gk = daily.groupby(keys)
    daily['cn'] = gk['size'].cumsum() - daily['size']
    daily['cs'] = gk['sum'].cumsum() - daily['sum']
    gd = x[ok].groupby('date')[val].agg(['size', 'sum']).sort_index()
    gm = ((gd['sum'].cumsum() - gd['sum']) / (gd['size'].cumsum() - gd['size']).replace(0, np.nan))
    daily['m'] = daily['date'].map(gm)
    daily['rate'] = (daily['cs'] + k * daily['m']) / (daily['cn'] + k)
    daily.loc[daily['cn'] == 0, 'rate'] = np.nan
    m = x[keys + ['date']].merge(daily[keys + ['date', 'rate', 'cn']], on=keys + ['date'], how='left')
    m.loc[~x[keys].notna().all(axis=1).values, ['rate', 'cn']] = np.nan
    return m['rate'].values, m['cn'].values


def load_ped():
    p = R + 'data/pedigree.csv'
    if not os.path.exists(p):
        return None
    pe = pd.read_csv(p, dtype={'horse_id': str}).drop_duplicates('horse_id')
    pe['父'] = pe['父'].replace('', np.nan); pe['母父'] = pe['母父'].replace('', np.nan)
    return pe[['horse_id', '父', '母父']]


def build(runs, ped=None):
    d = per_run(runs).sort_values(['horse_id', 'date', 'race_key']).reset_index(drop=True)
    if ped is not None:
        d = d.merge(ped, on='horse_id', how='left')
    else:
        d['父'] = np.nan; d['母父'] = np.nan
    f = pd.DataFrame({'race_key': d['race_key'], 'horse_id': d['horse_id'], '馬番': d['馬番'], 'date': d['date'], 'season': d['season']})
    # 当日に分かる条件
    f['turf'] = (d['芝ダ'] == '芝').astype(int)
    f['dist'] = d['距離']
    f['place'] = d['場']
    f['baba'] = d['baba']
    f['clv'] = d['clv']
    f['n'] = d['n']
    f['umapos'] = (d['馬番'] - 1) / (d['umamax'] - 1).clip(lower=1)
    f['kinryo'] = pd.to_numeric(d['斤量'], errors='coerce')
    f['female'] = d['性齢'].astype(str).str.startswith('牝').astype(int)
    f['bw'] = pd.to_numeric(d['馬体重'], errors='coerce')
    f['bwdiff'] = pd.to_numeric(d['増減'], errors='coerce')
    f['month'] = d['date'].dt.month
    # 戦績(同じ馬の前の走。馬は同じ日に2回走らない → 並びの1つ前までが過去)
    g = d.groupby('horse_id')
    assert (g['date'].diff().dt.days.fillna(1) > 0).all(), '同じ馬が同じ日に2走している'
    f['nrun'] = g.cumcount()
    f['nwin'] = g['win'].cumsum() - d['win']
    f['ntop3'] = g['top3'].cumsum() - d['top3']
    f['top3rate'] = f['ntop3'] / f['nrun'].replace(0, np.nan)
    sh = lambda c: g[c].shift(1)
    f['l_finpct'] = sh('finpct'); f['l_tdiff'] = sh('tdiff'); f['l_agpct'] = sh('agari_pct'); f['l_agrel'] = sh('agari_rel')
    f['l_c4'] = sh('c4pct'); f['l_dist'] = sh('距離'); f['l_clv'] = sh('clv'); f['l_fig'] = sh('fig')
    f['distdiff'] = d['距離'] - f['l_dist']
    f['l_sameturf'] = (sh('芝ダ') == d['芝ダ']).astype(float).where(f['nrun'] > 0)
    f['interval'] = (d['date'] - sh('date')).dt.days
    f['samejockey'] = (sh('騎手ID') == d['騎手ID']).astype(float).where(f['nrun'] > 0)
    for c, nm in [('finpct', 'm3_finpct'), ('tdiff', 'm3_tdiff'), ('agari_pct', 'm3_agpct'), ('fig', 'm3_fig')]:
        f[nm] = g[c].transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    for c, nm in [('tdiff', 'best_tdiff'), ('agari_pct', 'best_agpct'), ('fin', 'best_fin')]:
        f[nm] = g[c].transform(lambda s: s.shift(1).cummin().ffill())
    f['best_fig'] = g['fig'].transform(lambda s: s.shift(1).cummax().ffill())
    d['clv_top3'] = d['clv'].where(d['top3'] == 1)
    f['best_clv_top3'] = g['clv_top3'].transform(lambda s: s.shift(1).cummax().ffill())
    # 適性(今回の条件に依存するので馬ごとにループ)
    cols = {k: np.full(len(d), np.nan) for k in ['n_sameturf', 'r_sameturf', 'n_distband', 'r_distband', 'n_sameplace', 'r_samedir']}
    turf, dist, place, dire, top3 = d['芝ダ'].values, d['距離'].values, d['場'].values, d['回り'].astype(str).values, d['top3'].values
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
    for c, v in cols.items():
        f[c] = v
    f['jk_rate'], f['jk_n'] = person_rate(d, '騎手ID')
    f['tr_rate'], f['tr_n'] = person_rate(d, '調教師ID')
    # 血統(README 2.9): 父・母父の産駒の、その日より前の走の集計(血統を取得できた馬の走だけ)
    for col, pf in [('父', 'sire'), ('母父', 'bms')]:
        f[pf + '_top3'], f[pf + '_n'] = cum_stat(d, [col], 'top3')
        f[pf + '_turf_top3'], _ = cum_stat(d, [col, '芝ダ'], 'top3')
        f[pf + '_finpct'], _ = cum_stat(d, [col], 'finpct')
        f[pf + '_tdiff'], _ = cum_stat(d, [col], 'tdiff')
    f['has_ped'] = d['父'].notna().astype(int)
    # README 2.10: 前走の内容(v2)
    f['l_var'] = sh('var'); f['l_figadj'] = sh('figadj'); f['l_pace'] = sh('pace'); f['l_agari'] = sh('agari')
    f['l_gain'] = sh('gain'); f['l_winmargin'] = sh('winmargin')
    for c, nm in [('figadj', 'm3_figadj'), ('pace', 'm3_pace'), ('gain', 'm3_gain')]:
        f[nm] = g[c].transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    f['best_figadj'] = g['figadj'].transform(lambda s: s.shift(1).cummax().ffill())
    f['best_agari'] = g['agari'].transform(lambda s: s.shift(1).cummin().ffill())
    f['best_winmargin'] = g['winmargin'].transform(lambda s: s.shift(1).cummax().ffill())
    d['clv_win'] = d['clv'].where(d['win'] == 1)
    f['best_clv_win'] = g['clv_win'].transform(lambda s: s.shift(1).cummax().ffill())
    d['fp_op'] = d['finpct'].where(d['clv'] >= 3)
    f['op_best_finpct'] = g['fp_op'].transform(lambda s: s.shift(1).cummin().ffill())
    d['graded'] = (d['clv'] >= 4).astype(int)
    f['n_graded'] = g['graded'].cumsum() - d['graded']
    f['placechange'] = (sh('場') != d['場']).astype(float).where(f['nrun'] > 0)
    # 相手の強さ: 各走の他馬の、その走の時点の最高補正スピード指数の平均と勝ち上がり済みの割合 → その馬の後の走で使う
    bfa = f['best_figadj'].values; won = (f['nwin'] > 0).astype(float).values
    tmp = pd.DataFrame({'rk': d['race_key'].values, 'b': bfa, 'bn': ~np.isnan(bfa), 'w': won})
    tmp['b0'] = np.nan_to_num(tmp['b'])
    gr = tmp.groupby('rk')
    sb, nb, sw, nn = gr['b0'].transform('sum'), gr['bn'].transform('sum'), gr['w'].transform('sum'), gr['w'].transform('size')
    d['field_fig'] = ((sb - tmp['b0']) / (nb - tmp['bn']).replace(0, np.nan)).values
    d['field_win'] = ((sw - tmp['w']) / (nn - 1).replace(0, np.nan)).values
    f['l_field_fig'] = sh('field_fig'); f['l_field_win'] = sh('field_win')
    f['m3_field_fig'] = g['field_fig'].transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    d['ff_top3'] = d['field_fig'].where(d['top3'] == 1)
    f['best_top3_field_fig'] = g['ff_top3'].transform(lambda s: s.shift(1).cummax().ffill())
    # レース内の相対値
    for c in ['best_fig', 'l_fig', 'l_tdiff', 'top3rate', 'jk_rate', 'best_figadj', 'l_figadj', 'l_field_fig']:
        gr = f.groupby('race_key')[c]
        f[c + '_z'] = (f[c] - gr.transform('mean')) / gr.transform('std').replace(0, np.nan)
        f[c + '_rk'] = gr.rank(pct=True)
    # 目的変数・評価用(特徴量ではない)
    f['y_top3'] = d['top3']; f['fin'] = d['fin']; f['win'] = d['win']
    f['y_reg'] = -d['tdiff'] / (d['距離'] / 1000)  # S2 の目的変数(README 2.9)
    f['class'] = d['クラス']; f['turf_s'] = d['芝ダ']; f['race_name'] = d['レース名']
    for c in ['単勝オッズ', '複勝オッズ', '単勝払戻', '複勝払戻', '人気', '馬名']:
        f[c] = d[c].values
    return f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)


FEATS = ['turf', 'dist', 'place', 'baba', 'clv', 'n', 'umapos', 'kinryo', 'female', 'bw', 'bwdiff', 'month',
         'nrun', 'nwin', 'ntop3', 'top3rate', 'l_finpct', 'l_tdiff', 'l_agpct', 'l_agrel', 'l_c4', 'l_dist', 'l_clv', 'l_fig',
         'distdiff', 'l_sameturf', 'interval', 'samejockey', 'm3_finpct', 'm3_tdiff', 'm3_agpct', 'm3_fig',
         'best_tdiff', 'best_agpct', 'best_fin', 'best_fig', 'best_clv_top3',
         'n_sameturf', 'r_sameturf', 'n_distband', 'r_distband', 'n_sameplace', 'r_samedir',
         'jk_rate', 'jk_n', 'tr_rate', 'tr_n'] + [c + s for c in ['best_fig', 'l_fig', 'l_tdiff', 'top3rate', 'jk_rate'] for s in ['_z', '_rk']]
FEATS_V2 = ['l_var', 'l_figadj', 'm3_figadj', 'best_figadj', 'l_pace', 'm3_pace', 'l_agari', 'best_agari', 'l_gain', 'm3_gain',
            'l_winmargin', 'best_winmargin', 'l_field_fig', 'l_field_win', 'm3_field_fig', 'best_top3_field_fig',
            'best_clv_win', 'op_best_finpct', 'n_graded', 'placechange'] + [c + s for c in ['best_figadj', 'l_figadj', 'l_field_fig'] for s in ['_z', '_rk']]
FEATS_PED = [p + s for p in ['sire', 'bms'] for s in ['_top3', '_n', '_turf_top3', '_finpct', '_tdiff']]

if __name__ == '__main__':
    import time
    t0 = time.time()
    f = build(load_runs(), load_ped())
    f.to_csv(R + 'data/features.csv', index=False, encoding='utf-8-sig')
    print(f.shape, round(time.time() - t0, 1), 's')
    print(f.groupby('season').race_key.nunique().to_dict())
