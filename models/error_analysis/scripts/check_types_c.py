"""README 9.4 の型 E-011〜E-014 を 2023〜2025年の馬単位データで確かめる。→ out/types_c.csv
python3 -I scripts/check_types_c.py --ai <models/ai_index>
"""
import os, sys, argparse
import numpy as np, pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument('--ai', required=True); a = ap.parse_args()
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, '../out/')
d = pd.read_csv(OUT + 'horse_level.csv.gz', dtype={'race_key': str, 'horse_id': str}, low_memory=False)
r = pd.read_csv(os.path.abspath(a.ai) + '/data/runs_2yo.csv', dtype={'race_key': str, 'horse_id': str}, low_memory=False)
r = r[~r['着順'].astype(str).str.contains('取消|除外')].copy()
r['f'] = pd.to_numeric(r['着順'], errors='coerce'); r['nn'] = r.groupby('race_key')['馬番'].transform('size')
r['graded'] = r['クラス'].isin(['G1', 'G2', 'G3', '重賞'])
r = r.sort_values(['horse_id', '日付', 'race_key'])
g = r.groupby('horse_id')
r['l_n'] = g['nn'].shift(1); r['l_gwin'] = (r['graded'] & (r['f'] == 1)).groupby(r['horse_id']).shift(1)
r['l_gtop3'] = (r['graded'] & (r['f'] <= 3)).groupby(r['horse_id']).shift(1)
d = d.merge(r[['race_key', '馬番', 'l_n', 'l_gwin', 'l_gtop3']], on=['race_key', '馬番'], how='left')
d['c4pct'] = d['c4'] / d['nfield']
tot = d['ll_diff'].mean()
rows = []
def horse_type(tid, name, m):
    x = d[m]
    z = (x['ll_diff'].mean() - tot) / (x['ll_diff'].std() / np.sqrt(len(x)))
    rows.append({'id': tid, '型': name, '頭数': len(x), '実際の3着内率': x['y_top3'].mean(), 'AI3着内率': x['q_ai'].mean(), '市場3着内率': x['q_mk'].mean(),
                 'LL差(AI−市場)合計': x['ll_diff'].sum(), 'z': z, 'AI順位−人気順位 平均': (x['ai_rank'] - x['pop_rank']).mean(),
                 '標準誤差': (x['ai_rank'] - x['pop_rank']).std() / np.sqrt(len(x))})
horse_type('E-011', '前走が8頭以下', d['l_n'] <= 8)
horse_type('E-012', '前走で重賞1着', d['l_gwin'] == True)
horse_type('E-013', '前走で重賞3着以内', d['l_gtop3'] == True)
horse_type('E-014(事後)', '4角後方(60%より後ろ)から3着内', (d['c4pct'] > 0.6) & (d['y_top3'] == 1))
horse_type('参考', '3着内の馬すべて', d['y_top3'] == 1)
t = pd.DataFrame(rows); t.to_csv(OUT + 'types_c.csv', index=False, encoding='utf-8-sig')
print(t.round(3).to_string())
