"""AIモデル部の印のモデル第1段(models/ai_index README 13章)の判定を、AIモデル部のコードを使わずに予測ファイルから計算し直す(分析部 README 10.4)。
python3 -I scripts/recheck_marks_indep.py <pred_marks の CSV> <a> [main|turf8]
"""
# 分析部による独立の再計算(AIモデル部のコードは使わない)。13.1〜13.4 の定義どおり。
import sys, json, numpy as np, pandas as pd
from scipy.special import softmax
path, a = sys.argv[1], float(sys.argv[2]); SUB = sys.argv[3] if len(sys.argv) > 3 else 'main'
d = pd.read_csv(path, dtype={'race_key': str}, low_memory=False)
d = d[d[SUB] == True].copy()
if '人気' not in d.columns and 'pop' in d.columns: d['人気'] = d['pop']
d['top3'] = (pd.to_numeric(d['fin'], errors='coerce') <= 3).astype(int)
# A1: softmax(a*s) → Harville 3着内確率(勝率に単調なので順位は A0 と同じになるはず。計算して確かめる)
def harville(p):
    n = len(p); r = p.copy()
    for j in range(n):
        d1 = 1 - p[j]
        if d1 <= 1e-12: continue
        m = np.ones(n, bool); m[j] = False; r[m] += p[j] * p[m] / d1
        for k in range(n):
            if k == j: continue
            d2 = 1 - p[j] - p[k]
            if d2 <= 1e-12: continue
            m2 = m.copy(); m2[k] = False; r[m2] += p[j] * p[k] / d1 * p[m2] / d2
    return r
def ranks(g, col):  # 1が最良、同点は平均順位
    return g[col].rank(ascending=False, method='average')
rows = []
for rk, g in d.groupby('race_key', sort=True):
    g = g.copy()
    g['s_A1'] = harville(softmax(a * g['s_A0'].values))
    rr = pd.DataFrame({c: ranks(g, 's_' + c) for c in ['A0', 'A1', 'A2', 'A3']})
    g['s_A4'] = -rr.mean(axis=1) - 1e-9 * rr['A0']          # 順位平均の昇順、同点は A0 の順位が小さい方
    rec = {'race_key': rk, 'year': int(g['season'].iloc[0])}
    for c in ['A0', 'A1', 'A2', 'A3', 'A4']:
        o = g.sort_values(['s_' + c, '馬番'], ascending=[False, True])   # 点数の降順、同点は馬番の小さい方
        rec[c] = min(o['top3'].values[:5].sum() / 3, 1.0)
        for sd in range(3):
            if c in ('A0', 'A2', 'A3'):
                o2 = g.sort_values([f's_{c}_{sd}', '馬番'], ascending=[False, True]); rec[f'{c}_{sd}'] = min(o2['top3'].values[:5].sum() / 3, 1.0)
    for sd in range(3):  # A4 の単独シード版: シード sd の A0・A1(=A0)・A2・A3 の順位平均
        r1 = pd.DataFrame({c: g[f's_{c}_{sd}'].rank(ascending=False, method='average') for c in ['A0', 'A2', 'A3']})
        sc = -(r1['A0'] * 2 + r1['A2'] + r1['A3']) / 4 - 1e-9 * r1['A0']
        o3 = g.assign(_s=sc).sort_values(['_s', '馬番'], ascending=[False, True]); rec[f'A4_{sd}'] = min(o3['top3'].values[:5].sum() / 3, 1.0)
    rec['A1_diff_races'] = int(set(g.sort_values(['s_A1', '馬番'], ascending=[False, True])['馬番'][:5]) != set(g.sort_values(['s_A0', '馬番'], ascending=[False, True])['馬番'][:5]))
    if g['人気'].notna().all():
        rec['人気'] = min(g.sort_values(['人気', '馬番'])['top3'].values[:5].sum() / 3, 1.0)
    rows.append(rec)
R = pd.DataFrame(rows).sort_values('race_key', key=lambda s: s.astype(str)).reset_index(drop=True)
def boot(dr):
    rng = np.random.default_rng(0); n = len(dr)
    m = np.array([dr[rng.integers(0, n, n)].mean() for _ in range(2000)])
    return float((m > 0).mean()), [float(x) for x in np.percentile(m, [2.5, 97.5])]
out = {'races_all': len(R), 'A1と A0 で印が違うレース': int(R['A1_diff_races'].sum())}
sel = R[R['year'].between(2020, 2022)]
out['選択(2020〜2022 年ごとの平均の平均)'] = {c: float(sel.groupby('year')[c].mean().mean()) for c in ['A0', 'A1', 'A2', 'A3', 'A4']}
ev = R[R['year'].between(2023, 2025)].reset_index(drop=True)
out['評価 2023〜2025 M5'] = {c: float(ev[c].mean()) for c in ['A0', 'A1', 'A2', 'A3', 'A4']}
out['評価 races'] = len(ev)
for c in ['A2', 'A3', 'A4']:
    dr = (ev[c] - ev['A0']).values; pr, ci = boot(dr)
    seeds = {sd: float((ev[f'{c}_{sd}'] - ev[f'A0_{sd}']).mean()) for sd in range(3)} 
    y26 = R[R['year'] == 2026]
    out[c] = {'差': float(dr.mean()), '改善する割合': pr, '95%区間': ci,
              '年ごとの差': {int(k): float(v) for k, v in (ev[c] - ev['A0']).groupby(ev['year']).mean().items()},
              'シード別の差': seeds, '2026年の差': float((y26[c] - y26['A0']).mean()), '2026 races': len(y26)}
if '人気' in R:
    e2 = ev.dropna(subset=['人気']); out['参考 人気上位5頭 M5(評価期間)'] = [float(e2['人気'].mean()), float(e2['A0'].mean()), len(e2)]
print(json.dumps(out, ensure_ascii=False, indent=1))
