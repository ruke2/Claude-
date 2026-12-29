"""AI 指数 v3 の追加特徴量(v3/README.md 2章の事前登録どおり)。
build_v3(runs, ped) = 既存の build(runs, ped)(v2ped までの特徴量)に、L(レースレベル)・P(展開・脚質)・W(勝ちっぷり・実績)を足したもの。
すべて、その行の日付 D より前の走だけから作る。L は相手の走を t_R < 日付 < D に限り、assert で確かめる。
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import pandas as pd
from features import build, per_run, FEATS, FEATS_V2, FEATS_PED, R

FEATS_L = ['lv_l_winafter', 'lv_m3_winafter', 'lv_l_opfig_now', 'lv_l_optop3_op', 'lv_best_beaten_fig', 'lv_best_win_opfig']
FEATS_P = ['p_l_c1', 'p_m3_c1', 'p_l_agadj', 'p_m3_agadj', 'p_best_agadj', 'p_l_pacefront', 'p_n_frontwin']
FEATS_W = ['w_unbeaten', 'w_streak', 'w_n_opwin', 'w_n_gradedwin', 'w_samecourse_win', 'w_samedist_win', 'w_samecourse_top3']
BASE = FEATS + FEATS_V2 + FEATS_PED
FSET3 = {'C0': BASE, 'V3-L': BASE + FEATS_L, 'V3-P': BASE + FEATS_P, 'V3-W': BASE + FEATS_W,
         'V3-all': BASE + FEATS_L + FEATS_P + FEATS_W}
NAMES3 = {
    'lv_l_winafter': '前走の相手のその後の勝ち上がり率', 'lv_m3_winafter': '近3走の相手のその後の勝ち上がり率',
    'lv_l_opfig_now': '前走の相手の現時点の強さ', 'lv_l_optop3_op': '前走の相手のその後のOP以上3着内数',
    'lv_best_beaten_fig': '負かした相手の現時点の強さ(最大)', 'lv_best_win_opfig': '勝った走の相手の現時点の強さ(最大)',
    'p_l_c1': '前走の最初の位置取り', 'p_m3_c1': '近3走の位置取り(脚質)', 'p_l_agadj': '前走の位置補正上がり',
    'p_m3_agadj': '近3走の位置補正上がり', 'p_best_agadj': '最良の位置補正上がり', 'p_l_pacefront': '前走のスロー前残り度',
    'p_n_frontwin': '先行しての勝ち数',
    'w_unbeaten': '無敗', 'w_streak': '連勝数', 'w_n_opwin': 'OP以上の勝ち数', 'w_n_gradedwin': '重賞の勝ち数',
    'w_samecourse_win': '同コース同距離の勝ち数', 'w_samedist_win': '同じ芝ダ・距離の勝ち数', 'w_samecourse_top3': '同コース同距離の3着内数',
}
GROUP3 = {**{c: 'レースレベル' for c in FEATS_L}, **{c: '展開・脚質' for c in FEATS_P},
          **{c: ('適性' if c.startswith(('w_samecourse', 'w_samedist')) else '成績') for c in FEATS_W}}


MAXLAG = 5


def _q(key, cum, hk, day, side):
    """各 (馬, 日付) について、その馬の走のうち 日付<day(side='left')または 日付<=day(side='right')の最後の走の累積値と、その走の日付。"""
    pos = np.searchsorted(key, hk * 100000 + day, side=side) - 1
    ok = pos >= 0
    ok[ok] = (key[pos[ok]] // 100000) == hk[ok]
    v = np.where(ok, cum[np.clip(pos, 0, None)], 0.0)
    dd = np.where(ok, key[np.clip(pos, 0, None)] % 100000, -1)
    return v, dd, ok


def v3_feats(d):
    """d: per_run の出力(取消・除外を除く)。戻り値は race_key・horse_id と v3 の特徴量。"""
    d = d.sort_values(['horse_id', 'date', 'race_key']).reset_index(drop=True)
    g = d.groupby('horse_id')
    out = pd.DataFrame({'race_key': d['race_key'], 'horse_id': d['horse_id']})
    hk = d['horse_id'].astype('category').cat.codes.values.astype(np.int64)
    day = (d['date'] - pd.Timestamp('2000-01-01')).dt.days.values.astype(np.int64)
    # ---- 累積値(各馬の走の並び、その走を含む)----
    key = hk * 100000 + day
    assert (np.diff(key) > 0).all(), '馬・日付の並びが一意でない'
    one = np.ones(len(d))
    cnt = g.cumcount().values + 1.0
    cwin = g['win'].cumsum().values.astype(float)
    optop3 = ((d['top3'] == 1) & (d['clv'] >= 3)).astype(float)
    copt3 = optop3.groupby(d['horse_id']).cumsum().values
    cfig = d.groupby('horse_id')['figadj'].cummax()
    cfig = cfig.groupby(d['horse_id']).ffill().values
    # ---- L: (対象行 i, 過去走 j) の組 ----
    I, J, LAG = [], [], []
    # 古馬版: メモリのため、過去走は直近 MAXLAG 走まで(README 2.9)
    for idx in g.indices.values():
        n = len(idx)
        for k in range(1, n):
            lo = max(0, k - MAXLAG)
            I.append(np.full(k - lo, idx[k])); J.append(idx[lo:k]); LAG.append(np.arange(k - lo, 0, -1))
    I, J, LAG = np.concatenate(I), np.concatenate(J), np.concatenate(LAG)
    P = pd.DataFrame({'i': I, 'j': J, 'lag': LAG, 'h': hk[I], 'D': day[I], 'tR': day[J], 'rk': d['race_key'].values[J],
                      'finj': d['fin'].values[J], 'winj': d['win'].values[J]})
    assert (P['tR'] < P['D']).all()
    M = pd.DataFrame({'rk': d['race_key'].values, 'o': hk, 'fino': d['fin'].values})
    X = P.merge(M, on='rk', how='inner')
    X = X[X['o'] != X['h']].reset_index(drop=True)
    o, D, tR = X['o'].values.astype(np.int64), X['D'].values, X['tR'].values
    cntD, dD, okD = _q(key, cnt, o, D, 'left')
    cntT, dT, okT = _q(key, cnt, o, tR, 'right')
    # データ漏れの点検: D 時点の値は D より前の走、t_R 時点の値は t_R 以前の走(相手は t_R に R を走っているので必ずある)
    assert okT.all() and (dT == tR).all(), '相手の t_R の走が見つからない'
    assert (dD[okD] < D[okD]).all() and okD.all()
    winD, _, _ = _q(key, cwin, o, D, 'left'); winT, _, _ = _q(key, cwin, o, tR, 'right')
    optD, _, _ = _q(key, copt3, o, D, 'left'); optT, _, _ = _q(key, copt3, o, tR, 'right')
    figD, _, _ = _q(key, cfig, o, D, 'left')
    X['ran_after'] = (cntD - cntT) > 0
    X['won_after'] = ((winD - winT) > 0) & X['ran_after']
    X['opt_after'] = optD - optT
    assert (X['opt_after'] >= 0).all() and ((cntD - cntT) >= 0).all()
    X['fig_now'] = figD
    X['beaten'] = X['finj'].notna() & ((X['fino'] > X['finj']) | X['fino'].isna())
    gp = X.groupby(['i', 'j'])
    A = pd.DataFrame({'ran': gp['ran_after'].sum(), 'won': gp['won_after'].sum(), 'opt': gp['opt_after'].sum(),
                      'fig': gp['fig_now'].mean()})
    A['bfig'] = X[X['beaten']].groupby(['i', 'j'])['fig_now'].mean()
    A = A.reset_index().merge(P[['i', 'j', 'lag', 'winj']], on=['i', 'j'])
    A['wa'] = A['won'] / A['ran'].where(A['ran'] > 0)
    l1 = A[A['lag'] == 1].set_index('i')
    out['lv_l_winafter'] = l1['wa'].reindex(out.index).values
    out['lv_l_opfig_now'] = l1['fig'].reindex(out.index).values
    out['lv_l_optop3_op'] = l1['opt'].reindex(out.index).values
    out['lv_m3_winafter'] = A[A['lag'] <= 3].groupby('i')['wa'].mean().reindex(out.index).values
    out['lv_best_beaten_fig'] = A.groupby('i')['bfig'].max().reindex(out.index).values
    out['lv_best_win_opfig'] = A[A['winj'] == 1].groupby('i')['fig'].max().reindex(out.index).values
    # ---- P: 展開・脚質 ----
    c1 = pd.to_numeric(d['通過'].astype(str).str.split('-').str[0], errors='coerce') / d['n']
    ok = d['agari'].notna() & d['c4pct'].notna()
    t = pd.DataFrame({'rk': d['race_key'], 'x': d['c4pct'].where(ok), 'y': d['agari'].where(ok)})
    gr = t.groupby('rk')
    mx, my, nn = gr['x'].transform('mean'), gr['y'].transform('mean'), gr['x'].transform('count')
    cov = ((t['x'] - mx) * (t['y'] - my)).groupby(t['rk']).transform('sum')
    var = ((t['x'] - mx) ** 2).groupby(t['rk']).transform('sum')
    b = cov / var.replace(0, np.nan)
    agadj = (t['y'] - (my + b * (t['x'] - mx))).where(nn >= 4)
    pacefront = d['pace'] * (1 - d['c4pct'])
    frontwin = ((d['win'] == 1) & (d['c4pct'] <= 0.25)).astype(float)
    tmp = pd.DataFrame({'h': d['horse_id'], 'c1': c1.values, 'agadj': agadj.values, 'pf': pacefront.values, 'fw': frontwin.values})
    gt = tmp.groupby('h')
    out['p_l_c1'] = gt['c1'].shift(1).values
    out['p_m3_c1'] = gt['c1'].transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean()).values
    out['p_l_agadj'] = gt['agadj'].shift(1).values
    out['p_m3_agadj'] = gt['agadj'].transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean()).values
    out['p_best_agadj'] = gt['agadj'].transform(lambda s: s.shift(1).cummin().ffill()).values
    out['p_l_pacefront'] = gt['pf'].shift(1).values
    out['p_n_frontwin'] = (gt['fw'].cumsum() - tmp['fw']).values
    # ---- W: 勝ちっぷり・実績 ----
    nrun = g.cumcount().values
    nwin = (g['win'].cumsum() - d['win']).values
    out['w_unbeaten'] = np.where(nrun > 0, (nwin == nrun).astype(float), np.nan)
    st = np.zeros(len(d))
    w = d['win'].values
    for idx in g.indices.values():
        s = 0
        for k in idx:
            st[k] = s
            s = s + 1 if w[k] == 1 else 0
    out['w_streak'] = st
    for c, lv in [('w_n_opwin', 3), ('w_n_gradedwin', 4)]:
        x = ((d['win'] == 1) & (d['clv'] >= lv)).astype(float)
        out[c] = (x.groupby(d['horse_id']).cumsum() - x).values
    for c, keys, v in [('w_samecourse_win', ['場', '芝ダ', '距離'], 'win'), ('w_samedist_win', ['芝ダ', '距離'], 'win'),
                       ('w_samecourse_top3', ['場', '芝ダ', '距離'], 'top3')]:
        gg = d.groupby(['horse_id'] + keys)[v]
        out[c] = (gg.cumsum() - d[v]).values
    return out


def build_v3(runs, ped=None):
    f = build(runs, ped)
    v = v3_feats(per_run(runs))
    n0 = len(f)
    f = f.merge(v, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    assert len(f) == n0
    return f
