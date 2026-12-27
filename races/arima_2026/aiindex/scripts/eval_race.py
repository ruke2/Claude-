"""有馬記念専用モデルの評価と採用ルールの判定(README 7.2・7.3)。python3 -I scripts/eval_race.py
出力: out/race/eval_race_rank.csv、eval_race_prob.csv、eval_race_boot.csv、eval_race_seeds.csv、eval_race_arima.csv、eval_race_summary.json
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from train_eval_old import rank_metrics, race_spearman, per_race_prob, SEEDS
from train_race import load_race, CANDS, OUT
from common import softmax_by_race, harville_top3, fit_temperature

f = load_race()
P = pd.read_pickle(OUT + 'pred_race.pkl')
have = [c for c in CANDS if (P['cand'] == c).any()]
assert 'C4' in have, 'C4 の予測が無い'
key = ['race_key', 'horse_id']
W = f[f['season'].between(2018, 2026)][key + ['season', 'tgt', 'arima', 'fin', 'y_top3', 'pop', 'odds', 'race_name', 'date']].copy()
for c in have:
    x = P[P['cand'] == c][key + ['s'] + [f's_seed{sd}' for sd in SEEDS]].rename(columns={'s': f's_{c}', **{f's_seed{sd}': f's_{c}_{sd}' for sd in SEEDS}})
    W = W.merge(x, on=key, how='left', validate='one_to_one')
    assert W[f's_{c}'].notna().all(), c
W['s_pop'] = -W['pop']
temp = {}
for c in have:  # 温度: 2023〜2025年の行は 2022年の予測の対象レース、2026年の行は 2025年の予測の対象レース(README 7.2)
    for nm, yy in [('y2022', 2022), ('y2025', 2025)]:
        v = W[(W['season'] == yy) & W['tgt']]
        temp.setdefault(c, {})[nm] = float(fit_temperature(v[f's_{c}'].values, v['race_key'].values, v['fin'].values))
    aa = np.where(W['season'] == 2026, temp[c]['y2025'], temp[c]['y2022'])
    W[f'p_{c}'] = softmax_by_race(aa * W[f's_{c}'].values, W['race_key'].values)
allodds = W.groupby('race_key')['odds'].transform(lambda s: s.notna().all())
inv = 1 / W['odds']
W['p_mk'] = (inv / inv.groupby(W['race_key']).transform('sum')).where(allodds)
S = {'主対象 2023〜2025': W[W['season'].between(2023, 2025) & W['tgt']],
     **{f'主対象 {y}': W[(W['season'] == y) & W['tgt']] for y in [2023, 2024, 2025]},
     '2026 同条件(確認)': W[(W['season'] == 2026) & W['tgt']],
     '有馬記念 2018〜2025(参考)': W[W['arima'] & W['season'].between(2018, 2025)]}
rk, pr = [], []
for lab, d in S.items():
    for c in have + ['pop']:
        rk.append({'対象': lab, '並び': {'pop': '人気順'}.get(c, c), **rank_metrics(d, f's_{c}')})
    for c in have:
        pl, ll = per_race_prob(d, d[f'p_{c}'].values)
        pr.append({'対象': lab, '確率': c, 'レース数': len(pl), 'PL平均': pl.mean(), '3着内LL平均': ll.mean()})
    od = d[d['p_mk'].notna()]
    if len(od):
        plm, llm = per_race_prob(od, od['p_mk'].values)
        pr.append({'対象': lab, '確率': '市場(オッズのあるレース)', 'レース数': len(plm), 'PL平均': plm.mean(), '3着内LL平均': llm.mean()})
RK = pd.DataFrame(rk); PR = pd.DataFrame(pr)
RK.to_csv(OUT + 'eval_race_rank.csv', index=False, encoding='utf-8-sig'); PR.to_csv(OUT + 'eval_race_prob.csv', index=False, encoding='utf-8-sig')
# ブートストラップ(主対象57レース、B=2000、シード0)と採用ルール
main, chk = S['主対象 2023〜2025'], S['2026 同条件(確認)']
sp4 = race_spearman(main, 's_C4')
rng = np.random.default_rng(0)
idx = rng.integers(0, len(sp4), size=(2000, len(sp4)))
boot, rule, seeds, rule5 = [], {}, [], {}
for c in [x for x in have if x != 'C4'] + ['pop']:
    spc = race_spearman(main, f's_{c}').loc[sp4.index]
    dd = (spc - sp4).values
    bm = dd[idx].mean(axis=1)
    nm = {'pop': '人気順'}.get(c, c)
    boot.append({'比較': f'{nm}−C4', 'レース数': len(dd), '差': dd.mean(), '95%下': np.quantile(bm, 0.025), '95%上': np.quantile(bm, 0.975), '改善する割合': (bm > 0).mean()})
    if c == 'pop':
        continue
    s26 = race_spearman(chk, f's_{c}').mean() - race_spearman(chk, 's_C4').mean()
    r1, r2, r3 = bool(dd.mean() > 0), bool((bm > 0).mean() >= 0.95), bool(s26 >= 0)
    rule[c] = {'1_主対象でC4より高い': r1, '2_改善する割合0.95以上': r2, '3_2026でC4を下回らない': r3, '2026の差': float(s26), '主対象の差': float(dd.mean()),
               '改善する割合': float((bm > 0).mean()), '通過(漏れ点検を除く)': r1 and r2 and r3}
    sdiff = {sd: (race_spearman(main, f's_{c}_{sd}').loc[sp4.index] - race_spearman(main, f's_C4_{sd}').loc[sp4.index]).mean() for sd in SEEDS}
    seeds.append({'候補': c, **{f'seed{sd}の主対象の差': v for sd, v in sdiff.items()}})
    ydiff = {y: race_spearman(main[main['season'] == y], f's_{c}').mean() - race_spearman(main[main['season'] == y], 's_C4').mean() for y in [2023, 2024, 2025]}
    c5 = {'1_主対象でC4より高い': r1, '2_改善割合0.975以上': bool((bm > 0).mean() >= 0.975), '3_2年以上で正': bool(sum(v > 0 for v in ydiff.values()) >= 2),
          '4_seed単独ですべて正': bool(all(v > 0 for v in sdiff.values())), '5_2026でC4以上': r3, '年別の差': {str(k): float(v) for k, v in ydiff.items()},
          'seed別の差': {str(k): float(v) for k, v in sdiff.items()}, '参考_3年すべて正': bool(all(v > 0 for v in ydiff.values()))}
    c5['通過(漏れ点検を除く)'] = all(c5[k] for k in ['1_主対象でC4より高い', '2_改善割合0.975以上', '3_2年以上で正', '4_seed単独ですべて正', '5_2026でC4以上'])
    rule5[c] = c5
pd.DataFrame(boot).to_csv(OUT + 'eval_race_boot.csv', index=False, encoding='utf-8-sig')
pd.DataFrame(seeds).to_csv(OUT + 'eval_race_seeds.csv', index=False, encoding='utf-8-sig')
# 有馬記念の各年
ar = []
for (y, rk_), g in S['有馬記念 2018〜2025(参考)'].groupby(['season', 'race_key']):
    for c in have + ['pop']:
        m = rank_metrics(g, f's_{c}')
        o = np.argsort(-g[f's_{c}'].values, kind='stable'); fin = g['fin'].fillna(len(g)).values
        ar.append({'年': y, '並び': {'pop': '人気順'}.get(c, c), 'Spearman': m['Spearman'], '1着馬の順位': int(np.where(fin[o] == 1)[0][0]) + 1, '上位3頭の3着内数': int((fin[o[:3]] <= 3).sum())})
pd.DataFrame(ar).to_csv(OUT + 'eval_race_arima.csv', index=False, encoding='utf-8-sig')
summ = {'候補': have, '温度': temp, '採用ルール_旧3条件': rule, '採用ルール_正式5条件': rule5, '主対象レース数': int(main['race_key'].nunique()), '2026レース数': int(chk['race_key'].nunique())}
json.dump(summ, open(OUT + 'eval_race_summary.json', 'w'), ensure_ascii=False, indent=1)
print(RK[RK['対象'].isin(['主対象 2023〜2025', '2026 同条件(確認)', '有馬記念 2018〜2025(参考)'])][['対象', '並び', 'レース数', 'Spearman', 'NDCG@3']].round(4).to_string(index=False))
print(pd.DataFrame(boot).round(4).to_string(index=False))
print(json.dumps(rule5, ensure_ascii=False, indent=1))
