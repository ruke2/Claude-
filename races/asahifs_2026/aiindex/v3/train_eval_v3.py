"""AI 指数 v3 の学習・評価(v3/README.md 3〜4章の事前登録どおり)。
python3 -I v3/train_eval_v3.py  → v3/out/model_choice_v3.json、eval_v3_rank.csv、eval_v3_prob.csv、eval_v3_boot.csv、eval_v3_seeds.csv
"""
import os, sys, json, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import warnings; warnings.filterwarnings('ignore')
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from features import load_runs, load_ped
from features_v3 import build_v3, FSET3
from train_eval import train, rank_metrics, PARAMS
import train_eval as TE
from common import softmax_by_race, harville_top3, pl_top3_nll, fit_temperature, logloss

OUT = os.path.join(HERE, 'out') + '/'
CACHE = OUT + 'features_v3.pkl'  # コミットしない
B = 2000
SMOKE = os.environ.get('V3_SMOKE')  # コードの動作確認用: C0 だけ・B=20・出力は V3_SMOKE のフォルダ(v3 の結果は見ない)
if SMOKE:
    FSET3 = {'C0': FSET3['C0']}; B = 20; OUT = SMOKE.rstrip('/') + '/'
os.makedirs(OUT, exist_ok=True)
t0 = time.time()
if os.path.exists(CACHE):
    f = pd.read_pickle(CACHE)
else:
    f = build_v3(load_runs(), load_ped()); f.to_pickle(CACHE)
print('features', f.shape, round(time.time() - t0), 's', flush=True)
f = f[f['class'] != '新馬'].copy()
f['place'] = f['place'].astype('category')
f['odds'] = pd.to_numeric(f['単勝オッズ'], errors='coerce')
f = f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)
has_odds = f.groupby('race_key')['odds'].transform(lambda x: x.notna().all()).values
tr1, va = f[f['season'] <= 2021], f[f['season'] == 2022]
tr2, te = f[f['season'] <= 2022], f[f['season'].between(2023, 2025)]
tr3, y26 = f[f['season'] <= 2025], f[f['season'] == 2026]
print('rows', len(tr1), len(va), len(tr2), len(te), len(tr3), len(y26), flush=True)


def per_race(d, s, a):
    """レースごとの Spearman・PL・3着内LL(合計に足せる形)。"""
    rk = d['race_key'].values
    p = softmax_by_race(a * s, rk); q = harville_top3(p, rk)
    x = pd.DataFrame({'rk': rk, 's': s, 'fin': d['fin'].values, 'y': d['y_top3'].values, 'p': p, 'q': q})
    rows = []
    for k, g in x.groupby('rk', sort=False):
        fin = g['fin'].fillna(len(g)).values
        sp = spearmanr(g['s'], -fin).statistic if len(g) > 2 else np.nan
        rows.append({'rk': k, 'sp': sp, 'pl': pl_top3_nll(g['p'].values, np.zeros(len(g)), g['fin'].values),
                     'll3': logloss(g['y'].values, g['q'].values).sum(), 'n': len(g)})
    return pd.DataFrame(rows)


def top8(d, col):
    return float(np.mean([(g['fin'].fillna(99).values[np.argsort(-g[col].values, kind='stable')[:8]] <= 3).sum() for _, g in d.groupby('race_key', sort=False)]))


CH = OUT + 'model_choice_v3.json'
_saved = json.load(open(CH)) if os.path.exists(CH) else {}
RESUME = all(c in _saved and 'a_2026' in _saved[c] for c in FSET3)  # 実行時間の上限で止まったときの再開用: 2022年の選択と a を読み直す(計算は同じ)
choice = dict(_saved) if RESUME else {}
for c, feats in ({} if RESUME else FSET3).items():
    m1, it = train(tr1, 'regression', valid=va, feats=feats)
    s_va = m1.predict(va[feats], raw_score=True)
    rkv = va['race_key'].values
    a = fit_temperature(s_va, rkv, va['fin'].values)
    rm = rank_metrics(va.assign(s=s_va), 's')
    choice[c] = {'best_iter': int(it), 'a': float(a), 'sigma': float(pd.Series(s_va).groupby(rkv).transform(lambda z: z - z.mean()).std()),
                 'Spearman_2022': float(rm['Spearman']), 'NDCG3_2022': float(rm['NDCG@3']), 'n_feats': len(feats)}
    print(c, choice[c], flush=True)
chosen = max(FSET3, key=lambda k: choice[k]['Spearman_2022'])
if RESUME:
    assert choice['chosen'] == chosen
choice['chosen'] = chosen
json.dump(choice, open(OUT + 'model_choice_v3.json', 'w'), ensure_ascii=False, indent=1)
print('chosen', chosen, flush=True)

subsets = lambda d, ho: {'芝(主)': (d['turf'] == 1).values & ho, '全体(芝+ダ)': ho, '芝 OP・重賞': (d['turf'] == 1).values & (d['clv'] >= 3).values & ho}
ranks, probs, pr, A = [], [], {}, {}
v25 = f[f['season'] == 2025]
for c, feats in FSET3.items():  # 2026年の確認用の a・σ(README 7章 必須2: 2015〜2024年で学習→2025年で推定)
    if RESUME:
        A[('2023-2025', c)] = choice[c]['a']; A[('2026', c)] = choice[c]['a_2026']; continue
    m, _ = train(f[f['season'] <= 2024], 'regression', rounds=choice[c]['best_iter'], feats=feats)
    s25 = m.predict(v25[feats], raw_score=True)
    A[('2023-2025', c)] = choice[c]['a']
    A[('2026', c)] = fit_temperature(s25, v25['race_key'].values, v25['fin'].values)
    choice[c]['a_2026'] = float(A[('2026', c)])
    choice[c]['sigma_2026'] = float(pd.Series(s25).groupby(v25['race_key'].values).transform(lambda z: z - z.mean()).std())
json.dump(choice, open(OUT + 'model_choice_v3.json', 'w'), ensure_ascii=False, indent=1)
for period, trn, tst in [('2023-2025', tr2, te), ('2026', tr3, y26)]:
    ho = has_odds[tst.index]
    for c, feats in FSET3.items():
        pk = OUT + f'part_{period}_{c}.pkl'  # 途中保存(コミットしない)
        if os.path.exists(pk):
            s, rk_, pb_ = pd.read_pickle(pk); pr[(period, c)] = s; ranks += rk_; probs += pb_
            print(period, c, 'resumed', flush=True); continue
        n_r, n_p = len(ranks), len(probs)
        m, _ = train(trn, 'regression', rounds=choice[c]['best_iter'], feats=feats)
        s = m.predict(tst[feats], raw_score=True)
        pr[(period, c)] = s
        for lab, mk in subsets(tst, ho).items():
            x = tst[mk].assign(s=s[mk])
            rm = rank_metrics(x, 's'); rm['上位8頭の3着内数'] = top8(x, 's'); rm.update({'期間': period, '対象': lab, 'model': c, 'レース数': x['race_key'].nunique()}); ranks.append(rm)
            r = per_race(x, s[mk], A[(period, c)])
            probs.append({'期間': period, '対象': lab, 'model': c, 'レース数': len(r), 'Spearman': r['sp'].mean(), 'PL': r['pl'].sum(),
                          'PL/レース': r['pl'].mean(), '3着内LL': r['ll3'].sum(), '3着内LL/頭': r['ll3'].sum() / r['n'].sum()})
            if c == 'C0':
                pm = rank_metrics(x.assign(pop=-x['odds']), 'pop'); pm['上位8頭の3着内数'] = top8(x.assign(pop=-x['odds']), 'pop'); pm.update({'期間': period, '対象': lab, 'model': '人気順', 'レース数': x['race_key'].nunique()}); ranks.append(pm)
        pd.to_pickle((s, ranks[n_r:], probs[n_p:]), pk)
        print(period, c, 'done', round(time.time() - t0), 's', flush=True)
pd.DataFrame(ranks).to_csv(OUT + 'eval_v3_rank.csv', index=False, encoding='utf-8-sig')
pd.DataFrame(probs).to_csv(OUT + 'eval_v3_prob.csv', index=False, encoding='utf-8-sig')

# 選ばれた候補 − C0 のレース単位ブートストラップ(芝(主)、2023-2025 と 2026)
rng = np.random.default_rng(0)
boots = []
for period, tst in [('2023-2025', te), ('2026', y26)]:
    mk = subsets(tst, has_odds[tst.index])['芝(主)']
    x = tst[mk]
    rc = per_race(x, pr[(period, chosen)][mk], A[(period, chosen)]).set_index('rk')
    r0 = per_race(x, pr[(period, 'C0')][mk], A[(period, 'C0')]).set_index('rk').loc[rc.index]
    yr = x.drop_duplicates('race_key').set_index('race_key')['season'].loc[rc.index].values
    per_year = {int(y): float(np.nanmean((rc['sp'] - r0['sp']).values[yr == y])) for y in sorted(set(yr))}
    dsp, dpl, dll = (rc['sp'] - r0['sp']).values, (rc['pl'] - r0['pl']).values, (rc['ll3'] - r0['ll3']).values
    bs = {'sp': [], 'pl': [], 'll': []}
    for _ in range(B):
        i = rng.integers(0, len(rc), len(rc))
        bs['sp'].append(np.nanmean(dsp[i])); bs['pl'].append(dpl[i].sum()); bs['ll'].append(dll[i].sum())
    boots.append({'期間': period, '対象': '芝(主)', 'chosen': chosen, 'レース数': len(rc), '年ごとのSpearman差': json.dumps(per_year), '差>0の年数': sum(v > 0 for v in per_year.values()),
                  'Spearman差': np.nanmean(dsp), 'Spearman差_95下': np.percentile(bs['sp'], 2.5), 'Spearman差_95上': np.percentile(bs['sp'], 97.5),
                  'Spearman改善割合': np.mean(np.array(bs['sp']) > 0),
                  'PL差': dpl.sum(), 'PL差_95下': np.percentile(bs['pl'], 2.5), 'PL差_95上': np.percentile(bs['pl'], 97.5), 'PL改善割合': np.mean(np.array(bs['pl']) < 0),
                  '3着内LL差': dll.sum(), 'LL差_95下': np.percentile(bs['ll'], 2.5), 'LL差_95上': np.percentile(bs['ll'], 97.5), 'LL改善割合': np.mean(np.array(bs['ll']) < 0)})
pd.DataFrame(boots).to_csv(OUT + 'eval_v3_boot.csv', index=False, encoding='utf-8-sig')
print(pd.DataFrame(boots).round(4).T, flush=True)

# 参考: シード 1・2(選ばれた候補と C0、2023-2025 芝(主) の Spearman)
seeds = []
mk = subsets(te, has_odds[te.index])['芝(主)']
for sd in [0, 1, 2]:
    TE.PARAMS['seed'] = sd
    for c in sorted({chosen, 'C0'}):
        feats = FSET3[c]
        m, _ = train(tr2, 'regression', rounds=choice[c]['best_iter'], feats=feats)
        s = m.predict(te[feats], raw_score=True)
        r = per_race(te[mk], s[mk], choice[c]['a'])
        seeds.append({'seed': sd, 'model': c, 'Spearman': r['sp'].mean(), 'PL': r['pl'].sum(), '3着内LL': r['ll3'].sum()})
TE.PARAMS['seed'] = 0
pd.DataFrame(seeds).to_csv(OUT + 'eval_v3_seeds.csv', index=False, encoding='utf-8-sig')
print(pd.DataFrame(seeds), flush=True)
# C0 の再現確認: v2ped を ≤2022・255回で学習した s と models/ai_index の out/pred_test.csv(regression+v2+ped)の比較
PT = os.environ.get('PRED_TEST')
if PT and os.path.exists(PT) and not SMOKE:
    pt = pd.read_csv(PT, dtype={'race_key': str}, usecols=['race_key', '馬番', 's', 'model'])
    pt = pt[pt['model'] == 'regression+v2+ped']
    m, _ = train(tr2, 'regression', rounds=255, feats=FSET3['C0'])
    x = te[has_odds[te.index]][['race_key', '馬番']].assign(s_new=m.predict(te[has_odds[te.index]][FSET3['C0']], raw_score=True))
    j = x.merge(pt, on=['race_key', '馬番'], how='inner')
    rep = {'rows_new': len(x), 'rows_pred_test': len(pt), 'matched': len(j), 'max_abs_diff': float((j['s_new'] - j['s']).abs().max()),
           'mean_abs_diff': float((j['s_new'] - j['s']).abs().mean())}
    json.dump(rep, open(OUT + 'c0_repro.json', 'w'), ensure_ascii=False, indent=1)
    print('C0 再現', rep, flush=True)
print('done', round(time.time() - t0), 's')
