"""印のモデルの評価(README 13.4)。python3 -I scripts/marks_eval.py <pred.csv> <出力フォルダ> <a> [対象の列名]
pred は1行1頭: race_key, season, 馬番, fin, odds, s_A0・s_A2・s_A3(3シード平均)と s_<候補>_<シード>、対象のフラグ列(既定 main)。
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from marks_common import add_a1_a4, race_metrics, summarize, boot_share

src, out, a = sys.argv[1], sys.argv[2], float(sys.argv[3])
flag = sys.argv[4] if len(sys.argv) > 4 else 'main'
os.makedirs(out, exist_ok=True)
P = pd.read_csv(src, dtype={'race_key': str}, low_memory=False)
P = P[P[flag].astype(bool)].reset_index(drop=True)
P = add_a1_a4(P, a)
for sd in [0, 1, 2]:  # シード単独の A1・A4 も作る
    q = P[['race_key', '馬番'] + [f's_{c}_{sd}' for c in ['A0', 'A2', 'A3']]].rename(columns={f's_{c}_{sd}': f's_{c}' for c in ['A0', 'A2', 'A3']})
    q = add_a1_a4(q, a)
    for c in ['A1', 'A4']:
        P[f's_{c}_{sd}'] = q[f's_{c}'].values
P['s_POP'] = -P['odds']
cands = ['A0', 'A1', 'A2', 'A3', 'A4']
# A1 と A0 の上位5頭が違うレース数
from marks_common import marks_order
o0, o1 = marks_order(P, 's_A0'), marks_order(P, 's_A1')
diff_races = P.assign(a=o0 <= 5, b=o1 <= 5).groupby('race_key').apply(lambda g: (g['a'] != g['b']).any()).sum()
rm = {}
for c in cands + ['POP']:
    rm[c] = race_metrics(P, f's_{c}')
season = P.groupby('race_key')['season'].first()
has_odds = P.groupby('race_key')['odds'].apply(lambda x: x.notna().all())
rows = []
for c in cands + ['POP']:
    r = rm[c].join(season)
    if c == 'POP':
        r = r[has_odds.loc[r.index]]
    for lab, yrs in [('2020', [2020]), ('2021', [2021]), ('2022', [2022]), ('選択 2020〜2022', [2020, 2021, 2022]), ('2023', [2023]), ('2024', [2024]), ('2025', [2025]),
                     ('評価 2023〜2025', [2023, 2024, 2025]), ('確認 2026', [2026])]:
        x = r[r['season'].isin(yrs)]
        if len(x) == 0: continue
        s = summarize(x); s.update({'候補': c, '期間': lab}); rows.append(s)
T = pd.DataFrame(rows)
# 選択(年ごとの M5 の単純平均)
sel = {c: float(np.mean([T[(T['候補'] == c) & (T['期間'] == str(y))]['M5'].iloc[0] for y in [2020, 2021, 2022]])) for c in cands}
best = max(['A1', 'A2', 'A3', 'A4'], key=lambda c: (sel[c], -['A1', 'A2', 'A3', 'A4'].index(c)))
chosen = best if sel[best] > sel['A0'] else None
res = {'選択の M5(年平均)': sel, 'chosen': chosen, 'A1とA0で上位5頭が違うレース数': int(diff_races), '対象のレース数': int(P['race_key'].nunique())}
# 採用の条件(選ばれた候補と、参考にすべての候補)
ev = season[season.between(2023, 2025)].index
def cond(c):
    d = (rm[c]['M5'] - rm['A0']['M5'])
    de = d.loc[ev]
    sh, lo, hi = boot_share(de)
    yr = {y: float(d.loc[season[season == y].index].mean()) for y in [2023, 2024, 2025]}
    seeds = {}
    for sd in [0, 1, 2]:
        m_c = race_metrics(P[P['race_key'].isin(ev)], f's_{c}_{sd}')['M5']; m_0 = race_metrics(P[P['race_key'].isin(ev)], f's_A0_{sd}')['M5']
        seeds[sd] = float((m_c - m_0).mean())
    d26 = float(d.loc[season[season == 2026].index].mean())
    ok = {'1 評価の M5 が A0 より高い': float(de.mean()) > 0, '2 改善する割合 ≥ 0.975': sh >= 0.975,
          '3 3年のうち2年以上で高い': sum(v > 0 for v in yr.values()) >= 2, '4 シード単独でも差が正': all(v > 0 for v in seeds.values()),
          '5 2026年も A0 以上': d26 >= 0}
    return {'差の平均(2023〜2025)': float(de.mean()), '改善する割合': sh, '95%下': lo, '95%上': hi, '年ごとの差': yr, 'シード別の差': seeds, '2026年の差': d26,
            '条件': ok, 'すべて成立': all(ok.values())}
res['条件'] = {c: cond(c) for c in ['A1', 'A2', 'A3', 'A4']}
T.to_csv(out + '/marks_summary.csv', index=False, encoding='utf-8-sig')
pd.concat({c: rm[c] for c in cands + ['POP']}, names=['候補']).reset_index().to_csv(out + '/marks_by_race.csv', index=False, encoding='utf-8-sig')
json.dump(res, open(out + '/marks_result.json', 'w'), ensure_ascii=False, indent=1, default=float)
pd.set_option('display.width', 250)
print(T[T['期間'].isin(['選択 2020〜2022', '評価 2023〜2025', '確認 2026'])].round(4).to_string(index=False))
print(json.dumps({k: v for k, v in res.items() if k != '条件'}, ensure_ascii=False, default=float))
for c, v in res['条件'].items():
    print(c, round(v['差の平均(2023〜2025)'], 4), round(v['改善する割合'], 4), {k: round(x, 4) for k, x in v['年ごとの差'].items()}, {k: round(x, 4) for k, x in v['シード別の差'].items()}, round(v['2026年の差'], 4), v['すべて成立'])
