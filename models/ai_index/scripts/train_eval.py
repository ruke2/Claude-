"""学習と評価(README 2.2〜2.8 の事前登録どおり)。python3 -I scripts/train_eval.py
出力: out/eval_*.csv、out/pred_test.csv、out/model_choice.json
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.metrics import roc_auc_score
from scipy.stats import spearmanr
from features import FEATS, FEATS_PED, FEATS_V2, R
FSET = {'base': FEATS, 'ped': FEATS + FEATS_PED, 'v2': FEATS + FEATS_V2, 'v2ped': FEATS + FEATS_V2 + FEATS_PED}
from common import softmax_by_race, harville_top3, pl_top3_nll, fit_temperature, fit_combo, logloss

OUT = R + os.environ.get('AIX_OUT', 'out/')
os.makedirs(OUT, exist_ok=True)
PARAMS = dict(learning_rate=0.05, num_leaves=31, min_data_in_leaf=100, feature_fraction=0.8, bagging_fraction=0.8,
              bagging_freq=1, lambda_l2=1.0, seed=0, verbose=-1, num_threads=4, deterministic=True, force_row_wise=True)
BANDS = [1, 3, 6, 10, 20, 50, np.inf]
B = 2000


def load():
    f = pd.read_csv(R + os.environ.get('AIX_FEATURES', 'data/features.csv'), dtype={'race_key': str, 'horse_id': str}, low_memory=False)
    f = f[f['class'] != '新馬'].copy()
    f['place'] = f['place'].astype('category')
    f['rel'] = np.where(f['fin'] == 1, 3, np.where(f['fin'] == 2, 2, np.where(f['fin'] == 3, 1, 0)))
    f['odds'] = pd.to_numeric(f['単勝オッズ'], errors='coerce')
    f['fodds_lo'] = pd.to_numeric(f['複勝オッズ'].astype(str).str.split('-').str[0], errors='coerce')
    return f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)


def train(df, obj, rounds=None, valid=None, feats=FEATS):
    p = dict(PARAMS)
    X = df[feats]
    if obj in ('binary', 'regression'):
        lab = 'y_top3' if obj == 'binary' else 'y_reg'
        p.update(objective=obj, metric='binary_logloss' if obj == 'binary' else 'l2')
        ds = lgb.Dataset(X, df[lab], categorical_feature=['place'])
        vs = lgb.Dataset(valid[feats], valid[lab], reference=ds) if valid is not None else None
    else:
        p.update(objective='lambdarank', metric='ndcg', ndcg_eval_at=[3], label_gain=[0, 1, 3, 7])
        ds = lgb.Dataset(X, df['rel'], group=df.groupby('race_key', sort=False).size().values, categorical_feature=['place'])
        vs = lgb.Dataset(valid[feats], valid['rel'], group=valid.groupby('race_key', sort=False).size().values, reference=ds) if valid is not None else None
    if valid is not None:
        m = lgb.train(p, ds, 2000, valid_sets=[vs], callbacks=[lgb.early_stopping(100, verbose=False)])
        return m, m.best_iteration
    return lgb.train(p, ds, rounds), rounds


def score(m, df, feats=FEATS):
    return m.predict(df[feats], raw_score=True)  # binary は logit、lambdarank は生のスコア、regression は予測値


def rank_metrics(d, col):
    """スコア(大きいほど良い)と着順の一致。README 2.9 の主指標。"""
    sp, nd, w1, t1, f1, t3 = [], [], [], [], [], []
    ideal = 7 + 3 / np.log2(3) + 1 / 2
    for _, g in d.groupby('race_key', sort=False):
        fin = g['fin'].fillna(len(g)).values  # 中止は最下位扱い
        sc = g[col].values
        if len(g) > 2:
            sp.append(spearmanr(sc, -fin).statistic)
        o = np.argsort(-sc, kind='stable')
        gain = np.where(fin[o] == 1, 7, np.where(fin[o] == 2, 3, np.where(fin[o] == 3, 1, 0)))
        nd.append((gain[:3] / np.log2(np.arange(2, 5))).sum() / ideal)
        w1.append(fin[o[0]] == 1); t1.append(fin[o[0]] <= 3); f1.append(fin[o[0]]); t3.append((fin[o[:3]] <= 3).sum())
    return {'Spearman': np.nanmean(sp), 'NDCG@3': np.mean(nd), '1位の勝率': np.mean(w1), '1位の3着内率': np.mean(t1),
            '1位の平均着順': np.mean(f1), '上位3頭の3着内数': np.mean(t3)}


def market(df):
    inv = 1 / df['odds']
    return (inv / inv.groupby(df['race_key']).transform('sum')).values


def race_boot_idx(rk, rng):
    races = pd.unique(rk)
    pos = pd.Series(np.arange(len(rk))).groupby(np.asarray(rk)).indices
    pick = rng.choice(races, len(races), replace=True)
    return np.concatenate([pos[r] for r in pick])


def band_stats(d, col):
    """帯ごとの AUC と上位半分−下位半分の3着内率差、まとめ値。"""
    rows = []
    for lo, hi in zip(BANDS[:-1], BANDS[1:]):
        b = d[(d['odds'] >= lo) & (d['odds'] < hi)]
        y = b['y_top3'].values
        npos, nneg = y.sum(), len(y) - y.sum()
        auc = roc_auc_score(y, b[col]) if npos and nneg else np.nan
        aucm = roc_auc_score(y, b['q_mk']) if npos and nneg else np.nan
        r = b[col].rank(method='first')
        top = r > len(b) / 2
        diff = y[top.values].mean() - y[~top.values].mean() if len(b) >= 2 else np.nan
        rows.append({'帯': f'[{lo},{hi})', '頭数': len(b), '3着内': int(npos), 'pairs': npos * nneg, 'AUC_AI': auc, 'AUC_市場': aucm, '上位半分−下位半分': diff})
    t = pd.DataFrame(rows)
    ok = t['pairs'] > 0
    pooled_auc = np.average(t.loc[ok, 'AUC_AI'], weights=t.loc[ok, 'pairs'])
    pooled_diff = np.average(t.loc[ok, '上位半分−下位半分'], weights=t.loc[ok, '頭数'])
    pooled_aucm = np.average(t.loc[ok, 'AUC_市場'], weights=t.loc[ok, 'pairs'])
    return t, pooled_auc, pooled_diff, pooled_aucm


def roi_table(d, rng):
    d = d.copy()
    d['ev_win'] = d['p_ai'] * d['odds']
    d['ev_place'] = d['q_ai'] * d['fodds_lo']
    d['edge'] = d['p_ai'] - d['p_mk']
    d['ai_rank'] = d.groupby('race_key')['p_ai'].rank(ascending=False, method='first')
    d['pop_rank'] = d.groupby('race_key')['odds'].rank(method='first')
    strat = {
        'オッズのみ: 1番人気 単勝': (d['pop_rank'] == 1, '単勝払戻'),
        'オッズのみ: 全馬 単勝': (d['odds'].notna(), '単勝払戻'),
        'オッズのみ: 全馬 複勝': (d['fodds_lo'].notna(), '複勝払戻'),
        'AI1位 単勝': (d['ai_rank'] == 1, '単勝払戻'),
        'AI1位 複勝': (d['ai_rank'] == 1, '複勝払戻'),
        '単勝 期待値1.0以上': (d['ev_win'] >= 1.0, '単勝払戻'),
        '単勝 期待値1.2以上': (d['ev_win'] >= 1.2, '単勝払戻'),
        '単勝 エッジ0.05以上': (d['edge'] >= 0.05, '単勝払戻'),
        '複勝 期待値1.0以上': (d['ev_place'] >= 1.0, '複勝払戻'),
    }
    rows = []
    rk = d['race_key'].values
    for name, (mask, pay) in strat.items():
        mask = mask.fillna(False).values if hasattr(mask, 'fillna') else mask
        x = d[mask]
        n = len(x); ret = x[pay].sum(); hit = (x[pay] > 0).sum()
        bs = []
        if n:
            sub = pd.DataFrame({'rk': x['race_key'].values, 'pay': x[pay].values})
            agg = sub.groupby('rk').agg(n=('pay', 'size'), r=('pay', 'sum'))
            for _ in range(B):
                i = rng.integers(0, len(agg), len(agg))
                bs.append(agg['r'].values[i].sum() / (100 * agg['n'].values[i].sum()))
        rows.append({'買い方': name, '点数': n, 'レース数': x['race_key'].nunique(), '的中': int(hit), '回収率': ret / (100 * n) if n else np.nan,
                     '95%下限': np.percentile(bs, 2.5) if bs else np.nan, '95%上限': np.percentile(bs, 97.5) if bs else np.nan})
    return pd.DataFrame(rows)


def evaluate(d, label, rng, with_boot=True):
    """d: p_ai, q_ai, p_mk, q_mk, p_cb, q_cb, p_mo, q_mo を持つ評価期間の行。"""
    res = {'対象': label, 'レース数': d['race_key'].nunique(), '頭数': len(d)}
    y = d['y_top3'].values
    for k, nm in [('ai', 'AI'), ('mk', '市場'), ('mo', '市場(β)'), ('cb', '結合')]:
        res[f'3着内LL_{nm}'] = logloss(y, d[f'q_{k}'].values).sum()
        res[f'AUC_{nm}'] = roc_auc_score(y, d[f'q_{k}'])
        res[f'PL_{nm}'] = pl_top3_nll(d[f'p_{k}'].values, d['race_key'].values, d['fin'].values)
        res[f'勝率LL_{nm}'] = logloss(d['win'].values, d[f'p_{k}'].values).sum()
    sp = [spearmanr(g['p_ai'], -g['odds']).statistic for _, g in d.groupby('race_key') if len(g) > 2]
    res['Spearman_AI対人気'] = np.nanmean(sp)
    t, pa, pdf, pam = band_stats(d, 's')
    res['帯内AUC'] = pa; res['帯内 上位−下位'] = pdf; res['帯内AUC_市場'] = pam
    if with_boot:
        bs_auc, bs_diff, bs_ll = [], [], []
        rk = d['race_key'].values
        ll_cb = logloss(y, d['q_cb'].values); ll_mo = logloss(y, d['q_mo'].values)
        for _ in range(B):
            i = race_boot_idx(rk, rng)
            dd = d.iloc[i]
            _, a, df_, _ = band_stats(dd, 's')
            bs_auc.append(a); bs_diff.append(df_)
            bs_ll.append(ll_cb[i].sum() - ll_mo[i].sum())
        res['帯内AUC_95下'] = np.percentile(bs_auc, 2.5); res['帯内AUC_95上'] = np.percentile(bs_auc, 97.5)
        res['帯内差_95下'] = np.percentile(bs_diff, 2.5); res['帯内差_95上'] = np.percentile(bs_diff, 97.5)
        res['結合−市場β 3着内LL'] = ll_cb.sum() - ll_mo.sum()
        res['結合が良い割合(boot)'] = np.mean(np.array(bs_ll) < 0)
    return res, t


def add_probs(d, s, a, ab, b0):
    rk = d['race_key'].values
    d = d.copy()
    d['s'] = s
    d['p_ai'] = softmax_by_race(a * s, rk); d['q_ai'] = harville_top3(d['p_ai'].values, rk)
    if d['odds'].notna().all():
        d['p_mk'] = market(d); d['q_mk'] = harville_top3(d['p_mk'].values, rk)
        lpa, lpm = np.log(d['p_ai'].values), np.log(d['p_mk'].values)
        d['p_cb'] = softmax_by_race(ab[0] * lpa + ab[1] * lpm, rk); d['q_cb'] = harville_top3(d['p_cb'].values, rk)
        d['p_mo'] = softmax_by_race(b0[0] * lpm, rk); d['q_mo'] = harville_top3(d['p_mo'].values, rk)
    return d


if __name__ == '__main__':
    f = load()
    has_odds = f.groupby('race_key')['odds'].transform(lambda x: x.notna().all())
    tr1, va = f[f['season'] <= 2021], f[f['season'] == 2022]
    tr2, te = f[f['season'] <= 2022], f[f['season'].between(2023, 2025)]
    print('rows', len(tr1), len(va), len(tr2), len(te), 'seasons', sorted(f['season'].unique()), 'ped rows', int(f['has_ped'].sum()))

    def tune(obj, feats):
        m1, it = train(tr1, obj, valid=va, feats=feats)
        s_va = score(m1, va, feats)
        rkv = va['race_key'].values
        a = fit_temperature(s_va, rkv, va['fin'].values)
        p = softmax_by_race(a * s_va, rkv); q = harville_top3(p, rkv)
        x = va.assign(s=s_va)
        rm = rank_metrics(x, 's')
        vo = va[has_odds.loc[va.index].values]
        po = softmax_by_race(a * score(m1, vo, feats), vo['race_key'].values)
        pm = market(vo)
        ab = fit_combo(np.log(po), np.log(pm), vo['race_key'].values, vo['fin'].values, True)
        b0 = fit_combo(None, np.log(pm), vo['race_key'].values, vo['fin'].values, False)
        return {'best_iter': int(it), 'a': float(a), 'sigma': float(pd.Series(s_va).groupby(rkv).transform(lambda z: z - z.mean()).std()),
                'Spearman_2022': float(rm['Spearman']), 'NDCG3_2022': float(rm['NDCG@3']), 'LL3_2022': float(logloss(va['y_top3'].values, q).sum()),
                'alpha': float(ab[0]), 'beta': float(ab[1]), 'beta_only': float(b0[0]), 'feats': {tuple(v): k for k, v in FSET.items()}[tuple(feats)]}

    choice = {}
    for obj in ['lambdarank', 'regression', 'binary']:
        choice[obj] = tune(obj, FEATS); choice[obj]['obj'] = obj
        print(obj, choice[obj], flush=True)
    best = max(['lambdarank', 'regression'], key=lambda k: choice[k]['Spearman_2022'])
    # README 2.10: 目的は best に固定し、追加の特徴量(v2)・血統の有無を 2022年の Spearman 平均で選ぶ
    cands = [best]
    extra = [('+v2', 'v2')]
    if f['has_ped'].sum() > 0 and '--noped' not in sys.argv:  # 血統の取得が途中のときは --noped で血統あり版を作らない
        extra += [('+ped', 'ped'), ('+v2+ped', 'v2ped')]
    for suf, fs in extra:
        choice[best + suf] = tune(best, FSET[fs]); choice[best + suf]['obj'] = best
        print(best + suf, choice[best + suf], flush=True)
        cands.append(best + suf)
    chosen = max(cands, key=lambda k: choice[k]['Spearman_2022'])
    choice['chosen_noped'] = best
    choice['chosen'] = chosen
    json.dump(choice, open(OUT + 'model_choice.json', 'w'), ensure_ascii=False, indent=1)
    rng = np.random.default_rng(0)
    summ, bands, rois, preds, ranks = [], [], [], [], []
    variants = [k for k in choice if k not in ('chosen', 'chosen_noped')]
    te_o = te[has_odds.loc[te.index].values]
    for v in variants:
        c = choice[v]; feats = FSET[c['feats']]
        m2, _ = train(tr2, c['obj'], rounds=c['best_iter'], feats=feats)
        d = add_probs(te_o, score(m2, te_o, feats), c['a'], (c['alpha'], c['beta']), (c['beta_only'],))
        d['AI指数'] = (50 + 10 * (d['s'] - pd.Series(d['s']).groupby(d['race_key'].values).transform('mean').values) / c['sigma']).clip(0, 100)
        d['model'] = v
        preds.append(d)
        pd.DataFrame({'feature': feats, 'gain': m2.feature_importance('gain')}).sort_values('gain', ascending=False).to_csv(
            OUT + f'importance_{v}.csv', index=False, encoding='utf-8-sig')
        subsets = {'芝(主)': d[d['turf'] == 1], '全体(芝+ダ)': d, '芝 OP・重賞': d[(d['turf'] == 1) & (d['clv'] >= 3)]}
        for lab, x in subsets.items():
            rm = rank_metrics(x, 's'); rm.update({'model': v, '対象': lab, 'レース数': x['race_key'].nunique()}); ranks.append(rm)
            if v == variants[0]:
                pm_ = rank_metrics(x.assign(pop=-x['odds']), 'pop'); pm_.update({'model': '人気順', '対象': lab, 'レース数': x['race_key'].nunique()}); ranks.append(pm_)
            r, t = evaluate(x, lab, rng, with_boot=(lab == '芝(主)' and v in (chosen, best)))
            r['model'] = v; summ.append(r)
            t['対象'] = lab; t['model'] = v; bands.append(t)
            if lab == '芝(主)':
                rt = roi_table(x, rng); rt['model'] = v; rt['対象'] = lab; rois.append(rt)
        print(v, 'done', flush=True)
    pd.DataFrame(ranks).to_csv(OUT + 'eval_rank.csv', index=False, encoding='utf-8-sig')
    pd.DataFrame(summ).to_csv(OUT + 'eval_summary.csv', index=False, encoding='utf-8-sig')
    pd.concat(bands).to_csv(OUT + 'eval_bands.csv', index=False, encoding='utf-8-sig')
    pd.concat(rois).to_csv(OUT + 'eval_roi.csv', index=False, encoding='utf-8-sig')
    keep = ['race_key', 'date', 'race_name', 'class', 'turf', 'dist', '馬番', '馬名', 'fin', 'y_top3', 'odds', '人気', 's', 'p_ai', 'q_ai', 'p_mk', 'q_mk', 'p_cb', 'q_cb', 'AI指数', 'model']
    pd.concat(preds)[keep].to_csv(OUT + 'pred_test.csv', index=False, encoding='utf-8-sig')
    print('chosen', chosen)
