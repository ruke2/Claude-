"""当日馬体重(JRA 出馬表、保存 HTML)を馬番(td.num)で行を特定して読み、data/umaban_1220.csv を作る(K-33・J-35)。
各行の出走表部分(過去走の td.past より前)だけから 体重kg(増減) を読む。検算: 18頭・馬番1〜18・馬名と騎手が umaban_1218 と一致、
増減 = 当日体重 − 前走体重(学習データ runs_2yo.csv)が全頭一致。
python3 -I scripts/weights_1220.py <保存HTML> <runs_2yo.csv> <取得日時>
"""
import sys, re, html as H
import pandas as pd
sys.path.insert(0, __file__.rsplit('/', 1)[0]); import jra_get as j
src, runs_p, ts = sys.argv[1:4]
b = j.read(src); txt = lambda s: re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()
tb = b[b.find('<tbody'):b.find('</tbody>')]
rows = []
for tr in re.findall(r'<tr>(.*?)</tr>', tb, re.S):
    head = tr[:tr.find('class="past')] if 'class="past' in tr else tr
    num = txt(re.sub(r'<span class="horse_icon.*?</span>', '', re.search(r'<td class="num">(.*?)</td>', head, re.S).group(1), flags=re.S))
    name = txt(re.search(r'<div class="name">(.*?)</div>', head, re.S).group(1))
    jk = txt(re.search(r'<p class="jockey">(.*?)</p>', head, re.S).group(1))
    ws = re.findall(r'(\d{3})\s*kg\s*\(\s*([+\-]?\d+|0|\+0|-0)\s*\)', txt(head))
    assert len(ws) == 1, (num, name, ws)
    rows.append(dict(馬番=int(num), 馬名=name, 騎手=jk, 馬体重=int(ws[0][0]), 増減=int(ws[0][1])))
d = pd.DataFrame(rows)
u = pd.read_csv('data/umaban_1218.csv', encoding='utf-8-sig')
assert len(d) == 18 and sorted(d['馬番']) == list(range(1, 19))
assert dict(zip(d['馬番'], d['馬名'])) == dict(zip(u['馬番'].astype(int), u['馬名']))
jc = d.merge(u.assign(馬番=u['馬番'].astype(int))[['馬番','騎手']], on='馬番', suffixes=('', '_1218')); print('騎手の違い', jc[jc['騎手'] != jc['騎手_1218']][['馬番','馬名','騎手_1218','騎手']].values.tolist())
r = pd.read_csv(runs_p, low_memory=False, usecols=['馬名', '日付', '馬体重'])
last = r[r['馬名'].isin(d['馬名'])].sort_values('日付').groupby('馬名').tail(1).set_index('馬名')['馬体重']
d['前走体重'] = d['馬名'].map(pd.to_numeric(last, errors='coerce'))
d['差_検算'] = d['馬体重'] - d['前走体重']
bad = d[d['差_検算'] != d['増減']]
print(d.to_string(index=False)); print('増減の不一致', len(bad))
assert len(bad) == 0, bad
o = u.copy(); o['馬番'] = o['馬番'].astype(int)
o = o.drop(columns=['騎手']).merge(d[['馬番', '騎手', '馬体重', '増減']], on='馬番')
o['馬体重'] = o['馬体重'].astype(str) + '(' + o['増減'].map(lambda x: f'{x:+d}' if x else '0') + ')'
o['出典URL'] = 'https://www.jra.go.jp/JRADB/accessD.html?CNAME=pw01dde0109202605061120261220/A0'; o['取得日時'] = ts
o.drop(columns=['増減']).to_csv('data/umaban_1220.csv', index=False, encoding='utf-8-sig')
