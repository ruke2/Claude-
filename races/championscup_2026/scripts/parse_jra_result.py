"""2026年 本番の確定結果を JRA レース結果ページ・最終オッズページ(保存 HTML)から読み、data/result_2026.csv と data/result_2026_payouts.json を作る(review 2026-12-06)。python3 -I scripts/parse_jra_result.py"""
import re, json, sys, unicodedata
import pandas as pd
from bs4 import BeautifulSoup
import os
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
res_html, odds_html = R + 'data/raw/jra_result_chukyo_1206_11R.html', R + 'data/raw/jra_odds_tanpuku_1206_final.html'
FET_R, FET_O = '2026-12-06 18:01:42 JST', '2026-12-06 18:02:01 JST'
URL_R = 'https://www.jra.go.jp/JRADB/accessS.html (cname=pw01sde0107202604021120261206/85、JRA 今週の開催→レース結果(pw01sli00/AF)→中京2日(pw01srl00072026040220261206/92)→11R)'
URL_O = 'https://www.jra.go.jp/JRADB/accessO.html (cname=pw151ouS307202604021120261206Z/6C、JRA 今週の開催→オッズ(pw15oli00/6D)→中京2日(pw15orl00072026040220261206/50)→11R、最終オッズ)'
sp = lambda p: BeautifulSoup(open(p, 'rb').read().decode('cp932', errors='replace'), 'html.parser')
s, o = sp(res_html), sp(odds_html)
t = lambda x: x.get_text(' ', strip=True) if x else ''
odds = {}
for tr in o.select('table.tanpuku tbody tr'):
    n = tr.select_one('td.num')
    if n: odds[int(t(n))] = (float(t(tr.select_one('td.odds_tan'))), t(tr.select_one('td.horse')))
fuku = {}
for li in s.select('li.place div.line'):
    fuku[int(t(li.select_one('.num')))] = int(t(li.select_one('.yen')).replace(',', '').replace('円', '').strip())
text = s.get_text(' ', strip=True)
lap = [float(x) for x in re.search(r'ハロンタイム ([\d. -]+)', text).group(1).split(' - ')]
f3, l3 = round(sum(lap[:3]), 1), round(sum(lap[-3:]), 1)
baba = re.search(r'ダート (良|稍重|重|不良)', text).group(1); wx = re.search(r'天候 (\S+)', text).group(1)
def margin(m):
    m = unicodedata.normalize('NFKC', m).strip()
    m = re.sub(r'^(\d+) (\d)/(\d)$', r'\1.\2/\3', m)  # netkeiba 表記(1.1/2)にそろえる
    return m.replace('/', '/')
rows = []
for tr in s.select('table tbody tr'):
    pl = tr.select_one('td.place')
    if pl is None: continue
    b = int(t(tr.select_one('td.num'))); name = t(tr.select_one('td.horse'))
    assert odds[b][1] == name, (b, name)
    cor = [li.get_text(strip=True) for li in tr.select('td.corner li')]
    hw = t(tr.select_one('td.h_weight'))
    m = re.match(r'(\d+)\s*\(([+-]?\d+)\)', hw)
    rows.append({'着順': t(pl), '枠': int(re.search(r'枠(\d)', tr.select_one('td.waku img')['alt']).group(1)), '馬番': b, '馬名': name,
                 '性齢': t(tr.select_one('td.age')), '斤量': t(tr.select_one('td.weight')), '騎手': t(tr.select_one('td.jockey')),
                 'タイム': t(tr.select_one('td.time')), '着差': margin(t(tr.select_one('td.margin'))), '人気': int(t(tr.select_one('td.pop'))),
                 '単勝オッズ': odds[b][0], '複勝払戻': fuku.get(b, 0), '前半3F': f3, '後半3F': l3, '通過': '-'.join(cor),
                 '上り3F': float(t(tr.select_one('td.f_time'))), '馬体重': int(m[1]), '増減': int(m[2]),
                 '馬場': baba, '天候': wx, 'ラップ': '-'.join(map(str, lap)),
                 '出典URL': URL_R, '取得日時': FET_R, 'オッズ出典': URL_O, 'オッズ取得日時': FET_O})
d = pd.DataFrame(rows)
assert len(d) == 16 and sorted(d['馬番']) == list(range(1, 17))
# 人気の検算: 最終オッズの順位と結果ページの人気
assert (d['単勝オッズ'].rank(method='min').astype(int) == d['人気']).all()
pay = {}
for li in s.select('div.refund_area li'):
    k = t(li.select_one('dt'))
    if not k: continue
    pay[k] = [{'組': t(x.select_one('.num')), '払戻': int(t(x.select_one('.yen')).replace(',', '').replace('円', '').strip()),
               '人気': int(re.sub(r'\D', '', t(x.select_one('.pop'))))} for x in li.select('div.line')]
um = pd.read_csv(R + 'data/umaban_1203.csv', encoding='utf-8-sig')
assert dict(zip(um['馬番'], um['馬名'])) == dict(zip(d['馬番'], d['馬名']))
d.to_csv(R + 'data/result_2026.csv', index=False, encoding='utf-8-sig')
json.dump({'payouts': pay, 'lap': lap, '前半3F': f3, '後半3F': l3, '馬場': baba, '天候': wx, '出典URL': URL_R, '取得日時': FET_R},
          open(R + 'data/result_2026_payouts.json', 'w'), ensure_ascii=False, indent=1)
print(d.drop(columns=['出典URL', 'オッズ出典', '取得日時', 'オッズ取得日時', 'ラップ']).to_string(index=False))
print(lap, f3, l3, baba, wx, 'sum lap', round(sum(lap), 1)); print(json.dumps(pay, ensure_ascii=False))
