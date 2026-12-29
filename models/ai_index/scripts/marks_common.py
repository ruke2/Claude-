"""印のモデルの指標(README 13章)。2歳版・古馬版で共通に使う。"""
import numpy as np
import pandas as pd

CANDS = ['A0', 'A1', 'A2', 'A3', 'A4']


def harville_top3_race(p):
    """1レースの勝率 p から Harville の3着内確率(厳密計算)。"""
    n = len(p); q = np.zeros(n)
    for i in range(n):
        q[i] += p[i]
        for j in range(n):
            if j == i: continue
            pj = p[j]; d1 = 1 - pj
            q[i] += pj * p[i] / d1
            for k in range(n):
                if k == i or k == j: continue
                pk = p[k]; d2 = 1 - pj - pk
                if d2 <= 0: continue
                q[i] += pj * pk / d1 * p[i] / d2
    return q


def add_a1_a4(d, a):
    """A1(Harville)と A4(順位の平均)を足す。d は 1行1頭、列 race_key・馬番・s_A0・s_A2・s_A3。"""
    d = d.copy()
    q = np.zeros(len(d))
    for rk, idx in d.groupby('race_key').indices.items():
        z = a * d['s_A0'].values[idx]; z = np.exp(z - z.max()); p = z / z.sum()
        q[idx] = harville_top3_race(p)
    d['s_A1'] = q
    g = d.groupby('race_key')
    rk = sum(g[f's_{c}'].rank(ascending=False, method='average') for c in ['A0', 'A1', 'A2', 'A3']) / 4
    r0 = g['s_A0'].rank(ascending=False, method='first')
    d['s_A4'] = -(rk + r0 * 1e-6)  # 大きいほど良い形にそろえる。同点は A0 の順位
    return d


def marks_order(d, col):
    """レース内の印の順(1から)。点数の降順、同点は馬番の小さい方。"""
    o = d.sort_values(['race_key', col, '馬番'], ascending=[True, False, True])
    return o.groupby('race_key').cumcount().add(1).reindex(d.index)


def race_metrics(d, col):
    """レースごとの M4・M5・M6・◎勝・◎複・○▲複(2頭の和と頭数)・NDCG@3。fin は着順(中止は欠損)。"""
    d = d.assign(ord=marks_order(d, col), top3=(d['fin'] <= 3).astype(int), win=(d['fin'] == 1).astype(int))
    rel = np.where(d['fin'] == 1, 3, np.where(d['fin'] == 2, 2, np.where(d['fin'] == 3, 1, 0)))
    d['gain'] = 2.0 ** rel - 1
    out = []
    ideal = 7 + 3 / np.log2(3) + 1 / 2
    for rk, g in d.groupby('race_key', sort=True):
        r = {'race_key': rk}
        for m in (4, 5, 6):
            r[f'M{m}'] = min(int(g.loc[g['ord'] <= m, 'top3'].sum()), 3) / 3
        top = g[g['ord'] == 1]
        r['honmei_win'] = int(top['win'].sum()); r['honmei_top3'] = int(top['top3'].sum())
        r['taikou_top3'] = int(g.loc[g['ord'].isin([2, 3]), 'top3'].sum())
        gg = g.sort_values('ord').head(3)
        r['NDCG3'] = float((gg['gain'].values / np.log2(np.arange(2, 2 + len(gg)))).sum() / ideal)
        out.append(r)
    return pd.DataFrame(out).set_index('race_key')


def summarize(rm):
    return {'レース数': len(rm), 'M5': rm['M5'].mean(), 'M4': rm['M4'].mean(), 'M6': rm['M6'].mean(),
            '◎勝率': rm['honmei_win'].mean(), '◎複勝率': rm['honmei_top3'].mean(), '○▲複勝率': rm['taikou_top3'].sum() / (2 * len(rm)),
            'NDCG@3': rm['NDCG3'].mean()}


def boot_share(diff):
    """README 13.4 のブートストラップ。diff は race_key で並べた Series。"""
    d = diff.sort_index().values; n = len(d)
    rng = np.random.default_rng(0)
    m = np.array([d[rng.integers(0, n, n)].mean() for _ in range(2000)])
    return float((m > 0).mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))
