"""ブラッシュアップの前進検証(README 9章の事前登録どおり)。
python3 -I scripts/forward.py --ai <models/ai_index>            → out/fwd/
- 順位の候補 B0・K1・K2 を、Y=2022〜2025 について Y−1 年までで学習して Y を予測する(2022 は 2023 の較正用)。
- 較正の候補 A0〜A4 を、Y−1 年の予測で係数を決めて Y に当てる。
- 指標は順位(Spearman・NDCG@3・1位の勝率)と確率(上位3着 PL・3着内LL・勝率LL)を必ず並べる。
"""
import os, sys, json, argparse, time
import numpy as np, pandas as pd
import lightgbm as lgb
from scipy.optimize import minimize, minimize_scalar
from scipy.stats import spearmanr

ap = argparse.ArgumentParser(); ap.add_argument('--ai', required=True)
ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '../out/fwd/'))
ap.add_argument('--exp', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '../out/exp/'))
args = ap.parse_args()
AI = os.path.abspath(args.ai) + '/'; OUT = os.path.abspath(args.out) + '/'; EXP = os.path.abspath(args.exp) + '/'
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, AI + 'scripts')
from features import FEATS, FEATS_V2, FEATS_PED
from train_eval import PARAMS
from common import softmax_by_race, harville_top3, pl_top3_nll, logloss

FE = FEATS + FEATS_V2 + FEATS_PED
MONO_UP = ['jk_rate', 'jk_rate_z', 'jk_rate_rk', 'tr_rate', 'top3rate', 'top3rate_z', 'top3rate_rk']
B = 2000
POP_BANDS = [0, 1, 3, 6, 9, 99]


def load():
    f = pd.read_csv(AI + os.environ.get('AIX_FEATURES', 'data/features.csv'), dtype={'race_key': str, 'horse_id': str}, low_memory=False)
    f = f[f['class'] != '新馬'].copy()
    f['place'] = f['place'].astype('category')
    f['odds'] = pd.to_numeric(f['単勝オッズ'], errors='coerce')
    f['pop'] = pd.to_numeric(f['人気'], errors='coerce')
    return f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)


def params(cand):
    p = dict(PARAMS); p.update(objective='regression', metric='l2')
    if cand == 'K1':
        p['monotone_constraints'] = [1 if c in MONO_UP else 0 for c in FE]
        p['monotone_constraints_method'] = 'basic'
    return p


def weights(df, cand, ymax):
    if cand == 'K2':
        return (0.8 ** (ymax - df['season'])).values
    return None


def fit(df, cand, rounds=None, valid=None, ymax=None):
    p = params(cand)
    ds = lgb.Dataset(df[FE], df['y_reg'], weight=weights(df, cand, ymax), categorical_feature=['place'])
    if valid is not None:
        vs = lgb.Dataset(valid[FE], valid['y_reg'], weight=weights(valid, cand, ymax), reference=ds)
        m = lgb.train(p, ds, 2000, valid_sets=[vs], callbacks=[lgb.early_stopping(100, verbose=False)])
        return m.best_iteration
    return lgb.train(p, ds, rounds)


# ---- 較正 ----
def harville_disc(p, rk, lam):
    """割り引いた Harville: 2着・3着は p^lam に比例。lam=1 で Harville。"""
    out = np.zeros(len(p)); p = np.asarray(p, float)
    for idx in pd.Series(np.arange(len(p))).groupby(np.asarray(rk)).indices.values():
        q = p[idx]; w = q ** lam; n = len(q)
        r = q.copy()
        W = w.sum()
        for j in range(n):
            d1 = W - w[j]
            if d1 <= 1e-15:
                continue
            p2 = w / d1; p2[j] = 0
            r += q[j] * p2
            for k in range(n):
                if k == j or p2[k] == 0:
                    continue
                d2 = d1 - w[k]
                if d2 <= 1e-15:
                    continue
                p3 = w / d2; p3[j] = 0; p3[k] = 0
                r += q[j] * p2[k] * p3
        out[idx] = r
    return out


def ll3(y, q):
    return logloss(y, q).sum()


class Cal:
    """各較正の係数を前の年で決め、当てる。"""
    def __init__(self, kind):
        self.kind = kind

    def fit(self, s, rk, fin, y, n):
        k = self.kind
        pl = lambda a: pl_top3_nll(softmax_by_race(a * s, rk), rk, fin)
        self.a = minimize_scalar(pl, bounds=(0.01, 20), method='bounded').x
        if k == 'A1':
            f = lambda a: ll3(y, harville_top3(softmax_by_race(a * s, rk), rk))
            self.a = minimize_scalar(f, bounds=(0.01, 20), method='bounded', options={'xatol': 1e-3}).x
        elif k == 'A2':
            f = lambda th: pl_top3_nll(softmax_by_race(th[0] * (n / 12) ** th[1] * s, rk), rk, fin)
            self.th = minimize(f, [self.a, 0.0], method='Nelder-Mead', options={'xatol': 1e-3, 'fatol': 1e-3}).x
        elif k == 'A3':
            p = softmax_by_race(self.a * s, rk)
            f = lambda lam: ll3(y, harville_disc(p, rk, lam))
            self.lam = minimize_scalar(f, bounds=(0.3, 1.5), method='bounded', options={'xatol': 1e-3}).x
        elif k == 'A4':
            q0 = np.clip(harville_top3(softmax_by_race(self.a * s, rk), rk), 1e-6, 1 - 1e-6)
            X = np.c_[np.ones(len(q0)), np.log(q0 / (1 - q0)), np.log(n)]
            f = lambda c: ll3(y, 1 / (1 + np.exp(-X @ c)))
            self.c = minimize(f, [0, 1, 0], method='Nelder-Mead', options={'xatol': 1e-4, 'fatol': 1e-4, 'maxiter': 2000}).x
        return self

    def apply(self, s, rk, n):
        k = self.kind
        if k == 'A2':
            p = softmax_by_race(self.th[0] * (n / 12) ** self.th[1] * s, rk)
        else:
            p = softmax_by_race(self.a * s, rk)
        if k == 'A3':
            q = harville_disc(p, rk, self.lam)
        elif k == 'A4':
            q0 = np.clip(harville_top3(p, rk), 1e-6, 1 - 1e-6)
            X = np.c_[np.ones(len(q0)), np.log(q0 / (1 - q0)), np.log(n)]
            q = 1 / (1 + np.exp(-X @ self.c))
        else:
            q = harville_top3(p, rk)
        return p, q

    def coef(self):
        return {k: (v.tolist() if isinstance(v, np.ndarray) else float(v)) for k, v in self.__dict__.items() if k != 'kind'}


# ---- 指標(レースごと)----
def per_race(d, s, p, q):
    x = d[['race_key', 'fin', 'y_top3', 'win', 'turf', 'season', 'pop']].copy(); x['s'] = s; x['p'] = p; x['q'] = q
    x['band'] = pd.cut(x['pop'], POP_BANDS)
    rows = []
    for rk, g in x.groupby('race_key', sort=False):
        fin = g['fin'].fillna(len(g)).values; sc = g['s'].values
        o = np.argsort(-sc, kind='stable')
        gain = np.where(fin[o] == 1, 7, np.where(fin[o] == 2, 3, np.where(fin[o] == 3, 1, 0)))
        nd = (gain[:3] / np.log2(np.arange(2, 5))).sum() / (7 + 3 / np.log2(3) + 1 / 2)
        pl = pl_top3_nll(g['p'].values, np.zeros(len(g)), g['fin'].values)
        conc = tot = 0.0
        for _, b in g.groupby('band', observed=True):
            pos = b.loc[b['y_top3'] == 1, 's'].values; neg = b.loc[b['y_top3'] == 0, 's'].values
            if len(pos) and len(neg):
                cmp = pos[:, None] - neg[None, :]
                conc += (cmp > 0).sum() + 0.5 * (cmp == 0).sum(); tot += cmp.size
        rows.append({'race_key': rk, 'season': g['season'].iloc[0], 'turf': g['turf'].iloc[0],
                     'sp': spearmanr(sc, -fin).statistic if len(g) > 2 else np.nan, 'ndcg': nd, 'w1': float(fin[o[0]] == 1),
                     'pl': pl, 'll3': logloss(g['y_top3'].values, g['q'].values).sum(), 'llw': logloss(g['win'].values, g['p'].values).sum(),
                     'pair_conc': conc, 'pair_tot': tot})
    return pd.DataFrame(rows).set_index('race_key')


def summarize(r):
    return {'races': len(r), 'Spearman': r['sp'].mean(), 'NDCG@3': r['ndcg'].mean(), '1位の勝率': r['w1'].mean(),
            '上位3着PL(合計)': r['pl'].sum(), '3着内LL(合計)': r['ll3'].sum(), '勝率LL(合計)': r['llw'].sum(),
            '同レース同人気帯ペアAUC': r['pair_conc'].sum() / max(r['pair_tot'].sum(), 1)}


def diff(rc, rb, col, how, rng):
    dd = (rc[col] - rb[col]).dropna()
    stat = (lambda v: v.mean()) if how == 'mean' else (lambda v: v.sum())
    bs = [stat(dd.values[rng.integers(0, len(dd), len(dd))]) for _ in range(B)]
    by = dd.groupby(rc.loc[dd.index, 'season']).agg('mean' if how == 'mean' else 'sum')
    return {'diff': float(stat(dd.values)), 'lo': float(np.percentile(bs, 2.5)), 'hi': float(np.percentile(bs, 97.5)),
            'years': {int(k): round(float(v), 5) for k, v in by.items()}}


def pair_auc_diff(rc, rb, rng):
    c = rc['pair_conc'] - rb['pair_conc']; t = rb['pair_tot']
    v = c.sum() / t.sum()
    idx = np.arange(len(c)); bs = []
    for _ in range(B):
        i = rng.integers(0, len(c), len(c)); bs.append(c.values[i].sum() / t.values[i].sum())
    return {'diff': float(v), 'lo': float(np.percentile(bs, 2.5)), 'hi': float(np.percentile(bs, 97.5))}


if __name__ == '__main__':
    t0 = time.time()
    f = load()
    has_odds = f.groupby('race_key')['odds'].transform(lambda x: x.notna().all())
    # 学習回数(3.1 と同じ手順、重み・制約込み)
    its = {}
    for c in ['B0', 'K1', 'K2']:
        its[c] = fit(f[f['season'] <= 2021], c, valid=f[f['season'] == 2022], ymax=2022)
        print('rounds', c, its[c], round(time.time() - t0), flush=True)
    # 予測: Y=2022〜2025 を Y−1 年までで学習
    preds = {}
    for c in ['B0', 'K1', 'K2']:
        for Y in range(2022, 2026):
            tr = f[f['season'] <= Y - 1]; te = f[(f['season'] == Y) & has_odds]
            m = fit(tr, c, rounds=its[c], ymax=Y - 1)
            preds[(c, Y)] = pd.Series(m.predict(te[FE]), index=te.index)
        print('pred', c, round(time.time() - t0), flush=True)
    pd.DataFrame({f'{c}_{Y}': v for (c, Y), v in preds.items()}).to_csv(OUT + 'preds.csv.gz', compression='gzip')
    rng = np.random.default_rng(0)
    res = {'rounds': its}
    # ---- A: 較正(B0 のスコアで比べる)----
    def run_cal(c, kind):
        rows, coefs = [], {}
        for Y in range(2023, 2026):
            prv = f.loc[preds[(c, Y - 1)].index]; cur = f.loc[preds[(c, Y)].index]
            cal = Cal(kind).fit(preds[(c, Y - 1)].values, prv['race_key'].values, prv['fin'].values, prv['y_top3'].values, prv['n'].values.astype(float))
            p, q = cal.apply(preds[(c, Y)].values, cur['race_key'].values, cur['n'].values.astype(float))
            rows.append(per_race(cur, preds[(c, Y)].values, p, q)); coefs[Y] = cal.coef()
        return pd.concat(rows), coefs
    R = {}
    for kind in ['A0', 'A1', 'A2', 'A3', 'A4']:
        R[kind], co = run_cal('B0', kind)
        res[f'B0/{kind} 係数'] = co
        res[f'B0/{kind}'] = summarize(R[kind])
        print(kind, res[f'B0/{kind}'], co, round(time.time() - t0), flush=True)
    # 市場(参考)
    mk = []
    for Y in range(2023, 2026):
        cur = f.loc[preds[('B0', Y)].index]
        inv = 1 / cur['odds']; pm = (inv / inv.groupby(cur['race_key']).transform('sum')).values
        mk.append(per_race(cur, -cur['odds'].values, pm, harville_top3(pm, cur['race_key'].values)))
    res['市場(参考、確定オッズ)'] = summarize(pd.concat(mk))
    passA = {}
    for kind in ['A1', 'A2', 'A3', 'A4']:
        d3 = diff(R[kind], R['A0'], 'll3', 'sum', rng); dp = diff(R[kind], R['A0'], 'pl', 'sum', rng)
        ok = d3['diff'] < 0 and d3['hi'] < 0 and sum(v < 0 for v in d3['years'].values()) >= 2 and dp['diff'] <= 0
        res[f'{kind} vs A0'] = {'3着内LL': d3, 'PL': dp, 'pass': ok}; passA[kind] = ok
        print(kind, 'vs A0', res[f'{kind} vs A0'], flush=True)
    okA = [k for k in passA if passA[k]]
    chosenA = min(okA, key=lambda k: res[f'B0/{k}']['3着内LL(合計)']) if okA else 'A0'
    res['較正の選択'] = chosenA
    # ---- B: 順位 ----
    RB = {}
    for c in ['B0', 'K1', 'K2']:
        RB[c], co = run_cal(c, chosenA)
        res[f'{c}/{chosenA}'] = summarize(RB[c]); res[f'{c}/{chosenA} 係数'] = co
        print(c, res[f'{c}/{chosenA}'], flush=True)
    passB = {}
    for c in ['K1', 'K2']:
        ds = diff(RB[c], RB['B0'], 'sp', 'mean', rng); dpair = pair_auc_diff(RB[c], RB['B0'], rng); d3 = diff(RB[c], RB['B0'], 'll3', 'sum', rng)
        ok = ds['diff'] > 0 and ds['lo'] > 0 and sum(v > 0 for v in ds['years'].values()) >= 2 and dpair['diff'] >= -0.005 and d3['diff'] <= 0
        res[f'{c} vs B0'] = {'Spearman': ds, '同レース同人気帯ペアAUC': dpair, '3着内LL': d3, 'NDCG@3差': float((RB[c]['ndcg'] - RB['B0']['ndcg']).mean()),
                            'PL差': float(RB[c]['pl'].sum() - RB['B0']['pl'].sum()), 'pass': ok}
        passB[c] = ok
        print(c, 'vs B0', res[f'{c} vs B0'], flush=True)
    okB = [c for c in passB if passB[c]]
    if len(okB) == 2:
        res['注'] = '両方通った場合の合わせたものの確認は未実装。統括室に報告して、事前登録どおりに追加で行う'
    res['順位の選択'] = max(okB, key=lambda c: res[f'{c} vs B0']['Spearman']['diff']) if okB else 'B0'
    json.dump(res, open(OUT + 'forward_result.json', 'w'), ensure_ascii=False, indent=1, default=float)
    print('chosen', res['較正の選択'], res['順位の選択'], round(time.time() - t0), 's')
