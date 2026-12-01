"""2026年 JC の振り返り(KNOWLEDGE.md K-11・K-12)から出た補正の検証。候補と採用ルールは結果を見る前に固定した。

python3 scripts/compare_fix.py --out out/compare_fix.json

評価: JC の1年除外(2006〜2026年、21年)。λ=30、基本+当日バイアス。
候補: A0 現行 / N 人気帯の係数を外す / F 東京未経験の外国馬の東京芝3着内率を欠損に / NF 両方
採用ルール: 2006〜2026年の PL負対数尤度が A0 より小さく、かつ 2021〜2026年の PL が A0 以下のもののうち、全体の PL が最小のもの。
"""
import argparse, json, os, sys
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from jc.model import load, loyo, summarize, FEATS, BIAS, NINKI

P = os.path.join(HERE, '..', 'data') + '/'
YRS = list(range(2006, 2027))
CANDS = {'A0': (False, False), 'N': (True, False), 'F': (False, True), 'NF': (True, True)}


def run(name):
    drop_ninki, ftn = CANDS[name]
    d = load(P + 'japancup_1990_2026_data.csv', bias=P + 'japancup_bias_1990_2026.csv', foreign_tokyo_nan=ftn)
    feats = [f for f in FEATS + BIAS if not (drop_ninki and f in NINKI)]
    r = loyo(d, YRS, feats, 30.0)
    out = {}
    for lb, ys in [('2006-2026', YRS), ('2006-2020', YRS[:15]), ('2021-2026', YRS[15:]), ('2026', [2026])]:
        s = summarize(r[r['年'].isin(ys)])
        out[lb] = {k: s[k] for k in ['PL負対数尤度', 'PL負対数尤度_人気だけ', '3着内対数損失', '3着内対数損失_人気だけ', '印8頭の3着内', '◎の3着内(年)', '勝ち馬が印内(年)']}
    out['2026順位'] = r[r['年'] == 2026].assign(rk=lambda x: x['p3'].rank(ascending=False).astype(int)).set_index('馬名').loc[
        ['オンブズマン', 'カランダガン', 'ダノンデサイル'], 'rk'].to_dict()
    return name, out


ap = argparse.ArgumentParser(); ap.add_argument('--out', required=True); A = ap.parse_args()
with Pool(4) as p:
    res = dict(p.map(run, list(CANDS)))
a0 = res['A0']
ok = [n for n in res if n != 'A0' and res[n]['2006-2026']['PL負対数尤度'] < a0['2006-2026']['PL負対数尤度']
      and res[n]['2021-2026']['PL負対数尤度'] <= a0['2021-2026']['PL負対数尤度']]
best = min(ok, key=lambda n: res[n]['2006-2026']['PL負対数尤度']) if ok else 'A0'
json.dump({'結果': res, '採用': best}, open(A.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for n, r in res.items():
    print(n, '| 全体', r['2006-2026']['PL負対数尤度'], r['2006-2026']['3着内対数損失'], r['2006-2026']['印8頭の3着内'], '| 2006-20', r['2006-2020']['PL負対数尤度'],
          '| 2021-26', r['2021-2026']['PL負対数尤度'], r['2021-2026']['3着内対数損失'], '| 2026', r['2026']['PL負対数尤度'], '順位', r['2026順位'])
print('人気だけ', a0['2006-2026']['PL負対数尤度_人気だけ'], a0['2006-2020']['PL負対数尤度_人気だけ'], a0['2021-2026']['PL負対数尤度_人気だけ'], a0['2026']['PL負対数尤度_人気だけ'])
print('採用', best)
