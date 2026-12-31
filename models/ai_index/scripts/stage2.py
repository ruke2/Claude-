"""第2段の補正ルール R2 とレースごとのモデル選択 S(README 16章)。python3 -I scripts/stage2.py 2yo|old [main|turf8]
入力: 13章の予測(s_A0・s_A2・s_A3 とシード別)、15章の予測(s_B2 とシード別)、特徴量の表(l_c4・n_sameturf・nrun・place・class・dist)。
"""
import os, sys, json, itertools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from marks_common import add_a1_a4, race_metrics, boot_share
which = sys.argv[1]; flag = sys.argv[2] if len(sys.argv) > 2 else 'main'
if which == '2yo':
    B = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
    pa, pb = B + 'out/marks/pred_marks_2yo.csv', B + 'out/marks_b/pred_marks_b_2yo.csv'
    FT = pd.read_csv(B + 'data/features.csv', dtype={'race_key': str, 'horse_id': str}, usecols=['race_key', 'horse_id', 'l_c4', 'n_sameturf', 'nrun', 'place', 'class', 'dist'], low_memory=False)
    SIG, A = 0.354, 3.289
    CLS = lambda c: np.where(c == '未勝利', '未勝利', np.where(c == '1勝', '1勝', 'OP以上'))
    EDGES = [0, 1400, 1800, 10000]
else:
    B = '/home/user/Claude-/races/arima_2026/aiindex/'
    pa, pb = B + 'out/marks/pred_marks_old.csv', B + 'out/marks_b/pred_marks_b_old.csv'
    FT = pd.read_pickle(B + 'data/features_old.pkl')[['race_key', 'horse_id', 'l_c4', 'n_sameturf', 'nrun', 'place', 'class', 'dist']]
    SIG, A = 0.1526, 6.040087028232774
    CLS = lambda c: np.where(c == '3勝', '3勝', np.where(np.isin(c, ['OP', 'L']), 'OP/L', np.where(np.isin(c, ['G1', 'G2', 'G3', '重賞']), '重賞', 'その他')))
    EDGES = [0, 1400, 1800, 2200, 10000]
OUT = B + 'out/stage2/' + ('' if flag == 'main' else flag + '/')
os.makedirs(OUT, exist_ok=True)
SEEDS = [0, 1, 2]
P = pd.read_csv(pa, dtype={'race_key': str, 'horse_id': str}, low_memory=False)
P = P[P[flag].astype(bool)].reset_index(drop=True)
Bb = pd.read_csv(pb, dtype={'race_key': str, 'horse_id': str}, low_memory=False, usecols=lambda c: c in ['race_key', 'horse_id'] or c.startswith('s_B1') or c.startswith('s_B2'))
P = P.merge(Bb, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
P = P.drop(columns=[c for c in ['class', 'dist'] if c in P.columns]).merge(FT, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
assert P['s_B2'].notna().all() and P['s_B1'].notna().all()
P = add_a1_a4(P, A)
for sd in SEEDS:
    q = P[['race_key', '馬番'] + [f's_{c}_{sd}' for c in ['A0', 'A2', 'A3']]].rename(columns={f's_{c}_{sd}': f's_{c}' for c in ['A0', 'A2', 'A3']})
    P[f's_A4_{sd}'] = add_a1_a4(q, A)['s_A4'].values
P['date'] = pd.to_datetime(P['date'])
# ---- 速い M5(印の順: 点数の降順、同点は馬番の小さい方。13.1 と同じ)----
P = P.sort_values(['race_key', '馬番']).reset_index(drop=True)
races = np.sort(P['race_key'].unique()); rid = pd.Categorical(P['race_key'], categories=races).codes
top3 = (P['fin'] <= 3).values.astype(int)
def m5(score):
    r = pd.Series(score).groupby(rid).rank(method='first', ascending=False).values
    hit = np.bincount(rid, weights=top3 * (r <= 5), minlength=len(races))
    return pd.Series(np.minimum(hit, 3) / 3, index=races)
chk = race_metrics(P, 's_A0')['M5'].reindex(races)
assert np.allclose(chk.values, m5(P['s_A0'].values).values), '速い M5 が 13章の計算と合わない'
season = P.groupby('race_key')['season'].first().reindex(races)
def yearmean(m, yrs): return float(np.mean([m[season.values == y].mean() for y in yrs]))
# ---- 16.1 R2 ----
lead = (P['l_c4'] <= 0.25).values; close = (P['l_c4'] > 0.60).values
nlead = pd.Series(lead.astype(int)).groupby(rid).transform('sum').values
t1, t2, t3 = lead.astype(float), (close & (nlead >= 5)).astype(float), ((P['nrun'] >= 1) & (P['n_sameturf'] == 0)).values.astype(float)
TERMS = {'1': t1, '2': -t2, '3': t3}
grid = np.round(np.arange(0, 1.01, 0.1), 1)
def adj(base, rule, deltas):
    s = base.copy()
    for k, dlt in zip(rule, deltas): s = s + dlt * SIG * TERMS[k]
    return s
rules = ['1', '2', '3', '12', '13', '23', '123']
fit = {}
for rule in rules:
    best = None
    for dl in itertools.product(grid, repeat=len(rule)):
        v = yearmean(m5(adj(P['s_A0'].values, rule, dl)), [2020, 2021, 2022])
        key = (round(v, 12), -sum(dl), tuple(-x for x in dl))
        if best is None or key > best[0]: best = (key, dl, v)
    fit[rule] = {'delta': list(best[1]), 'M5_2020_2022': best[2]}
a0sel = yearmean(m5(P['s_A0'].values), [2020, 2021, 2022])
best_rule = max(rules, key=lambda r: (round(fit[r]['M5_2020_2022'], 12), -len(r)))
chosen_r2 = best_rule if fit[best_rule]['M5_2020_2022'] > a0sel else None
ev = season.index[season.between(2023, 2025).values]; y26 = season.index[(season == 2026).values]
def conditions(m_c, m_0, seeds_c, seeds_0):
    d = m_c - m_0; de = d.loc[ev]; sh, lo, hi = boot_share(de)
    yr = {y: float(d[season.values == y].mean()) for y in [2023, 2024, 2025]}
    sd = {s: float((seeds_c[s] - seeds_0[s]).loc[ev].mean()) for s in SEEDS}
    d26 = float(d.loc[y26].mean())
    ok = {'1': float(de.mean()) > 0, '2': sh >= 0.975, '3': sum(v > 0 for v in yr.values()) >= 2, '4': all(v > 0 for v in sd.values()), '5': d26 > 0}
    return {'差の平均(2023〜2025)': float(de.mean()), '改善する割合': sh, '95%下': lo, '95%上': hi, '年ごとの差': yr, 'シード別の差': sd, '2026年の差': d26, '条件': ok, 'すべて成立': all(ok.values())}
M0 = m5(P['s_A0'].values); S0 = {s: m5(P[f's_A0_{s}'].values) for s in SEEDS}
r2res = {}
for rule in rules:
    dl = fit[rule]['delta']
    mc = m5(adj(P['s_A0'].values, rule, dl)); sc = {s: m5(adj(P[f's_A0_{s}'].values, rule, dl)) for s in SEEDS}
    r2res[rule] = {**fit[rule], 'M5_2023_2025': float(mc.loc[ev].mean()), 'M5_2026': float(mc.loc[y26].mean()), **conditions(mc, M0, sc, S0)}
nb = []
for rule in rules:
    dl = fit[rule]['delta']
    for i in range(len(rule)):
        for step in (-0.1, 0.1):
            x = list(dl); x[i] = round(x[i] + step, 1)
            if 0 <= x[i] <= 1.0:
                nb.append({'rule': 'R2-' + rule, 'delta': x, '動かした項': rule[i], 'M5_2020_2022': yearmean(m5(adj(P['s_A0'].values, rule, x)), [2020, 2021, 2022]), '選んだ点の M5': fit[rule]['M5_2020_2022']})
pd.DataFrame(nb).to_csv(OUT + 'r2_neighbors.csv', index=False, encoding='utf-8-sig')
out = {'A0': {'M5_2020_2022': a0sel, 'M5_2023_2025': float(M0.loc[ev].mean()), 'M5_2026': float(M0.loc[y26].mean())}, 'R2': r2res, 'R2_chosen': chosen_r2}
# ---- 16.2 S ----
attr = P.groupby('race_key').agg(date=('date', 'first'), cls=('class', 'first'), dist=('dist', 'first'), place=('place', 'first')).reindex(races)
attr['cls'] = CLS(attr['cls'].astype(str).values); attr['band'] = pd.cut(attr['dist'], EDGES, labels=False)
attr['season'] = season.values
cand = ['A2', 'A3', 'A4', 'B1', 'B2']  # 16.5 Q9 (a): 13・15章の A0 以外の候補すべて
THR = 1 - 0.025 / len(cand)  # 16.5 Q10
MS = {c: m5(P[f's_{c}'].values) for c in ['A0'] + cand}
MSs = {(c, s): m5(P[f's_{c}_{s}'].values) for c in ['A0'] + cand for s in SEEDS}
def boot_vec(d):
    rng = np.random.default_rng(0); n = len(d)
    return float((np.array([d[rng.integers(0, n, n)].mean() for _ in range(2000)]) > 0).mean())
LEVELS = [['cls', 'band', 'place'], ['cls', 'band'], ['band'], []]
def choose(r, M):
    a = attr.loc[r]
    past = attr[(attr['date'] < a['date']) & (attr['season'] >= 2020)]
    for lv, keys in enumerate(LEVELS):
        s = past
        for k in keys: s = s[s[k] == a[k]]
        if len(s) >= 40: break
    else:
        return 'A0', 4, len(s), (s['date'].max() if len(s) else pd.NaT)
    idx = np.sort(s.index.values)
    best = None
    for c in cand:
        d = (M[c] - M['A0']).loc[idx].values
        if boot_vec(d) < THR: continue
        yrs = s.groupby('season').size(); yrs = yrs[yrs >= 5].index
        wins = [ (M[c].loc[s.index[s['season'] == y]].mean() > M['A0'].loc[s.index[s['season'] == y]].mean()) for y in yrs]
        if sum(wins) >= 2 and sum(wins) / max(len(wins), 1) >= 2 / 3:
            if best is None or d.mean() > best[1]: best = (c, d.mean())
    return (best[0] if best else 'A0'), lv, len(s), s['date'].max()
targets = season.index[(season >= 2023).values]
rows = []
for r in targets:
    c, lv, n, mx = choose(r, MS)
    assert pd.isna(mx) or mx < attr.loc[r, 'date'], f'集合に対象日以降のレースがある: {r}'
    seeds_choice = {s: choose(r, {k: MSs[(k, s)] for k in ['A0'] + cand})[0] for s in SEEDS}
    rows.append({'race_key': r, 'date': attr.loc[r, 'date'].date(), 'season': int(attr.loc[r, 'season']), '選んだ候補': c, '段階': lv, '集合のレース数': n,
                 '集合の最大の日付': (mx.date() if not pd.isna(mx) else None), **{f'選んだ候補_シード{s}': seeds_choice[s] for s in SEEDS}})
C = pd.DataFrame(rows).set_index('race_key')
C.to_csv(OUT + 's_choices.csv', encoding='utf-8-sig')
mS = pd.Series([MS[c].loc[r] for r, c in C['選んだ候補'].items()], index=C.index)
mS_seed = {s: pd.Series([MSs[(c, s)].loc[r] for r, c in C[f'選んだ候補_シード{s}'].items()], index=C.index) for s in SEEDS}
full = lambda x, base: base.copy().where(~base.index.isin(x.index), x.reindex(base.index))
out['S'] = conditions(full(mS, M0), M0, {s: full(mS_seed[s], S0[s]) for s in SEEDS}, S0)
out['S'].update({'M5_2023_2025': float(full(mS, M0).loc[ev].mean()), 'M5_2026': float(full(mS, M0).loc[y26].mean()),
                 'A0のままの割合': float((C['選んだ候補'] == 'A0').mean()), '切り替え': {f'{k[0]}_{k[1]}': int(v) for k, v in C[C['選んだ候補'] != 'A0'].groupby(['season', '選んだ候補']).size().items()},
                 '段階の分布': {str(k): int(v) for k, v in C['段階'].value_counts().sort_index().items()}})
json.dump(out, open(OUT + 'stage2_result.json', 'w'), ensure_ascii=False, indent=1, default=lambda o: o if not isinstance(o, tuple) else str(o))
pd.DataFrame({'race_key': races, 'year': season.values, 'M5_A0': M0.values, **{f'M5_R2_{r}': m5(adj(P['s_A0'].values, r, fit[r]['delta'])).values for r in rules},
              'M5_S': full(mS, M0).values}).to_csv(OUT + 'm5_by_race_stage2.csv', index=False, encoding='utf-8-sig')
print(json.dumps({'A0': out['A0'], 'R2_chosen': chosen_r2}, ensure_ascii=False))
for r in rules:
    v = r2res[r]; print('R2-' + r, v['delta'], round(v['M5_2020_2022'], 4), round(v['M5_2023_2025'], 4), round(v['差の平均(2023〜2025)'], 4), round(v['改善する割合'], 3), round(v['2026年の差'], 4), v['条件'], v['すべて成立'])
v = out['S']; print('S', round(v['M5_2023_2025'], 4), round(v['差の平均(2023〜2025)'], 4), round(v['改善する割合'], 3), {k: round(x, 4) for k, x in v['年ごとの差'].items()}, {k: round(x, 4) for k, x in v['シード別の差'].items()}, round(v['2026年の差'], 4), v['条件'], 'A0のまま', round(v['A0のままの割合'], 3), v['切り替え'], v['段階の分布'])
