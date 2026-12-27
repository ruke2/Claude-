"""保存した2歳戦の結果ページ(data/raw/res_*.html.gz)とオッズページ(odds_*.html.gz)を読み、
data/runs_2yo.csv(1行=1頭1走)を作る。解析の部品は races/hanshinjf_2026/scripts/parse_results.py・fetch_history.py(データ部)と同じ。
python3 -I scripts/parse_results.py
"""
import re, sys, os, csv, glob, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
from bs4 import BeautifulSoup
import pandas as pd
from concurrent.futures import ProcessPoolExecutor

R = j.R
nf = lambda s: unicodedata.normalize('NFKC', s or '').strip()
t = lambda x: nf(x.get_text(' ', strip=True)) if x else ''
PLACE = {'01': '札幌', '02': '函館', '03': '福島', '04': '新潟', '05': '東京', '06': '中山', '07': '中京', '08': '京都', '09': '阪神', '10': '小倉'}


def margin(m):
    return re.sub(r'^(\d+) (\d)/(\d)$', r'\1.\2/\3', nf(m))


def parse_rows(s):
    rows = []
    for tr in s.select('table tbody tr'):
        pl = tr.select_one('td.place')
        if pl is None or tr.select_one('td.horse') is None:
            continue
        a = tr.select_one('td.horse a')
        hid = re.search(r'pw01dud\d0(\d{10})/', a['href']).group(1) if a and a.get('href') else ''
        jk = tr.select_one('td.jockey a'); tn = tr.select_one('td.trainer a')
        jid = re.search(r"pw04kmk00(\d+)/", jk.get('onclick', '')) if jk else None
        tid = re.search(r"pw05cmk00(\d+)/", tn.get('onclick', '')) if tn else None
        cor = [li.get_text(strip=True) for li in tr.select('td.corner li')]
        hw = t(tr.select_one('td.h_weight'))
        m = re.match(r'(\d+)\s*(?:\(([+-]?\d+|初出走|前計不)\))?', hw)  # 古馬版 12/23: 増減の欄が無い(海外帰り・外国馬)行も体重を取る
        wk = tr.select_one('td.waku img')
        rows.append({'着順': t(pl), '枠': int(re.search(r'枠(\d)', wk['alt']).group(1)) if wk else None,
                     '馬番': int(t(tr.select_one('td.num'))), '馬名': t(a) if a else t(tr.select_one('td.horse')), 'horse_id': hid, '馬href': a['href'] if a and a.get('href') else '',
                     '馬記号': '|'.join(i['alt'] for i in tr.select('td.horse span.horse_icon img')),
                     '性齢': t(tr.select_one('td.age')), '斤量': t(tr.select_one('td.weight')),
                     '騎手': t(tr.select_one('td.jockey')), '騎手ID': jid.group(1) if jid else '',
                     '調教師': t(tr.select_one('td.trainer')), '調教師ID': tid.group(1) if tid else '',
                     'タイム': t(tr.select_one('td.time')), '着差': margin(t(tr.select_one('td.margin'))),
                     '通過': '-'.join(cor), '上がり3F': t(tr.select_one('td.f_time')),
                     '馬体重': m.group(1) if m else '', '増減': m.group(2) if m else '',
                     '人気': t(tr.select_one('td.pop'))})
    return rows


def header(s, html):
    ti = s.select_one('div.race_title') or s
    name = t(ti.select_one('span.race_name')) if ti.select_one('span.race_name') else ''
    gi = ti.select_one('span.race_name img')
    grade = ''
    if gi is not None:
        m = re.search(r'icon_grade_(\w+)\.png', gi.get('src', ''))
        grade = m.group(1).upper() if m else nf(gi.get('alt', ''))
    txt = nf(s.get_text(' ', strip=True))
    wx = re.search(r'天候 (\S+)', txt)
    baba = re.search(r'(芝|ダート) (良|稍重|重|不良)', txt)
    lap = re.search(r'ハロンタイム ([\d. -]+)', txt)
    pay = {}
    for kind, num, yen in re.findall(r'aria-label="(単勝|複勝)、(\d+)番、([\d,]+)円', html):
        pay.setdefault(kind, {})[int(num)] = int(yen.replace(',', ''))
    return {'レース名': name, '格アイコン': grade, '条件_年齢': t(ti.select_one('div.cell.category')),
            '条件_クラス': t(ti.select_one('div.cell.class')), '条件_記号': t(ti.select_one('div.cell.rule')),
            'コース表記': t(ti.select_one('div.cell.course')).replace('コース:', '').strip(),
            '天候': wx.group(1) if wx else '', '馬場': baba.group(2) if baba else '',
            'ラップ': '-'.join(x.strip() for x in lap.group(1).split(' - ')) if lap else ''}, pay


def parse_odds(p):
    s = BeautifulSoup(j.read(p), 'html.parser')
    od = {}
    for tr in s.select('table.tanpuku tbody tr'):
        n = tr.select_one('td.num')
        if n and t(n).isdigit():
            fk = tr.select_one('td.odds_fuku')
            mn, mx = (fk.select_one('span.min'), fk.select_one('span.max')) if fk else (None, None)
            od[int(t(n))] = (t(tr.select_one('td.odds_tan')), f'{t(mn)}-{t(mx)}' if mn else '', t(tr.select_one('td.horse')))
    return od


def kaku(grade, cls, name):
    g = {'G1': 'G1', 'G2': 'G2', 'G3': 'G3', 'JPN1': 'G1', 'JPN2': 'G2', 'JPN3': 'G3', 'LISTED': 'L', 'NO': '重賞'}.get(grade, grade)
    if g in ('G1', 'G2', 'G3', '重賞', 'L'):
        return g
    if '新馬' in cls or '新馬' in name:
        return '新馬'
    if '未勝利' in cls or '未勝利' in name:
        return '未勝利'
    if re.search(r'1勝クラス|500万', cls):
        return '1勝'
    if 'オープン' in cls:
        return 'OP'
    return '?'


def one(p):
    key = re.search(r'res_(\d+)\.html', p).group(1)  # 場2+年4+回2+日2+R2+日付8
    html = j.read(p)
    s = BeautifulSoup(html, 'html.parser')
    hd, pay = header(s, html)
    rows = parse_rows(s)
    op = j.RAW + f'odds_{key}.html.gz'
    od = parse_odds(op) if os.path.exists(op) else {}
    crs = hd['コース表記']
    m = re.match(r'([\d,]+)\s*メートル\s*\((芝|ダート)・?\s*(右|左|直線)?\s*(外|内)?', crs)
    out = []
    for x in rows:
        x.update({'race_key': key, '日付': f'{key[12:16]}-{key[16:18]}-{key[18:20]}', '年': int(key[2:6]),
                  '場': PLACE.get(key[:2], key[:2]), 'R': int(key[10:12]), '頭数': len(rows), **hd,
                  '距離': int(m.group(1).replace(',', '')) if m else None, '芝ダ': ('芝' if m.group(2) == '芝' else 'ダ') if m else '',
                  '回り': m.group(3) if m and m.group(3) else '', '内外': m.group(4) if m and m.group(4) else '',
                  'クラス': kaku(hd['格アイコン'], hd['条件_クラス'], hd['レース名']),
                  '単勝払戻': pay.get('単勝', {}).get(x['馬番'], 0), '複勝払戻': pay.get('複勝', {}).get(x['馬番'], 0),
                  '単勝オッズ': '', '複勝オッズ': ''})
        if od:
            o = od.get(x['馬番'])
            if o and o[2] == x['馬名']:
                x['単勝オッズ'], x['複勝オッズ'] = o[0], o[1]
            else:
                x['単勝オッズ'] = 'NG'
        out.append(x)
    return out


if __name__ == '__main__':
    files = sorted(glob.glob(j.RAW + 'res_*.html.gz'))
    with ProcessPoolExecutor(4) as ex:
        allr = [r for rs in ex.map(one, files, chunksize=20) for r in rs]
    d = pd.DataFrame(allr)
    assert (d['単勝オッズ'] != 'NG').all(), d[d['単勝オッズ'] == 'NG'][['race_key', '馬番', '馬名']].head()
    d = d[d['条件_年齢'].str.contains('2歳')]
    first = ['race_key', '日付', '年', '場', 'R', 'レース名', 'クラス', '芝ダ', '距離', '回り', '内外', '馬場', '頭数', '着順', '枠', '馬番', '馬名', 'horse_id']
    d = d[first + [c for c in d.columns if c not in first]]
    d.to_csv(R + 'data/runs_2yo.csv', index=False, encoding='utf-8-sig')
    print(len(files), 'pages', len(d), 'rows', d.groupby('年').race_key.nunique().to_dict())
