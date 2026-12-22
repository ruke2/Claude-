"""v3 で出走馬の AI 指数を出す(predict_race.py と同じ手順。特徴量は build_v3、版は v3/out/model_choice_v3.json の chosen)。
python3 -I v3/predict_v3.py asahifs2026 1218
→ out/ai_index_asahifs2026_v3_<タグ>.csv(公開用: publish.py と同じ列)、v3/out/shap_<名>_v3_<タグ>.csv、v3/out/factors_<名>_v3_<タグ>.csv、*_meta.json
- 温度 a・σ: 2015〜2024年で学習したモデルで2025年を予測して推定。本番: 2015年〜本番の前日までの全データで学習(回数は model_choice_v3.json)。
"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import warnings; warnings.filterwarnings('ignore')
import numpy as np
import pandas as pd
from features import load_runs, load_ped, R
from features_v3 import build_v3, FSET3, NAMES3, GROUP3
from train_eval import train
from feat_names import name as jname0
from common import softmax_by_race, harville_top3, fit_temperature
import factors as FA

name, tag = sys.argv[1], sys.argv[2]
ver = sys.argv[3] if len(sys.argv) > 3 else None
jname = lambda c: NAMES3.get(c, jname0(c))
E = json.load(open(R + f'data/entries_{name}.json', encoding='utf-8'))
ch = json.load(open(HERE + '/out/model_choice_v3.json'))
ver = ver or ch['chosen']
feats = FSET3[ver]; it = ch[ver]['best_iter']
pub = R + f'out/ai_index_{name}_v3_{tag}.csv'
assert not os.path.exists(pub), f'既にある(上書きしない): {pub}'
runs = load_runs()
date = E['日付']; key = E['race_key']
runs = runs[runs['日付'] < date]
rows = [{'race_key': key, '日付': date, '年': int(date[:4]), '場': E['場'], 'R': E['R'], 'レース名': E['レース名'], 'クラス': E['クラス'],
         '芝ダ': E['芝ダ'], '距離': E['距離'], '回り': E['回り'], '内外': E.get('内外', ''), '馬場': E.get('馬場', '良'),
         '着順': '', '枠': h.get('枠'), '馬番': h['馬番'], '馬名': h['馬名'], 'horse_id': str(h['horse_id']),
         '性齢': h['性齢'], '斤量': h['斤量'], '騎手': h.get('騎手', ''), '騎手ID': str(h.get('騎手ID', '')),
         '調教師': h.get('調教師', ''), '調教師ID': str(h.get('調教師ID', '')), '馬体重': h.get('馬体重'), '増減': h.get('増減'),
         '条件_年齢': '2歳'} for h in E['出走馬']]
f = build_v3(pd.concat([runs, pd.DataFrame(rows)], ignore_index=True), load_ped())
f['place'] = f['place'].astype('category')
tgt = f[f['race_key'] == key].copy()
assert len(tgt) == len(E['出走馬'])
hist = f[(f['race_key'] != key) & (f['class'] != '新馬')].sort_values(['date', 'race_key', '馬番'])
m1, _ = train(hist[hist['season'] <= 2024], 'regression', rounds=it, feats=feats)
v = hist[hist['season'] == 2025]
s_v = m1.predict(v[feats], raw_score=True)
a = fit_temperature(s_v, v['race_key'].values, v['fin'].values)
sig = pd.Series(s_v).groupby(v['race_key'].values).transform(lambda x: x - x.mean()).std()
m2, _ = train(hist, 'regression', rounds=it, feats=feats)
s = m2.predict(tgt[feats], raw_score=True)
rk = np.zeros(len(tgt))
tgt['AI勝率'] = softmax_by_race(a * s, rk)
tgt['AI3着内率'] = harville_top3(tgt['AI勝率'].values, rk)
tgt['s'] = s
tgt['AI指数'] = (50 + 10 * (s - s.mean()) / sig).clip(0, 100)
tgt['AI順位'] = pd.Series(s, index=tgt.index).rank(ascending=False, method='first').astype(int)
ct = m2.predict(tgt[feats], pred_contrib=True)[:, :-1]
ct = ct - ct.mean(axis=0)
assert np.allclose(ct.sum(axis=1), s - s.mean(), atol=1e-6)
up, dn = [], []
for row in ct:
    o = np.argsort(row)
    up.append('; '.join(f'{jname(feats[j])} {row[j]:+.3f}' for j in o[::-1][:3] if row[j] > 0))
    dn.append('; '.join(f'{jname(feats[j])} {row[j]:+.3f}' for j in o[:3] if row[j] < 0))
tgt['押し上げた要因'] = up; tgt['押し下げた要因'] = dn
pd.DataFrame(ct, columns=[jname(c) for c in feats], index=tgt['馬名'].values).to_csv(HERE + f'/out/shap_{name}_v3_{tag}.csv', encoding='utf-8-sig')
# 要素別(factors.py と同じ割り当て。v3 の追加分は GROUP3)
f2g = {**FA.f2g, **GROUP3}
assert set(feats) <= set(f2g)
g = pd.DataFrame(ct, columns=feats).T.groupby(lambda c: f2g[c]).sum().T.reindex(columns=FA.ORDER, fill_value=0.0) * (10 / sig)
g['合計'] = g.sum(axis=1); g.index = tgt.index
# 公開用(publish.py と同じ列)
eh = pd.DataFrame(E['出走馬']).set_index('馬名')
tgt['騎手_由来'] = tgt['馬名'].map(eh['騎手_由来']) if '騎手_由来' in eh else '出馬表'
tgt['馬体重_由来'] = tgt['馬名'].map(eh['馬体重_由来'])
tgt['入力の馬番'] = tgt['馬名'].map(eh['馬番']); tgt['枠'] = tgt['馬名'].map(eh.get('枠', pd.Series(dtype=float)))
tgt['騎手'] = tgt['馬名'].map(eh['騎手']); tgt['馬体重'] = tgt['馬名'].map(eh['馬体重']); tgt['増減'] = tgt['馬名'].map(eh['増減'])
if E.get('馬番確定'):
    tgt['馬番'] = tgt['入力の馬番'].astype(int); tgt['仮番'] = ''
else:
    tgt['馬番'] = ''; tgt['仮番'] = tgt['入力の馬番'].astype(int); tgt['枠'] = ''
cols = ['AI順位', '馬番', '馬名', 'AI指数', 'AI勝率', 'AI3着内率', '押し上げた要因', '押し下げた要因',
        '枠', '仮番', '騎手', '騎手_由来', '馬体重', '増減', '馬体重_由来', 's']
GE = ['要素_' + c for c in FA.ORDER + ['合計']]
out = tgt[cols].join(g.set_axis(GE, axis=1)).sort_values('AI順位')
n = len(out)
assert abs(out['AI勝率'].sum() - 1) < 1e-9 and abs(out['AI3着内率'].sum() - min(3, n)) < 1e-6
assert sorted(out['AI順位']) == list(range(1, n + 1))
ok = out['AI指数'].between(0.01, 99.99)
assert (out.loc[ok, '要素_合計'] - (out.loc[ok, 'AI指数'] - 50)).abs().max() < 1e-6
out['版'] = f'v3({ver})・採用条件を満たさない(参考)'
out.to_csv(pub, index=False, encoding='utf-8-sig')
out[['馬番', '馬名', 'AI順位', 'AI指数'] + GE].set_axis(['馬番', '馬名', 'AI順位', 'AI指数'] + FA.ORDER + ['合計'], axis=1).round(3).to_csv(HERE + f'/out/factors_{name}_v3_{tag}.csv', index=False, encoding='utf-8-sig')
json.dump({'version': ver, 'rounds': it, 'a': a, 'sigma': sig, 'train_rows': len(hist), 'train_max_date': str(hist['date'].max()), 'n_feats': len(feats)},
          open(HERE + f'/out/ai_index_{name}_v3_{tag}_meta.json', 'w'), ensure_ascii=False, indent=1, default=str)
pd.set_option('display.width', 250); pd.set_option('display.max_colwidth', 80)
print(out[['AI順位', '馬番', '馬名', 'AI指数', 'AI勝率', 'AI3着内率'] + GE].round(3).to_string(index=False))
print('version', ver, 'a', a, 'sigma', sig, 'rounds', it, 'AI勝率の合計', out['AI勝率'].sum(), 'AI3着内率の合計', out['AI3着内率'].sum())
