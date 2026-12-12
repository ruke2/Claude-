"""外れの分析の補助(README 2章)。AI 自身の誤差(実際 − AI 3着内率)が特徴量で予測できるか、AI 順位別の当たり方、ペース別の目的変数の幅。
python3 -I scripts/diag_extra.py --ai <models/ai_index>
"""
import os, sys, json, argparse
import numpy as np, pandas as pd
import lightgbm as lgb
ap = argparse.ArgumentParser(); ap.add_argument('--ai', required=True); ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '../out/'))
a = ap.parse_args(); AI = os.path.abspath(a.ai) + '/'; OUT = os.path.abspath(a.out) + '/'
sys.path.insert(0, AI + 'scripts')
from features import FEATS, FEATS_V2, FEATS_PED
FE = FEATS + FEATS_V2 + FEATS_PED
d = pd.read_csv(OUT + 'horse_level.csv.gz', dtype={'race_key': str}, low_memory=False)
feat = pd.read_csv(AI + 'data/features.csv', dtype={'race_key': str, 'horse_id': str}, low_memory=False)
X = d[['race_key', '馬番']].merge(feat[['race_key', '馬番'] + FE + ['y_reg']], on=['race_key', '馬番'], how='left')
X['place'] = X['place'].astype('category')
res = {}
# 1) AI 自身の誤差 e = y_top3 − q_ai を、AI と同じ特徴量 + AI スコアで予測できるか(レース単位5分割)
races = d['race_key'].unique(); rng = np.random.default_rng(0); fold = d['race_key'].map(dict(zip(races, rng.integers(0, 5, len(races))))).values
P = dict(learning_rate=0.03, num_leaves=15, min_data_in_leaf=200, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, seed=0, verbose=-1, num_threads=4)
XX = X[FE].copy(); XX['ai_s'] = d['s'].values; XX['q_ai'] = d['q_ai'].values
e = (d['y_top3'] - d['q_ai']).values
pr = np.zeros(len(d)); imp = np.zeros(XX.shape[1])
for k in range(5):
    tr, te = fold != k, fold == k
    m = lgb.train(P, lgb.Dataset(XX[tr], e[tr]), 200); pr[te] = m.predict(XX[te]); imp += m.feature_importance('gain')
res['AI誤差の予測 R2(CV)'] = float(1 - ((e - pr) ** 2).sum() / ((e - e.mean()) ** 2).sum())
res['AI誤差の予測 重要度上位'] = {k: round(float(v / imp.sum()), 4) for k, v in pd.Series(imp, XX.columns).sort_values(ascending=False).head(12).items()}
# 補正後の3着内率で対数損失がどれだけ下がるか(参考、CV)
q2 = np.clip(d['q_ai'] + pr, 0.003, 0.997)
ll = lambda y, q: -(y * np.log(q) + (1 - y) * np.log(1 - q))
res['3着内LL AI / 誤差補正後(CV) / 市場'] = [float(ll(d['y_top3'], d['q_ai']).sum()), float(ll(d['y_top3'], q2).sum()), float(ll(d['y_top3'], d['q_mk']).sum())]
# 2) AI 順位・人気順位ごとの3着内率と AI 3着内率
t = d.groupby(d['ai_rank'].clip(upper=8)).agg(n=('y_top3', 'size'), actual=('y_top3', 'mean'), q_ai=('q_ai', 'mean'), q_mk=('q_mk', 'mean'))
t2 = d.groupby(d['pop_rank'].clip(upper=8)).agg(n=('y_top3', 'size'), actual=('y_top3', 'mean'), q_ai=('q_ai', 'mean'), q_mk=('q_mk', 'mean'))
t.to_csv(OUT + 'calib_by_ai_rank.csv', encoding='utf-8-sig'); t2.to_csv(OUT + 'calib_by_pop_rank.csv', encoding='utf-8-sig')
# 3) ペース(事後)別の、目的変数 y_reg のレース内の幅(標準偏差)。スローでは着差が詰まり、L2 回帰での重みが小さくなる
d['y_reg'] = X['y_reg'].values
w = d.groupby('race_key').agg(pace=('race_pace', 'first'), sd=('y_reg', 'std'))
w['pc'] = pd.cut(w['pace'], [-99, -1, 1, 99], labels=['ハイ', 'ミドル', 'スロー'])
res['レース内の y_reg の標準偏差(ペース別の平均)'] = {str(k): round(float(v), 4) for k, v in w.groupby('pc', observed=True)['sd'].mean().items()}
# 4) AI 1位と1番人気が違うレースで、どちらが勝ったか
g = d.groupby('race_key')
ai1 = d.loc[g['s'].idxmax()].set_index('race_key'); p1 = d.loc[g['odds'].idxmin()].set_index('race_key')
diff = ai1['馬番'] != p1['馬番']
res['AI1位≠1番人気 のレース数'] = int(diff.sum())
res['そのとき AI1位の勝率 / 1番人気の勝率'] = [float((ai1.loc[diff, 'fin'] == 1).mean()), float((p1.loc[diff, 'fin'] == 1).mean())]
res['そのとき AI1位の単勝オッズ中央値'] = float(ai1.loc[diff, 'odds'].median())
json.dump(res, open(OUT + 'diag_extra.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1)); print(t.round(3)); print(t2.round(3))
