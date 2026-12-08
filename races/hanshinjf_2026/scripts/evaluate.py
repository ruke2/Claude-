"""事前登録(README)の候補 B1〜B5・B7・B8・B9 と M0(人気だけ、c 学習)、c=1(市場そのまま)の評価と採用ルール (a)〜(e)。
python3 -I scripts/evaluate.py(先に scripts/features.py を実行)。出力は out/ の CSV。
"""
import os
import sys
import numpy as np
import pandas as pd
from scipy.stats import spearmanr, pearsonr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import BLOCKS, ALL_FEATS  # noqa: E402
from pl import Std, fit, race_nll, softmax, harville_top3_fast, top3_ll  # noqa: E402

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
SEL = list(range(2006, 2020))
CON = list(range(2020, 2026))
YEARS = SEL + CON
CANDS = ['M0', 'B1', 'B2', 'B3', 'B4', 'B5', 'B7', 'B8', 'B9']
NBOOT = 20000

d = pd.read_csv(R + 'out/hjf_features_2006_2025.csv', encoding='utf-8-sig')
d = d.sort_values(['年', '馬番']).reset_index(drop=True)
RACE = {y: g for y, g in d.groupby('年')}


def race_arrays(y, feats, std):
    g = RACE[y]
    lp = np.log(g['市場確率'].values)
    Z = std(g[feats].values.astype(float)) if feats else np.zeros((len(g), 0))
    fin = g['着順'].values
    order = [int(np.where(fin == k)[0][0]) for k in (1, 2, 3)]
    assert all((fin == k).sum() == 1 for k in (1, 2, 3))
    return lp, Z, order


def train(feats, years, c_fixed=None):
    X = d[d['年'].isin(years)][feats].values.astype(float) if feats else np.zeros((1, 0))
    std = Std(X) if feats else (lambda A: np.zeros((len(A), 0)))
    races = [race_arrays(y, feats, std) for y in years]
    c, b = fit(races, len(feats), c_fixed=c_fixed)
    return c, b, std


def predict(y, feats, c, b, std):
    lp, Z, order = race_arrays(y, feats, std)
    nono = Z @ b if len(feats) else np.zeros(len(lp))
    s = c * lp + nono
    w = softmax(s)
    q = harville_top3_fast(w)
    assert np.isclose(w.sum(), 1) and np.isclose(q.sum(), 3)
    g = RACE[y]
    yv = (g['着順'].values <= 3).astype(float)
    pl, _ = race_nll(s, order)
    top8 = np.argsort(-q)[:8]
    pop = g['人気'].values
    rho = spearmanr(np.argsort(np.argsort(-w)) + 1, pop)[0]
    m8 = np.argsort(pop)[:8]  # 1〜8番人気(同じ人気は無い、J-05)
    lp8, n8 = lp[m8], nono[m8]
    adj = float(np.mean(c * (lp8[:-1] - lp8[1:])))
    rows = pd.DataFrame({'年': y, '馬番': g['馬番'].values, '馬名': g['馬名'].values, '人気': pop, '着順': g['着順'].values,
                         '市場確率': g['市場確率'].values, '勝率': w, '3着内確率': q, '非オッズ': nono})
    return dict(年=y, PL=pl, LL3=top3_ll(q, yv), 印8=float(yv[top8].sum()), Spearman=rho,
                非オッズSD=float(np.std(n8)), 隣接差=adj, c=c), rows


def run(name):
    feats = [] if name in ('M0', 'c=1') else BLOCKS[name]
    cf = 1.0 if name == 'c=1' else None
    out, preds = [], []
    for y in SEL:  # 選択期間: 期間内の1年除外
        c, b, std = train(feats, [t for t in SEL if t != y], cf)
        r, p = predict(y, feats, c, b, std)
        out.append({**r, '期間': '選択'}); preds.append(p)
    for y in CON:  # 確認期間: 逐次
        c, b, std = train(feats, list(range(2006, y)), cf)
        r, p = predict(y, feats, c, b, std)
        out.append({**r, '期間': '確認'}); preds.append(p)
    yr = pd.DataFrame(out); yr.insert(0, '候補', name)
    pr = pd.concat(preds); pr.insert(0, '候補', name)
    return yr, pr


def checks():
    # 1) c=1 の PL が市場確率そのものの PL と一致
    for y in YEARS:
        g = RACE[y]
        p = g['市場確率'].values
        fin = g['着順'].values
        i1, i2, i3 = [int(np.where(fin == k)[0][0]) for k in (1, 2, 3)]
        direct = -np.log(p[i1] * p[i2] / (1 - p[i1]) * p[i3] / (1 - p[i1] - p[i2]))
        v, _ = race_nll(np.log(p), [i1, i2, i3])
        assert np.isclose(direct, v), (y, direct, v)
    # 2) 勾配の数値検算(B9、全20年)
    feats = BLOCKS['B9']
    X = d[feats].values.astype(float)
    std = Std(X)
    races = [race_arrays(y, feats, std) for y in YEARS]
    rng = np.random.default_rng(3)
    th = rng.normal(0, 0.3, len(feats) + 1); th[0] = 0.9

    def f(t):
        return sum(race_nll(t[0] * lp + Z @ t[1:], od)[0] for lp, Z, od in races)
    gr = np.zeros_like(th)
    for lp, Z, od in races:
        _, g = race_nll(th[0] * lp + Z @ th[1:], od)
        gr += np.r_[g @ lp, Z.T @ g]
    num = np.array([(f(th + e) - f(th - e)) / 2e-6 for e in np.eye(len(th)) * 1e-6])
    assert np.allclose(gr, num, atol=1e-4), np.abs(gr - num).max()
    print('検算: c=1 の PL = 市場確率の PL(20年一致)、勾配の数値検算 OK')


def boot_neg(diff):
    rng = np.random.default_rng(0)
    idx = rng.integers(0, len(diff), (NBOOT, len(diff)))
    return float((diff[idx].sum(1) < 0).mean())


def main():
    checks()
    allyr, allpr = [], []
    for name in ['c=1'] + CANDS:
        yr, pr = run(name)
        allyr.append(yr); allpr.append(pr)
    yr = pd.concat(allyr, ignore_index=True)
    pr = pd.concat(allpr, ignore_index=True)
    # 勝率合計1・3着内確率合計3の検算(全候補・全年)
    s = pr.groupby(['候補', '年'])[['勝率', '3着内確率']].sum()
    assert np.allclose(s['勝率'], 1) and np.allclose(s['3着内確率'], 3)
    yr.to_csv(R + 'out/eval_by_year.csv', index=False, encoding='utf-8-sig')
    pr.to_csv(R + 'out/eval_predictions.csv', index=False, encoding='utf-8-sig')

    m0 = yr[yr['候補'] == 'M0'].set_index('年')
    rows = []
    for name in ['c=1'] + CANDS:
        t = yr[yr['候補'] == name].set_index('年')
        sel, con = t.loc[SEL], t.loc[CON]
        diff = (t['PL'] - m0['PL']).loc[YEARS].values
        r = dict(候補=name, 特徴量数=0 if name in ('M0', 'c=1') else len(BLOCKS[name]),
                 選択PL=sel['PL'].sum(), 選択LL3=sel['LL3'].sum(), 選択印8=sel['印8'].sum(),
                 確認PL=con['PL'].sum(), 確認LL3=con['LL3'].sum(), 確認印8=con['印8'].sum(),
                 Spearman20=t['Spearman'].mean(), 非オッズSD20=t['非オッズSD'].mean(), 隣接差20=t['隣接差'].mean(),
                 PL差20=diff.sum(), boot負割合=boot_neg(diff) if name != 'M0' else np.nan)
        r['a'] = bool(r['選択PL'] < m0.loc[SEL, 'PL'].sum() and r['選択LL3'] < m0.loc[SEL, 'LL3'].sum()) if name not in ('M0', 'c=1') else None
        r['c_'] = bool(r['確認PL'] < m0.loc[CON, 'PL'].sum())
        r['d'] = bool(r['Spearman20'] <= 0.85 and r['非オッズSD20'] >= r['隣接差20'])
        r['e'] = bool(r['boot負割合'] >= 0.80) if name != 'M0' else None
        rows.append(r)
    sm = pd.DataFrame(rows).rename(columns={'c_': 'c'})
    passa = sm[sm['a'] == True]  # noqa: E712
    if len(passa):
        pick = passa.sort_values('選択PL').iloc[0]['候補']
        prow = sm.set_index('候補').loc[pick]
        ok = bool(prow['c'] and prow['d'] and prow['e'])
        concl = f'(a) を満たす候補: {list(passa["候補"])}。(b) で {pick} を選択。(c){prow["c"]} (d){prow["d"]} (e){prow["e"]} → ' + \
            (f'{pick} が採用ルールを満たす(採用はユーザー承認後)' if ok else 'どの候補も採用ルールを満たさない')
    else:
        pick, concl = None, '(a) を満たす候補なし → どの候補も採用ルールを満たさない'
    sm['(b)選択'] = sm['候補'] == pick
    sm.to_csv(R + 'out/eval_summary.csv', index=False, encoding='utf-8-sig')
    pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
    print(sm.round(3).to_string(index=False))
    print('結論:', concl)

    # 年ごとの PL(候補−M0)
    piv = yr.pivot(index='年', columns='候補', values='PL')
    dif = piv[['c=1'] + CANDS[1:]].sub(piv['M0'], axis=0)
    dif.insert(0, 'M0_PL', piv['M0'])
    dif.to_csv(R + 'out/eval_pl_diff_by_year.csv', encoding='utf-8-sig')
    print(dif.round(3).to_string())

    # 参考: 特徴量と(実際の3着内 − 市場の3着内確率)の相関(20年)
    ref = []
    qm = pr[pr['候補'] == 'c=1'].set_index(['年', '馬番'])['3着内確率']
    dd = d.set_index(['年', '馬番'])
    resid = (dd['着順'] <= 3).astype(float) - qm.loc[dd.index]
    for f in ALL_FEATS:
        x = dd[f]
        ok = x.notna()
        r_, p_ = pearsonr(x[ok], resid[ok])
        ref.append(dict(特徴量=f, n=int(ok.sum()), 相関=r_, p値=p_))
    ref = pd.DataFrame(ref)
    ref.to_csv(R + 'out/ref_corr_resid.csv', index=False, encoding='utf-8-sig')
    print(ref.round(4).to_string(index=False))

    # 参考: 全20年で学習した係数(標準化単位)と c
    co = []
    for name in CANDS:
        feats = [] if name == 'M0' else BLOCKS[name]
        c, b, std = train(feats, YEARS)
        co.append({'候補': name, 'c': c, **dict(zip(feats, b))})
    co = pd.DataFrame(co)
    co.to_csv(R + 'out/coef_all20.csv', index=False, encoding='utf-8-sig')
    print(co.round(3).T.to_string())


if __name__ == '__main__':
    main()
