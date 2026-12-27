"""判定の独立再計算(有馬記念 2026 分析担当)。AI指数担当の評価の予測ファイルから、順位と確率の指標を自前のコードで計算し直す。
AI指数担当のコード(models/ai_index の common.py・train_eval.py など)は import しない。定義は同じにそろえる(下の定義)。

python3 -I scripts/recompute_eval.py --pred <予測CSV(.gz 可)> --cands C0,C1 [--base 人気] \
    [--filter 'turf==1'] [--years 2023-2025] [--boot 2000] [--seed 0] --out <出力の接頭辞>

予測CSV(1行1頭、評価期間の全頭。取消・除外は入れない):
- 必須: race_key, year(または date), fin(着順。中止は空 = 最下位扱い), s_<候補>(スコア、大きいほど良い)
- 任意: p_<候補>(AI勝率。無いときは --temp <候補>=a で softmax(a·s) を作る)、q_<候補>(3着内率。無いときは Harville)
- 人気の比較に: 人気(確定), 単勝オッズ(確定)。人気の勝率は 1/単勝オッズ をレース内で合計1に正規化
- 任意の絞り込み用: turf(1=芝), class, n など(--filter に pandas の query 式で書く)
定義(models/ai_index train_eval.py rank_metrics・common.py と同じ定義。コードは独立):
- Spearman: スコアと −着順の順位相関(同率は平均順位)。3頭以上のレースだけ。レースの平均。
- NDCG@3: スコア上位3頭の利得(1着7・2着3・3着1)を log2(順位+1) で割った和 / 理想値(7 + 3/log2 3 + 1/2)。
- 上位3頭の3着内数、1位の勝率: スコア上位(同点は並び順)で数える。
- PL: 上位3着の Plackett-Luce 負対数尤度の合計(−Σ log(p_k /(1 − 前の着の p の和)))。着順3以内の馬だけを着順・並び順で最大3頭(common.py と同じ)。小さいほど良い。
- 3着内LL: 3着内確率(Harville)の二値対数損失の合計(確率は 1e-6〜1−1e-6 に切る)。小さいほど良い。
- ブートストラップ: レース単位の復元抽出(既定 2,000回、シード 0)。差 = 候補 − 比較相手。Spearman・NDCG は差の平均、PL・LL は差の合計。
  改善割合 = 再標本で 差 > 0(Spearman・NDCG)/ 差 < 0(PL・LL)の割合。95% 区間は 2.5・97.5 パーセンタイル。
"""
import argparse, json
import numpy as np, pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument('--pred', required=True)
ap.add_argument('--cands', required=True, help='候補名(列 s_<名>)をカンマ区切り')
ap.add_argument('--base', default='人気', help='比較相手: 人気 または候補名')
ap.add_argument('--temp', default='', help='p_ が無い候補の温度 a。例 C0=1.8,C1=2.0')
ap.add_argument('--filter', default='')
ap.add_argument('--years', default='')
ap.add_argument('--boot', type=int, default=2000)
ap.add_argument('--seed', type=int, default=0)
ap.add_argument('--out', required=True)
a = ap.parse_args()

d = pd.read_csv(a.pred, encoding='utf-8-sig', low_memory=False)
if 'year' not in d.columns:
    d['year'] = pd.to_datetime(d['date']).dt.year
if a.filter:
    d = d.query(a.filter)
if a.years:
    y0, y1 = map(int, a.years.split('-')); d = d[d['year'].between(y0, y1)]
d = d.copy()
d['fin'] = pd.to_numeric(d['fin'], errors='coerce')
d['fin_r'] = d['fin'].fillna(d.groupby('race_key')['race_key'].transform('size'))
cands = a.cands.split(',')
temps = dict((k, float(v)) for k, v in (x.split('=') for x in a.temp.split(',') if x))
use_pop = a.base == '人気' or '人気' in cands


def rankavg(x):
    return pd.Series(x).rank(method='average').values


def spearman(x, y):
    rx, ry = rankavg(x), rankavg(y)
    rx, ry = rx - rx.mean(), ry - ry.mean()
    den = np.sqrt((rx ** 2).sum() * (ry ** 2).sum())
    return np.nan if den == 0 else float((rx * ry).sum() / den)


def harville(p):
    n = len(p); q = p.astype(float).copy()
    for j in range(n):
        for k in range(n):
            if k == j: continue
            p2 = p[j] * p[k] / (1 - p[j])
            q[k] += p2
            for i in range(n):
                if i == j or i == k: continue
                q[i] += p2 * p[i] / (1 - p[j] - p[k])
    return q


IDEAL = 7 + 3 / np.log2(3) + 1 / 2
methods = list(dict.fromkeys(cands + [a.base]))
rows = []
for rk, g in d.groupby('race_key', sort=False):
    fin = g['fin_r'].values; n = len(g); y = (fin <= 3).astype(float)
    r = {'race_key': rk, 'year': int(g['year'].iloc[0]), 'n': n}
    for m in methods:
        if m == '人気':
            pop = pd.to_numeric(g['人気'], errors='coerce').values
            od = pd.to_numeric(g['単勝オッズ'], errors='coerce').values
            if np.isnan(pop).any():
                r['skip_' + m] = 1; continue
            sc = -pop
            if np.isnan(od).any():   # オッズが欠けるレースは順位の指標だけ(確率の指標は欠損)
                p = q = None
            else:
                p = (1 / od) / (1 / od).sum(); q = harville(p)
        else:
            sc = g['s_' + m].values.astype(float)
            if 'p_' + m in g.columns:
                p = g['p_' + m].values.astype(float)
            else:
                e = np.exp(temps[m] * (sc - sc.max())); p = e / e.sum()
            q = g['q_' + m].values.astype(float) if 'q_' + m in g.columns else harville(p)
        o = np.argsort(-sc, kind='stable')
        gain = np.select([fin[o] == 1, fin[o] == 2, fin[o] == 3], [7, 3, 1], 0)[:3]
        r['sp_' + m] = spearman(sc, -fin) if n > 2 else np.nan
        r['nd_' + m] = float((gain / np.log2(np.arange(2, 2 + len(gain)))).sum() / IDEAL)
        r['t3_' + m] = int((fin[o[:3]] <= 3).sum()); r['w1_' + m] = int(fin[o[0]] == 1)
        if p is None:
            r['pl_' + m] = r['ll_' + m] = r['psum_' + m] = np.nan; continue
        oo = [i for i in np.argsort(fin, kind='stable') if fin[i] <= 3][:3]; used = 0.0; pl = 0.0
        for i in oo:
            pl -= np.log(max(p[i], 1e-12) / max(1 - used, 1e-12)); used += p[i]
        qc = np.clip(q, 1e-6, 1 - 1e-6)
        r['pl_' + m] = pl; r['ll_' + m] = float(-(y * np.log(qc) + (1 - y) * np.log(1 - qc)).sum())
        r['psum_' + m] = float(p.sum())
    rows.append(r)
R = pd.DataFrame(rows)
# 比較できるレースは、全ての方法がそろったレースだけ(人気が無いレースは除く)
skip = [c for c in R.columns if c.startswith('skip_')]
R = R[R[skip].isna().all(axis=1)] if skip else R
R = R.reset_index(drop=True)
R.to_csv(a.out + '_per_race.csv', index=False, encoding='utf-8-sig')
MET = {'sp': ('Spearman', 'mean', 1), 'nd': ('NDCG@3', 'mean', 1), 't3': ('上位3頭の3着内数', 'mean', 1), 'w1': ('1位の勝率', 'mean', 1),
       'pl': ('PL', 'sum', -1), 'll': ('3着内LL', 'sum', -1)}
out = {'pred': a.pred, 'filter': a.filter, 'years': a.years, 'races': int(len(R)), 'horses': int(R['n'].sum()),
       'psum_maxdev': {m: float((R['psum_' + m] - 1).abs().max()) for m in methods}, 'prob_races': {m: int(R['pl_' + m].notna().sum()) for m in methods}, 'level': {}, 'diff': {}, 'year_diff': {}}
for m in methods:
    out['level'][m] = {MET[k][0]: float(getattr(R[k + '_' + m], MET[k][1])()) for k in MET}
    out['level'][m].update({'PL平均': float(R['pl_' + m].mean()), '3着内LL平均': float(R['ll_' + m].mean())})
rng = np.random.default_rng(a.seed); n = len(R)
idx = [rng.integers(0, n, n) for _ in range(a.boot)]
for c in cands:
    if c == a.base: continue
    res = {}
    for k, (nm, agg, sgn) in MET.items():
        dd = (R[k + '_' + c] - R[k + '_' + a.base]).values
        f = np.nanmean if agg == 'mean' else np.nansum
        bs = np.array([f(dd[i]) for i in idx])
        ok = ~np.isnan(dd)
        res[nm] = {'差': float(f(dd)), 'レース数': int(ok.sum()), '差のレース平均': float(np.nanmean(dd)), '95%下': float(np.percentile(bs, 2.5)), '95%上': float(np.percentile(bs, 97.5)),
                   '改善割合': float(np.mean(sgn * bs > 0))}
    out['diff'][f'{c}−{a.base}'] = res
    out['year_diff'][f'{c}−{a.base}'] = {int(y): {'Spearman差': float((g['sp_' + c] - g['sp_' + a.base]).mean()), 'PL差': float((g['pl_' + c] - g['pl_' + a.base]).sum()),
                                                 '3着内LL差': float((g['ll_' + c] - g['ll_' + a.base]).sum()), 'races': int(len(g))} for y, g in R.groupby('year')}
json.dump(out, open(a.out + '.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
