"""有馬記念 2006〜2025年の全出走馬の結果を JRA のレース結果ページ・オッズページ(保存 HTML)から読み、
data/arima_results_2006_2025.csv を作る。所属・父・母父は馬ページ(fetch_horses.py が保存)から付ける。
朝日杯版からの追加: 複勝オッズ(下限・上限、オッズページ)、複勝払戻(結果ページ)、前半3F・後半3F(ラップから計算。2500m は1本目が100m(K-17)なので
前半3F = 1本目(100m) + 2本目 + 3本目 + 4本目の半分(按分))、上り3F_JRA(結果ページの 上り 3F 表示、後半3F との照合用)。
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
                     '調教師cname': (re.search(r"(pw05cmk\d+)/", str(tr.select_one('td.trainer'))) or [None, ''])[1],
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
            'ラップ': '-'.join(x.strip() for x in lap.group(1).split(' - ')) if lap else '',
            '上り3F_JRA': (re.search(r'上り 4F [\d.]+ - 3F ([\d.]+)', txt) or re.search(r'3F ([\d.]+)', txt)).group(1)}


def split3f(lap, dist):
    """前半3F・後半3F(ラップから)。1本目が100m(距離が200で割り切れない)なら 4本目を按分する(K-17)。"""
    L = [float(x) for x in lap.split('-')]
    first = dist % 200 == 100
    assert len(L) == (dist + 100) // 200 if first else len(L) == dist // 200, (dist, len(L))
    zen = L[0] + L[1] + L[2] + L[3] / 2 if first else L[0] + L[1] + L[2]
    return round(zen, 2), round(sum(L[-3:]), 1), round(sum(L), 1)


def fuku_pay(s):
    d = {}
    li = s.select_one('li.place')
    for x in li.select('div.line'):
        d[int(t(x.select_one('div.num')))] = int(t(x.select_one('div.yen')).replace(',', '').replace('円', ''))
    return d


def parse_odds_page(s):
    od = {}
    for tr in s.select('table.tanpuku tbody tr'):
        n = tr.select_one('td.num')
        if n:
            fk = tr.select_one('td.odds_fuku')
            mn, mx = (t(fk.select_one('span.min')), t(fk.select_one('span.max'))) if fk and fk.select_one('span.min') else (t(fk), '')
            od[int(t(n))] = (t(tr.select_one('td.odds_tan')), t(tr.select_one('td.horse')), mn, mx)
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
        # 中山芝2500 の確認(結果ページのコース表記)
        assert r['場'] == '中山' and r['コース'] == '芝2500' and '2,500' in hd['コース表記'] and '芝' in hd['コース表記'], (y, r['場'], hd['コース表記'])
        zen, kou, tot = split3f(hd['ラップ'], 2500)
        hd.update({'前半3F': zen, '後半3F': kou, 'ラップ合計': tot})
        fp = fuku_pay(s)
        od = parse_odds_page(o)
        rows = parse_result_page(s)
        # 一覧の頭数は 取消・除外 を含まない(2007・2010・2011・2024年の 取消 で確認)。中止 は出走に含む
        nx = sum(x['着順'] in ('取消', '除外') for x in rows)
        assert len(rows) - nx == int(r['頭数_一覧']), (y, len(rows), nx)
        ranks = [x['着順'] for x in rows if x['着順'].isdigit()]
        dup = sorted({k for k in ranks if ranks.count(k) > 1}, key=int)
        for x in rows:
            # 1着馬の着差欄には レコード・基準タイム などの注記が入る(着差ではない)→ 備考へ移す
            if x['着順'] == '1':
                x['備考'] = x['着差']; x['着差'] = ''
            assert od[x['馬番']][1] == x['馬名'], (y, x['馬番'])
            x['単勝オッズ'] = od[x['馬番']][0]
            x['複勝オッズ下限'], x['複勝オッズ上限'] = od[x['馬番']][2], od[x['馬番']][3]
            x['複勝払戻'] = fp.get(x['馬番'], '')
            if x['着順'] in ('取消', '除外'):  # オッズページの単勝・複勝欄は 取消 の文字、通過は空(---)
                x['単勝オッズ'] = x['複勝オッズ下限'] = x['複勝オッズ上限'] = ''
            x['通過'] = x['通過'].strip('-')  # 取消 は ---、中止 は 6-6-- のように空のコーナーが残る
            x.update({'年': y, 'race_id_netkeiba形式': r['race_id_netkeiba形式'], '開催日': r['開催日'], '開催': r['開催'],
                      '頭数': len(rows) - nx, '行数_結果ページ': len(rows),
                      '出走区分': x['着順'] if not x['着順'].isdigit() else ('同着' if x['着順'] in dup else '完走'), **hd})
            if '--no-horse' not in sys.argv:
                hp = horse_profile(x['horse_id'])
                hp['所属_馬ページ'] = hp.pop('所属', '')
                x.update(hp)
                # 所属は結果ページの調教師(出走時)の調教師ページ(accessC、fetch_trainers.py)から取る。
                # 馬ページの調教師は現在の値で、転厩・引退後は出走時と違う(31行、うち所属が変わる例 7行。R-04)
                tp = j.RAW + f"jra_trainer_{x['調教師cname']}.html"
                if x['調教師cname'] and os.path.exists(tp):
                    m = re.search(r'所属 (美浦|栗東)', nf(BeautifulSoup(j.read(tp), 'html.parser').get_text(' ', strip=True)))
                    x['所属'] = m.group(1) if m else ''
                elif 'カクチ' in x['馬記号']:
                    x['所属'] = '地方'  # 地方所属馬(2006〜2009年 コスモバルク、田部 和則)は調教師リンクが無い
                else:
                    x['所属'] = ''
            x['出典URL'] = r['結果URL']
            # 施行場・コース(年ごと。開催は G1 過去成績ページ、コースは結果ページのコース表記)
            x['施行場'] = r['場']
            x['施行コース'] = f"{r['場']}{r['コース']}{'外回り' if '外' in hd['コース表記'] else ''}"
            x['G1過去成績URL'] = r['G1過去成績URL']
            x['オッズ出典'] = f"https://www.jra.go.jp/JRADB/accessO.html (POST cname={r['オッズcname']})"
            out.append(x)
    d = pd.DataFrame(out)
    # 検算: 1着のタイム = ラップ合計、後半3F = JRA の上り3F 表示
    for y, g in d.groupby('年'):
        w = g[g['着順'] == '1'].iloc[0]
        mm, ss = w['タイム'].split(':')
        assert abs(int(mm) * 60 + float(ss) - w['ラップ合計']) < 0.05, (y, w['タイム'], w['ラップ合計'])
        assert abs(w['後半3F'] - float(w['上り3F_JRA'])) < 0.05, y
        assert (g['複勝払戻'] != '').sum() == 3, y  # 複勝の払戻は3頭(8頭以上・3着内の同着なし)
    first = ['年', 'race_id_netkeiba形式', '開催日', '開催', '頭数', '着順', '枠', '馬番', '馬名', 'horse_id', '馬記号', '性齢', '斤量',
             '騎手', '調教師', '所属', '馬体重', '増減', '単勝オッズ', '人気', '複勝オッズ下限', '複勝オッズ上限', '複勝払戻', '上がり3F', '通過', 'タイム', '着差', '前半3F', '後半3F', '上り3F_JRA', 'ラップ', 'ラップ合計', '馬場', '天候']
    d = d[[c for c in first if c in d.columns] + [c for c in d.columns if c not in first]]
    d.to_csv(R + 'data/arima_results_2006_2025.csv', index=False, encoding='utf-8-sig')
    print(len(d), d.groupby('年').size().to_dict())
