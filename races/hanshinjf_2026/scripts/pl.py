"""Plackett-Luce(上位3着の順序)と Harville の3着内確率。
s = c·log p + Σ β_k·z_k、z は学習年の行だけで標準化(欠損は学習年の平均で補完 → 0)。
目的関数 = 学習年の PL 負対数尤度の合計 + λ·Σβ²(λ=5、c には罰則なし)。
"""
import itertools
import numpy as np
from scipy.optimize import minimize

LAM = 5.0
TOPK = 3


class Std:
    def __init__(self, X):
        self.mu = np.nanmean(X, 0)
        sd = np.nanstd(X, 0)
        self.sd = np.where(sd > 0, sd, 1.0)

    def __call__(self, X):
        Z = (X - self.mu) / self.sd
        return np.where(np.isnan(Z), 0.0, Z)


def race_nll(s, order):
    """s: そのレースの全馬のスコア、order: 1〜3着の行位置。PL 負対数尤度とスコア勾配"""
    rem = np.ones(len(s), bool)
    nll, g = 0.0, np.zeros(len(s))
    for i in order[:TOPK]:
        m = s[rem].max()
        e = np.exp(s - m) * rem
        Zs = e.sum()
        pi = e / Zs
        nll += -(s[i] - m - np.log(Zs))
        g += pi
        g[i] -= 1
        rem[i] = False
    return nll, g


def fit(races, nfeat, lam=LAM, c_fixed=None):
    """races: list of (logp, Z, order)。返り値 (c, beta)"""
    def obj(th):
        c = c_fixed if c_fixed is not None else th[0]
        b = th[1:] if c_fixed is None else th
        tot, gc, gb = 0.0, 0.0, np.zeros(nfeat)
        for lp, Z, od in races:
            s = c * lp + (Z @ b if nfeat else 0)
            v, g = race_nll(s, od)
            tot += v
            gc += g @ lp
            if nfeat:
                gb += Z.T @ g
        tot += lam * (b ** 2).sum()
        gb += 2 * lam * b
        return tot, (np.r_[gc, gb] if c_fixed is None else gb)
    if c_fixed is not None and nfeat == 0:
        return c_fixed, np.zeros(0)
    x0 = np.r_[1.0, np.zeros(nfeat)] if c_fixed is None else np.zeros(nfeat)
    r = minimize(obj, x0, jac=True, method='L-BFGS-B', options={'maxiter': 5000, 'gtol': 1e-8})
    assert r.success, r.message
    if c_fixed is None:
        return float(r.x[0]), r.x[1:]
    return c_fixed, r.x


def softmax(s):
    e = np.exp(s - s.max())
    return e / e.sum()


def harville_top3(w):
    """勝率 w から Harville 式で3着内確率(厳密計算)"""
    n = len(w)
    q = w.copy()
    for i in range(n):
        for j in range(n):
            if j == i:
                continue
            pij = w[j] * w[i] / (1 - w[j])  # j 1着、i 2着
            q[i] += pij
            for k in range(n):
                if k in (i, j):
                    continue
                q[i] += w[k] * w[j] / (1 - w[k]) * w[i] / (1 - w[k] - w[j])  # k 1着、j 2着、i 3着
    return q


def harville_top3_fast(w):
    n = len(w)
    q = w.copy()
    W1 = w[:, None]
    # 2着: Σ_j≠i w_j w_i/(1−w_j)
    a = w / (1 - w)
    q += w * (a.sum() - a)
    # 3着: Σ_{k≠j, k,j≠i} w_k w_j/(1−w_k) · w_i/(1−w_k−w_j)
    M = W1 * w[None, :] / (1 - W1)  # M[k,j]
    np.fill_diagonal(M, 0)
    D = 1 - W1 - w[None, :]
    np.fill_diagonal(D, 1)
    for i in range(n):
        Mi = M.copy()
        Mi[i, :] = 0
        Mi[:, i] = 0
        q[i] += w[i] * (Mi / D).sum()
    return q


def top3_ll(q, y):
    q = np.clip(q, 1e-12, 1 - 1e-12)
    return float(-(y * np.log(q) + (1 - y) * np.log(1 - q)).sum())


if __name__ == '__main__':
    rng = np.random.default_rng(1)
    w = rng.dirichlet(np.ones(7))
    q1, q2 = harville_top3(w), harville_top3_fast(w)
    # 全順列での確認
    q3 = np.zeros(7)
    for perm in itertools.permutations(range(7), 3):
        a, b, c = perm
        q3[list(perm)] += w[a] * w[b] / (1 - w[a]) * w[c] / (1 - w[a] - w[b])
    assert np.allclose(q1, q2) and np.allclose(q1, q3) and np.isclose(q1.sum(), 3)
    print('Harville 検算 OK', q1.sum())
