"""距離帯別の SHAP の集計(README 14章)。2歳・古馬で共通。
python3 -I scripts/shap_band.py 2yo|old
"""
import os, sys, json, time
import numpy as np, pandas as pd
which = sys.argv[1]
if which == '2yo':
    BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
    sys.path.insert(0, BASE + 'scripts')
    from marks_2yo import fit, FE
    from train_eval import load
    f = load(); f = f[f['season'] >= 2015]; START = 2015; ROUNDS = 227
    tgt = lambda d: d[(d['turf'] == 1)]
else:
    BASE = '/home/user/Claude-/races/arima_2026/aiindex/'
    sys.path.insert(0, BASE + 'scripts')
    from marks_old import fit, FE, ROUNDS_A0 as ROUNDS
    from train_eval_old import load
    f = load(); START = 2017
    tgt = lambda d: d
OUT = BASE + 'out/shap_band/'
os.makedirs(OUT, exist_ok=True)


def group(c):
    if c.startswith('jk_') or c == 'samejockey': return '騎手'
    if c.startswith('tr_'): return '調教師'
    if c.startswith(('sire_', 'bms_')): return '血統'
    if c.startswith('lv_'): return 'レースレベル'
    if c.startswith('p_') or c in ('l_pace', 'm3_pace'): return '展開・脚質'
    if c.startswith('w_'): return '勝ちっぷり'
    if c.startswith('a_'): return '古馬向け A'
    if 'field' in c or c in ('l_clv', 'best_clv_top3', 'best_clv_win', 'op_best_finpct', 'n_graded'): return '相手・格'
    if 'fig' in c or c == 'l_var': return 'スピード指数'
    if 'ag' in c or c in ('l_c4', 'l_gain', 'm3_gain'): return '上がり・位置'
    if 'tdiff' in c or 'winmargin' in c: return 'タイム差・着差'
    if c.startswith(('n_same', 'r_same', 'n_dist', 'r_dist')): return '適性'
    if c in ('nrun', 'nwin', 'ntop3', 'l_finpct', 'm3_finpct', 'best_fin') or c.startswith('top3rate'): return '戦績・着順'
    return '当日の条件'


def band(d):
    return pd.cut(d, [0, 1400, 1800, 2200, 10000], labels=['〜1400', '1401〜1800', '1801〜2200', '2201〜'])


t0 = time.time()
parts = []
for y in [2023, 2024, 2025]:
    tr, te = f[f['season'].between(START, y - 1)], tgt(f[f['season'] == y])
    ct = 0
    for sd in [0, 1, 2]:
        m, _ = fit(tr, 'regression', sd, rounds=ROUNDS)
        ct = ct + m.predict(te[FE], pred_contrib=True)[:, :-1] / 3
    raw = pd.DataFrame(ct, columns=FE, index=te.index)
    cen = raw - raw.groupby(te['race_key'].values).transform('mean')
    parts.append((te[['race_key', 'dist']], raw, cen)); print(y, len(te), round(time.time() - t0), flush=True)
meta = pd.concat([p[0] for p in parts]); raw = pd.concat([p[1] for p in parts]); cen = pd.concat([p[2] for p in parts])
meta['band'] = band(meta['dist'])
rows, grows = [], []
for kind, S in [('中心化', cen), ('中心化なし', raw)]:
    A = S.abs()
    for b, idx in list(meta.groupby('band', observed=True).groups.items()) + [('全体', meta.index)]:
        mean = A.loc[idx].mean(); share = mean / mean.sum() * 100
        rk = mean.rank(ascending=False, method='min').astype(int)
        for c in FE:
            rows.append({'種類': kind, '距離帯': b, '行数': len(idx), 'レース数': meta.loc[idx, 'race_key'].nunique(), '特徴量': c, 'まとまり': group(c),
                         '平均|SHAP|': mean[c], '割合%': share[c], '順位': rk[c]})
T = pd.DataFrame(rows)
G = T.groupby(['種類', '距離帯', '行数', 'レース数', 'まとまり'], observed=True)['割合%'].sum().reset_index()
allg = G[G['距離帯'] == '全体'].set_index(['種類', 'まとまり'])['割合%']
G['全体との差(pt)'] = G['割合%'] - [allg[(k, g)] for k, g in zip(G['種類'], G['まとまり'])]
T.to_csv(OUT + 'shap_band_features.csv', index=False, encoding='utf-8-sig'); G.to_csv(OUT + 'shap_band_groups.csv', index=False, encoding='utf-8-sig')
pd.set_option('display.width', 250)
w = G[G['種類'] == '中心化'].pivot(index='まとまり', columns='距離帯', values='割合%').round(1)
print(w.to_string()); print(G[G['種類'] == '中心化'].drop_duplicates('距離帯')[['距離帯', '行数', 'レース数']].to_string(index=False))
top = T[(T['種類'] == '中心化') & (T['順位'] <= 8)].sort_values(['距離帯', '順位'])
print(top.pivot_table(index='順位', columns='距離帯', values='特徴量', aggfunc='first').to_string())
print('done', round(time.time() - t0))
