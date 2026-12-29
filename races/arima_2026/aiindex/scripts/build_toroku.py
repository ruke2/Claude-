"""特別登録馬(JRA accessT)から登録馬の一覧を作り、馬ページ(父・母父)を取る。
python3 -I scripts/build_toroku.py data/raw/toroku_arima2026_1222.html.gz "<出典URL>" "<取得日時>" → data/arima2026_toroku.csv
"""
import sys, re, csv, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
import fetch_pedigree as fp

src, url, ts = sys.argv[1:4]
b = j.read(src)
rows = []
for href, name, w in re.findall(r'<td class="horse"><a href="([^"]+)">([^<]*)</a></td>\s*<td class="weight">([\d.]+)</td>', b):
    hid = re.search(r'pw01dud\d0(\d{10})/', href).group(1)
    p = j.get('https://www.jra.go.jp' + href, f'horse_{hid}.html')
    ped = fp.parse(p)
    rows.append({'馬名': name, 'horse_id': hid, '負担重量': w, '馬href': href, '父': ped['父'], '母父': ped['母父'], '出典URL': url, '取得日時': ts})
with open(j.R + 'data/arima2026_toroku.csv', 'w', newline='', encoding='utf-8-sig') as f:
    wr = csv.DictWriter(f, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
print(len(rows), [r['馬名'] for r in rows])
