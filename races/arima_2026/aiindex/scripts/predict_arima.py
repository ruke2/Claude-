"""有馬記念 2026 の出走馬に古馬版 AI 指数を当てる(README 2.3 本番・2.5・3章)。
python3 -I scripts/predict_arima.py <タグ> [候補名]
- 入力: data/entries_arima2026_<タグ>.json(build_entries_arima.py)。候補は既定で out/eval_old_summary.json の final(無ければ model_choice_old.json の chosen)。
- 本番モデル: 2017年〜2026-12-20 の芝の学習行で、調整で決めた回数、シード 0・1・2。温度 a・σ は 2017〜2024年で学習したモデルの 2025年主対象の予測で推定。
  モデルは out/models_old/<候補>/ に保存し、次のタグでは読み直す(学習データは同じため)。
- 出力: out/ai_index_arima2026_<タグ>.csv、out/shap_arima2026_<タグ>.csv、out/factors_arima2026_<タグ>.csv、out/ai_index_arima2026_<タグ>_meta.json
- 検算: AI勝率の合計1、AI3着内率の合計3、SHAP の合計 = s − 出走馬内平均、要素の合計 = AI指数 − 50。
"""
import os, re, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
import lightgbm as lgb
from features import load_runs, load_ped, R
from features_old import build_old, FSET, NAMES_A, FEATS_A, FEATS_U
from features_v3 import NAMES3, GROUP3
from feat_names import NAMES
from train_eval_old import PARAMS, SEEDS, UPPER
from common import softmax_by_race, harville_top3, fit_temperature
import factors as F0

tag = sys.argv[1]
E = json.load(open(R + f'data/entries_arima2026_{tag}.json', encoding='utf-8'))
summ = R + 'out/eval_old_summary.json'
ch = json.load(open(R + 'out/model_choice_old.json'))
cand = sys.argv[2] if len(sys.argv) > 2 else (json.load(open(summ))['final'] if os.path.exists(summ) else ch['chosen'])
RACE = cand.startswith('R')  # 有馬記念専用モデル(README 7章)
if RACE:
    from train_race import FEATS as FEATS_RACE, weight as race_weight
    from features_r3 import build_race, NAMES_R3
    feats = FEATS_RACE[cand]; rounds = json.load(open(R + 'out/race/rounds_race.json'))[cand]
else:
    feats = FSET[cand]; rounds = ch['rounds'][cand]
    NAMES_R3 = {}
otag = f'{tag}_{cand}' if RACE else tag
JN = {**NAMES, **NAMES3, **NAMES_A, **NAMES_R3}
jname = lambda c: JN.get(c, c)

runs = load_runs()
runs = runs[runs['日付'] < E['日付']]
assert (runs['日付'] >= '2026-11-01').sum() > 1000 and (runs['芝ダ'] == '芝').sum() > 100000, '古馬の戦績(runs_old)が読めていない'
key = E['race_key']
rows = []
for h in E['出走馬']:
    rows.append({'race_key': key, '日付': E['日付'], '年': 2026, '場': E['場'], 'R': E['R'], 'レース名': E['レース名'], 'クラス': E['クラス'],
                 '芝ダ': E['芝ダ'], '距離': E['距離'], '回り': E['回り'], '内外': E['内外'], '馬場': E['馬場'], '着順': '', '枠': h.get('枠'),
                 '馬番': h['馬番'], '馬名': h['馬名'], 'horse_id': h['horse_id'], '性齢': h['性齢'], '斤量': h['斤量'], '騎手': h['騎手'],
                 '騎手ID': h['騎手ID'], '調教師': h['調教師'], '調教師ID': h['調教師ID'], '馬体重': h['馬体重'], '増減': h['増減'],
                 '条件_年齢': E['条件_年齢'], 'ラップ': '', 'タイム': '', '通過': '', '上がり3F': ''})
ped = load_ped()
fped = [{'horse_id': h['horse_id'], '父': h.get('父'), '母父': h.get('母父')} for h in E['出走馬'] if h.get('外国馬')]
if fped:  # 外国馬の父・母父は出馬表の値(JRA 出馬表ページ)
    ped = pd.concat([ped, pd.DataFrame(fped)], ignore_index=True)
f = (build_race if RACE else build_old)(pd.concat([runs, pd.DataFrame(rows)], ignore_index=True), ped)
f['place'] = f['place'].astype('category')
tgt = f[f['race_key'] == key].copy()
if not E['馬番確定']:
    tgt['umapos'] = 0.5
tgt['n'] = E['頭数']
hist = f[(f['race_key'] != key) & (f['turf_s'] == '芝') & (f['class'] != '新馬') & ~f['条件_年齢'].astype(str).str.contains('2歳') & (f['season'] >= 2017)]
if cand == 'C6':
    hist = hist[hist['clv'] >= 2.33]
UPR = {'OP', 'L', 'G3', '重賞', 'G2', 'G1'}
if cand == 'R2':
    hist = hist[(hist['class'].isin(UPR) & hist['dist'].between(2000, 3000)) | ((hist['place'].astype(str) == '中山') & (hist['dist'] >= 2200))]
hist = hist.sort_values(['date', 'race_key', '馬番'])
MD = R + f'out/models_old/{cand}/'
os.makedirs(MD, exist_ok=True)


def model(name, tr, seed):
    p = MD + f'{name}_seed{seed}.txt'
    if os.path.exists(p):
        return lgb.Booster(model_file=p)
    ds = lgb.Dataset(tr[feats], tr['y_reg'], weight=race_weight(tr) if cand in ('R1', 'R4') else None, categorical_feature=['place'])
    m = lgb.train(dict(PARAMS, seed=seed), ds, rounds)
    m.save_model(p)
    return m


tp = MD + 'temp.json'
if os.path.exists(tp):
    T = json.load(open(tp))
else:
    v = hist[(hist['season'] == 2025) & hist['class'].isin(UPPER) & hist['dist'].between(1800, 3000) & (hist['n'] >= 8)]
    if RACE:  # README 7.2: 温度は 2025年の、有馬記念と同じ条件の対象レースで推定
        v = f[(f['season'] == 2025) & (f['turf_s'] == '芝') & (f['n'] >= 8) & ((f['class'].isin(['G1', 'G2']) & f['dist'].between(2200, 2600))
              | ((f['place'].astype(str) == '中山') & (f['dist'] >= 2200) & f['class'].isin(UPR)))].copy()
        if 'x_cur_speed_cls' in feats:  # README 9.4 案(b)
            v['x_cur_speed_cls'] = np.nan
    s_v = np.mean([model('le2024', hist[hist['season'] <= 2024], sd).predict(v[feats]) for sd in SEEDS], axis=0)
    a = fit_temperature(s_v, v['race_key'].values, v['fin'].values)
    sig = float((pd.Series(s_v) - pd.Series(s_v).groupby(v['race_key'].values).transform('mean')).std())
    T = {'a': float(a), 'sigma': sig, 'train_max_date': str(hist['date'].max()), 'train_rows': len(hist), 'rounds': rounds}
    json.dump(T, open(tp, 'w'), ensure_ascii=False, indent=1)
ms = [model('prod', hist, sd) for sd in SEEDS]
X = tgt[feats]
s = np.mean([m.predict(X) for m in ms], axis=0)
ct = np.mean([m.predict(X, pred_contrib=True)[:, :-1] for m in ms], axis=0)
ct = ct - ct.mean(axis=0)
assert np.allclose(ct.sum(axis=1), s - s.mean(), atol=1e-6)
rk = np.zeros(len(tgt))
tgt['s'] = s
tgt['AI勝率'] = softmax_by_race(T['a'] * s, rk)
tgt['AI3着内率'] = harville_top3(tgt['AI勝率'].values, rk)
tgt['AI指数'] = (50 + 10 * (s - s.mean()) / T['sigma']).clip(0, 100)
tgt['AI順位'] = pd.Series(s, index=tgt.index).rank(ascending=False, method='first').astype(int)
up, dn = [], []
for row in ct:
    o = np.argsort(row)
    up.append('; '.join(f'{jname(feats[j])} {row[j] * 10 / T["sigma"]:+.1f}' for j in o[::-1][:3] if row[j] > 0))
    dn.append('; '.join(f'{jname(feats[j])} {row[j] * 10 / T["sigma"]:+.1f}' for j in o[:3] if row[j] < 0))
tgt['押し上げた要因(指数pt)'] = up; tgt['押し下げた要因(指数pt)'] = dn
by = {h['horse_id']: h for h in E['出走馬']}
for c in ['馬番_由来', '騎手', '騎手_由来', '馬体重_由来']:
    tgt[c] = tgt['horse_id'].map(lambda x: by[x].get(c, ''))
out = tgt[['馬番', '馬名', 'horse_id', 'AI指数', 'AI順位', 'AI勝率', 'AI3着内率', 's', '押し上げた要因(指数pt)', '押し下げた要因(指数pt)',
           '騎手', '騎手_由来', 'jk_rate', '馬番_由来', '馬体重_由来']].sort_values('AI順位')
if not E['馬番確定']:  # 監査 N-3: 枠順確定前の番号は登録順の仮番号で、本当の馬番ではない
    out.insert(1, '仮番号(登録順)', out['馬番'])
    out['馬番'] = pd.NA
stage_reg = '登録段階' in str(E['入力'])
out['馬場_仮定'] = E['馬場']
adopted = re.match(r'\d{4}', tag) is not None and tag[:4] >= '1225' or tag.startswith('test')  # ユーザー決定 12/24(claude/hq cf218be): 1227 版以降は条件付きで正式採用
head = (f'有馬記念専用AI指数 {cand}(学習は2026-12-20まで)。事前登録(README 7章)の採用ルールを通った候補。採用の可否はユーザー判断待ち。比べる基準は C4。' if RACE else
        f'古馬版AI指数 {cand}(学習は2026-12-20まで)。条件付きで正式採用(ユーザー決定 12/24)・人気順に届かない。条件: 2026年では C2 に対する改善を確認できなかった。人気順・市場には届かない。C4 と C5 は区別できない。'
        if adopted else f'古馬版AI指数 {cand}(学習は2026-12-20まで)。参考値: 検証期間の主対象で人気順の並びに届かない。正式採用はユーザー承認待ち。')
out['注記'] = (head
             + (f'出走{len(out)}頭(枠順確定)。' if E['馬番確定'] else
                (f'登録段階({len(out)}頭、勝率は登録全頭で合計1)。特徴量の頭数は出走可能頭数の{E["頭数"]}を入れた。出走馬内の z・順位・先行馬の数は登録{len(out)}頭で計算した。'
                 if stage_reg else f'出馬表段階・枠順未確定({len(out)}頭、馬番は未定で位置は中央0.5)。特徴量の頭数・出走馬内の z・順位・先行馬の数は出走{len(out)}頭で計算した。')))
fr = [h['馬名'] for h in E['出走馬'] if h.get('外国馬')]
out['評価'] = out['馬名'].map(lambda n: '戦績データ無し(外国馬、K-12)。数値は参考にならない。騎手の成績(jk_rate)は JRA での過去の騎乗から計算した値' if n in fr else '')
out['注記'] = out['注記'] + (f'勝率・3着内率は{len(out)}頭(外国馬 {"・".join(fr)} を含む)で合計1・3。外国馬は JRA の戦績が無く、特徴量のほとんどが欠損で評価できない。' if fr else '')
if str(E['入力']).endswith('.csv'):  # 入力の出馬表との照合(馬番・騎手)
    src = pd.read_csv(R + E['入力'] if not os.path.isabs(E['入力']) else E['入力'], dtype=str).fillna('')
    src['馬名'] = src['馬名'].str.replace(r'\s+', '', regex=True)
    sm = src.set_index('馬名')
    nm = out['馬名'].str.replace(r'\s+', '', regex=True)
    assert set(nm) == set(sm.index) and len(out) == len(sm), '出馬表と馬名が合わない'
    assert all(str(a).replace(' ', '') == str(sm.loc[n, '騎手']).replace(' ', '') for n, a in zip(nm, out['騎手'])), '騎手が出馬表と合わない'
    if E['馬番確定']:
        assert all(int(a) == int(sm.loc[n, '馬番']) for n, a in zip(nm, out['馬番'])), '馬番が出馬表と合わない'
assert abs(out['AI勝率'].sum() - 1) < 1e-9 and abs(out['AI3着内率'].sum() - min(3, len(out))) < 1e-6
out.to_csv(R + f'out/ai_index_arima2026_{otag}.csv', index=False, encoding='utf-8-sig')
pd.DataFrame(ct, columns=feats, index=tgt['馬名'].values).to_csv(R + f'out/shap_arima2026_{otag}.csv', encoding='utf-8-sig')
# 要素別(factors.py の対応表 + 古馬版の追加分)
f2g = dict(F0.f2g)
f2g.update(GROUP3)
f2g.update({'a_age': 'その他', 'a_gelding': 'その他', 'a_age3_in_open': 'その他', 'a_kinryo_rel': 'その他', 'a_kinryo_diff': 'その他',
            'a_n365': 'その他', 'a_long_rest': 'その他', 'a_long_top3': '適性', 'a_long_best_finpct': '適性', 'a_g1_n': 'レースレベル',
            'a_g1_best_finpct': 'レースレベル', 'a_g12_top3': 'レースレベル', 'a_l_pace_front': '展開・脚質', 'a_n_hipace_top3': '展開・脚質'})
f2g.update({'r_nak_tdiff': '適性', 'r_lgg_tdiff': '適性', 'r_g1_tdiff': 'レースレベル', 'r_jk_grade_rate': '騎手調教師', 'r_gen_gap3': 'その他'})
for c in FEATS_U:
    f2g[c] = ('騎手調教師' if c.startswith('u_jk') else '展開・脚質' if c in ('u_fastest_pace', 'u_hipace_best_finpct', 'u_slowfin_top3rate', 'u_field_nfront', 'u_field_front_share')
              else 'その他' if c in ('u_runs_since_rest', 'u_winter_top3rate', 'u_bw_vs_top3', 'u_tr_east_share', 'u_transport') else '適性')
assert set(feats) <= set(f2g), set(feats) - set(f2g)
k = 10 / T['sigma']
G = pd.DataFrame(ct, columns=feats).T.groupby(lambda c: f2g[c]).sum().T * k
G = G[[g for g in F0.ORDER if g in G.columns]]
G['合計'] = G.sum(axis=1)
G.insert(0, 'AI指数', tgt['AI指数'].values); G.insert(0, 'AI順位', tgt['AI順位'].values); G.insert(0, '馬名', tgt['馬名'].values)
ok = G['AI指数'].between(0.01, 99.99)
assert (G.loc[ok, '合計'] - (G.loc[ok, 'AI指数'] - 50)).abs().max() < 1e-6
G.sort_values('AI順位').round(2).to_csv(R + f'out/factors_arima2026_{otag}.csv', index=False, encoding='utf-8-sig')
pd.DataFrame([{'要素': f2g[c], '特徴量': c, '日本語名': jname(c)} for c in feats]).to_csv(R + f'out/factor_map_{cand}.csv', index=False, encoding='utf-8-sig')
json.dump({'tag': otag, 'cand': cand, '採用': ('有馬記念専用の候補。採用の可否はユーザー判断待ち' if RACE else '条件付きで正式採用(ユーザー決定 12/24、claude/hq cf218be)' if adopted else '参考値(承認前)'), **T, 'entries': E['入力'], '馬番確定': E['馬番確定'], '頭数': E['頭数'], '外国馬': fr, '勝率の合計の扱い': f'{len(out)}頭で勝率合計1・3着内率合計3' + (f'(外国馬 {"・".join(fr)} を含む。戦績データ無しで数値は参考にならない)' if fr else ''), '頭数_説明': ('特徴量の頭数(n)の値。' + (f'出走頭数{len(out)}。出走馬内の z・順位・先行馬の数も出走{len(out)}頭で計算' if not stage_reg else f'登録{len(out)}頭だが、出走可能頭数(フルゲート)の{E["頭数"]}を入れた。出走馬内の z・順位・先行馬の数は登録{len(out)}頭で計算')), '馬場': E['馬場']},
          open(R + f'out/ai_index_arima2026_{otag}_meta.json', 'w'), ensure_ascii=False, indent=1)
pd.set_option('display.width', 250)
print(out.drop(columns=['horse_id', 's']).round(3).to_string(index=False))
print('cand', cand, 'a', round(T['a'], 3), 'sigma', round(T['sigma'], 4), '勝率合計', round(out['AI勝率'].sum(), 6), '3着内率合計', round(out['AI3着内率'].sum(), 6))
