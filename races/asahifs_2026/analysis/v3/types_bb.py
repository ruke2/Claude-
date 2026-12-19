"""ブラッドバローズ型の台帳データ(types_bb_prereg.md の定義)。
python3 -I types_bb.py --ea <models/error_analysis> → out_types_bb.csv(このフォルダ)
"""
import os, argparse
import numpy as np, pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument('--ea', required=True); a = ap.parse_args()
EA = os.path.abspath(a.ea) + '/'; HERE = os.path.dirname(os.path.abspath(__file__)) + '/'
d = pd.read_csv(EA + 'out/horse_level.csv.gz', dtype={'race_key': str, 'horse_id': str}, low_memory=False)
r = pd.read_csv(EA + 'work/ai_index/data/runs_2yo.csv', dtype={'race_key': str, 'horse_id': str}, low_memory=False)
r = r[~r['着順'].astype(str).str.contains('取消|除外')].copy()
r['f'] = pd.to_numeric(r['着順'], errors='coerce')
r['nige'] = r['通過'].astype(str).str.split('-').str[0].eq('1')
r['graded'] = r['クラス'].isin(['G1', 'G2', 'G3', '重賞'])
r = r.sort_values(['horse_id', '日付'])
g = {k: v for k, v in r.groupby('horse_id')}
rows = []
for i, h in d[['horse_id', 'date']].iterrows():
    p = g.get(h['horse_id'])
    p = p[p['日付'] < h['date']] if p is not None else None
    if p is None or len(p) == 0:
        rows.append((0, 0, False, False)); continue
    w = p[p['f'] == 1]
    rows.append((len(p), len(w), bool(len(w) and w['nige'].all()), bool((w['graded']).any())))
P = pd.DataFrame(rows, index=d.index, columns=['p_nrun', 'p_nwin', 'allwin_nige', 'graded_win'])
d = pd.concat([d, P], axis=1)
assert (d['p_nrun'] == d['nrun']).mean() > 0.99, (d['p_nrun'] == d['nrun']).mean()   # 出走数が features と合うか
assert (d['p_nwin'] == d['nwin']).mean() > 0.99, (d['p_nwin'] == d['nwin']).mean()
med = d.groupby('race_key')['l_figadj'].transform('median')
d['slow'] = d['l_figadj'].notna() & (d['l_figadj'] <= med)
unb = (d['p_nrun'] >= 2) & (d['p_nwin'] == d['p_nrun'])
T = {'B1 無敗(2戦以上)': unb, 'B2 無敗・勝ちはすべて逃げ': unb & d['allwin_nige'], 'B3 無敗・重賞勝ちあり': unb & d['graded_win'],
     'B4 B2かつB3(ブラッドバローズ型)': unb & d['allwin_nige'] & d['graded_win'], 'B5 無敗・時計が平凡': unb & d['slow'],
     'B6 B2かつ時計が平凡': unb & d['allwin_nige'] & d['slow']}
out = [{'型': '全体', '頭数': len(d), '実際の3着内率': d['y_top3'].mean(), 'AI3着内率': d['q_ai'].mean(), '市場3着内率': d['q_mk'].mean(),
        'AI順位平均': d['ai_rank'].mean(), '人気順位平均': d['pop_rank'].mean(), 'AI−人気 平均': (d['ai_rank'] - d['pop_rank']).mean(), 'AI−人気 SE': np.nan, 'z(全体比)': np.nan}]
for k, m in T.items():
    x = d[m]; df = x['ai_rank'] - x['pop_rank']
    out.append({'型': k, '頭数': len(x), '実際の3着内率': x['y_top3'].mean(), 'AI3着内率': x['q_ai'].mean(), '市場3着内率': x['q_mk'].mean(),
                'AI順位平均': x['ai_rank'].mean(), '人気順位平均': x['pop_rank'].mean(), 'AI−人気 平均': df.mean(),
                'AI−人気 SE': df.std() / np.sqrt(len(x)) if len(x) > 1 else np.nan,
                'z(全体比)': (x['ll_diff'].mean() - d['ll_diff'].mean()) / (x['ll_diff'].std() / np.sqrt(len(x))) if len(x) > 1 else np.nan})
O = pd.DataFrame(out); O.to_csv(HERE + 'out_types_bb.csv', index=False, encoding='utf-8-sig')
pd.set_option('display.width', 250); print(O.round(3).to_string(index=False))
x = d[T['B4 B2かつB3(ブラッドバローズ型)']]
print(x[['date', 'race_name', '馬名', 'fin', 'ai_rank', 'pop_rank', 'q_ai', 'q_mk', 'p_nrun']].sort_values('date').to_string(index=False))
x[['date', 'race_name', '馬名', 'fin', 'ai_rank', 'pop_rank', 'q_ai', 'q_mk', 'p_nrun', 'slow']].sort_values('date').to_csv(HERE + 'out_types_bb_B4.csv', index=False, encoding='utf-8-sig')
