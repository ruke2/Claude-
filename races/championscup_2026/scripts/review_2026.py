"""2026年の事後成績(PL負対数尤度・3着内対数損失)と基礎値a の順位相関(review 2026-12-06)。python3 scripts/review_2026.py → out/review_2026_scores.csv・out/review_2026_a.csv"""
import sys, json
import os
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
sys.path.insert(0, R)
import numpy as np, pandas as pd
from scipy.stats import spearmanr
from cc.model import day_score, harville
coef = json.load(open(R + 'out/model_2026.json'))['day']
tab = pd.read_csv(R + 'out/cc_2026_tenkai.csv', encoding='utf-8-sig')
res = pd.read_csv(R + 'data/result_2026.csv', encoding='utf-8-sig')
uma = dict(zip(res['馬名'], res['馬番'])); fin = dict(zip(res['馬名'], res['着順']))
O = {'1957前日': pd.read_csv(R + 'data/odds_1205_1957_real.csv', encoding='utf-8-sig'),
     '1506直前': pd.read_csv(R + 'data/odds_1206_1506_real.csv', encoding='utf-8-sig'), '確定': res}
FB, IO = -0.587, 1.126
top = list(res.sort_values('着順')['馬名'][:3])
def pl(p, names):
    p = dict(zip(names, p)); tot = 0; used = 0
    for h in top:
        tot -= np.log(p[h] / (1 - used)); used += p[h]
    return tot
def ll3(p3, names):
    y = np.array([fin[n] <= 3 for n in names]); p3 = np.clip(np.asarray(p3), 1e-9, 1 - 1e-9)
    return float(-(np.log(p3[y]).sum() + np.log(1 - p3[~y]).sum()) / len(y))
def rank_of(p, names, h):
    s = pd.Series(p, index=names).rank(ascending=False, method='min'); return int(s[h])
rows = []; detail = {}
for ok, od in O.items():
    odds = dict(zip(od['馬名'], pd.to_numeric(od['単勝オッズ'])))
    for mk, kw in [('D(バイアス0)', dict(fb=0, io=0)), ('D+当日バイアス', dict(fb=FB, io=IO)),
                   ('D+当日バイアス+実ペース', dict(fb=FB, io=IO, pace=-0.4 + 0.0))]:
        t = day_score(tab, coef, odds, umaban=uma, kfb=coef['kfb'], kio=coef['kio'], **kw)
        n = list(t['馬名']); pw = t['推定勝率%'].values / 100; p3 = t['3着内スコア'].values / 100
        rows.append({'オッズ': ok, 'モデル': mk, 'PL': pl(pw, n), '3着内LL': ll3(p3, n), **{f'{h}の3着内順位': rank_of(p3, n, h) for h in top},
                     '1着の勝率%': 100 * pw[n.index(top[0])], '印8頭の3着内': int(sum(fin[h] <= 3 for h in t['馬名'][t['印'] != '']))})
        detail[(ok, mk)] = t
    q = 1 / pd.Series(odds); q = q / q.sum(); n = list(q.index)
    pw, p3 = harville(np.log(q.values))
    rows.append({'オッズ': ok, 'モデル': '人気だけ', 'PL': pl(pw, n), '3着内LL': ll3(p3, n), **{f'{h}の3着内順位': rank_of(p3, n, h) for h in top},
                 '1着の勝率%': 100 * pw[n.index(top[0])], '印8頭の3着内': int(sum(fin[h] <= 3 for h in pd.Series(p3, index=n).nlargest(8).index))})
    detail[(ok, '人気だけ')] = pd.DataFrame({'馬名': n, 'p勝': pw, 'p3': p3})
g = pd.read_csv(R + 'data/gdb_cc2026_1206.csv', encoding='utf-8-sig')
assert dict(zip(g['馬名'], g['馬番'])) == uma
gw = g['win_prob'].values / g['win_prob'].sum(); n = list(g['馬名'])
_, gp3 = harville(np.log(gw))
for lab, p3 in [('GDB(win_prob+Harville)', gp3), ('GDB(place_prob そのまま)', g['place_prob'].values)]:
    rows.append({'オッズ': '(オッズ不使用)', 'モデル': lab, 'PL': pl(gw, n), '3着内LL': ll3(p3, n), **{f'{h}の3着内順位': rank_of(p3, n, h) for h in top},
                 '1着の勝率%': 100 * gw[n.index(top[0])], '印8頭の3着内': int(sum(fin[h] <= 3 for h in pd.Series(p3, index=n).nlargest(8).index))})
print('GDB place_prob vs Harville max diff', np.abs(gp3 - g['place_prob'].values).max())
R0 = pd.DataFrame(rows); pd.set_option('display.width', 250)
print(R0.round(4).to_string(index=False))
# 再現: 1957 D と out/day_1205_1957_real.csv
old = pd.read_csv(R + 'out/day_1205_1957_real.csv', encoding='utf-8-sig')
t = detail[('1957前日', 'D(バイアス0)')]
m = old.merge(t, on='馬名'); print('再現 max diff 3着内', (m['3着内スコア_x'] - m['3着内スコア_y'].round(3)).abs().max())
# 1-3着馬の順位(確定オッズ)
for ok in O:
    for mk in ['D(バイアス0)', 'D+当日バイアス', '人気だけ']:
        t = detail[(ok, mk)]; col = '3着内スコア' if mk != '人気だけ' else 'p3'
        r = t.set_index('馬名')[col].rank(ascending=False, method='min')
        print(ok, mk, {h: int(r[h]) for h in top}, {h: round(float(t.set_index('馬名')[col][h]) * (1 if mk != '人気だけ' else 100), 2) for h in top})
# 基礎値a
fo = O['確定']; od = dict(zip(fo['馬名'], fo['単勝オッズ'])); nk = dict(zip(fo['馬名'], fo['人気']))
a = tab[tab['馬名'].isin(fin)].copy()
a['着順'] = a['馬名'].map(fin); a['人気'] = a['馬名'].map(nk); a['確定オッズ'] = a['馬名'].map(od); a['馬番'] = a['馬名'].map(uma)
a['a順位'] = a['基礎値a'].rank(ascending=False, method='min').astype(int)
tb = detail[('確定', 'D+当日バイアス')].set_index('馬名'); t0 = detail[('確定', 'D(バイアス0)')].set_index('馬名')
a['バイアス項'] = [coef['kfb'] * FB / 2 * (0.5 - r['初角率(バイアス用)']) / 0.5 + coef['kio'] * IO / 2 * (0.5 - (uma[h] - 1) / 15) / 0.5 for h, r in a.set_index('馬名').iterrows()]
a['D3着内%_確定'] = a['馬名'].map(t0['3着内スコア']); a['D+バイアス3着内%_確定'] = a['馬名'].map(tb['3着内スコア'])
a = a.sort_values('着順')
print(a[['着順', '馬番', '馬名', '人気', '確定オッズ', '基礎値a', 'a順位', 'ペース感応度b', '初角率(バイアス用)', 'バイアス項', 'D3着内%_確定', 'D+バイアス3着内%_確定']].round(3).to_string(index=False))
print('spearman a vs 着順', spearmanr(a['基礎値a'], -a['着順']))
print('spearman 人気 vs 着順', spearmanr(-a['人気'], -a['着順']))
print('spearman バイアス項 vs 着順', spearmanr(a['バイアス項'], -a['着順']))
gg = g.set_index('馬名'); print('spearman GDB vs 着順', spearmanr(a['馬名'].map(gg['win_prob']), -a['着順']))
R0.to_csv(R + 'out/review_2026_scores.csv', encoding='utf-8-sig', index=False)
a.to_csv(R + 'out/review_2026_a.csv', encoding='utf-8-sig', index=False)
