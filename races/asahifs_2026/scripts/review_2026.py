"""朝日杯FS 2026 の事後成績(参考、1レース)。PL(上位3着の負対数尤度)・3着内LL(Harville、1頭あたり平均)・Spearman(着順)・上位3/8頭の3着内数。
python3 -I scripts/review_2026.py <AI現行 _1220> <AI v3 _v3_1220>
"""
import sys, itertools, numpy as np, pandas as pd
from scipy.stats import spearmanr
res = pd.read_csv('data/result_2026.csv', encoding='utf-8-sig')
o14 = pd.read_csv('data/odds_1220_1430_tanpuku.csv', encoding='utf-8-sig')
ai = pd.read_csv(sys.argv[1], encoding='utf-8-sig'); v3 = pd.read_csv(sys.argv[2], encoding='utf-8-sig')
fin = dict(zip(res['馬番'], res['着順'])); order = res.sort_values('着順')['馬番'].tolist()
def norm(d): s = sum(d.values()); return {k: v / s for k, v in d.items()}
P = {'AI(当日馬体重版)': norm(dict(zip(ai['馬番'].astype(int), ai['AI勝率']))),
     'v3(参考)': norm(dict(zip(v3['馬番'].astype(int), v3['AI勝率']))),
     '人気(確定)': norm(dict(zip(res['馬番'], 1 / res['単勝オッズ']))),
     '人気(14:30)': norm(dict(zip(o14['馬番'], 1 / o14['単勝'])))}
def pl(p):
    a, b, c = order[:3]; return -np.log(p[a] * p[b] / (1 - p[a]) * p[c] / (1 - p[a] - p[b]))
def top3(p):
    q = {k: 0.0 for k in p}
    for a, b, c in itertools.permutations(p, 3):
        x = p[a] * p[b] / (1 - p[a]) * p[c] / (1 - p[a] - p[b]); q[a] += x; q[b] += x; q[c] += x
    assert abs(sum(q.values()) - 3) < 1e-9; return q
rows = []
for k, p in P.items():
    assert abs(sum(p.values()) - 1) < 1e-9 and len(p) == 18
    q = top3(p); y = {b: int(fin[b] <= 3) for b in p}
    ll = -np.mean([y[b] * np.log(q[b]) + (1 - y[b]) * np.log(1 - q[b]) for b in p])
    rank = pd.Series(p).rank(ascending=False, method='first')
    rho = spearmanr([rank[b] for b in p], [fin[b] for b in p])[0]
    t3 = sum(fin[b] <= 3 for b in rank[rank <= 3].index); t8 = sum(fin[b] <= 3 for b in rank[rank <= 8].index)
    w = order[0]
    rows.append({'予想': k, 'PL': round(pl(p), 3), '3着内LL': round(ll, 3), 'Spearman': round(rho, 3), '上位3頭の3着内': t3, '上位8頭の3着内': t8,
                 '1着馬の勝率': round(p[w], 3), '1着馬の順位': int(rank[w]), '2着馬の順位': int(rank[order[1]]), '3着馬の順位': int(rank[order[2]])})
d = pd.DataFrame(rows); d.to_csv('out/review_2026_scores.csv', index=False, encoding='utf-8-sig'); print(d.to_string(index=False))
# 馬ごと
m = res[['着順', '馬番', '馬名', '人気', '単勝オッズ', '通過', '上り3F']].merge(ai[['馬番', 'AI順位', 'AI指数']], on='馬番').merge(v3[['馬番', 'AI順位']].rename(columns={'AI順位': 'v3順位'}), on='馬番')
m.to_csv('out/review_2026_ranks.csv', index=False, encoding='utf-8-sig'); print(m.to_string(index=False))
# 1〜3着の位置(当日バイアスと同じ定義: 4角順位率・馬番率)
n = len(res); t = res[res['着順'] <= 3]
c4 = t['通過'].str.split('-').str[-1].astype(int)
print('1〜3着 4角率', round(((c4 - 1) / (n - 1)).mean(), 3), '馬番率', round(((t['馬番'] - 1) / (n - 1)).mean(), 3))
