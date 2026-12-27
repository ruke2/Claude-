"""朝日杯FS 2026 の事後比較(分析担当)。AI 指数・人気だけ(確定)・人気だけ(参考表示時点)を、同じ定義の順位と確率の指標で並べる。
python3 -I scripts/compare.py --index <AI指数CSV> --result <結果CSV> --odds <参考表示時点の単勝CSV> --out <出力の接頭辞>
入力:
- AI指数CSV: 列 馬番, 馬名, s, AI勝率, AI3着内率(AIモデル部 predict_race.py の出力)。
- 結果CSV(JRA 公式): 列 着順, 馬番, 馬名, 人気(確定), 単勝オッズ(確定)。着順が数字でない馬(取消・除外)は除く。中止は最下位扱い。
- 時点の単勝CSV: 列 馬番, 馬名, 単勝, 人気(AI 指数を最終の参考表示したときに並べたオッズ・人気)。
定義:
- Spearman: 順位相関。AI は s(スコア)と −着順、人気は −人気 と −着順(post_race.py と同じ。同率は平均順位)。参考に勝率と −着順 も出す。
- 上位k頭の3着内数: 各方法の1位〜k位(AI は s の降順、人気は人気順)のうち3着以内の頭数。k=3・8。
- 勝率: AI は AI勝率。人気だけは 1/単勝オッズ を合計1に正規化。
- 上位3着 PL 負対数尤度: −Σ_{k=1..3} log(p_k /(1 − 前の着の p の和))。小さいほど良い。
- 3着内LL: Harville の3着内確率(AI は AI3着内率、AIモデル部と同じ Harville)の二値対数損失の合計(post_race.py と同じ)と、頭数での平均(阪神JF review_2026.py と同じ)。小さいほど良い。
"""
import argparse, json
import numpy as np, pandas as pd
from scipy.stats import spearmanr

ap = argparse.ArgumentParser()
ap.add_argument('--index', required=True); ap.add_argument('--result', required=True)
ap.add_argument('--odds', required=True); ap.add_argument('--odds-label', default='参考表示時点')
ap.add_argument('--out', required=True)
a = ap.parse_args()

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

rd = lambda f: pd.read_csv(f, encoding='utf-8-sig')
ix, rs, od = rd(a.index), rd(a.result), rd(a.odds)
rs['fin'] = pd.to_numeric(rs['着順'], errors='coerce')
rs = rs[rs['fin'].notna() | rs['着順'].astype(str).str.contains('中止')].copy()
rs['fin_r'] = rs['fin'].fillna(len(rs))
B = sorted(rs['馬番'].astype(int))
name = dict(zip(rs['馬番'], rs['馬名']))
for nm, df in (('AI指数', ix), ('時点の単勝', od)):          # 馬番と馬名の全頭照合(K-33)
    m = dict(zip(df['馬番'], df['馬名']))
    bad = [b for b in B if m.get(b) != name[b]]
    assert not bad, f'{nm} の馬番・馬名が結果と合わない: {bad}'
fin = dict(zip(rs['馬番'], rs['fin_r']))
y = np.array([fin[b] <= 3 for b in B])

def norm(odds):
    q = np.array([1 / float(odds[b]) for b in B]); return q / q.sum()

def evaluate(lab, score, pw, p3, note):
    pw = np.asarray(pw, float); s = pw.sum()
    pw = pw / s                                     # AI勝率は出走馬だけで合計1にそろえる(取消があったとき)
    order = [B[i] for i in np.argsort(-np.asarray(score, float), kind='stable')]
    top = sorted(B, key=lambda b: fin[b])[:3]
    pmap = dict(zip(B, pw)); used = 0.0; pl = 0.0
    for h in top:
        pl -= np.log(pmap[h] / (1 - used)); used += pmap[h]
    q = np.clip(np.asarray(p3, float), 1e-9, 1 - 1e-9)
    ll = float(-(np.log(q[y]).sum() + np.log(1 - q[~y]).sum()))
    rk = {b: i + 1 for i, b in enumerate(order)}
    return {'方法': lab, 'Spearman(スコア,着順)': spearmanr(score, [-fin[b] for b in B])[0],
            'Spearman(勝率,着順)': spearmanr(pw, [-fin[b] for b in B])[0],
            '上位3頭の3着内': sum(fin[b] <= 3 for b in order[:3]), '上位8頭の3着内': sum(fin[b] <= 3 for b in order[:8]),
            '上位3着PL': pl, '3着内LL(合計)': ll, '3着内LL(頭数平均)': ll / len(B),
            '1着馬の勝率': pmap[top[0]], '1〜3着馬の順位': '/'.join(str(rk[h]) for h in top),
            '勝率の合計(正規化前)': s, '備考': note}

ixm = ix.set_index('馬番')
ai_p = [ixm.loc[b, 'AI勝率'] for b in B]
ai_q = [ixm.loc[b, 'AI3着内率'] for b in B]
odm = od.set_index('馬番')
p_fin = norm(dict(zip(rs['馬番'], rs['単勝オッズ']))); p_now = norm(odm['単勝'].to_dict())
pop_fin = dict(zip(rs['馬番'], pd.to_numeric(rs['人気'], errors='coerce'))); pop_now = odm['人気'].to_dict()
rows = [evaluate('AI指数', [ixm.loc[b, 's'] for b in B], ai_p, ai_q, 'AI勝率・AI3着内率(取消が無ければ AIモデル部の値そのまま)'),
        evaluate('人気だけ(確定)', [-pop_fin[b] for b in B], p_fin, harville3(p_fin), '結果CSVの確定人気・確定単勝オッズ'),
        evaluate(f'人気だけ({a.odds_label})', [-pop_now[b] for b in B], p_now, harville3(p_now), f'時点の単勝CSV({a.odds_label})')]
if len(ai_p) == len(ix):   # 取消が無いとき、AI3着内率が Harville(AI勝率) と一致するかを確かめる
    d = float(np.max(np.abs(harville3(ai_p) - np.array(ai_q))))
    rows[0]['備考'] += f'。Harville(AI勝率) との最大差 {d:.2e}'
S = pd.DataFrame(rows)
assert all(S['上位3頭の3着内'] <= 3) and all(S['上位8頭の3着内'] <= 3)
assert abs(S.loc[0, '3着内LL(合計)'] / len(B) - S.loc[0, '3着内LL(頭数平均)']) < 1e-12
K = rs[['着順', '馬番', '馬名', '人気']].rename(columns={'人気': '確定人気'}).copy()
K['時点人気'] = K['馬番'].map(pop_now); K['AI順位'] = K['馬番'].map(ixm['s'].rank(ascending=False, method='first').astype(int))
K['AI勝率'] = K['馬番'].map(ixm['AI勝率']); K['市場勝率(確定)'] = K['馬番'].map(dict(zip(B, p_fin))); K['市場勝率(時点)'] = K['馬番'].map(dict(zip(B, p_now)))
S.to_csv(a.out + '_scores.csv', index=False, encoding='utf-8-sig'); K.to_csv(a.out + '_horses.csv', index=False, encoding='utf-8-sig')
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
print(S.drop(columns=['備考']).round(4).to_string(index=False)); print(K.round(4).to_string(index=False))
