"""x_cur_speed_cls の別の点検(README 9.3)。2015〜2026年の芝のレースから無作為に200レース(シード0)を選ぶ。
その日・同じ場の、今回と後のレース番号の結果(勝ち時計)を消して speed_table を計算し直し、元の cls_cur と比べる。
python3 -I scripts/check_cur_speed.py → out/race/check_cur_speed.csv
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from features import per_run, load_runs, R
from features_r3b import speed_table

d = per_run(load_runs())
rr0 = d[d['芝ダ'] == '芝'].drop_duplicates('race_key')[['race_key', '日付', '場', 'R', '距離', 'base', 'wintime']]
full = speed_table(rr0).set_index('race_key')
rng = np.random.default_rng(0)
pick = rng.choice(rr0['race_key'].values, 200, replace=False)
rows = []
for rk in pick:
    t = full.loc[rk]
    rr = rr0.copy()
    later = (rr['日付'] == t['日付']) & (rr['場'] == t['場']) & (rr['R'] >= t['R'])
    rr.loc[later, 'wintime'] = np.nan
    v = speed_table(rr).set_index('race_key').loc[rk, 'cls_cur']
    a = t['cls_cur']
    rows.append({'race_key': rk, '元': a, '切り落とし': v, '不一致': not ((np.isnan(a) and np.isnan(v)) or a == v)})
r = pd.DataFrame(rows)
r.to_csv(R + 'out/race/check_cur_speed.csv', index=False, encoding='utf-8-sig')
print('races', len(r), '値あり', int(r['元'].notna().sum()), '不一致', int(r['不一致'].sum()))
