"""ガミらない買い目(3連複+ワイド、3連複のみ、3連複+馬連)をモデルの確率から組む。
(japancup/scripts/bet_plan.py のチャンピオンズカップ版。変更: cc.model・cc_2026_tenkai・umaban_1203 を使う、
 --odds-json で JRA オッズページから作った JSON(scripts/parse_jra_odds.py --combo-out)を読める、案に 3連複のみ を追加)

python3 scripts/bet_plan.py --budget 6000 [--fb 0 --io 0] [--margin 0.9] [--odds-json data/odds_MMDD_HHMM_combo.json] [--out out/bet_plan.json]

- オッズ: netkeiba の API(単勝 type=1、馬連 type=4、ワイド type=5、3連複 type=7)をその時点で取得する
  https://race.netkeiba.com/api/api_get_jra_odds.html?race_id=202605050812&type=N&action=init
- モデル: out/model_2026.json の当日式(score_day と同じ)で勝率を出し、Harville 式で3着内の組の確率を計算
- ガミらない条件: どの1点が当たっても払戻 ≥ 合計投資額。各点の額 ≥ 合計/オッズ が必要で、Σ(1/オッズ) ≤ 1 のときだけ成立。
  100円単位の丸めとオッズの変動に備え、Σ(1/オッズ) ≤ margin(既定0.9)に抑える。ワイドは下限オッズで計算する。
- 点の選び方: 条件を満たす範囲で、モデル上の「どれか1点以上が当たる確率」の増え方 ÷ (1/オッズ) が大きい点から順に加える。
- 金額: 各点 = 合計/オッズ を100円単位に切り上げ、その合計が予算に収まる最小の合計を探す(余りはオッズ最大の点に)。払戻 ≥ 合計 を全点で検算する。
- 点数は --max-points(既定10)まで。
注意: 回収率100%超は検証で確認できていない(README 9.1)。ガミらないのは当たった場合の話で、外れれば投資額は全額失う。
"""
import argparse, itertools, json, math, os, sys
import numpy as np
import pandas as pd
import requests
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from cc.model import day_score

RID = '202607040211'
API = 'https://race.netkeiba.com/api/api_get_jra_odds.html?race_id=' + RID + '&type={}&action=init'


ODDS_JSON = None
KIND = {1: '単勝', 4: '馬連', 5: 'ワイド', 7: '3連複'}


def odds(t):
    if ODDS_JSON:
        j = json.load(open(ODDS_JSON, encoding='utf-8'))
        o = j['odds'][KIND[t]]
        f = lambda x: np.nan if x is None else float(x)
        return {k: (f(v[0]), f(v[1])) for k, v in o.items()}, 'JRA ' + KIND[t], j['現在時刻(JRA表示)'][KIND[t]]
    j = requests.get(API.format(t), headers={'User-Agent': 'Mozilla/5.0'}, timeout=30).json()
    o = j['data']['odds'][str(t)]
    f = lambda x: float(str(x).replace(',', '')) if str(x).replace(',', '').replace('.', '').isdigit() else np.nan
    return {k: (f(v[0]), f(v[1])) for k, v in o.items()}, j['status'], j['data'].get('official_datetime')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget', type=int, default=10000)
    ap.add_argument('--fb', type=float, default=0.0); ap.add_argument('--io', type=float, default=0.0)
    ap.add_argument('--pace', type=float)
    ap.add_argument('--margin', type=float, default=0.9)
    ap.add_argument('--max-points', type=int, default=10)
    ap.add_argument('--bets', help='買い目を指定して金額だけ計算する。例: "W:4-9,U:4-9,T:4-6-9"(W=ワイド、U=馬連、T=3連複)')
    ap.add_argument('--odds-json'); ap.add_argument('--out')
    ap.add_argument('--exclude', default='', help='買い目の候補から外す馬番(カンマ区切り)。確率の計算には残す。前日の薄い票で単勝だけ歪んだ馬の感度確認用')
    A = ap.parse_args()
    global ODDS_JSON
    ODDS_JSON = A.odds_json
    D = os.path.join(HERE, '..')
    M = json.load(open(f'{D}/out/model_2026.json', encoding='utf-8'))
    tab = pd.read_csv(f'{D}/out/cc_2026_tenkai.csv', encoding='utf-8-sig')
    um = pd.read_csv(f'{D}/data/umaban_1203.csv', encoding='utf-8-sig')
    name = dict(zip(um['馬番'], um['馬名']))
    w1, st, ts = odds(1)
    win = {name[int(k)]: v[0] for k, v in w1.items()}
    t = day_score(tab, M['day'], win, pace=A.pace, fb=A.fb, io=A.io, umaban=dict(zip(um['馬名'], um['馬番'])),
                  kfb=M['day'].get('kfb', 0), kio=M['day'].get('kio', 0))
    p = dict(zip(t['馬番'].astype(int), t['推定勝率%'] / 100))
    H = sorted(p)
    # Harville: 1〜3着の順列確率 → 3頭の組の確率
    P3 = {}
    for a, b, c in itertools.permutations(H, 3):
        pr = p[a] * p[b] / (1 - p[a]) * p[c] / (1 - p[a] - p[b])
        P3[frozenset((a, b, c))] = P3.get(frozenset((a, b, c)), 0) + pr
    P2top = {}  # 馬連: 1・2着の組
    for a, b in itertools.permutations(H, 2):
        k = frozenset((a, b)); P2top[k] = P2top.get(k, 0) + p[a] * p[b] / (1 - p[a])
    outcomes = list(P3.items())  # 3着内の組ごとに、どの買い目が当たるかを判定
    trio, _, _ = odds(7); wide, _, _ = odds(5); quin, _, _ = odds(4)
    key = lambda s: frozenset(int(s[i:i + 2]) for i in range(0, len(s), 2))
    cands = []
    for k, (o, _) in trio.items():
        if o > 0: cands.append(('3連複', key(k), o))
    wide_c = [('ワイド', key(k), lo) for k, (lo, hi) in wide.items() if lo > 0]
    quin_c = [('馬連', key(k), o) for k, (o, _) in quin.items() if o > 0]

    def hit(b, s3, order=None):
        kind, s, _ = b
        return s == s3 if kind == '3連複' else s <= s3 if kind == 'ワイド' else None

    # 馬連は 1・2着の組が必要なので、3着内の組では判定できない。順列で扱う
    perms = [((a, b, c), p[a] * p[b] / (1 - p[a]) * p[c] / (1 - p[a] - p[b])) for a, b, c in itertools.permutations(H, 3)]

    def plan(pool):
        chosen, inv = [], 0.0
        hitp = np.zeros(len(perms))
        while True:
            best, gain = None, 0
            for b in pool:
                if b in chosen or inv + 1 / b[2] > A.margin or len(chosen) >= A.max_points:
                    continue
                kind, s, o = b
                if kind == '3連複': h = np.array([frozenset(x) == s for x, _ in perms])
                elif kind == 'ワイド': h = np.array([s <= frozenset(x) for x, _ in perms])
                else: h = np.array([s == frozenset(x[:2]) for x, _ in perms])
                pr = np.array([q for _, q in perms])
                g = (pr * (h & (hitp == 0))).sum() / (1 / o)
                if g > gain: best, gain, bh = b, g, h
            if best is None:
                break
            chosen.append(best); inv += 1 / best[2]; hitp = hitp + bh
        pr = np.array([q for _, q in perms])
        return chosen, inv, float((pr * (hitp > 0)).sum())

    # 候補はモデル上位の馬に絞る(計算量のため。上位8頭)
    top = set(t.head(8)['馬番'].astype(int)) - {int(x) for x in A.exclude.split(',') if x}
    res = {}
    pr_all = np.array([q for _, q in perms])

    def hits(b):
        kind, ss, o = b
        if kind == '3連複': return np.array([frozenset(x) == ss for x, _ in perms])
        if kind == 'ワイド': return np.array([ss <= frozenset(x) for x, _ in perms])
        return np.array([ss == frozenset(x[:2]) for x, _ in perms])

    if A.bets:
        look = {('3連複', b[1]): b for b in cands}
        look.update({('ワイド', b[1]): b for b in wide_c}); look.update({('馬連', b[1]): b for b in quin_c})
        kinds = {'T': '3連複', 'W': 'ワイド', 'U': '馬連'}
        chosen = [look[(kinds[x.split(':')[0]], frozenset(int(i) for i in x.split(':')[1].split('-')))] for x in A.bets.split(',')]
        inv = sum(1 / b[2] for b in chosen)
        hp = np.zeros(len(perms), bool)
        for b in chosen: hp |= hits(b)
        groups = [('指定', chosen, inv, float((pr_all * hp).sum()))]
    else:
        groups = []
        for lab, extra in [('3連複+ワイド', wide_c), ('3連複のみ', []), ('3連複+馬連', quin_c)]:
            pool = [b for b in cands + extra if b[1] <= top]
            groups.append((lab, *plan(pool)))
    for lab, chosen, inv, ph in groups:
        # 各点 = 100円単位で 合計/オッズ 以上。合計が予算以上で、全点の払戻 ≥ 合計 となる最小の合計を探す
        T = A.budget
        while True:
            stakes = [max(100, math.ceil(T / b[2] / 100) * 100) for b in chosen]
            if sum(stakes) <= T or not chosen:
                break
            T += 100
        # 余りは、払戻が最も小さい点から100円ずつ足す(払戻をなるべく均等に)
        rest = T - sum(stakes)
        while rest >= 100 and chosen:
            i = int(np.argmin([s_ * b[2] for s_, b in zip(stakes, chosen)]))
            stakes[i] += 100; rest -= 100
        total = sum(stakes)
        pays = [s * b[2] for s, b in zip(stakes, chosen)]
        ok = all(x >= total for x in pays)
        ev = 0.0
        for (x, q) in perms:
            r = 0
            for s, b in zip(stakes, chosen):
                kind, ss, o = b
                if (kind == '3連複' and frozenset(x) == ss) or (kind == 'ワイド' and ss <= frozenset(x)) or (kind == '馬連' and ss == frozenset(x[:2])):
                    r += s * o
            ev += q * r
        res[lab] = {'買い目': [{'券種': b[0], '馬番': sorted(b[1]), '馬名': [name[i] for i in sorted(b[1])], 'オッズ': b[2], '金額': s,
                              '払戻': round(s * b[2])} for b, s in zip(chosen, stakes)],
                    '合計': total, 'Σ1/オッズ': round(inv, 4), 'モデル的中確率': round(ph, 4), '払戻≥合計(全点)': ok,
                    'モデル期待払戻': round(ev), 'モデル期待回収率': round(ev / total, 3) if total else None}
    out = {'オッズ時刻': ts, 'status': st, '条件': vars(A), '結果': res}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if A.out:
        json.dump(out, open(A.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
