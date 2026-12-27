"""人気だけ(市場)の PL・3着内LL を、train_eval_v3.py と同じ対象で計算する(監査の 軽 の指摘、8.2 の表の空欄)。
市場勝率 = (1/単勝オッズ) をレース内で合計1。3着内率は Harville。確定オッズなので発走前より有利に出うる。
python3 -I v3/pop_prob.py → v3/out/eval_v3_prob_pop.csv
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import numpy as np, pandas as pd
from common import harville_top3, pl_top3_nll, logloss
f = pd.read_pickle(HERE + '/out/features_v3.pkl')
f = f[f['class'] != '新馬'].copy()
f['odds'] = pd.to_numeric(f['単勝オッズ'], errors='coerce')
f = f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)
ho = f.groupby('race_key')['odds'].transform(lambda x: x.notna().all()).values
rows = []
for period, mk in [('2023-2025', f['season'].between(2023, 2025).values), ('2026', (f['season'] == 2026).values)]:
    for lab, sub in [('芝(主)', (f['turf'] == 1).values), ('全体(芝+ダ)', np.ones(len(f), bool)), ('芝 OP・重賞', (f['turf'] == 1).values & (f['clv'] >= 3).values)]:
        x = f[mk & ho & sub]
        rk = x['race_key'].values
        inv = 1 / x['odds']; p = (inv / inv.groupby(rk).transform('sum')).values
        q = harville_top3(p, rk)
        rows.append({'期間': period, '対象': lab, 'model': '人気順', 'レース数': x['race_key'].nunique(),
                     'PL': pl_top3_nll(p, rk, x['fin'].values), '3着内LL': logloss(x['y_top3'].values, q).sum()})
r = pd.DataFrame(rows); r.to_csv(HERE + '/out/eval_v3_prob_pop.csv', index=False, encoding='utf-8-sig'); print(r.round(2).to_string())
