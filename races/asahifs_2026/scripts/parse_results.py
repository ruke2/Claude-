"""朝日杯FS 2006〜2025年の全出走馬の結果を JRA のレース結果ページ・オッズページ(保存 HTML)から読み、
data/afs_results_2006_2025.csv を作る。所属・父・母父は馬ページ(fetch_history.py が保存)から付ける。
python3 -I scripts/parse_results.py [--no-horse]
"""
import re, sys, os, csv, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
from bs4 import BeautifulSoup
import pandas as pd

R = j.R
nf = lambda s: unicodedata.normalize('NFKC', s or '').strip()
t = lambda x: nf(x.get_text(' ', strip=True)) if x else ''
sp = lambda p: BeautifulSoup(j.read(p), 'html.parser')


def margin(m):
    m = nf(m)
    return re.sub(r'^(\d+) (\d)/(\d)$', r'\1.\2/\3', m)


def parse_result_page(s):
    """レース結果ページ(新旧とも同じ形)の各行。"""
    rows = []
    for tr in s.select('table tbody tr'):
        pl = tr.select_one('td.place')
        if pl is None or tr.select_one('td.horse') is None:
            continue
        a = tr.select_one('td.horse a')
        hid = re.search(r'pw01dud\d0(\d{10})/', a['href']).group(1) if a and a.get('href') else ''
        icons = '|'.join(i['alt'] for i in tr.select('td.horse span.horse_icon img'))
        cor = [li.get_text(strip=True) for li in tr.select('td.corner li')]
        hw = t(tr.select_one('td.h_weight'))
        m = re.match(r'(\d+)\s*\(([+-]?\d+|初出走|前計不)\)', hw)
        wk = tr.select_one('td.waku img')
        rows.append({'着順': t(pl), '枠': int(re.search(r'枠(\d)', wk['alt']).group(1)) if wk else None,
                     '馬番': int(t(tr.select_one('td.num'))), '馬名': t(a) if a else t(tr.select_one('td.horse')), 'horse_id': hid,
                     '馬記号': icons, '性齢': t(tr.select_one('td.age')), '斤量': t(tr.select_one('td.weight')),
                     '騎手': t(tr.select_one('td.jockey')), '調教師': t(tr.select_one('td.trainer')),
                     'タイム': t(tr.select_one('td.time')), '着差': margin(t(tr.select_one('td.margin'))),
                     '通過': '-'.join(cor), '上がり3F': t(tr.select_one('td.f_time')),
                     '馬体重': m.group(1) if m else (hw or ''), '増減': m.group(2) if m else '',
                     '人気': t(tr.select_one('td.pop'))})
    return rows


def race_header(s):
    txt = nf(s.get_text(' ', strip=True))
    wx = re.search(r'天候 (\S+)', txt)
    baba = re.search(r'(芝|ダート) (良|稍重|重|不良)', txt)
    crs = s.select_one('div.cell.course')
    lap = re.search(r'ハロンタイム ([\d. -]+)', txt)
    return {'天候': wx.group(1) if wx else '', '馬場': baba.group(2) if baba else '',
            'コース表記': t(crs).replace('コース:', '').strip() if crs else '',
            'ラップ': '-'.join(x.strip() for x in lap.group(1).split(' - ')) if lap else ''}


def parse_odds_page(s):
    od = {}
    for tr in s.select('table.tanpuku tbody tr'):
        n = tr.select_one('td.num')
        if n:
            od[int(t(n))] = (t(tr.select_one('td.odds_tan')), t(tr.select_one('td.horse')))
    return od


def horse_profile(hid):
    p = j.RAW + f'jra_horse_{hid}.html'
    if not os.path.exists(p):
        return {}
    s = sp(p)
    txt = nf(s.get_text(' ', strip=True))
    def g(k):
        m = re.search(k + r' (.+?) (?:性別|馬主名|母|馬齢|調教師名|母の父|生年月日|生産牧場|母の母|毛色|産地|馬名意味|取引市場|賞金)', txt)
        return m.group(1).strip() if m else ''
    tr = g('調教師名')
    sh = re.search(r'[((](美浦|栗東|地方|外国|[^))]*)[))]', tr)
    # 外国調教馬(例 2024年 メイデイレディ、調教師 J.リー)は所属のカッコが無い → 外国 とする
    shz = sh.group(1) if sh else ('外国' if tr else '')
    return {'父': g('父'), '母父': g('母の父'), '調教師_馬ページ': tr, '所属': shz,
            '生年月日': g('生年月日')}


if __name__ == '__main__':
    ids = list(csv.DictReader(open(R + 'data/race_ids.csv', encoding='utf-8-sig')))
    out = []
    for r in ids:
        y = int(r['年'])
        s = sp(j.RAW + f'jra_result_{y}.html')
        o = sp(j.RAW + f'jra_odds_{y}.html')
        hd = race_header(s)
        od = parse_odds_page(o)
        rows = parse_result_page(s)
        assert len(rows) == int(r['頭数_一覧']), (y, len(rows))
        for x in rows:
            # 1着馬の着差欄には レコード・基準タイム などの注記が入る(着差ではない)→ 備考へ移す
            if x['着順'] == '1':
                x['備考'] = x['着差']; x['着差'] = ''
            assert od[x['馬番']][1] == x['馬名'], (y, x['馬番'])
            x['単勝オッズ'] = od[x['馬番']][0]
            x.update({'年': y, 'race_id_netkeiba形式': r['race_id_netkeiba形式'], '開催日': r['開催日'], '開催': r['開催'],
                      '頭数': len(rows), **hd})
            if '--no-horse' not in sys.argv:
                x.update(horse_profile(x['horse_id']))
                # 地方所属馬(馬記号 カクチ)は馬ページの調教師にカッコが無く 外国 と判定される(2013年 プレイアンドリアル、河津 裕昭)→ 地方 に直す
                if x.get('所属') == '外国' and 'カクチ' in x['馬記号']:
                    x['所属'] = '地方'
            x['出典URL'] = r['結果URL']
            # 施行場・コース(年ごと。開催は G1 過去成績ページ、コースは結果ページのコース表記)
            x['施行場'] = r['場']
            x['施行コース'] = f"{r['場']}{r['コース']}{'外回り' if '外' in hd['コース表記'] else ''}"
            x['G1過去成績URL'] = r['G1過去成績URL']
            x['オッズ出典'] = f"https://www.jra.go.jp/JRADB/accessO.html (POST cname={r['オッズcname']})"
            out.append(x)
    d = pd.DataFrame(out)
    first = ['年', 'race_id_netkeiba形式', '開催日', '開催', '頭数', '着順', '枠', '馬番', '馬名', 'horse_id', '馬記号', '性齢', '斤量',
             '騎手', '調教師', '所属', '馬体重', '増減', '単勝オッズ', '人気', '上がり3F', '通過', 'タイム', '着差']
    d = d[[c for c in first if c in d.columns] + [c for c in d.columns if c not in first]]
    d.to_csv(R + 'data/afs_results_2006_2025.csv', index=False, encoding='utf-8-sig')
    print(len(d), d.groupby('年').size().to_dict())
