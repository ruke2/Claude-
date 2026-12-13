"""当日オッズ(JRA 単勝・複勝・馬連)を読み、data/odds_1213_<HHMM>_tanpuku.csv と out/distortion_1213_<HHMM>.csv を作り、前日 19:57 と比べる。
python3 -I scripts/odds_1213.py --hhmm 1316 --fetched "2026-12-13 13:17:39-13:17:41"
保存 HTML: data/raw/jra_odds_tanpuku_1213_<HHMM>.html、data/raw/jra_odds_umaren_1213_<HHMM>.html(K-18、C-16、J-26)
"""
import argparse, os, re
import numpy as np, pandas as pd
from bs4 import BeautifulSoup
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
SRC = ('https://www.jra.go.jp/JRADB/accessO.html(JRA 今週の開催 https://www.jra.go.jp/keiba/thisweek/ → オッズ → 阪神4日 '
       'cname=pw15orl00092026050420261213/A2 → 11R 単勝・複勝 cname=pw151ouS309202605041120261213Z/3A、馬連 pw154ouS309202605041120261213Z/C6)')
ap = argparse.ArgumentParser(); ap.add_argument('--hhmm', required=True); ap.add_argument('--fetched', required=True)
A = ap.parse_args()
sp = lambda p: BeautifulSoup(open(p, 'rb').read().decode('cp932', errors='replace'), 'html.parser')
num = lambda x: float(x.replace(',', '')) if re.fullmatch(r'[\d,]+(\.\d+)?', x.strip()) else None
s = sp(R + f'data/raw/jra_odds_tanpuku_1213_{A.hhmm}.html')
ts = re.search(r'(\d+)時(\d+)分現在', s.get_text(' ', strip=True)); ts = f'{int(ts[1]):02d}:{int(ts[2]):02d}'
assert ts.replace(':', '') == A.hhmm, ts
um = pd.read_csv(R + 'data/umaban_1211.csv', encoding='utf-8-sig'); name = dict(zip(um['馬番'].astype(int), um['馬名']))
rows = []
for tr in s.select('table.tanpuku tbody tr'):
    n = tr.select_one('td.num')
    if n is None: continue
    b = int(n.get_text(strip=True)); h = tr.select_one('td.horse').get_text(strip=True)
    assert name[b] == h, (b, h)
    fk = tr.select_one('td.odds_fuku')
    rows.append({'馬番': b, '馬名': h, '単勝': num(tr.select_one('td.odds_tan').get_text(strip=True)),
                 '複勝下限': num(fk.select_one('span.min').get_text()), '複勝上限': num(fk.select_one('span.max').get_text())})
d = pd.DataFrame(rows); assert len(d) == 18 and d['単勝'].notna().all()
d['人気'] = d['単勝'].rank(method='min').astype(int)
d['オッズ時刻'] = f'12/13 {ts}現在(JRA 表示、当日発売)'; d['取得日時'] = A.fetched + ' JST'; d['出典'] = SRC
d.sort_values('馬番').to_csv(R + f'data/odds_1213_{A.hhmm}_tanpuku.csv', index=False, encoding='utf-8-sig')
# 前日比較
p = pd.read_csv(R + 'data/odds_1212_1957_tanpuku.csv', encoding='utf-8-sig')
assert dict(zip(p['馬番'], p['馬名'])) == dict(zip(d['馬番'], d['馬名']))
c = d.merge(p[['馬番', '単勝', '人気']], on='馬番', suffixes=('', '_前日'))
c['市場勝率'] = (1 / c['単勝']) / (1 / c['単勝']).sum(); c['市場勝率_前日'] = (1 / c['単勝_前日']) / (1 / c['単勝_前日']).sum()
c['勝率差pt'] = 100 * (c['市場勝率'] - c['市場勝率_前日']); c['人気変化'] = c['人気_前日'] - c['人気']
print('1/単勝 合計', round((1 / d['単勝']).sum(), 4), '前日', round((1 / p['単勝']).sum(), 4))
print(c.sort_values(['人気', '馬番'])[['馬番', '馬名', '単勝', '人気', '単勝_前日', '人気_前日', '人気変化', '市場勝率', '勝率差pt', '複勝下限', '複勝上限']].round(4).to_string(index=False))
# 馬連と単勝の歪み(K-19、1212 と同じ規則: log(比_馬連) のロバスト z の絶対値 > 3)
u = sp(R + f'data/raw/jra_odds_umaren_1213_{A.hhmm}.html')
tu = re.search(r'(\d+)時(\d+)分現在', u.get_text(' ', strip=True)); print('馬連', tu[0])
inv = {}
for tb in u.select('table.umaren'):
    a = int(tb.caption.get_text(strip=True))
    for tr in tb.select('tbody tr'):
        k = tuple(sorted([a, int(tr.th.get_text(strip=True))])); v = num(tr.td.get_text(strip=True)); assert v, k; inv[k] = 1 / v
assert len(inv) == 153, len(inv)
tot = sum(inv.values()); sh = {b: 0.0 for b in name}
for (a, b), v in inv.items(): sh[a] += v / tot; sh[b] += v / tot
c['単勝シェア'] = c['市場勝率']; c['馬連絡みシェア'] = c['馬番'].map(sh)
c['比_馬連'] = c['単勝シェア'] / (c['馬連絡みシェア'] / 2)
lr = np.log(c['比_馬連']); med = lr.median(); mad = (lr - med).abs().median()
c['比_馬連_ロバストz'] = (lr - med) / (1.4826 * mad); c['外れ'] = c['比_馬連_ロバストz'].abs() > 3
c['馬連絡み順位'] = c['馬連絡みシェア'].rank(ascending=False, method='min').astype(int)
print('1/馬連 合計', round(tot, 4))
o = c.sort_values('人気')[['馬番', '馬名', '単勝', '人気', '馬連絡み順位', '単勝シェア', '馬連絡みシェア', '比_馬連', '比_馬連_ロバストz', '外れ', '単勝_前日', '人気_前日', '勝率差pt']]
o.to_csv(R + f'out/distortion_1213_{A.hhmm}.csv', index=False, encoding='utf-8-sig')
print(o.round(3).to_string(index=False))
