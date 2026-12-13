"""阪神JF 2026 本番の1〜3着の 4角位置率・馬番率とペースを、当日バイアス(data/bias_1213_1432.csv)と同じ基準で換算する(review 2026-12-13、K-13・K-14)。
python3 -I scripts/review_bias_2026.py → out/review_2026_bias.csv
- 4角率 = (4角順位−1)/(頭数−1)、馬番率 = (馬番−1)/(頭数−1)。頭数は着順が数字の馬(day_bias_1213.py と同じ)。
- 基準1(当日バイアスと同じ): japancup_bias_1990_2026.csv の 当日4角率・当日馬番率(東京芝、JC 当日の芝レース)。符号は 正=前/内。
- 基準2(参考): 阪神JF 2006〜2025年 20回の1〜3着(data/hjf_results_2006_2025.csv、同じ定義)。ペース(前半3F−後半3F)も20回と比べる。
"""
import os
import numpy as np, pandas as pd
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
res = pd.read_csv(R + 'data/result_2026.csv', encoding='utf-8-sig')
n = int(res['着順'].astype(str).str.fullmatch(r'\d+').sum())
t3 = res[res['着順'] <= 3].copy()
t3['4角'] = t3['通過'].str.split('-').str[-1].astype(int)
t3['4角率'] = (t3['4角'] - 1) / (n - 1); t3['馬番率'] = (t3['馬番'] - 1) / (n - 1)
a4, au = t3['4角率'].mean(), t3['馬番率'].mean()
b = pd.read_csv(R + '../../japancup/data/japancup_bias_1990_2026.csv', encoding='utf-8-sig')
m4, s4, mu, su = b['当日4角率'].mean(), b['当日4角率'].std(ddof=1), b['当日馬番率'].mean(), b['当日馬番率'].std(ddof=1)
fb, io = float(np.clip(-(a4 - m4) / s4, -2, 2)), float(np.clip(-(au - mu) / su, -2, 2))
day = pd.read_csv(R + 'data/bias_1213_1432.csv', encoding='utf-8-sig').iloc[-1]
d4, du = float(day['1着4角率']), float(day['1着馬番率'])
# 阪神JF 過去20回
h = pd.read_csv(R + 'data/hjf_results_2006_2025.csv', encoding='utf-8-sig')
yr = []
for y, g in h.groupby('年'):
    g = g[g['着順'].astype(str).str.fullmatch(r'\d+')]; k = len(g); tt = g[g['着順'].astype(int) <= 3]
    c4 = tt['通過'].astype(str).str.split('-').str[-1].astype(int)
    lap = [float(x) for x in g['ラップ'].iloc[0].split('-')]
    yr.append({'年': y, '4角率': ((c4 - 1) / (k - 1)).mean(), '馬番率': ((tt['馬番'] - 1) / (k - 1)).mean(),
               '前半3F': round(sum(lap[:3]), 1), '後半3F': round(sum(lap[-3:]), 1)})
Y = pd.DataFrame(yr); Y['前半−後半'] = (Y['前半3F'] - Y['後半3F']).round(1)
lap = [float(x) for x in res['ラップ'].iloc[0].split('-')]
f3, l3 = round(sum(lap[:3]), 1), round(sum(lap[-3:]), 1)
z = lambda v, s: (v - s.mean()) / s.std(ddof=1)
rec = {'本番1〜3着': ' / '.join(f"{r.着順}着 {r.馬番} {r.馬名} 4角{r['4角']}番手 4角率{r['4角率']:.3f} 馬番率{r['馬番率']:.3f}" for _, r in t3.iterrows()),
       '本番4角率': a4, '本番馬番率': au, '本番の前残り度(当日と同じ基準)': fb, '本番の内外度(当日と同じ基準)': io,
       '当日4角率(4・5・7・9R)': d4, '当日馬番率': du, '当日の前残り度': -0.377, '当日の内外度': 0.467,
       '前半3F': f3, '後半3F': l3, '前半−後半': round(f3 - l3, 1),
       'HJF過去20回 4角率 平均±SD': f"{Y['4角率'].mean():.3f}±{Y['4角率'].std(ddof=1):.3f}", '本番4角率のz(HJF20回)': z(a4, Y['4角率']),
       'HJF過去20回 馬番率 平均±SD': f"{Y['馬番率'].mean():.3f}±{Y['馬番率'].std(ddof=1):.3f}", '本番馬番率のz(HJF20回)': z(au, Y['馬番率']),
       'HJF過去20回 前半−後半 平均±SD': f"{Y['前半−後半'].mean():.2f}±{Y['前半−後半'].std(ddof=1):.2f}",
       '前半−後半 が2026年以上の年': ','.join(map(str, Y.loc[Y['前半−後半'] >= round(f3 - l3, 1) - 1e-9, '年'])),
       '基準': f'当日と同じ: japancup_bias 当日4角率 {m4:.4f}±{s4:.4f}・当日馬番率 {mu:.4f}±{su:.4f}(n={len(b)})'}
out = pd.DataFrame([rec])
out.to_csv(R + 'out/review_2026_bias.csv', index=False, encoding='utf-8-sig')
for k, v in rec.items(): print(k, ':', round(v, 4) if isinstance(v, float) else v)
print(Y.round(3).to_string(index=False))
print('HJF20回 4角率と前半−後半の相関', round(Y['4角率'].corr(Y['前半−後半']), 3))
