"""事前固定の候補 A〜E と 人気だけ を 2014〜2025年の1年除外で比べ、採用ルールで判定する(README モデル候補と採用ルール)。
python3 scripts/compare_cand.py  → out/compare_cand.csv、out/loyo_<候補>.csv
"""
import os, sys
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, H)
import pandas as pd
from cc.model import load, loyo, summarize, FEATS, BIAS

DATA, BI = os.path.join(H, 'data', 'cc_2000_2026_data.csv'), os.path.join(H, 'data', 'cc_bias_2000_2025.csv')
CAND = {'A': dict(y0=2008, lam=30, g1=False, bias=True), 'B': dict(y0=2008, lam=30, g1=True, bias=True),
        'C': dict(y0=2000, lam=30, g1=False, bias=True), 'D': dict(y0=2008, lam=100, g1=False, bias=True),
        'E': dict(y0=2008, lam=30, g1=False, bias=False)}
EV = list(range(2014, 2026))
rows, pop = [], None
for k, c in CAND.items():
    d = load(DATA, BI, dirt_g1=c['g1'])
    r = loyo(d, EV, FEATS + (BIAS if c['bias'] else []), c['lam'], train_from=c['y0'], train_to=2025)
    r.to_csv(os.path.join(H, 'out', f'loyo_{k}.csv'), index=False, encoding='utf-8-sig')
    s, rec = summarize(r), r[r['年'] >= 2021]
    s2 = summarize(rec)
    by = r.groupby('年')[['PL', 'PL人気だけ']].first()
    rows.append({'候補': k, 'PL_2014-2025': s['PL負対数尤度'], '3着内LL': s['3着内対数損失'], '印8頭の3着内': s['印8頭の3着内'],
                 '勝ち馬が印内': s['勝ち馬が印内(年)'], '◎の3着内': s['◎の3着内(年)'], 'PL_2014-2020': round(by.loc[:2020, 'PL'].sum(), 3),
                 'PL_2021-2025': s2['PL負対数尤度'], '3着内LL_2021-2025': s2['3着内対数損失'], '印8頭の3着内_2021-2025': s2['印8頭の3着内']})
    if pop is None:
        pop = {'候補': '人気だけ', 'PL_2014-2025': s['PL負対数尤度_人気だけ'], '3着内LL': s['3着内対数損失_人気だけ'],
               '印8頭の3着内': s['印8頭の3着内_人気だけ'], '勝ち馬が印内': None, '◎の3着内': None,
               'PL_2014-2020': round(by.loc[:2020, 'PL人気だけ'].sum(), 3), 'PL_2021-2025': s2['PL負対数尤度_人気だけ'],
               '3着内LL_2021-2025': s2['3着内対数損失_人気だけ'], '印8頭の3着内_2021-2025': s2['印8頭の3着内_人気だけ']}
        # 人気だけの 勝ち馬が印内・◎の3着内(市場確率の上位8頭・1位)
        rk = r.groupby('年')['p3人気だけ'].rank(ascending=False, method='first')
        pop['勝ち馬が印内'] = int(((r['着順数値'] == 1) & (rk <= 8)).sum())
        pop['◎の3着内'] = int(((r['着順数値'] <= 3) & (rk == 1)).sum())
    print(k, 'done', flush=True)
t = pd.DataFrame(rows + [pop])
t['条件i'] = t['PL_2014-2025'] < pop['PL_2014-2025']
t['条件ii'] = t['PL_2021-2025'] <= pop['PL_2021-2025']
pd.set_option('display.width', 250)
print(t.to_string(index=False))
ok = t[(t['候補'] != '人気だけ') & t['条件i'] & t['条件ii']]
print('採用:', ok.sort_values('PL_2014-2025').iloc[0]['候補'] if len(ok) else '人気だけ(条件を満たす候補なし)')
t.to_csv(os.path.join(H, 'out', 'compare_cand.csv'), index=False, encoding='utf-8-sig')
