"""新しい2歳戦での今のモデルの成績の記録(README 9.5)。順位と確率を並べて出す。
python3 -I scripts/eval_new.py --ai <models/ai_index> [--from 2026-12-13] [--to 2026-12-28]
- モデル: regression+v2+ped(回数は版ごとの model_choice.json。fixbest 227、current 255)を、--from の前日までの全データで学習。温度 a は、2015〜2024年で学習したモデルで2025年を予測し、上位3着 PL で決める(AIモデル部の predict_race.py と同じ)。
- 対象: --from〜--to の新馬以外の2歳戦。オッズがあるレースは市場の同じ指標も出す。
出力: out/new/eval_new.json、out/new/pred_new.csv
"""
import os, sys, json, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(); ap.add_argument('--ai', required=True)
ap.add_argument('--from', dest='d0', default='2026-12-13'); ap.add_argument('--to', dest='d1', default='2026-12-28')
ap.add_argument('--version', default='fixbest', choices=['fixbest', 'current'],
                help='fixbest = 正式版(features.py の既定、data/features.csv、out/model_choice.json)、current = 修正前の版(参考、AIX_FIX_BEST=0 で作る data/features_legacy.csv、out/legacy_cummax/model_choice.json)')
a = ap.parse_args(); AI = os.path.abspath(a.ai) + '/'; OUT = os.path.join(HERE, f'../out/new/{a.version}/'); os.makedirs(OUT, exist_ok=True)
# 統括室 12/24(ユーザー決定): best_* 修正版を正式版にする。特徴量と学習回数は AIモデル部の出力をそのまま使う
# AIモデル部 a18fcbf 以降: features.py は既定で修正版、AIX_FIX_BEST=0 のときだけ旧版
FEATS_FILE = 'data/features.csv' if a.version == 'fixbest' else 'data/features_legacy.csv'
CHOICE = AI + ('out/model_choice.json' if a.version == 'fixbest' else 'out/legacy_cummax/model_choice.json')
os.environ['AIX_FEATURES'] = FEATS_FILE
if not os.path.exists(AI + FEATS_FILE):
    raise SystemExit(f'{FEATS_FILE} が無い(fixbest は python3 -I scripts/features.py、current は AIX_FIX_BEST=0 AIX_FEATURES=data/features_legacy.csv python3 -I scripts/features.py で作る)')
ch = json.load(open(CHOICE)); ver = ch['chosen']; ROUNDS = int(ch[ver]['best_iter'])
assert ver == 'regression+v2+ped', ver
sys.argv = [sys.argv[0], '--ai', AI]
sys.path.insert(0, HERE)
from forward import load, fit, per_race, summarize, FE
from common import softmax_by_race, harville_top3, fit_temperature
f = load()
f['date'] = pd.to_datetime(f['date'])
d0, d1 = pd.Timestamp(a.d0), pd.Timestamp(a.d1)
tr = f[f['date'] < d0]; te = f[(f['date'] >= d0) & (f['date'] <= d1)]
if len(te) == 0:
    raise SystemExit(f'{a.d0}〜{a.d1} の新馬以外のレースが data/runs_2yo.csv に無い(AIモデル部のデータ更新を待つ)')
m1 = fit(f[f['season'] <= 2024], 'B0', rounds=ROUNDS); v = f[f['season'] == 2025]
aa = fit_temperature(m1.predict(v[FE]), v['race_key'].values, v['fin'].values)
m = fit(tr, 'B0', rounds=ROUNDS)
s = m.predict(te[FE]); rk = te['race_key'].values
p = softmax_by_race(aa * s, rk); q = harville_top3(p, rk)
res = {'版': a.version, '特徴量': FEATS_FILE, '学習回数': ROUNDS, '期間': [a.d0, a.d1], '学習の最終日': str(tr['date'].max().date()), 'a': float(aa), 'AI(今のモデル)': summarize(per_race(te, s, p, q))}
pop = te['pop'].fillna(99).values
res['人気順(順位の指標だけ)'] = {k: v for k, v in summarize(per_race(te, -pop, p, q)).items() if k in ('races', 'Spearman', 'NDCG@3', '1位の勝率')}
ok = te.groupby('race_key')['odds'].transform(lambda x: x.notna().all()).values
if ok.any():
    t2 = te[ok]; inv = 1 / t2['odds']; pm = (inv / inv.groupby(t2['race_key']).transform('sum')).values
    res['オッズのあるレース: AI'] = summarize(per_race(t2, s[ok], p[ok], q[ok]))
    res['オッズのあるレース: 市場'] = summarize(per_race(t2, -t2['odds'].values, pm, harville_top3(pm, t2['race_key'].values)))
te.assign(s=s, p_ai=p, q_ai=q)[['race_key', 'date', 'race_name', '馬番', '馬名', 'fin', 'pop', 'odds', 's', 'p_ai', 'q_ai']].to_csv(OUT + 'pred_new.csv', index=False, encoding='utf-8-sig')
json.dump(res, open(OUT + 'eval_new.json', 'w'), ensure_ascii=False, indent=1, default=float)
print(json.dumps(res, ensure_ascii=False, indent=1, default=float))
