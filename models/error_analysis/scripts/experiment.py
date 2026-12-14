"""改善案の検証(README 3章の事前登録どおり)。
python3 -I scripts/experiment.py --ai <models/ai_index> --stage loyo     # 段階1・2(1年除外 2016〜2022年)
python3 -I scripts/experiment.py --ai <models/ai_index> --stage final --cand <名前>   # 2026年の最終確認と 2023〜2025年の参考
候補は CANDS に登録する(目的・特徴量・分割の組み合わせ)。新しい候補は README に事前登録してから足す。
"""
import os, sys, json, argparse, time
import numpy as np
import pandas as pd
import lightgbm as lgb
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

ap = argparse.ArgumentParser()
ap.add_argument('--ai', required=True)
ap.add_argument('--stage', choices=['extra', 'loyo', 'final'], required=True)
ap.add_argument('--cand', default=None)
ap.add_argument('--cands', default=None, help='段階2の候補をカンマ区切りで(既定は登録順)')
ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '../out/exp/'))
args = ap.parse_args()
AI = os.path.abspath(args.ai) + '/'
OUT = os.path.abspath(args.out) + '/'
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, AI + 'scripts'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import FEATS, FEATS_V2, FEATS_PED, per_run, load_runs
from train_eval import PARAMS
from extra_features import build_extra, F1, F2

BASE_F = FEATS + FEATS_V2 + FEATS_PED
B = 2000
POP_BANDS = [0, 1, 3, 6, 9, 99]


# ---- 候補の登録(README 3.2)----
CANDS = {
    'B0': dict(target='y_reg', feats=BASE_F, split=None),
    'T1': dict(target='y_z', feats=BASE_F, split=None),
    'T2': dict(target='y_fin', feats=BASE_F, split=None),
}
STAGE2 = {'F1': dict(add=F1), 'F2': dict(add=F2), 'M1': dict(split='nrun1')}


def make_cand(base, blocks):
    c = dict(CANDS[base])
    c['feats'] = list(c['feats'])
    for b in blocks:
        if 'add' in STAGE2[b]:
            c['feats'] = c['feats'] + STAGE2[b]['add']
        if 'split' in STAGE2[b]:
            c['split'] = STAGE2[b]['split']
    return c


def load():
    f = pd.read_csv(AI + 'data/features.csv', dtype={'race_key': str, 'horse_id': str}, low_memory=False)
    ex_p = OUT + 'extra_features.csv'
    if not os.path.exists(ex_p):
        raise SystemExit('先に --stage extra を実行する')
    ex = pd.read_csv(ex_p, dtype={'race_key': str})
    f = f.merge(ex, on=['race_key', '馬番'], how='left', validate='1:1')
    f = f[f['class'] != '新馬'].copy()
    f['place'] = f['place'].astype('category')
    # 目的変数
    f['y_z'] = f.groupby('race_key')['y_reg'].transform(lambda s: (s - s.mean()) / s.std() if s.std() > 0 else s * 0)
    f['y_fin'] = np.where(f['fin'].notna(), -(f['fin'] - 1) / (f['n'] - 1).clip(lower=1), -1.0)
    f['pop'] = pd.to_numeric(f['人気'], errors='coerce')
    return f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)


def fit(df, c, rounds=None, valid=None):
    p = dict(PARAMS); p.update(objective='regression', metric='l2')
    ds = lgb.Dataset(df[c['feats']], df[c['target']], categorical_feature=['place'])
    if valid is not None:
        vs = lgb.Dataset(valid[c['feats']], valid[c['target']], reference=ds)
        m = lgb.train(p, ds, 2000, valid_sets=[vs], callbacks=[lgb.early_stopping(100, verbose=False)])
        return m, m.best_iteration
    return lgb.train(p, ds, rounds), rounds


def parts(df, c):
    if c['split'] == 'nrun1':
        return {'n1': df['nrun'] == 1, 'n2': df['nrun'] != 1}
    return {'all': pd.Series(True, index=df.index)}


def tune(f, c):
    tr, va = f[f['season'] <= 2021], f[f['season'] == 2022]
    its = {}
    for k, m in parts(f, c).items():
        _, its[k] = fit(tr[m.loc[tr.index]], c, valid=va[m.loc[va.index]])
    return its


def train_predict(tr, te, c, its):
    s = np.full(len(te), np.nan)
    for k, m in parts(tr, c).items():
        mt = parts(te, c)[k]
        mod, _ = fit(tr[m], c, rounds=its[k])
        s[mt.values] = mod.predict(te.loc[mt, c['feats']])
    return s


def race_metrics(te, s):
    """レースごとの Spearman・NDCG@3・1位の勝率・芝。"""
    x = te[['race_key', 'fin', 'turf', 'season', 'pop', 'y_top3']].copy(); x['s'] = s
    out = []
    for rk, g in x.groupby('race_key', sort=False):
        fin = g['fin'].fillna(len(g)).values; sc = g['s'].values
        sp = spearmanr(sc, -fin).statistic if len(g) > 2 else np.nan
        o = np.argsort(-sc, kind='stable')
        gain = np.where(fin[o] == 1, 7, np.where(fin[o] == 2, 3, np.where(fin[o] == 3, 1, 0)))
        nd = (gain[:3] / np.log2(np.arange(2, 5))).sum() / (7 + 3 / np.log2(3) + 1 / 2)
        out.append((rk, sp, nd, float(fin[o[0]] == 1), g['turf'].iloc[0], g['season'].iloc[0]))
    return pd.DataFrame(out, columns=['race_key', 'sp', 'ndcg', 'w1', 'turf', 'season']).set_index('race_key')


def band_auc(te, s):
    """人気順位の帯の中での3着内 AUC(ペア数重み)。"""
    x = te[['pop', 'y_top3', 'race_key']].copy(); x['s'] = s
    x['band'] = pd.cut(x['pop'], POP_BANDS)
    num = den = 0.0
    for _, b in x.groupby('band', observed=True):
        y = b['y_top3'].values; p = y.sum(); n = len(y) - p
        if p and n:
            num += roc_auc_score(y, b['s']) * p * n; den += p * n
    return num / den


def compare(te, s_c, s_b, rng):
    """候補 − 基準 の差(レース平均)、ブートストラップ区間、年別、帯内 AUC の差。"""
    mc, mb = race_metrics(te, s_c), race_metrics(te, s_b)
    dd = (mc['sp'] - mb['sp']).dropna()
    rk = dd.index.values
    bs = [dd.values[rng.integers(0, len(dd), len(dd))].mean() for _ in range(B)]
    by = dd.groupby(mc.loc[rk, 'season']).mean()
    # 帯内 AUC: 全体の値の差(参考にブートストラップも)
    auc_c, auc_b = band_auc(te, s_c), band_auc(te, s_b)
    turf = mc['turf'] == 1
    return {'races': int(len(dd)), 'sp_cand': float(mc['sp'].mean()), 'sp_base': float(mb['sp'].mean()), 'sp_diff': float(dd.mean()),
            'sp_diff_lo': float(np.percentile(bs, 2.5)), 'sp_diff_hi': float(np.percentile(bs, 97.5)),
            'years_pos': int((by > 0).sum()), 'years': {int(k): round(float(v), 5) for k, v in by.items()},
            'bandauc_cand': float(auc_c), 'bandauc_base': float(auc_b), 'bandauc_diff': float(auc_c - auc_b),
            'turf_sp_diff': float((mc.loc[turf, 'sp'] - mb.loc[turf, 'sp']).mean()),
            'ndcg_diff': float((mc['ndcg'] - mb['ndcg']).mean()), 'w1_diff': float((mc['w1'] - mb['w1']).mean())}


def passes(r, nyears=7):
    return (r['sp_diff'] > 0 and r['sp_diff_lo'] > 0 and r['years_pos'] >= (5 if nyears == 7 else 0)
            and r['bandauc_diff'] >= -0.005 and r['turf_sp_diff'] >= 0)


def loyo(f, c, its):
    s = np.full(len(f), np.nan)
    pool = f[f['season'] <= 2022]
    for y in range(2016, 2023):
        tr = pool[pool['season'] != y]; te_m = (f['season'] == y).values
        s[te_m] = train_predict(tr, f[te_m], c, its)
    return s


if __name__ == '__main__':
    t0 = time.time()
    if args.stage == 'extra':
        runs = load_runs()
        d = per_run(runs)
        ex = build_extra(d)
        ex.to_csv(OUT + 'extra_features.csv', index=False, encoding='utf-8-sig')
        print(ex.shape, ex[F1 + F2].describe().T.round(3).to_string()); sys.exit()
    f = load()
    ev = (f['season'].between(2016, 2022)).values
    if args.stage == 'loyo':
        log = {}
        s = {}
        its_all = {}
        for name in ['B0', 'T1', 'T2']:
            c = CANDS[name]; its = tune(f, c); its_all[name] = its
            s[name] = loyo(f, c, its)[ev]
            print(name, its, round(time.time() - t0), 's', flush=True)
        te = f[ev]
        rng = np.random.default_rng(0)
        for name in ['T1', 'T2']:
            r = compare(te, s[name], s['B0'], rng); r['pass'] = passes(r); r['its'] = its_all[name]; log[name + ' vs B0'] = r
            print(name, json.dumps(r, ensure_ascii=False), flush=True)
        ok = [n for n in ['T1', 'T2'] if log[n + ' vs B0']['pass']]
        base = max(ok, key=lambda n: log[n + ' vs B0']['sp_diff']) if ok else 'B0'
        log['stage1_choice'] = base
        print('stage1 ->', base, flush=True)
        # 段階2
        res2 = {}
        for blk in STAGE2:
            c = make_cand(base, [blk]); its = tune(f, c)
            s[blk] = loyo(f, c, its)[ev]
            r = compare(te, s[blk], s[base], rng); r['pass'] = passes(r); r['its'] = its; res2[blk] = r; log[f'{base}+{blk} vs {base}'] = r
            print(blk, json.dumps(r, ensure_ascii=False), round(time.time() - t0), 's', flush=True)
        ok2 = [b for b in STAGE2 if res2[b]['pass']]
        final = [base]
        if len(ok2) >= 2:
            c = make_cand(base, ok2); its = tune(f, c)
            s['combo'] = loyo(f, c, its)[ev]
            r = compare(te, s['combo'], s[base], rng); r['pass'] = passes(r); r['its'] = its; log[f'{base}+{"+".join(ok2)} vs {base}'] = r
            print('combo', json.dumps(r, ensure_ascii=False), flush=True)
            chosen_blocks = ok2 if r['pass'] else [max(ok2, key=lambda b: res2[b]['sp_diff'])]
        else:
            chosen_blocks = ok2
        log['stage2_blocks'] = chosen_blocks
        log['chosen'] = base + ''.join('+' + b for b in chosen_blocks)
        # 選んだもの vs B0(1年除外、参考)
        if log['chosen'] != 'B0':
            c = make_cand(base, chosen_blocks); its = tune(f, c)
            sc = loyo(f, c, its)[ev]
            r = compare(te, sc, s['B0'], rng); r['pass'] = passes(r); r['its'] = its; log[f'{log["chosen"]} vs B0'] = r
            print('chosen vs B0', json.dumps(r, ensure_ascii=False), flush=True)
        json.dump(log, open(OUT + 'loyo_result.json', 'w'), ensure_ascii=False, indent=1)
        print('chosen', log['chosen'], round(time.time() - t0), 's')
    else:
        name = args.cand
        parts_ = name.split('+')
        c = make_cand(parts_[0], parts_[1:]); cb = CANDS['B0']
        its, itb = tune(f, c), tune(f, cb)
        rng = np.random.default_rng(0)
        out = {'cand': name, 'its': its, 'its_B0': itb}
        for lab, trm, tem in [('2023-2025(参考、分析に使った期間)', f['season'] <= 2022, f['season'].between(2023, 2025)),
                              ('2026(最終確認)', f['season'] <= 2025, f['season'] == 2026)]:
            tr, te = f[trm], f[tem]
            sc, sb = train_predict(tr, te, c, its), train_predict(tr, te, cb, itb)
            r = compare(te, sc, sb, rng)
            # 人気順との比較(人気の昇順 = 良い)
            sp_pop = -te['pop'].fillna(99).values
            rp = compare(te, sc, sp_pop, rng); rb = compare(te, sb, sp_pop, rng)
            r['cand_vs_人気順'] = {k: rp[k] for k in ['sp_cand', 'sp_base', 'sp_diff', 'sp_diff_lo', 'sp_diff_hi', 'turf_sp_diff']}
            r['B0_vs_人気順'] = {k: rb[k] for k in ['sp_cand', 'sp_base', 'sp_diff', 'sp_diff_lo', 'sp_diff_hi', 'turf_sp_diff']}
            out[lab] = r
            pd.DataFrame({'race_key': te['race_key'].values, '馬番': te['馬番'].values, 's_cand': sc, 's_B0': sb}).to_csv(
                OUT + f'pred_{name}_{lab[:4]}.csv', index=False, encoding='utf-8-sig')
            print(lab, json.dumps(r, ensure_ascii=False), flush=True)
        json.dump(out, open(OUT + f'final_{name}.json', 'w'), ensure_ascii=False, indent=1)
