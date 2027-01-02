"""馬ページの出走レース表から海外の走を抜き出す(README 17.1)。python3 -I scripts/parse_overseas.py
→ /home/user/Claude-/races/arima_2026/aiindex/out/overseas/overseas_runs.csv、horses_status.csv
"""
import os, re, gzip, glob, sys
import pandas as pd
RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'raw') + '/'
OUT = '/home/user/Claude-/races/arima_2026/aiindex/out/overseas/'
os.makedirs(OUT, exist_ok=True)
JRA = set('札幌 函館 福島 新潟 東京 中山 中京 京都 阪神 小倉'.split())
NAR = set('園田 笠松 名古 門別 川崎 大井 金沢 佐賀 盛岡 船橋 浦和 高知 水沢 姫路 帯広 荒尾 福山 旭川 札幌 上山 足利 宇都 高崎 益田 中津 三条 新潟 北見 岩見 紋別 ばんえい'.split())
GR = {'g1': 'G1', 'g2': 'G2', 'g3': 'G3', 'listed': 'L'}
ids = pd.read_csv('/home/user/Claude-/races/arima_2026/aiindex/data/runs_old.csv.gz', dtype={'horse_id': str}, usecols=['horse_id'])['horse_id'].dropna().unique()
rows, status = [], []
for hid in ids:
    p2, p1 = RAW + f'horse2_{hid}.html.gz', RAW + f'horse_{hid}.html.gz'
    p = p2 if os.path.exists(p2) else (p1 if os.path.exists(p1) else None)
    if p is None:
        status.append({'horse_id': hid, 'page': '', 'n_overseas': 0, '取得': 'なし'}); continue
    t = gzip.open(p).read().decode('cp932', 'replace')
    j = t.find('出走レース')
    body = t[j:t.find('</table>', j)] if j >= 0 else ''
    k = 0
    for tr in re.findall(r'<tr>(.*?)</tr>', body, flags=re.S):
        tds = re.findall(r'<td[^>]*>(.*?)</td>', tr, flags=re.S)
        if len(tds) < 10: continue
        place = re.sub(r'<[^>]+>', '', tds[1]).strip()
        if not place or place in JRA or place in NAR or 'accessS' in tds[2]: continue
        m = re.match(r'(\d+)年(\d+)月(\d+)日', re.sub(r'<[^>]+>', '', tds[0]).strip())
        if not m: continue
        g = re.search(r'icon_grade_s_([a-z0-9]+)\.png', tds[2])
        sd = re.match(r'(芝|ダ)(\d+)', re.sub(r'<[^>]+>', '', tds[3]).strip())
        fin = re.sub(r'<[^>]+>', '', tds[7]).strip()
        rows.append({'horse_id': hid, '日付': f'{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}', '国': place,
                     'レース名': re.sub(r'<[^>]+>', '', tds[2]).strip(), '格': GR.get(g.group(1), '') if g else '',
                     '芝ダ': {'芝': '芝', 'ダ': 'ダート'}.get(sd.group(1)) if sd else None, '距離': int(sd.group(2)) if sd else None,
                     '頭数': pd.to_numeric(re.sub(r'<[^>]+>', '', tds[5]).strip(), errors='coerce'), '着順_表記': fin,
                     '着順': pd.to_numeric(fin, errors='coerce'), '斤量': pd.to_numeric(re.sub(r'<[^>]+>', '', tds[9]).strip(), errors='coerce'), 'page': os.path.basename(p)})
        k += 1
    status.append({'horse_id': hid, 'page': os.path.basename(p), 'n_overseas': k, '取得': 'あり'})
o = pd.DataFrame(rows).drop_duplicates(['horse_id', '日付', 'レース名'])
o.to_csv(OUT + 'overseas_runs.csv', index=False, encoding='utf-8-sig')
s = pd.DataFrame(status); s.to_csv(OUT + 'horses_status.csv', index=False, encoding='utf-8-sig')
print('horses', len(s), 'pages', int((s['取得'] == 'あり').sum()), 'overseas rows', len(o), 'horses with overseas', o['horse_id'].nunique())
print(o['国'].value_counts().to_dict()); print(o['格'].value_counts().to_dict()); print(o['日付'].str[:4].value_counts().sort_index().to_dict())
