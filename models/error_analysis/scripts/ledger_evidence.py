"""LEDGER.md の各型の根拠の数値を、外れの分析の馬単位データ(out/horse_level.csv.gz)から計算する。
python3 -I scripts/ledger_evidence.py [--in out/horse_level.csv.gz] → out/ledger_evidence.csv
"""
import os, sys, argparse
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ledger_rules import RULES, _safe
ap = argparse.ArgumentParser(); ap.add_argument('--in', dest='inp', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '../out/horse_level.csv.gz'))
a = ap.parse_args()
d = pd.read_csv(a.inp, dtype={'race_key': str}, low_memory=False)
d['first_surface'] = (d['n_sameturf'] == 0).astype(int).where(d['nrun'] > 0, 0)
recs = d.to_dict('records')
rows = []
for rid, nm, dr, fn in RULES:
    m = np.array([_safe(fn, {k: v for k, v in h.items() if not (isinstance(v, float) and np.isnan(v))}) for h in recs])
    x = d[m]
    rows.append({'id': rid, '型': nm, '向き': dr, '頭数': len(x), '実際の3着内率': x['y_top3'].mean(), 'AI3着内率': x['q_ai'].mean(), '市場3着内率': x['q_mk'].mean(),
                 'AI−実際': x['q_ai'].mean() - x['y_top3'].mean(), 'LL差(AI−市場)平均': x['ll_diff'].mean(), 'LL差合計': x['ll_diff'].sum(),
                 # README 4章 手順4: 全体の LL差平均からの離れを標準誤差で割った値。+2 以上で AI が相対的に弱い型として確定、それ以外は参考
                 'z(全体比)': (x['ll_diff'].mean() - d['ll_diff'].mean()) / (x['ll_diff'].std() / np.sqrt(len(x)))})
r = pd.DataFrame(rows)
r.to_csv(os.path.join(os.path.dirname(a.inp), 'ledger_evidence.csv'), index=False, encoding='utf-8-sig')
print(r.round(3).to_string())
