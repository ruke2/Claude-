"""AIモデル部 15章(B1・B2)の判定を、予測ファイルから独立に計算し直す(分析部 README 10.7)。
python3 -I scripts/recheck_marks_b.py <13章の pred_marks> <15章の pred_marks_b> <main|turf8>
"""
# 分析部の独立再計算: 15章 B1・B2 vs A0(13章の s_A0)。13.4 のブートストラップ、条件5は差 > 0
import sys, json, numpy as np, pandas as pd
pa, pb, sub = sys.argv[1], sys.argv[2], sys.argv[3]
A = pd.read_csv(pa, dtype={'race_key': str}, low_memory=False); A = A[A[sub] == True]
Bd = pd.read_csv(pb, dtype={'race_key': str}, low_memory=False)
cols = ['race_key', '馬番', 'season', 'fin', 's_A0'] + [f's_A0_{i}' for i in range(3)]
d = A[cols].merge(Bd[['race_key', '馬番'] + [c for c in Bd.columns if c.startswith('s_B')]], on=['race_key', '馬番'], how='inner', validate='1:1')
assert len(d) == len(A), (len(d), len(A))
d['top3'] = (pd.to_numeric(d['fin'], errors='coerce') <= 3).astype(int)
def m5(g, col):
    o = g.sort_values([col, '馬番'], ascending=[False, True]); return min(o['top3'].values[:5].sum() / 3, 1.0)
rows = []
for rk, g in d.groupby('race_key', sort=True):
    r = {'race_key': rk, 'year': int(g['season'].iloc[0])}
    for c in ['A0', 'B1', 'B2']:
        r[c] = m5(g, 's_' + c)
        for i in range(3): r[f'{c}_{i}'] = m5(g, f's_{c}_{i}')
    rows.append(r)
R = pd.DataFrame(rows).sort_values('race_key', key=lambda s: s.astype(str)).reset_index(drop=True)
sel = {c: float(R[R.year.between(2020, 2022)].groupby('year')[c].mean().mean()) for c in ['A0', 'B1', 'B2']}
ev = R[R.year.between(2023, 2025)].reset_index(drop=True); y26 = R[R.year == 2026]
out = {'races': len(R), 'eval races': len(ev), '選択': sel}
for c in ['B1', 'B2']:
    dr = (ev[c] - ev['A0']).values; n = len(dr); rng = np.random.default_rng(0)
    m = np.array([dr[rng.integers(0, n, n)].mean() for _ in range(2000)])
    out[c] = {'差': float(dr.mean()), '改善する割合': float((m > 0).mean()), '95%区間': [float(x) for x in np.percentile(m, [2.5, 97.5])],
              '年': {int(k): round(float(v), 4) for k, v in (ev[c] - ev['A0']).groupby(ev['year']).mean().items()},
              'シード': [round(float((ev[f'{c}_{i}'] - ev[f'A0_{i}']).mean()), 4) for i in range(3)], '2026': float((y26[c] - y26['A0']).mean())}
print(json.dumps(out, ensure_ascii=False, indent=1))
