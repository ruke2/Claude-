"""2026年 阪神JF 特別登録馬(JRA 特別レース登録馬ページ、保存 HTML)から data/hjf2026_entries.csv を作る。
登録ページには 馬名・負担重量 しか無いので、性齢・所属・父・母父は馬ページ(accessU、登録ページの馬名リンク)から取る。
経路: https://www.jra.go.jp/keiba/thisweek/ → 特別レース登録馬(accessT pw03trl00/29)→ 阪神ジュベナイルF(pw03tde000905041120261213/FD)。
python3 -I scripts/build_entries.py
"""
import re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
from parse_results import sp, t, nf, horse_profile
import pandas as pd

R = j.R
CN = 'pw03tde000905041120261213/FD'
FN = 'jra_toroku_hjf2026_20261208.html'
s = sp(j.RAW + FN)
txt = nf(s.get_text(' ', strip=True))
assert '阪神ジュベナイル' in txt and '2026年12月13日' in txt and '5回阪神4日' in txt
rows = []
for tr in s.select('table tbody tr'):
    a = tr.select_one('td.horse a')
    if a is None:
        continue
    href = a['href']
    hid = re.search(r'pw01dud\d0(\d{10})/', href).group(1)
    j.get('https://www.jra.go.jp' + href, f'jra_horse_{hid}.html')
    hs = sp(j.RAW + f'jra_horse_{hid}.html')
    ht = nf(hs.get_text(' ', strip=True))
    sex = re.search(r'性別 (\S+)', ht); age = re.search(r'馬齢 (\d+)歳', ht)
    pr = horse_profile(hid)
    rows.append({'年': 2026, 'race_id_netkeiba形式': '202609050411', '馬名': t(a), 'horse_id': hid,
                 '性齢': (sex.group(1) if sex else '') + (age.group(1) if age else ''), '斤量': t(tr.select_one('td.weight')),
                 '所属': pr.get('所属', ''), '調教師_馬ページ': pr.get('調教師_馬ページ', ''), '父': pr.get('父', ''), '母父': pr.get('母父', ''),
                 '生年月日': pr.get('生年月日', ''), '馬ページhref': href,
                 '出典URL': f'https://www.jra.go.jp/JRADB/accessT.html (POST cname={CN})', '取得日時': '2026-12-08 JST(fetch_log.tsv 参照)'})
d = pd.DataFrame(rows)
print(len(d), d['馬名'].nunique())
d.to_csv(R + 'data/hjf2026_entries.csv', index=False, encoding='utf-8-sig')
print(d[['馬名', '性齢', '斤量', '所属', '調教師_馬ページ', '父', '母父']].to_string(index=False))
