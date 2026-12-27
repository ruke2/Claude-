"""(B) 帯内の識別力の見直し(分析部の指摘 12/12、評価方法の見直しでモデル変更ではない)。
元の帯内 AUC は、別々のレースの馬を同じ帯にまとめて比べるので、スコアの尺度がレースでそろうだけで上がりうる。
(1) レース内の順位率: s をレース内で順位率(0〜1)にしてから、元と同じ帯ごとの AUC(ペア数で重み付け)。
(2) 同じレース内のペア: 同じレース・同じオッズ帯の (3着内, 3着外) のペアだけで、s が3着内の方が高い割合(同点 0.5)。
市場(q_mk、帯内のオッズの違い)も同じ方法で並べる。レース単位ブートストラップ 2,000回(シード0)。
python3 -I scripts/band_within_race.py [版] → out/eval_band_within_race.csv
"""
import os, sys
import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
ver = sys.argv[1] if len(sys.argv) > 1 else 'regression+v2+ped'
BANDS = [1, 3, 6, 10, 20, 50, np.inf]
p = pd.read_csv(R + 'out/pred_test.csv', dtype={'race_key': str})
d = p[(p['model'] == ver) & (p['turf'] == 1)].copy()
d['band'] = pd.cut(d['odds'], BANDS, right=False, labels=False)
d['s_rk'] = d.groupby('race_key')['s'].rank(pct=True)
d['mk_rk'] = d.groupby('race_key')['q_mk'].rank(pct=True)
races = d['race_key'].unique()


def pooled(dd, col, w):
    num = den = 0.0
    for b, g in dd.groupby('band'):
        y = g['y_top3'].values; ww = w[g.index]
        if y.min() == y.max():
            continue
        a = roc_auc_score(y, g[col].values, sample_weight=ww)
        pr = (ww * y).sum() * (ww * (1 - y)).sum()
        num += a * pr; den += pr
    return num / den


# (2) 同じレース内のペア: レースごとに 一致数 と ペア数 を数える
def race_pairs(col):
    out = {}
    for rk, g in d.groupby('race_key'):
        c = n = 0.0
        for b, h in g.groupby('band'):
            pos = h.loc[h['y_top3'] == 1, col].values; neg = h.loc[h['y_top3'] == 0, col].values
            if len(pos) and len(neg):
                diff = pos[:, None] - neg[None, :]
                c += (diff > 0).sum() + 0.5 * (diff == 0).sum(); n += diff.size
        out[rk] = (c, n)
    return pd.DataFrame(out, index=['c', 'n']).T


rp = {col: race_pairs(col) for col in ['s', 'q_mk']}
w1 = pd.Series(1.0, index=d.index)
rows = []
res = {'元(プール、s)': pooled(d, 's', w1), '(1) レース内の順位率': pooled(d, 's_rk', w1),
       '(1) 市場 レース内の順位率': pooled(d, 'mk_rk', w1),
       '(2) 同じレース内のペア': rp['s']['c'].sum() / rp['s']['n'].sum(), '(2) 市場 同じレース内のペア': rp['q_mk']['c'].sum() / rp['q_mk']['n'].sum()}
rng = np.random.default_rng(0)
idx_by_race = d.groupby('race_key').indices
boot = {k: [] for k in res}
for _ in range(2000):
    pick = rng.choice(races, len(races), replace=True)
    cnt = pd.Series(pick).value_counts()
    w = pd.Series(0.0, index=d.index)
    for rk, k in cnt.items():
        w.iloc[idx_by_race[rk]] = k
    boot['元(プール、s)'].append(pooled(d, 's', w)); boot['(1) レース内の順位率'].append(pooled(d, 's_rk', w))
    boot['(1) 市場 レース内の順位率'].append(pooled(d, 'mk_rk', w))
    for col, k in [('s', '(2) 同じレース内のペア'), ('q_mk', '(2) 市場 同じレース内のペア')]:
        x = rp[col].loc[cnt.index].mul(cnt.values, axis=0)
        boot[k].append(x['c'].sum() / x['n'].sum())
for k, v in res.items():
    lo, hi = np.percentile(boot[k], [2.5, 97.5])
    rows.append({'方法': k, '帯内AUC': v, '95%下': lo, '95%上': hi, '0.5以下の割合': float(np.mean(np.array(boot[k]) <= 0.5))})
t = pd.DataFrame(rows)
t.insert(0, '版', ver)
t['レース数'] = len(races); t['同じレース内のペア数'] = int(rp['s']['n'].sum())
# 帯ごと(2)
per = []
for b, g in d.groupby('band'):
    c = n = 0.0
    for rk, h in g.groupby('race_key'):
        pos = h.loc[h['y_top3'] == 1, 's'].values; neg = h.loc[h['y_top3'] == 0, 's'].values
        if len(pos) and len(neg):
            diff = pos[:, None] - neg[None, :]; c += (diff > 0).sum() + 0.5 * (diff == 0).sum(); n += diff.size
    per.append({'帯': f'[{BANDS[int(b)]},{BANDS[int(b)+1]})', '同じレース内のペア数': int(n), 'AUC_同じレース内': c / n if n else np.nan})
t.to_csv(R + 'out/eval_band_within_race.csv', index=False, encoding='utf-8-sig')
pd.DataFrame(per).to_csv(R + 'out/eval_band_within_race_byband.csv', index=False, encoding='utf-8-sig')
print(t.round(4).to_string(index=False)); print(pd.DataFrame(per).round(4).to_string(index=False))
