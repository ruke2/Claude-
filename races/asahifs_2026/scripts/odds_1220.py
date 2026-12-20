"""当日オッズ(JRA、12/20 14:30 現在)を読み、data/odds_1220_1430_tanpuku.csv・out/distortion_1220_1430.csv・out/ai_odds_asahifs2026_1220_1430.csv を作る。
阪神JF の scripts/odds_1213.py を朝日杯FS 用に直したもの。歪みの規則も同じ(log(単勝シェア/(馬連絡みシェア/2)) のロバスト z の絶対値 > 3、K-19)。
python3 -I scripts/odds_1219.py <AI指数CSV> --fetched "2026-12-19 20:00:51-20:00:54"
"""
import argparse, os, re
import numpy as np, pandas as pd
from bs4 import BeautifulSoup
from scipy.stats import spearmanr
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
SRC = ('https://www.jra.go.jp/JRADB/accessO.html(JRA 今週の開催 → オッズ pw15oli00/6D → 阪神6日 pw15orl00092026050620261220/2F '
       '→ 11R 単勝・複勝 pw151ouS309202605061120261220Z/43、馬連 pw154ouS309202605061120261220Z/CF)')
ap = argparse.ArgumentParser(); ap.add_argument('ai'); ap.add_argument('--fetched', required=True); A = ap.parse_args()
sp = lambda p: BeautifulSoup(open(p, 'rb').read().decode('cp932', errors='replace'), 'html.parser')
num = lambda x: float(x.replace(',', '')) if re.fullmatch(r'[\d,]+(\.\d+)?', x.strip()) else None
s = sp(R + 'data/raw/jra_odds_tanpuku_1220.html')
assert '朝日杯' in s.get_text()
ts = re.search(r'(\d+)時(\d+)分現在', s.get_text(' ', strip=True)); ts = f'{int(ts[1]):02d}:{int(ts[2]):02d}'
um = pd.read_csv(R + 'data/umaban_1218.csv', encoding='utf-8-sig'); name = dict(zip(um['馬番'].astype(int), um['馬名']))
rows = []
for tr in s.select('table.tanpuku tbody tr'):
    n = tr.select_one('td.num')
    if n is None: continue
    b = int(n.get_text(strip=True)); h = tr.select_one('td.horse').get_text(strip=True)
    assert name[b] == h, (b, h)
    fk = tr.select_one('td.odds_fuku')
    rows.append({'馬番': b, '馬名': h, '単勝': num(tr.select_one('td.odds_tan').get_text(strip=True)),
                 '複勝下限': num(fk.select_one('span.min').get_text()), '複勝上限': num(fk.select_one('span.max').get_text())})
d = pd.DataFrame(rows); assert len(d) == 18 and d['単勝'].notna().all() and sorted(d['馬番']) == list(range(1, 19))
d['人気'] = d['単勝'].rank(method='min').astype(int)
d['オッズ時刻'] = f'12/20 {ts}現在(JRA 表示、当日)'; d['取得日時'] = A.fetched + ' JST'; d['出典'] = SRC
d.sort_values('馬番').to_csv(R + 'data/odds_1220_1430_tanpuku.csv', index=False, encoding='utf-8-sig')
d['市場勝率'] = (1 / d['単勝']) / (1 / d['単勝']).sum()
print('1/単勝 合計', round((1 / d['単勝']).sum(), 4))
# 馬連と単勝の歪み
u = sp(R + 'data/raw/jra_odds_umaren_1220.html')
tu = re.search(r'(\d+)時(\d+)分現在', u.get_text(' ', strip=True)); print('馬連', tu[0])
inv = {}
for tb in u.select('table.umaren'):
    a = int(tb.caption.get_text(strip=True))
    for tr in tb.select('tbody tr'):
        k = tuple(sorted([a, int(tr.th.get_text(strip=True))])); v = num(tr.td.get_text(strip=True)); assert v, k; inv[k] = 1 / v
assert len(inv) == 153, len(inv)
tot = sum(inv.values()); sh = {b: 0.0 for b in name}
for (a, b), v in inv.items(): sh[a] += v / tot; sh[b] += v / tot
assert abs(sum(sh.values()) - 2) < 1e-9
c = d.copy(); c['馬連絡みシェア'] = c['馬番'].map(sh)
c['比_馬連'] = c['市場勝率'] / (c['馬連絡みシェア'] / 2)
lr = np.log(c['比_馬連']); med = lr.median(); mad = (lr - med).abs().median()
c['比_馬連_ロバストz'] = (lr - med) / (1.4826 * mad); c['外れ'] = c['比_馬連_ロバストz'].abs() > 3
c['馬連絡み順位'] = c['馬連絡みシェア'].rank(ascending=False, method='min').astype(int)
o = c.sort_values('人気')[['馬番', '馬名', '単勝', '人気', '馬連絡み順位', '市場勝率', '馬連絡みシェア', '比_馬連', '比_馬連_ロバストz', '外れ']]
o.to_csv(R + 'out/distortion_1220_1430.csv', index=False, encoding='utf-8-sig')
print(o.round(3).to_string(index=False))
# AI と並べる
ai = pd.read_csv(A.ai, encoding='utf-8-sig')
ai['馬番'] = ai['馬番'].astype(int)
assert dict(zip(ai['馬番'], ai['馬名'])) == dict(zip(d['馬番'], d['馬名']))
assert abs(ai['AI勝率'].sum() - 1) < 1e-6 and abs(ai['AI3着内率'].sum() - 3) < 1e-6
m = ai[['AI順位', '馬番', '馬名', 'AI指数', 'AI勝率', 'AI3着内率']].merge(d[['馬番', '単勝', '人気', '市場勝率', 'オッズ時刻']], on='馬番')
m['人気とAIの差'] = m['AI順位'] - m['人気']
m = m.sort_values('AI順位')
m.to_csv(R + 'out/ai_odds_asahifs2026_1220_1430.csv', index=False, encoding='utf-8-sig')
rho, p = spearmanr(m['AI順位'], m['人気'])
print(f'Spearman(AI順位, 人気) {rho:.3f} p={p:.4f}', 'AI上位8と人気上位8の一致', len(set(m[m['AI順位'] <= 8]['馬番']) & set(m[m['人気'] <= 8]['馬番'])))
print(m.round(3).to_string(index=False))
low = m[(m['人気'] <= 6) & ((m['人気とAIの差'] >= 5) | (m['AI順位'] >= 9))]
print('人気上位で AI が低い:', low[['馬番', '馬名', '人気', 'AI順位']].values.tolist())
