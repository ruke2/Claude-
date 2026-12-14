"""朝日杯FS 2026 の特別登録馬(JRA 特別レース登録馬ページ)から data/entries_asahifs2026.json と data/asahifs2026_toroku.csv を作る。
- 登録ページ: https://www.jra.go.jp/JRADB/accessT.html (POST cname=pw03tde000905061120261220/C4)。馬名・負担重量と馬ページへのリンクがある。
- 馬ページ(accessU、登録ページの馬名リンク): 性別・馬齢・父・母父。horse_id はリンクの CNAME から取る(models/ai_index と同じ形式)。
- 戦績: data/runs_2yo.csv(JRA の2歳戦の結果、〜2026-12-13)。調教師ID・前走の騎手・前走の馬体重はここから取る。
- 騎手は登録時点では未定。暫定として前走の騎手を入れる(仮定。出馬表 12/17 で update_entries.py により置き換える)。
- 馬番は未定。仮の通し番号(登録ページの並び順=五十音)を入れる。馬番の位置の要因は意味を持たない。
python3 -I scripts/build_entries.py
"""
import os, sys, re, json, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
from fetch_pedigree import parse as ped_parse
from features import fill_ids
from bs4 import BeautifulSoup
import pandas as pd

R = j.R
CN = 'pw03tde000905061120261220/C4'
FN = 'jra_toroku_asahifs2026_20261214'
nf = lambda x: unicodedata.normalize('NFKC', x or '').strip()
p = j.post('/JRADB/accessT.html', CN, FN)
html = j.read(p)
s = BeautifulSoup(html, 'html.parser')
txt = re.sub(r'\s+', ' ', nf(s.get_text(' ', strip=True)))
assert '朝日杯フューチュリティステークス' in txt and '2026年12月20日' in txt and '5回阪神6日' in txt and '第1回特別登録 19頭' in txt
regs = []
for a in s.find_all('a', href=True):
    m = re.search(r'pw01dud\d0(\d{10})/', a['href'])
    if not m:
        continue
    tr = a.find_parent('tr')
    wt = tr.select_one('td.weight') if tr else None
    regs.append({'馬名': nf(a.get_text()), 'horse_id': m.group(1), '馬href': a['href'],
                 '斤量': float(nf(wt.get_text())) if wt else None})
reg = pd.DataFrame(regs).drop_duplicates('horse_id').reset_index(drop=True)
assert len(reg) == 19 and reg['馬名'].nunique() == 19, reg

runs = fill_ids(pd.read_csv(R + 'data/runs_2yo.csv', low_memory=False, dtype={'horse_id': str, '騎手ID': str, '調教師ID': str}))
runs = runs.sort_values(['日付', 'race_key'])
rows, hs = [], []
for i, x in reg.iterrows():
    hp = j.get('https://www.jra.go.jp' + x['馬href'], f"jra_horse_{x['horse_id']}")
    ht = re.sub(r'\s+', ' ', nf(re.sub(r'<[^>]+>', ' ', j.read(hp))))
    sex = re.search(r'性別 (\S+)', ht); age = re.search(r'馬齢 (\d+)歳', ht)
    tr_name = re.search(r'調教師名 (.+?) (?:\(|（)', ht)
    pd_ = ped_parse(hp)
    my = runs[runs['horse_id'] == x['horse_id']]
    last = my.iloc[-1] if len(my) else None
    seirei = (sex.group(1) if sex else '') + (age.group(1) if age else '')
    rec = {'仮番': i + 1, '馬名': x['馬名'], 'horse_id': x['horse_id'], '性齢': seirei, '斤量': x['斤量'],
           '父': pd_['父'], '母父': pd_['母父'], '調教師_馬ページ': tr_name.group(1) if tr_name else '',
           'JRA2歳戦の出走数': len(my), '勝利数': int((pd.to_numeric(my['着順'], errors='coerce') == 1).sum()) if len(my) else 0,
           '前走日付': last['日付'] if last is not None else '', '前走': f"{last['場']}{last['R']}R {last['レース名']} {last['芝ダ']}{last['距離']} {last['着順']}着" if last is not None else '',
           '前走騎手': last['騎手'] if last is not None else '', '前走騎手ID': str(last['騎手ID']) if last is not None else '',
           '調教師_前走': last['調教師'] if last is not None else '', '調教師ID': str(last['調教師ID']) if last is not None else '',
           '前走馬体重': last['馬体重'] if last is not None else '',
           '馬ページhref': x['馬href'], '出典URL': f'https://www.jra.go.jp/JRADB/accessT.html (POST cname={CN})', '取得日': '2026-12-14'}
    rows.append(rec)
    hs.append({'馬番': i + 1, '馬名': x['馬名'], 'horse_id': x['horse_id'], '性齢': seirei, '斤量': x['斤量'],
               '騎手ID': rec['前走騎手ID'], '騎手': rec['前走騎手'], '騎手_由来': '前走の騎手(仮定)',
               '調教師': rec['調教師_前走'], '調教師ID': rec['調教師ID'], '馬href': x['馬href'], '前走調教師名': rec['調教師_前走']})
d = pd.DataFrame(rows)
d.to_csv(R + 'data/asahifs2026_toroku.csv', index=False, encoding='utf-8-sig')
E = {'日付': '2026-12-20', 'race_key': '09202605061120261220', '場': '阪神', 'R': 11, 'レース名': '朝日杯フューチュリティステークス', 'クラス': 'G1',
     '芝ダ': '芝', '距離': 1600, '回り': '右', '内外': '外', '馬場': '良', '馬番確定': False,
     '注記': '特別登録19頭(2026-12-14 取得)。馬番は仮の通し番号、騎手は前走の騎手(仮定)、馬体重は未設定(update_entries.py --bwlast で前走の値)。',
     '出走馬': hs}
json.dump(E, open(R + 'data/entries_asahifs2026.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
pd.set_option('display.width', 250)
print(d[['仮番', '馬名', 'horse_id', '性齢', '斤量', '父', '母父', '調教師_馬ページ', '調教師_前走', 'JRA2歳戦の出走数', '勝利数', '前走日付', '前走', '前走騎手', '前走騎手ID', '前走馬体重']].to_string(index=False))
