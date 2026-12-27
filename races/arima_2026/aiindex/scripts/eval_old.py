"""古馬版の評価表(README 2.6・2.7)。train_eval_old.py の out/pred_old.pkl を読む。python3 -I scripts/eval_old.py
出力: out/eval_old_rank.csv、out/eval_old_prob.csv、out/eval_old_boot.csv、out/eval_old_seeds.csv、out/eval_old_arima.csv、out/eval_old_summary.json
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from train_eval_old import load, rank_metrics, race_spearman, per_race_prob, CANDS, OUT, B, SEEDS
from common import softmax_by_race, fit_temperature

f = load()
P = pd.read_pickle(OUT + 'pred_old.pkl')
ch = json.load(open(OUT + 'model_choice_old.json'))
chosen = ch['chosen']
key = ['race_key', 'horse_id']
W = f[key + ['season', 'main', 'fin', 'y_top3', 'pop', 'odds', 'class', 'dist', 'place', 'race_name', 'n']].copy()
for c in CANDS:
    x = P[P['cand'] == c][key + ['s'] + [f's_seed{sd}' for sd in SEEDS]].rename(columns={'s': f's_{c}', **{f's_seed{sd}': f's_{c}_{sd}' for sd in SEEDS}})
    W = W.merge(x, on=key, how='left')
W['s_pop'] = -W['pop']
# 温度 a・σ: 検証年 2022 の主対象(README 2.5)
# 温度 a・σ(README 2.11): 候補ごと。2020〜2025年の行は 2022年(≤2021 学習)の主対象で、2026年の行は 2025年(≤2024 学習)の主対象で推定
temp = {}
for c in CANDS:
    for nm, yy in [('y2022', 2022), ('y2025', 2025)]:
        v = W[(W['season'] == yy) & W['main']]
        a = fit_temperature(v[f's_{c}'].values, v['race_key'].values, v['fin'].values)
        sig = (v[f's_{c}'] - v.groupby('race_key')[f's_{c}'].transform('mean')).std()
        temp.setdefault(c, {})[nm] = {'a': float(a), 'sigma': float(sig)}
from common import harville_top3
for c in CANDS:
    aa = np.where(W['season'] == 2026, temp[c]['y2025']['a'], temp[c]['y2022']['a'])
    W[f'p_{c}'] = softmax_by_race(aa * W[f's_{c}'].fillna(0).values, W['race_key'].values)
    W[f'q_{c}'] = harville_top3(W[f'p_{c}'].values, W['race_key'].values)
allodds = W.groupby('race_key')['odds'].transform(lambda s: s.notna().all())
inv = 1 / W['odds']
W['p_mk'] = (inv / inv.groupby(W['race_key']).transform('sum')).where(allodds)


def subsets():
    tf = W['season']
    yield '主対象 2023〜2025', W[tf.between(2023, 2025) & W['main']]
    for y in [2023, 2024, 2025]:
        yield f'主対象 {y}', W[(tf == y) & W['main']]
    yield '主対象 2026(確認)', W[(tf == 2026) & W['main']]
    yield '芝 全クラス 2023〜2025', W[tf.between(2023, 2025)]
    yield '芝 G1・G2 2000〜2500 2023〜2025', W[tf.between(2023, 2025) & W['class'].isin(['G1', 'G2']) & W['dist'].between(2000, 2500)]
    yield '中山芝2500 2020〜2026', W[tf.between(2020, 2026) & (W['place'] == '中山') & (W['dist'] == 2500)]


rank_rows, prob_rows = [], []
for lab, d in subsets():
    d = d[d[f's_{chosen}'].notna()]
    for c in CANDS + ['pop']:
        rank_rows.append({'対象': lab, '並び': {'pop': '人気順'}.get(c, c), **rank_metrics(d, f's_{c}')})
    od = d[d['p_mk'].notna()]
    for c in CANDS:
        pl, ll = per_race_prob(d, d[f'p_{c}'].values)
        plo, llo = per_race_prob(od, od[f'p_{c}'].values) if len(od) else (pd.Series(dtype=float), pd.Series(dtype=float))
        prob_rows.append({'対象': lab, '確率': c, 'レース数': len(pl), 'PL平均': pl.mean(), '3着内LL平均': ll.mean(),
                          'オッズありレース数': len(plo), 'PL平均_オッズあり': plo.mean(), '3着内LL平均_オッズあり': llo.mean()})
    if len(od):
        plm, llm = per_race_prob(od, od['p_mk'].values)
        prob_rows.append({'対象': lab, '確率': '市場', 'オッズありレース数': len(plm), 'PL平均_オッズあり': plm.mean(), '3着内LL平均_オッズあり': llm.mean()})
rk = pd.DataFrame(rank_rows); pr = pd.DataFrame(prob_rows)
rk.to_csv(OUT + 'eval_old_rank.csv', index=False, encoding='utf-8-sig'); pr.to_csv(OUT + 'eval_old_prob.csv', index=False, encoding='utf-8-sig')

# ブートストラップ(主対象 2023〜2025、2026)
rng = np.random.default_rng(0)
boot = []
for lab, d in [('主対象 2023〜2025', W[W['season'].between(2023, 2025) & W['main']]), ('主対象 2026(確認)', W[(W['season'] == 2026) & W['main']])]:
    spc = race_spearman(d, f's_{chosen}')
    pairs = [('Spearman', spc, race_spearman(d, 's_C2'), f'{chosen}−C2'), ('Spearman', spc, race_spearman(d, 's_pop'), f'{chosen}−人気順')]
    plc, llc = per_race_prob(d, d[f'p_{chosen}'].values); pl2, ll2 = per_race_prob(d, d['p_C2'].values)
    pairs += [('PL', plc, pl2, f'{chosen}−C2'), ('3着内LL', llc, ll2, f'{chosen}−C2')]
    od = d[d['p_mk'].notna()]
    if len(od):
        plo, llo = per_race_prob(od, od[f'p_{chosen}'].values); plm, llm = per_race_prob(od, od['p_mk'].values)
        pairs += [('PL', plo, plm, f'{chosen}−市場(オッズあり)'), ('3着内LL', llo, llm, f'{chosen}−市場(オッズあり)')]
    for met, a_, b_, nm in pairs:
        dd = (a_ - b_.reindex(a_.index)).dropna().values
        bs = np.array([dd[rng.integers(0, len(dd), len(dd))].mean() for _ in range(B)])
        good = (bs > 0) if met == 'Spearman' else (bs < 0)
        boot.append({'対象': lab, '指標': met, '比較': nm, 'レース数': len(dd), '差': dd.mean(), '95%下': np.percentile(bs, 2.5),
                     '95%上': np.percentile(bs, 97.5), '改善する割合': good.mean()})
bt = pd.DataFrame(boot); bt.to_csv(OUT + 'eval_old_boot.csv', index=False, encoding='utf-8-sig')

# シードごと
sd_rows = []
d = W[W['season'].between(2023, 2025) & W['main']]
for c in CANDS:
    v_ = [race_spearman(d, f's_{c}_{sd}').mean() for sd in SEEDS]
    sd_rows.append({'候補': c, **{f'seed{sd}': x for sd, x in zip(SEEDS, v_)}, '3シード平均のスコア': race_spearman(d, f's_{c}').mean(), '範囲': max(v_) - min(v_)})
pd.DataFrame(sd_rows).to_csv(OUT + 'eval_old_seeds.csv', index=False, encoding='utf-8-sig')

# 有馬記念(参考): 2020〜2022 は調整の予測(その年で早期打ち切りしたので やや有利)、2023〜2025 は評価の予測
ar = []
for y in range(2020, 2026):
    g = W[(W['season'] == y) & W['race_name'].astype(str).str.contains('有馬記念')]
    if not len(g):
        continue
    for c in [chosen, 'C2', 'pop']:
        col = f's_{c}'
        r = g[col].rank(ascending=False, method='first')
        win = g['fin'] == 1
        ar.append({'年': y, '並び': {'pop': '人気順'}.get(c, c), '頭数': len(g), 'Spearman': race_spearman(g, col).mean(),
                   '1着馬の順位': int(r[win].iloc[0]) if win.any() else None,
                   '上位3頭の3着内数': int((g.loc[r <= 3, 'fin'] <= 3).sum())})
pd.DataFrame(ar).to_csv(OUT + 'eval_old_arima.csv', index=False, encoding='utf-8-sig')

# 予測ファイル(README 2.11 必須4)
R2 = f[['race_key', 'horse_id', 'date', '人気', '単勝オッズ']]
X = W.merge(R2, on=['race_key', 'horse_id'], how='left')
X['ref'] = np.where(X['class'].isin(['G1', 'G2']) & X['dist'].between(2000, 2500), 'G1G2_2000_2500', '') 
X.loc[(X['place'].astype(str) == '中山') & (X['dist'] == 2500), 'ref'] = X['ref'] + '|中山芝2500'
X.loc[X['race_name'].astype(str).str.contains('有馬記念'), 'ref'] = X['ref'] + '|有馬記念'
cols = ['race_key', 'horse_id', 'date', 'season', 'fin', 'y_top3', '人気', '単勝オッズ', 'class', 'dist', 'n', 'main', 'ref'] + \
       [f'{k}_{c}' for c in CANDS for k in ('s', 'p', 'q')] + [f's_{c}_{sd}' for c in CANDS for sd in SEEDS]
X[cols].rename(columns={'dist': '距離', 'n': '頭数', 'main': '主対象'}).to_csv(OUT + 'pred_old_eval.csv', index=False, encoding='utf-8-sig')

# 採用を勧める条件(2.7)
main = rk[rk['対象'] == '主対象 2023〜2025'].set_index('並び')
m26 = rk[rk['対象'] == '主対象 2026(確認)'].set_index('並び')
pm = pr[(pr['対象'] == '主対象 2023〜2025')].set_index('確率')
cond = {'chosen': chosen, 'temp': temp}
if chosen != 'C2':
    b = bt[(bt['対象'] == '主対象 2023〜2025') & (bt['指標'] == 'Spearman') & (bt['比較'] == f'{chosen}−C2')].iloc[0]
    yrs = [rk[rk['対象'] == f'主対象 {y}'].set_index('並び') for y in (2023, 2024, 2025)]
    nyr = sum(int(t.loc[chosen, 'Spearman'] > t.loc['C2', 'Spearman']) for t in yrs)
    cond['a_years_positive'] = nyr
    cond['a'] = bool(main.loc[chosen, 'Spearman'] > main.loc['C2', 'Spearman'] and b['改善する割合'] >= 0.975 and nyr >= 2)
    sdt = pd.DataFrame(sd_rows).set_index('候補')
    cond['e'] = bool(all(sdt.loc[chosen, f'seed{sd}'] > sdt.loc['C2', f'seed{sd}'] for sd in SEEDS))
    cond['b'] = bool(pm.loc[chosen, 'PL平均'] <= pm.loc['C2', 'PL平均'] and pm.loc[chosen, '3着内LL平均'] <= pm.loc['C2', '3着内LL平均'])
    cond['c'] = bool(m26.loc[chosen, 'Spearman'] > m26.loc['C2', 'Spearman'])
    cond['final'] = chosen if (cond['a'] and cond['b'] and cond['c'] and cond['e']) else 'C2'
else:
    cond['final'] = 'C2'
cond['spearman_main_final'] = float(main.loc[cond['final'], 'Spearman'])
cond['show_condition_spearman_ge_0.25'] = bool(cond['spearman_main_final'] >= 0.25)
cond['pop_spearman_main'] = float(main.loc['人気順', 'Spearman'])
json.dump(cond, open(OUT + 'eval_old_summary.json', 'w'), ensure_ascii=False, indent=1)
pd.set_option('display.width', 250)
print(rk.round(4).to_string()); print(pr.round(4).to_string()); print(bt.round(4).to_string())
print(pd.DataFrame(sd_rows).round(4).to_string()); print(pd.DataFrame(ar).to_string()); print(cond)
