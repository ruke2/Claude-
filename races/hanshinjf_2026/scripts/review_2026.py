"""阪神JF 2026 の事後成績(参考、review 2026-12-13)。1レースだけなので、どの方法が良いかの結論は出さない。
python3 -I scripts/review_2026.py → out/review_2026_scores.csv・out/review_2026_ranks.csv
- 勝率 p(合計1)から: PL = 1〜3着の順序の負対数尤度 −Σ log(p_k/(1−前の着の p の和))。
- 3着内確率は Harville(全順列の厳密計算)。3着内対数損失 = 18頭平均の二値対数損失。
- Spearman: スコア(勝率)と −着順(18頭)。同率は平均順位。
- 1〜3着馬の順位: 勝率の降順(method=min)。上位3頭・上位8頭の3着内数。
対象: 人気だけ(確定単勝・14:50 単勝・14:15 単勝の 1/オッズ を正規化)、AI 指数(当日馬体重版 out/ai_index_hjf2026_1213.csv、
期限版 out/ai_index_change_1213.csv)、ギャンブルデータバンク(data/gdb_hjf2026_1213.csv、レース後取得、参考)。
"""
import os, sys
import numpy as np, pandas as pd
from scipy.stats import spearmanr
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
res = pd.read_csv(R + 'data/result_2026.csv', encoding='utf-8-sig')
fin = dict(zip(res['馬番'], res['着順'])); name = dict(zip(res['馬番'], res['馬名']))
top = list(res.sort_values('着順')['馬番'][:3])
B = sorted(fin)

def harville3(p):
    p = np.asarray(p, float); n = len(p); out = p.copy()
    for j in range(n):
        for i in range(n):
            if i == j: continue
            out[i] += p[j] * p[i] / (1 - p[j])
            for k in range(n):
                if k in (i, j): continue
                out[i] += p[j] * p[k] / (1 - p[j]) * p[i] / (1 - p[j] - p[k])
    return out

def pl(pw):
    tot, used = 0.0, 0.0
    for h in top:
        tot -= np.log(pw[h] / (1 - used)); used += pw[h]
    return tot

def score(lab, pw, note):
    pw = {b: pw[b] for b in B}; s = sum(pw.values()); assert abs(s - 1) < 1e-6, (lab, s)
    p3 = dict(zip(B, harville3([pw[b] for b in B])))
    assert abs(sum(p3.values()) - 3) < 1e-6
    y = np.array([fin[b] <= 3 for b in B]); q = np.clip([p3[b] for b in B], 1e-9, 1 - 1e-9)
    ll = float(-(np.log(q[y]).sum() + np.log(1 - q[~y]).sum()) / len(B))
    rk = pd.Series(pw).rank(ascending=False, method='min').astype(int)
    rho = spearmanr([pw[b] for b in B], [-fin[b] for b in B])[0]
    order = list(pd.Series(pw).sort_values(ascending=False, kind='stable').index)
    return {'方法': lab, 'PL': pl(pw), '3着内LL(18頭平均)': ll, 'Spearman(勝率,着順)': rho,
            **{f'{fin[h]}着 {h} {name[h]} の順位': int(rk[h]) for h in top},
            '1着馬の勝率': pw[top[0]], '上位3頭の3着内': int(sum(fin[b] <= 3 for b in order[:3])),
            '上位8頭の3着内': int(sum(fin[b] <= 3 for b in order[:8])), '上位3頭': '-'.join(map(str, order[:3])), '備考': note}, rk

def mkt(odds):
    q = {b: 1 / float(odds[b]) for b in B}; s = sum(q.values()); return {b: q[b] / s for b in B}

rows, ranks = [], {}
o1450 = pd.read_csv(R + 'data/odds_1213_1450_tanpuku.csv', encoding='utf-8-sig')
ai = pd.read_csv(R + 'out/ai_index_hjf2026_1213.csv', encoding='utf-8-sig')
ch = pd.read_csv(R + 'out/ai_index_change_1213.csv', encoding='utf-8-sig')
gdb = pd.read_csv(R + 'data/gdb_hjf2026_1213.csv', encoding='utf-8-sig')
fx = pd.read_csv(R + 'out/ai_index_hjf2026_1213_fixed.csv', encoding='utf-8-sig')
for d_ in (o1450, ai, ch, gdb, fx):
    assert dict(zip(d_['馬番'], d_['馬名'])) == name
# 再現: AI の 3着内率は Harville(AIモデル部と同じ定義)
a3 = dict(zip(B, harville3([dict(zip(ai['馬番'], ai['AI勝率']))[b] for b in B])))
assert max(abs(a3[b] - v) for b, v in zip(ai['馬番'], ai['AI3着内率'])) < 1e-9
src = [('人気だけ(確定単勝)', mkt(dict(zip(res['馬番'], res['単勝オッズ']))), 'data/result_2026.csv の最終オッズ'),
       ('人気だけ(14:50 単勝)', mkt(dict(zip(o1450['馬番'], o1450['単勝']))), 'data/odds_1213_1450_tanpuku.csv'),
       ('人気だけ(14:15 単勝)', mkt(dict(zip(ai['馬番'], ai['単勝']))), 'out/ai_index_hjf2026_1213.csv の 単勝(14:15)'),
       ('AI指数(当日馬体重版)', dict(zip(ai['馬番'], ai['AI勝率'])), 'out/ai_index_hjf2026_1213.csv。馬体重は umaban_1213.csv(4頭の値が誤り、J-31)'),
       ('AI指数(当日馬体重・訂正版)', dict(zip(fx['馬番'], fx['AI勝率'])), 'out/ai_index_hjf2026_1213_fixed.csv。正しい馬体重で再計算(J-35)'),
       ('AI指数(期限版、前走馬体重)', dict(zip(ch['馬番'], ch['AI勝率_期限版'])), 'out/ai_index_change_1213.csv AI勝率_期限版'),
       ('GDB(win_prob)', dict(zip(gdb['馬番'], gdb['win_prob'])), 'data/gdb_hjf2026_1213.csv、レース後取得、参考(K-15)')]
for lab, pw, note in src:
    r, rk = score(lab, pw, note); rows.append(r); ranks[lab] = rk
S = pd.DataFrame(rows)
# GDB place_prob と Harville の差
g3 = harville3([dict(zip(gdb['馬番'], gdb['win_prob']))[b] for b in B])
print('GDB place_prob − Harville 最大差', float(np.max(np.abs(g3 - np.array([dict(zip(gdb['馬番'], gdb['place_prob']))[b] for b in B])))))
# 分析部(claude/model-error-analysis post_阪神JF2026.md)の定義での再計算: 順位(AI順位・人気)と着順の Spearman
rho_ai_rank = spearmanr(ai.set_index('馬番').loc[B, 'AI順位'], [fin[b] for b in B])[0]
rho_pop_final = spearmanr(res.set_index('馬番').loc[B, '人気'], [fin[b] for b in B])[0]
rho_pop_1415 = spearmanr(ai.set_index('馬番').loc[B, '人気_x'], [fin[b] for b in B])[0]
print(f'分析部の定義: Spearman(AI順位,着順) {rho_ai_rank:.4f}、(確定人気,着順) {rho_pop_final:.4f}、(14:15人気,着順) {rho_pop_1415:.4f}')
S['分析部の値'] = ''
S.loc[S['方法'] == 'AI指数(当日馬体重版)', '分析部の値'] = 'Spearman 0.645、上位3頭の3着内 2'
S.loc[S['方法'] == '人気だけ(確定単勝)', '分析部の値'] = 'Spearman 0.385、上位3頭の3着内 2'
pd.set_option('display.width', 300); pd.set_option('display.max_columns', 30)
print(S.drop(columns=['備考']).round(4).to_string(index=False))
S.to_csv(R + 'out/review_2026_scores.csv', index=False, encoding='utf-8-sig')
K = res[['着順', '馬番', '馬名', '人気', '単勝オッズ', '通過', '上り3F']].copy()
for lab in ranks: K[lab + ' 順位'] = K['馬番'].map(ranks[lab])
K.to_csv(R + 'out/review_2026_ranks.csv', index=False, encoding='utf-8-sig')
print(K.to_string(index=False))
