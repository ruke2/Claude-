"""[有馬記念 2026 分析担当の写し] 元: models/error_analysis/scripts/post_race.py(claude/model-error-analysis 0077fe4)。
変更は3点だけ: (1) 過去走のCSVを --runs で指定(古馬版の学習データ。既定は元と同じ <ai>/data/runs_2yo.csv)、
(2) 市場の Harville を自前の関数にした(AI のスクリプトを import しない。定義は common.harville_top3 と同じ)、
(3) --append は LEDGER.md に書かず、追記案を out/ledger_row_<race>.txt に書く(親の確認後に手で追記する)。
レース後の外れの分析(README 4章の手順 1)。1レースの AI 指数と結果から、外れの馬・型を出し、台帳の行を作る。
python3 -I scripts/post_race.py --ai <models/ai_index> --index <AI指数CSV> --result <結果CSV> \
    --date 2026-12-13 --race 阪神JF2026 --turf 芝 --dist 1600 --cls G1 [--lap 12.3-10.8-...] [--append]
- AI指数CSV: AIモデル部 predict_race.py の出力(馬番, 馬名, horse_id, s, AI順位, AI3着内率, jk_rate など)。
- 結果CSV: 列 馬番, 着順(数字。中止・除外は空や文字)、人気。任意で 単勝オッズ、通過(例 3-3-2-1)。
出力: out/post_<race>.md(人が読む要約)、out/post_<race>.csv(馬ごと)。--append で LEDGER.md の 3章に1行足す。
"""
import os, sys, argparse
import numpy as np, pandas as pd
from scipy.stats import spearmanr
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, '../../../../models/error_analysis/scripts')))
from ledger_rules import tag, tag_race

ap = argparse.ArgumentParser()
for k in ['ai', 'index', 'result', 'date', 'race', 'turf', 'cls']:
    ap.add_argument('--' + k, required=True)
ap.add_argument('--dist', type=int, required=True)
ap.add_argument('--lap', default=None)
ap.add_argument('--runs', default=None)
ap.add_argument('--append', action='store_true')
ap.add_argument('--out', default=os.path.join(HERE, '../out/'))
a = ap.parse_args()
AI = os.path.abspath(a.ai) + '/'; OUT = os.path.abspath(a.out) + '/'


def pace_of(lap, dist):
    v = [float(x) for x in str(lap).split('-')]
    seg = [dist - 200 * (len(v) - 1)] + [200] * (len(v) - 1)
    cd, ct = 0, 0.0
    for L, t in zip(seg, v):
        if cd + L >= 600:
            return ct + t * (600 - cd) / L - sum(v[-3:])
        cd += L; ct += t


ix = pd.read_csv(a.index, dtype={'horse_id': str})
rs = pd.read_csv(a.result)
d = ix.merge(rs, on='馬番', how='left', suffixes=('', '_res'))
d['fin'] = pd.to_numeric(d['着順'], errors='coerce')
d = d[d['fin'].notna() | d['着順'].astype(str).str.contains('中止')].copy()   # 取消・除外は除く。中止は最下位扱い
d['fin_r'] = d['fin'].fillna(len(d))
d['pop'] = pd.to_numeric(d['人気'], errors='coerce')
d['ai_rank'] = d['s'].rank(ascending=False, method='first').astype(int)
d['pop_rank'] = d['pop'].rank(method='first')
# 過去の走から状況を作る(レース当日より前)
runs = pd.read_csv(a.runs or AI + 'data/runs_2yo.csv', dtype={'horse_id': str, 'race_key': str}, low_memory=False)
runs = runs[runs['日付'] < a.date].copy()
runs['f'] = pd.to_numeric(runs['着順'], errors='coerce')
runs = runs[~runs['着順'].astype(str).str.contains('取消|除外')]
runs['n'] = runs.groupby('race_key')['馬番'].transform('size')
runs = runs.sort_values(['horse_id', '日付'])
sit = []
for hid in d['horse_id']:
    h = runs[runs['horse_id'] == hid]
    if len(h) == 0:
        sit.append({'nrun': 0}); continue
    last = h.iloc[-1]
    sit.append({'nrun': len(h), 'nwin': int((h['f'] == 1).sum()),
                'interval': (pd.Timestamp(a.date) - pd.Timestamp(last['日付'])).days, 'distdiff': a.dist - int(last['距離']),
                'first_surface': int(not (h['芝ダ'] == a.turf).any()), 'l_pop': pd.to_numeric(last['人気'], errors='coerce'),
                'l_finpct': (last['f'] - 1) / max(last['n'] - 1, 1) if pd.notna(last['f']) else 1.0})
S = pd.DataFrame(sit, index=d.index)
d = pd.concat([d, S], axis=1)
recs = d.to_dict('records')
d['型'] = ['; '.join(f'{i} {n}' for i, n, _ in tag({k: v for k, v in r.items() if not (isinstance(v, float) and np.isnan(v))})) for r in recs]
d['外れ'] = np.select([(d['fin_r'] <= 3) & (d['ai_rank'] - d['pop_rank'] >= 5), (d['fin_r'] > 3) & (d['ai_rank'] <= 3) & (d['pop_rank'] - d['ai_rank'] >= 5),
                      (d['fin_r'] <= 3) & (d['ai_rank'] >= 7), (d['fin_r'] > 3) & (d['ai_rank'] <= 3)],
                     ['見逃し(人気は見ていた)', '過大評価(人気は見限っていた)', '見逃し', '過大評価'], '')
sp_ai = spearmanr(d['s'], -d['fin_r']).statistic
sp_pop = spearmanr(-d['pop'], -d['fin_r']).statistic
ai_top3 = int((d.nsmallest(3, 'ai_rank')['fin_r'] <= 3).sum()); pop_top3 = int((d.nsmallest(3, 'pop_rank')['fin_r'] <= 3).sum())
# 確率の指標(README 9章: 順位と確率を必ず並べる)。上位3着 PL 負対数尤度(勝率から)と3着内対数損失(3着内率から)
def pl3(p):
    o = d.assign(_p=p).sort_values('fin_r', kind='stable'); used = 0.0; t = 0.0
    for v in o['_p'].values[:3]:
        t -= np.log(max(v, 1e-12) / max(1 - used, 1e-12)); used += v
    return t
def ll3(q):
    q = np.clip(np.asarray(q, float), 1e-6, 1 - 1e-6); y = (d['fin_r'] <= 3).astype(int).values
    return float(-(y * np.log(q) + (1 - y) * np.log(1 - q)).sum())
prob = {}
if 'AI勝率' in d.columns:
    prob['AI'] = (pl3(d['AI勝率'].values), ll3(d['AI3着内率'].values) if 'AI3着内率' in d.columns else np.nan)
od = pd.to_numeric(d.get('単勝オッズ', pd.Series(np.nan, index=d.index)), errors='coerce')
if od.notna().all():
    pm = (1 / od) / (1 / od).sum()
    def harville_top3(p):
        p = np.asarray(p, float); q = p.copy(); n = len(p)
        for j in range(n):
            for k in range(n):
                if k == j: continue
                p2 = p[j] * p[k] / (1 - p[j]); q[k] += p2
                for i in range(n):
                    if i in (j, k): continue
                    q[i] += p2 * p[i] / (1 - p[j] - p[k])
        return q
    prob['市場'] = (pl3(pm.values), ll3(harville_top3(pm.values)))
prob_txt = '; '.join(f'{k} 上位3着PL {v[0]:.3f}・3着内LL {v[1]:.3f}' for k, v in prob.items()) or '確率の列が無い'
race = {'class': a.cls, 'dist': a.dist, 'n': len(d)}
if a.lap:
    race['pace'] = pace_of(a.lap, a.dist)
if '通過' in d.columns:
    w = d[d['fin'] == 1]
    if len(w):
        race['win_c4pct'] = float(str(w['通過'].iloc[0]).split('-')[-1]) / len(d)
rt = tag_race(race)
os.makedirs(OUT, exist_ok=True)
cols = ['馬番', '馬名', 'ai_rank', 'pop_rank', 'fin', 'AI指数', 'AI3着内率', 'nrun', 'interval', 'distdiff', 'first_surface', 'l_pop', 'jk_rate', '外れ', '型']
d.sort_values('fin_r')[[c for c in cols if c in d.columns]].to_csv(OUT + f'post_{a.race}.csv', index=False, encoding='utf-8-sig')
L = [f'# レース後の外れの分析: {a.race}({a.date}、{a.turf}{a.dist}m、{a.cls}、{len(d)}頭)', '',
     f'- AI 指数: {a.index}。結果: {a.result}。',
     f'- 順位: Spearman(スコアと着順) AI {sp_ai:.4f} / 人気順 {sp_pop:.4f}。上位3頭の3着内数: AI {ai_top3} / 人気 {pop_top3}。',
     f'- 確率: {prob_txt}(小さいほど良い。市場は結果CSVの単勝オッズがあるときだけ)。',
     f'- レースの状況: ' + (', '.join(f'{k}={v:.3f}' if isinstance(v, float) else f'{k}={v}' for k, v in race.items())),
     f'- 当てはまったレースの型: ' + ('; '.join(f'{i} {n}' for i, n in rt) if rt else 'なし'), '',
     '| 着順 | 馬番 | 馬名 | AI順位 | 人気 | 外れ | 当てはまった馬の型 |', '|---|---|---|---|---|---|---|']
for _, r in d.sort_values('fin_r').iterrows():
    L.append(f"| {'' if pd.isna(r['fin']) else int(r['fin'])} | {int(r['馬番'])} | {r['馬名']} | {r['ai_rank']} | {'' if pd.isna(r['pop']) else int(r['pop'])} | {r['外れ']} | {r['型']} |")
miss = d[d['外れ'] != '']
from collections import Counter
cnt = Counter(t.split(' ')[0] for x in miss['型'] for t in x.split('; ') if t)
L += ['', '- 外れの馬に多かった型: ' + (', '.join(f'{k}×{v}' for k, v in cnt.most_common()) if cnt else 'なし'),
      '- 台帳の型に当てはまらない外れは、新しい型の候補として README 4章の手順で調べる。']
open(OUT + f'post_{a.race}.md', 'w').write('\n'.join(L) + '\n')
print('\n'.join(L))
if a.append:
    row = f"| {a.date} | {a.race} | {sp_ai:.4f} | {sp_pop:.4f} | {', '.join(i for i, _ in rt) or '−'}; 外れ馬 {', '.join(f'{k}×{v}' for k, v in cnt.most_common()) or '−'} | AI上位3頭の3着内 {ai_top3}、人気 {pop_top3}。out/post_{a.race}.md |"
    p = OUT + f'ledger_row_{a.race}.txt'
    open(p, 'w').write(row + '\n')
    print('LEDGER.md への追記案:', p, row)
