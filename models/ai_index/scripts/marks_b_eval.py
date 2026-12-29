"""B1・B2 の評価(README 15.4)。python3 -I scripts/marks_b_eval.py <pred_marks(13章)> <pred_marks_b> <出力> <対象の列>
A0 は 13章の予測ファイルの s_A0(3シード平均)と s_A0_<シード>。条件5は 2026年の差 > 0。
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from marks_common import race_metrics, summarize, boot_share
pa, pb, out, flag = sys.argv[1:5]
os.makedirs(out, exist_ok=True)
A = pd.read_csv(pa, dtype={'race_key': str, 'horse_id': str}, low_memory=False)
B = pd.read_csv(pb, dtype={'race_key': str, 'horse_id': str}, low_memory=False)
cols = ['race_key', 'horse_id'] + [c for c in B.columns if c.startswith('s_B')] + ['band']
P = A.merge(B[cols], on=['race_key', 'horse_id'], how='left', validate='one_to_one')
assert P['s_B1'].notna().all() and P['s_B2'].notna().all()
P = P[P[flag].astype(bool)].reset_index(drop=True)
cands = ['A0', 'B1', 'B2']
rm = {c: race_metrics(P, f's_{c}') for c in cands}
season = P.groupby('race_key')['season'].first()
rows = []
for c in cands:
    r = rm[c].join(season)
    for lab, yrs in [('2020', [2020]), ('2021', [2021]), ('2022', [2022]), ('選択 2020〜2022', [2020, 2021, 2022]), ('2023', [2023]), ('2024', [2024]), ('2025', [2025]),
                     ('評価 2023〜2025', [2023, 2024, 2025]), ('確認 2026', [2026])]:
        x = r[r['season'].isin(yrs)]
        s = summarize(x); s.update({'候補': c, '期間': lab}); rows.append(s)
T = pd.DataFrame(rows)
sel = {c: float(np.mean([T[(T['候補'] == c) & (T['期間'] == str(y))]['M5'].iloc[0] for y in [2020, 2021, 2022]])) for c in cands}
best = max(['B1', 'B2'], key=lambda c: (sel[c], -['B1', 'B2'].index(c)))
chosen = best if sel[best] > sel['A0'] else None
ev = season[season.between(2023, 2025)].index
def cond(c):
    d = rm[c]['M5'] - rm['A0']['M5']; de = d.loc[ev]
    sh, lo, hi = boot_share(de)
    yr = {y: float(d.loc[season[season == y].index].mean()) for y in [2023, 2024, 2025]}
    seeds = {}
    for sd in [0, 1, 2]:
        q = P[P['race_key'].isin(ev)]
        seeds[sd] = float((race_metrics(q, f's_{c}_{sd}')['M5'] - race_metrics(q, f's_A0_{sd}')['M5']).mean())
    d26 = float(d.loc[season[season == 2026].index].mean())
    ok = {'1 評価の M5 が A0 より高い': float(de.mean()) > 0, '2 改善する割合 ≥ 0.975': sh >= 0.975, '3 3年のうち2年以上で高い': sum(v > 0 for v in yr.values()) >= 2,
          '4 シード単独でも差が正': all(v > 0 for v in seeds.values()), '5 2026年の差 > 0': d26 > 0}
    return {'差の平均(2023〜2025)': float(de.mean()), '改善する割合': sh, '95%下': lo, '95%上': hi, '年ごとの差': yr, 'シード別の差': seeds, '2026年の差': d26, '条件': ok, 'すべて成立': all(ok.values())}
res = {'選択の M5(年平均)': sel, 'chosen': chosen, '対象のレース数': int(P['race_key'].nunique()), '条件': {c: cond(c) for c in ['B1', 'B2']}}
T.to_csv(out + '/marks_b_summary.csv', index=False, encoding='utf-8-sig')
w = pd.concat({c: rm[c]['M5'] for c in cands}, axis=1); w.columns = [f'M5_{c}' for c in cands]; w.insert(0, 'year', season.loc[w.index].values)
w.reset_index().to_csv(out + '/m5_by_race_b.csv', index=False, encoding='utf-8-sig')
json.dump(res, open(out + '/marks_b_result.json', 'w'), ensure_ascii=False, indent=1, default=float)
pd.set_option('display.width', 250)
print(T[T['期間'].isin(['選択 2020〜2022', '評価 2023〜2025', '確認 2026'])].round(4).to_string(index=False))
print(json.dumps({k: v for k, v in res.items() if k != '条件'}, ensure_ascii=False, default=float))
for c, v in res['条件'].items():
    print(c, round(v['差の平均(2023〜2025)'], 4), round(v['改善する割合'], 4), {k: round(x, 4) for k, x in v['年ごとの差'].items()}, {k: round(x, 4) for k, x in v['シード別の差'].items()}, round(v['2026年の差'], 4), v['すべて成立'])
