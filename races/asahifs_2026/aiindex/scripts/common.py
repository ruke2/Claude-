"""確率の変換・評価の共通部品(README 2.5・2.7)。"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar


def softmax_by_race(s, rk):
    s = pd.Series(np.asarray(s, float))
    m = s.groupby(rk).transform('max')
    e = np.exp(s - m)
    return (e / e.groupby(rk).transform('sum')).values


def harville_top3(p, rk):
    """勝率から Harville 式で3着内確率。レースごとに O(n^3)。"""
    out = np.zeros(len(p))
    p = np.asarray(p, float)
    for idx in pd.Series(np.arange(len(p))).groupby(np.asarray(rk)).indices.values():
        q = p[idx]
        n = len(q)
        r = q.copy()
        for j in range(n):
            d1 = 1 - q[j]
            if d1 <= 1e-12:
                continue
            m = np.ones(n, bool); m[j] = False
            r[m] += q[j] * q[m] / d1  # 2着
            for k in range(n):
                if k == j:
                    continue
                d2 = 1 - q[j] - q[k]
                if d2 <= 1e-12:
                    continue
                m2 = m.copy(); m2[k] = False
                r[m2] += q[j] * q[k] / d1 * q[m2] / d2  # 3着
        out[idx] = r
    return out


def pl_top3_nll(p, rk, fin):
    """上位3着の Plackett-Luce 負対数尤度(合計)。同着は着順・並び順で順序づける。"""
    df = pd.DataFrame({'p': p, 'rk': rk, 'fin': fin})
    tot = 0.0
    for _, g in df.groupby('rk', sort=False):
        g = g[g['fin'] <= 3].sort_values('fin', kind='stable')
        used = 0.0
        for v in g['p'].values[:3]:
            tot -= np.log(max(v, 1e-12) / max(1 - used, 1e-12))
            used += v
    return tot


def fit_temperature(s, rk, fin):
    f = lambda a: pl_top3_nll(softmax_by_race(a * s, rk), rk, fin)
    r = minimize_scalar(f, bounds=(0.01, 20), method='bounded')
    return r.x


def fit_combo(lp_ai, lp_mk, rk, fin, use_ai=True):
    """勝率 ∝ exp(α·log AI + β·log 市場)。use_ai=False なら β のみ。"""
    def f(th):
        s = (th[0] * lp_ai if use_ai else 0) + th[-1] * lp_mk
        return pl_top3_nll(softmax_by_race(s, rk), rk, fin)
    x0 = [0.3, 1.0] if use_ai else [1.0]
    r = minimize(f, x0, method='Nelder-Mead', options={'xatol': 1e-4, 'fatol': 1e-4})
    return r.x


def logloss(y, q):
    q = np.clip(q, 1e-6, 1 - 1e-6)
    return -(y * np.log(q) + (1 - y) * np.log(1 - q))
