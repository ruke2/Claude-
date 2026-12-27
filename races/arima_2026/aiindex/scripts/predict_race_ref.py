"""結果を見た後の参考比較(2026-12-27、統括室の指示)。有馬記念専用の8候補で、1227 稍重版と同じ入力の16頭を予測する。採用の判断には使わない。
python3 -I scripts/predict_race_ref.py 1227 → out/race/ref_arima2026_1227_cands.csv
- 特徴量は build_race_b(C4・R3・R3b の特徴量をすべて含む)で1回だけ作る。
- 学習行・回数・重み・R5 の設定は train_race.py と同じ。本番モデルの学習行と温度の推定は predict_arima.py の R の経路と同じ。
- 検算: 同じ経路で C4 を out/models_old/C4 の保存済みモデルから計算し、ai_index_arima2026_1227.csv の s と一致することを確かめる。
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
import lightgbm as lgb
from features import load_runs, load_ped, R
from features_r3b import build_race_b
from train_race import FEATS, weight, R5_PARAMS, R5_ROUNDS
from train_eval_old import PARAMS, SEEDS
from common import softmax_by_race, harville_top3, fit_temperature

tag = sys.argv[1]
E = json.load(open(R + f'data/entries_arima2026_{tag}.json', encoding='utf-8'))
runs = load_runs(); runs = runs[runs['日付'] < E['日付']]
key = E['race_key']
rows = [{'race_key': key, '日付': E['日付'], '年': 2026, '場': E['場'], 'R': E['R'], 'レース名': E['レース名'], 'クラス': E['クラス'],
         '芝ダ': E['芝ダ'], '距離': E['距離'], '回り': E['回り'], '内外': E['内外'], '馬場': E['馬場'], '着順': '', '枠': h.get('枠'),
         '馬番': h['馬番'], '馬名': h['馬名'], 'horse_id': h['horse_id'], '性齢': h['性齢'], '斤量': h['斤量'], '騎手': h['騎手'],
         '騎手ID': h['騎手ID'], '調教師': h['調教師'], '調教師ID': h['調教師ID'], '馬体重': h['馬体重'], '増減': h['増減'],
         '条件_年齢': E['条件_年齢'], 'ラップ': '', 'タイム': '', '通過': '', '上がり3F': ''} for h in E['出走馬']]
ped = load_ped()
f = build_race_b(pd.concat([runs, pd.DataFrame(rows)], ignore_index=True), ped)
f['place'] = f['place'].astype('category')
tgt = f[f['race_key'] == key].copy(); tgt['n'] = E['頭数']
hist = f[(f['race_key'] != key) & (f['turf_s'] == '芝') & (f['class'] != '新馬') & ~f['条件_年齢'].astype(str).str.contains('2歳') & (f['season'] >= 2017)]
hist = hist.sort_values(['date', 'race_key', '馬番'])
UPR = {'OP', 'L', 'G3', '重賞', 'G2', 'G1'}
v = f[(f['season'] == 2025) & (f['turf_s'] == '芝') & (f['n'] >= 8) & ((f['class'].isin(['G1', 'G2']) & f['dist'].between(2200, 2600))
      | ((f['place'].astype(str) == '中山') & (f['dist'] >= 2200) & f['class'].isin(UPR)))]
rnd = json.load(open(R + 'out/race/rounds_race.json'))

# 検算: C4 は保存済みの本番モデルで、1227 版の s と一致するか
c4 = [lgb.Booster(model_file=R + f'out/models_old/C4/prod_seed{sd}.txt') for sd in SEEDS]
s4 = np.mean([m.predict(tgt[FEATS['C4']]) for m in c4], axis=0)
ref = pd.read_csv(R + f'out/ai_index_arima2026_{tag}.csv').set_index('馬番')['s']
d4 = np.abs(s4 - ref.loc[tgt['馬番'].values].values).max()
print('C4 check max diff', d4); assert d4 < 1e-9


def sub(x, c):
    if c == 'R2':
        x = x[(x['class'].isin(UPR) & x['dist'].between(2000, 3000)) | ((x['place'].astype(str) == '中山') & (x['dist'] >= 2200))]
    if c == 'R5':
        x = x[(x['place'].astype(str) == '中山') & (x['dist'] == 2500)]
    w = None
    if c in ('R1', 'R4', 'R1b', 'R4b'):
        w = weight(x) * (np.where((x['place'].astype(str) == '中山') & (x['dist'] == 2500), 2.0, 1.0) if c in ('R1b', 'R4b') else 1.0)
    return x, w


def train(x, c, sd):
    x, w = sub(x, c)
    p = dict(PARAMS, seed=sd, **(R5_PARAMS if c == 'R5' else {}))
    return lgb.train(p, lgb.Dataset(x[FEATS[c]], x['y_reg'], weight=w, categorical_feature=['place']), rnd.get(c, R5_ROUNDS if c == 'R5' else None))


out = tgt[['馬番', '馬名']].copy()
out['C4_s'] = s4
meta = {}
for c in ['R1', 'R2', 'R3', 'R4', 'R1b', 'R3b', 'R4b', 'R5']:
    sv = np.mean([train(hist[hist['season'] <= 2024], c, sd).predict(v[FEATS[c]]) for sd in SEEDS], axis=0)
    a = fit_temperature(sv, v['race_key'].values, v['fin'].values)
    sig = float((pd.Series(sv) - pd.Series(sv).groupby(v['race_key'].values).transform('mean')).std())
    s = np.mean([train(hist, c, sd).predict(tgt[FEATS[c]]) for sd in SEEDS], axis=0)
    out[c + '_s'] = s
    out[c + '_指数'] = (50 + 10 * (s - s.mean()) / sig).clip(0, 100)
    out[c + '_順位'] = pd.Series(s, index=out.index).rank(ascending=False, method='first').astype(int)
    out[c + '_勝率'] = softmax_by_race(a * s, np.zeros(len(s)))
    assert abs(out[c + '_勝率'].sum() - 1) < 1e-9 and abs(harville_top3(out[c + '_勝率'].values, np.zeros(len(s))).sum() - 3) < 1e-6
    meta[c] = {'a': float(a), 'sigma': sig, 'rounds': rnd.get(c, R5_ROUNDS), 'features': len(FEATS[c])}
    print(c, meta[c], flush=True)
out['C4_順位'] = pd.Series(s4, index=out.index).rank(ascending=False, method='first').astype(int)
out = out.sort_values('馬番')
os.makedirs(R + 'out/race', exist_ok=True)
out.to_csv(R + f'out/race/ref_arima2026_{tag}_cands.csv', index=False, encoding='utf-8-sig')
json.dump({'注記': '結果を見た後の参考比較。採用の判断には使わない(統括室の指示 2026-12-27)', 'C4検算_最大差': float(d4), **meta},
          open(R + f'out/race/ref_arima2026_{tag}_cands_meta.json', 'w'), ensure_ascii=False, indent=1)
print('REFDONE')
