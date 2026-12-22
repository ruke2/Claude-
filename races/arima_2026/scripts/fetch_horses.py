"""朝日杯FS 2006〜2025年の出走馬の馬ページ(accessU)を保存する(parse_results.py の 父・母父・所属・生年月日 用)。
リンクは保存済みの結果ページ(data/raw/jra_result_YYYY.html)の馬名リンクから取る。python3 -I scripts/fetch_horses.py
"""
import re, sys, os, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
from bs4 import BeautifulSoup

n = 0
for r in csv.DictReader(open(j.R + 'data/race_ids.csv', encoding='utf-8-sig')):
    s = BeautifulSoup(j.read(j.RAW + f"jra_result_{r['年']}.html"), 'html.parser')
    for a in s.select('table tbody tr td.horse a'):
        hid = re.search(r'pw01dud\d0(\d{10})/', a['href']).group(1)
        href = a['href']
        j.get('https://www.jra.go.jp' + href if href.startswith('/') else href, f'jra_horse_{hid}.html')
        n += 1
    print(r['年'], n, flush=True)
