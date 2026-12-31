"""AIモデル部 16章(第2段の補正 R2・レースごとのモデル選択 S)の判定を、AIモデル部の stage2.py を使わずに計算し直す(分析部 README 11.4)。
python3 -I scripts/recheck_stage2.py --p13 <pred_marks(13章)> --p15 <pred_marks_b(15章)> --sigma <σ> --out <出力dir> [--feat <features.csv>] [--sub main]
- R2 は --feat(型の列 l_c4・nrun・n_sameturf のある特徴量の表)があるときだけ計算する。
- S は 16.2・16.5 のとおり: 候補 A2・A3・A4・B1・B2、閾値 1−0.025/5、似たレースは date < D・2020年以降・同じ対象、段階 0〜3、40レース以上、年ごとの安定。
"""
import argparse, json, itertools, os
import numpy as np, pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument('--p13', required=True); ap.add_argument('--p15', required=True); ap.add_argument('--sigma', type=float, required=True)
ap.add_argument('--feat', default=None); ap.add_argument('--sub', default='main'); ap.add_argument('--out', required=True)
ap.add_argument('--kind', choices=['2yo', 'old'], required=True)
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)

A = pd.read_csv(a.p13, dtype={'race_key': str}, low_memory=False); A = A[A[a.sub] == True]
Bd = pd.read_csv(a.p15, dtype={'race_key': str}, low_memory=False)
bc = [c for c in Bd.columns if c.startswith('s_B')] + [c for c in ['dist'] if c in Bd.columns and c not in A.columns]
d = A.merge(Bd[['race_key', '馬番'] + bc], on=['race_key', '馬番'], how='left', validate='1:1')
assert d['s_B1'].notna().all()
d['top3'] = (pd.to_numeric(d['fin'], errors='coerce') <= 3).astype(int)
d['date'] = pd.to_datetime(d['date'])
if a.feat:
    hdr = pd.read_csv(a.feat, nrows=0).columns
    key = ['race_key', '馬番'] if '馬番' in hdr else ['race_key', 'horse_id']   # 古馬の型の表は horse_id で結合する
    F = pd.read_csv(a.feat, dtype={'race_key': str, 'horse_id': str}, usecols=key + ['l_c4', 'nrun', 'n_sameturf'], low_memory=False)
    if 'horse_id' in key:
        d['horse_id'] = d['horse_id'].astype(str)
    d = d.merge(F, on=key, how='left', validate='1:1', suffixes=('', '_f'))
    nr = d['nrun_f'] if 'nrun_f' in d else d['nrun']
    d['t_sen'] = (d['l_c4'] <= 0.25).astype(float)
    d['t_sashi'] = (d['l_c4'] > 0.60).astype(float)
    d['n_front'] = d.groupby('race_key')['t_sen'].transform('sum')
    d['t_r2'] = ((d['t_sashi'] == 1) & (d['n_front'] >= 5)).astype(float)
    d['t_sh'] = ((nr >= 1) & (d['n_sameturf'] == 0)).astype(float)
d = d.sort_values(['race_key', '馬番']).reset_index(drop=True)
races = d['race_key'].unique()
grp = d.groupby('race_key', sort=True).indices


def m5_vec(score):
    """レースごとの M5(点数の降順、同点は馬番の小さい方)。d は race_key・馬番の順。"""
    out = np.empty(len(races))
    s = np.asarray(score, float); t = d['top3'].values
    for i, rk in enumerate(races):
        ix = grp[rk]
        o = np.lexsort((d['馬番'].values[ix], -s[ix]))   # 第1キー −s、第2キー 馬番
        out[i] = min(t[ix][o][:5].sum() / 3, 1.0)
    return out


R = pd.DataFrame({'race_key': races}).set_index('race_key')
R['year'] = d.groupby('race_key', sort=True)['season'].first().values
R['date'] = d.groupby('race_key', sort=True)['date'].first().values


def boot_ratio(dr):
    rng = np.random.default_rng(0); n = len(dr)
    m = np.array([dr[rng.integers(0, n, n)].mean() for _ in range(2000)])
    return float((m > 0).mean()), [float(x) for x in np.percentile(m, [2.5, 97.5])]


def judge(col, seeds_cols=None):
    ev = R[R['year'].between(2023, 2025)]; y26 = R[R['year'] == 2026]
    dr = (ev[col] - ev['A0']).values
    pr, ci = boot_ratio(dr)
    yd = (ev[col] - ev['A0']).groupby(ev['year']).mean()
    res = {'M5_2020_2022': float(R[R.year.between(2020, 2022)].groupby('year')[col].mean().mean()), 'M5_2023_2025': float(ev[col].mean()),
           '差': float(dr.mean()), '改善する割合': pr, '95%区間': ci, '年ごとの差': {int(k): float(v) for k, v in yd.items()},
           '2026年の差': float((y26[col] - y26['A0']).mean())}
    if seeds_cols:
        res['シード別の差'] = [float((ev[c] - ev[b]).mean()) for c, b in seeds_cols]
    return res


out = {}
R['A0'] = m5_vec(d['s_A0'])
for sd in range(3):
    R[f'A0_{sd}'] = m5_vec(d[f's_A0_{sd}'])
# ---- R2 ----
if a.feat:
    sel_years = R['year'].between(2020, 2022).values
    def sel_score(m):
        x = pd.Series(m[sel_years]); return float(x.groupby(R['year'].values[sel_years]).mean().mean())
    terms = {'1': (d['t_sen'].values, +1), '2': (d['t_r2'].values, -1), '3': (d['t_sh'].values, +1)}
    grid = np.round(np.arange(0, 1.01, 0.1), 1)
    rules = ['1', '2', '3', '12', '13', '23', '123']
    r2 = {}
    for rl in rules:
        best = None
        for ds in itertools.product(grid, repeat=len(rl)):
            s = d['s_A0'].values.copy()
            for k, dl in zip(rl, ds):
                v, sign = terms[k]; s = s + sign * dl * a.sigma * v
            sc = sel_score(m5_vec(s))
            key = (-sc, sum(ds), ds)               # M5 最大 → δ の和が小さい → 辞書順
            if best is None or key < best[0]:
                best = (key, ds, sc)
        ds = best[1]
        def apply(base):
            s = d[base].values.copy()
            for k, dl in zip(rl, ds):
                v, sign = terms[k]; s = s + sign * dl * a.sigma * v
            return s
        R['R2_' + rl] = m5_vec(apply('s_A0'))
        for sd in range(3):
            R[f'R2_{rl}_{sd}'] = m5_vec(apply(f's_A0_{sd}'))
        r2[rl] = {'delta': [float(x) for x in ds], **judge('R2_' + rl, [(f'R2_{rl}_{sd}', f'A0_{sd}') for sd in range(3)])}
        print('R2', rl, r2[rl]['delta'], round(r2[rl]['M5_2020_2022'], 4), round(r2[rl]['差'], 4), r2[rl]['改善する割合'], flush=True)
    out['R2'] = r2
    a0sel = sel_score(R['A0'].values)
    best_rule = max(rules, key=lambda rl: (round(r2[rl]['M5_2020_2022'], 12), -len(rl)))
    out['R2 選択'] = best_rule if r2[best_rule]['M5_2020_2022'] > a0sel + 1e-12 else 'なし'
# ---- S ----
CAND = ['A2', 'A3', 'A4', 'B1', 'B2']; THR = 1 - 0.025 / len(CAND)
def a4_score(sfx):
    rr = pd.DataFrame({c: d.groupby('race_key')[f's_{c}{sfx}'].rank(ascending=False, method='average') for c in ['A0', 'A2', 'A3']})
    if sfx == '':
        return -(rr['A0'] * 2 + rr['A2'] + rr['A3']) / 4 - 1e-9 * rr['A0']   # A1 は A0 と同じ順位
    return -(rr['A0'] * 2 + rr['A2'] + rr['A3']) / 4 - 1e-9 * rr['A0']
for sfx in ['', '_0', '_1', '_2']:
    for c in ['A2', 'A3', 'B1', 'B2']:
        R[c + sfx] = m5_vec(d[f's_{c}{sfx}'])
    R['A4' + sfx] = m5_vec(a4_score(sfx))
# 属性
info = d.groupby('race_key', sort=True).first()
cls = info['class'].astype(str)
if a.kind == '2yo':
    R['cls'] = np.where(cls == '未勝利', '未勝利', np.where(cls == '1勝', '1勝', 'OP以上'))
    bands = [0, 1400, 1800, 99999]
else:
    R['cls'] = np.where(cls == '3勝', '3勝', np.where(cls.isin(['OP', 'L']), 'OP/L', np.where(cls.isin(['G1', 'G2', 'G3', '重賞']), '重賞', 'その他')))
    bands = [0, 1400, 1800, 2200, 99999]
R['band'] = pd.cut(info['dist'].values, bands, right=True, labels=False)
R['place'] = R.index.str[:2]                            # race_key の先頭2桁 = 場コード(競馬場と1対1)
R['turf'] = 1
cache = {}
def idx_for(n):
    if n not in cache:
        rng = np.random.default_rng(0); cache[n] = np.stack([rng.integers(0, n, n) for _ in range(2000)])
    return cache[n]
levels = [['cls', 'band', 'place', 'turf'], ['cls', 'band', 'turf'], ['band', 'turf'], ['turf']]
Rr = R.reset_index()
def choose(r, sfx):
    D = r['date']; pool = Rr[(Rr['date'] < D) & (Rr['year'] >= 2020)]
    for lv, keys in enumerate(levels):
        m = np.ones(len(pool), bool)
        for k in keys:
            m &= (pool[k].values == r[k])
        S = pool[m]
        if len(S) >= 40:
            break
    else:
        return 'A0', None, len(S), None
    ix = idx_for(len(S)); a0 = S['A0' + sfx].values
    ok = []
    for c in CAND:
        dr = S[c + sfx].values - a0
        ratio = float((dr[ix].mean(axis=1) > 0).mean())
        yy = pd.DataFrame({'y': S['year'].values, 'c': S[c + sfx].values, 'a': a0})
        g = yy.groupby('y').agg(n=('c', 'size'), c=('c', 'mean'), a=('a', 'mean')); g = g[g['n'] >= 5]
        win = int((g['c'] > g['a']).sum())
        stable = win >= 2 and len(g) > 0 and win / len(g) >= 2 / 3
        if ratio >= THR and stable:
            ok.append((dr.mean(), -CAND.index(c), c))
    pick = max(ok)[2] if ok else 'A0'
    return pick, lv, len(S), S['date'].max()
rows = []
tg = Rr[Rr['year'] >= 2023]
for _, r in tg.iterrows():
    rec = {'race_key': r['race_key']}
    rec['選んだ候補'], rec['段階'], rec['集合のレース数'], mx = choose(r, '')
    rec['集合の最大の日付'] = mx
    assert mx is None or mx < r['date']
    for sd in range(3):
        rec[f'選んだ候補_シード{sd}'] = choose(r, f'_{sd}')[0]
    rows.append(rec)
C = pd.DataFrame(rows).set_index('race_key')
R.loc[C.index, 'S'] = [R.loc[k, c] for k, c in C['選んだ候補'].items()]
for sd in range(3):
    R.loc[C.index, f'S_{sd}'] = [R.loc[k, c + f'_{sd}'] for k, c in C[f'選んだ候補_シード{sd}'].items()]
out['S'] = judge('S', [(f'S_{sd}', f'A0_{sd}') for sd in range(3)])
out['S 切り替えたレース'] = {str(k): int(v) for k, v in C['選んだ候補'].value_counts().items()}
out['S A0 のままの割合'] = float((C['選んだ候補'] == 'A0').mean())
C.to_csv(os.path.join(a.out, 's_choices_recheck.csv'), encoding='utf-8-sig')
R.to_csv(os.path.join(a.out, 'm5_recheck.csv'), encoding='utf-8-sig')
json.dump(out, open(os.path.join(a.out, 'recheck.json'), 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: v for k, v in out.items() if k != 'R2'}, ensure_ascii=False, indent=1, default=str))
