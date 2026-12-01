"""学習して、対象年の展開表(基礎値a・ペース感応度b)と係数を出す。既定は暫定採用の候補 D(学習 2008〜2025年、λ=100、基本+当日バイアス、dirt_g1=False)。
python3 scripts/train.py [--from 2008] [--to 2025] [--lam 100] [--dirt-g1] [--no-bias] [--year 2026] [--outdir out]
出力: out/model_YEAR.json(係数・当日式の係数)、out/cc_YEAR_tenkai.csv
"""
import argparse, os, sys
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, H)
import numpy as np
from cc.model import load, design, fit, day_table, save_model, mean_pace, FEATS, BIAS

ap = argparse.ArgumentParser()
ap.add_argument('--data', default=os.path.join(H, 'data', 'cc_2000_2026_data.csv'))
ap.add_argument('--bias', default=os.path.join(H, 'data', 'cc_bias_2000_2025.csv'))
ap.add_argument('--year', type=int, default=2026)
ap.add_argument('--from', dest='y0', type=int, default=2008); ap.add_argument('--to', dest='y1', type=int, default=2025)
ap.add_argument('--lam', type=float, default=100.0); ap.add_argument('--dirt-g1', action='store_true'); ap.add_argument('--no-bias', action='store_true')
ap.add_argument('--outdir', default=os.path.join(H, 'out'))
A = ap.parse_args()
os.makedirs(A.outdir, exist_ok=True)
d = load(A.data, A.bias, dirt_g1=A.dirt_g1)
years = [y for y in sorted(d['年'].unique()) if A.y0 <= y <= A.y1 and d.loc[d['年'] == y, '着順数値'].notna().any()]
pm = mean_pace(d, years)
FE = FEATS + ([] if A.no_bias else BIAS)
m = fit(d, design(d, pm), years, FE, A.lam)
m['dirt_g1'] = A.dirt_g1
tab, coef = day_table(m, d, A.year, pm)
assert len(tab) == (d['年'] == A.year).sum()
tab.to_csv(f'{A.outdir}/cc_{A.year}_tenkai.csv', index=False, encoding='utf-8-sig')
save_model(m, coef, f'{A.outdir}/model_{A.year}.json')
print('学習年', years[0], '-', years[-1], f'({len(years)}年) 平均ペース {pm:.3f} λ={A.lam} dirt_g1={A.dirt_g1} バイアス={not A.no_bias}')
raw = sorted(((k, float(v)) for k, v in zip(m['feats'], np.array(m['w']) / np.array(m['sd']))), key=lambda x: -abs(x[1]))
print('係数(生の単位)', {k: round(v, 4) for k, v in raw})
print('係数(標準化)', {k: round(float(v), 4) for k, v in sorted(zip(m['feats'], m['w']), key=lambda x: -abs(x[1]))})
