"""出走馬の AI 指数を出す(README 2.3 の阪神JF 2026 用の手順)。
- 温度 a・σ: 2015〜2024年で学習したモデルで2025年を予測して推定。
- 本番のモデル: 2015年〜本番の前日までの全データで学習(回数は model_choice.json の調整用の値)。
入力: data/entries_<名>.json(レース条件と出走馬: 馬番・馬名・horse_id・騎手ID・調教師ID・斤量・性齢・馬体重・増減)
python3 -I scripts/predict_race.py hjf2026 [odds.csv]  → out/ai_index_<名>.csv
odds.csv(任意): 馬番,単勝オッズ,複勝オッズ下限 。あれば期待値・エッジを出す。
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from features import build, load_runs, FEATS, R
from train_eval import train, PARAMS, load as _load
from common import softmax_by_race, harville_top3, fit_temperature

name = sys.argv[1]
E = json.load(open(R + f'data/entries_{name}.json', encoding='utf-8'))
ch = json.load(open(R + 'out/model_choice.json'))
obj = ch['chosen']; it = ch[obj]['best_iter']
runs = load_runs()
date = E['日付']
runs = runs[runs['日付'] < date]
key = E['race_key']
rows = []
for h in E['出走馬']:
    rows.append({'race_key': key, '日付': date, '年': int(date[:4]), '場': E['場'], 'R': E['R'], 'レース名': E['レース名'], 'クラス': E['クラス'],
                 '芝ダ': E['芝ダ'], '距離': E['距離'], '回り': E['回り'], '内外': E.get('内外', ''), '馬場': E.get('馬場', '良'),
                 '着順': '', '枠': h.get('枠'), '馬番': h['馬番'], '馬名': h['馬名'], 'horse_id': str(h['horse_id']),
                 '性齢': h['性齢'], '斤量': h['斤量'], '騎手': h.get('騎手', ''), '騎手ID': str(h.get('騎手ID', '')),
                 '調教師': h.get('調教師', ''), '調教師ID': str(h.get('調教師ID', '')), '馬体重': h.get('馬体重'), '増減': h.get('増減'),
                 '条件_年齢': '2歳'})
tg = pd.DataFrame(rows)
f = build(pd.concat([runs, tg], ignore_index=True))
f['place'] = f['place'].astype('category')
f['rel'] = np.where(f['fin'] == 1, 3, np.where(f['fin'] == 2, 2, np.where(f['fin'] == 3, 1, 0)))
tgt = f[f['race_key'] == key].copy()
hist = f[(f['race_key'] != key) & (f['class'] != '新馬')].sort_values(['date', 'race_key', '馬番'])
# 温度: ≤2024 で学習 → 2025 を予測
m1, _ = train(hist[hist['season'] <= 2024], obj, rounds=it)
v = hist[hist['season'] == 2025]
s_v = m1.predict(v[FEATS], raw_score=True)
a = fit_temperature(s_v, v['race_key'].values, v['fin'].values)
sig = pd.Series(a * s_v).groupby(v['race_key'].values).transform(lambda x: x - x.mean()).std()
# 本番モデル
m2, _ = train(hist, obj, rounds=it)
s = m2.predict(tgt[FEATS], raw_score=True)
rk = np.zeros(len(tgt))
tgt['AI勝率'] = softmax_by_race(a * s, rk)
tgt['AI3着内率'] = harville_top3(tgt['AI勝率'].values, rk)
tgt['AI指数'] = (50 + 10 * (a * s - (a * s).mean()) / sig).clip(0, 100)
tgt['AI順位'] = tgt['AI勝率'].rank(ascending=False, method='first').astype(int)
out = tgt[['馬番', '馬名', 'horse_id', 'AI指数', 'AI順位', 'AI勝率', 'AI3着内率', 'nrun', 'nwin', 'l_finpct', 'l_tdiff', 'best_fig', 'l_agpct', 'jk_rate']].copy()
if len(sys.argv) > 2:
    od = pd.read_csv(sys.argv[2])
    out = out.merge(od, on='馬番', how='left')
    inv = 1 / out['単勝オッズ']
    out['市場勝率'] = inv / inv.sum()
    out['期待値_単勝'] = out['AI勝率'] * out['単勝オッズ']
    out['エッジ'] = out['AI勝率'] - out['市場勝率']
    if '複勝オッズ下限' in out:
        out['期待値_複勝'] = out['AI3着内率'] * out['複勝オッズ下限']
    out['人気'] = out['単勝オッズ'].rank(method='min').astype(int)
out = out.sort_values('AI順位')
assert abs(out['AI勝率'].sum() - 1) < 1e-9 and abs(out['AI3着内率'].sum() - min(3, len(out))) < 1e-6
out.to_csv(R + f'out/ai_index_{name}.csv', index=False, encoding='utf-8-sig')
json.dump({'model': obj, 'rounds': it, 'a': a, 'sigma': sig, 'train_rows': len(hist), 'train_max_date': str(hist['date'].max())},
          open(R + f'out/ai_index_{name}_meta.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(out.round(3).to_string(index=False))
print('a', a, 'sigma', sig, 'model', obj, 'rounds', it)
