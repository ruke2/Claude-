"""阪神JF 出走馬(2006〜2025年)・2026年特別登録馬の、その年の阪神JFより前の戦績を JRA 公式から作る。
- 馬ページ(accessU、リンクは結果ページ・登録ページの馬名リンクから取る)の戦績表: 1行=1走。
- JRA の走は、戦績表のレース名リンク(accessS pw01sde...)の結果ページから、その馬の行(着差・上がり3F・通過・枠・馬番)と
  レースの格・コース(内外)・上がり3F のレース内順位を足す。地方・海外の走は馬ページにある項目だけ。
python3 -I scripts/fetch_history.py past   → data/hjf_history_2006_2025.csv
python3 -I scripts/fetch_history.py 2026   → data/hjf2026_history.csv(data/hjf2026_entries.csv が先に必要)
"""
import re, sys, os, csv, unicodedata, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
from parse_results import parse_result_page, race_header, horse_profile, sp, t, nf
import pandas as pd

R = j.R
GRADE = {'G1': 'G1', 'G2': 'G2', 'G3': 'G3', 'Ⅰ': 'G1', 'Ⅱ': 'G2', 'Ⅲ': 'G3', 'JpnⅠ': 'Jpn1', 'JpnⅡ': 'Jpn2', 'JpnⅢ': 'Jpn3'}


def horse_url_from_href(href):
    return 'https://www.jra.go.jp' + href if href.startswith('/') else href


def parse_horse_runs(s):
    runs = []
    tb = None
    for tbl in s.select('table'):
        ths = [t(x) for x in tbl.select('thead th')]
        if '年月日' in ths and 'レース名' in ths:
            tb = tbl; break
    if tb is None:
        return runs
    for tr in tb.select('tbody tr'):
        td = tr.select('td')
        if len(td) < 13:
            continue
        a = td[2].select_one('a')
        gi = td[2].select_one('img')
        g = ''
        if gi is not None:
            alt = nf(gi.get('alt', ''))
            g = alt.replace('G', 'G') if alt else ''
            src = gi.get('src', '')
            m = re.search(r'icon_grade_s_(\w+)\.png', src)
            g = m.group(1).upper() if m else alt
        dm = re.match(r'(\d{4})年(\d+)月(\d+)日', t(td[0]))
        runs.append({'日付': f'{dm.group(1)}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}', '場': t(td[1]),
                     'レース名': t(a) if a else t(td[2]), '格_アイコン': g,
                     '距離表記': t(td[3]), '馬場状態': t(td[4]), '頭数': t(td[5]), '人気': t(td[6]), '着順': t(td[7]),
                     '騎手': t(td[8]), '斤量': t(td[9]), '馬体重': t(td[10]), 'タイム': t(td[11]),
                     '1着馬(2着馬)': t(td[13]) if len(td) > 13 else '',
                     '結果cname': re.search(r'CNAME=(pw01sde[^"&]+)', a['href']).group(1) if a and a.get('href') else ''})
    return runs


def race_class(s):
    """結果ページの見出しから レース名・条件・格・コース。"""
    ti = s.select_one('div.race_title') or s
    name = t(ti.select_one('span.race_name')) if ti.select_one('span.race_name') else ''
    gi = ti.select_one('span.race_name img')
    grade = ''
    if gi is not None:
        m = re.search(r'icon_grade_(\w+)\.png', gi.get('src', ''))
        grade = m.group(1).upper() if m else nf(gi.get('alt', ''))
    cat = t(ti.select_one('div.cell.category')); cls = t(ti.select_one('div.cell.class'))
    rule = t(ti.select_one('div.cell.rule')); crs = t(ti.select_one('div.cell.course')).replace('コース:', '').strip()
    return {'レース名_結果': name, '条件_年齢': cat, '条件_クラス': cls, '条件_記号': rule, '格_結果': grade, 'コース_結果': crs}


def kaku(r):
    """格: 新馬/未勝利/1勝クラス(500万)/OP/重賞の格。"""
    g = (r.get('格_結果') or r.get('格_アイコン') or '').upper()
    # アイコンのファイル名: g1/g2/g3/jpn1〜3、listed(リステッド)、no(格付けのない重賞。例 2012・2013年のアルテミスS)
    g = {'G1': 'G1', 'G2': 'G2', 'G3': 'G3', 'JPN1': 'Jpn1', 'JPN2': 'Jpn2', 'JPN3': 'Jpn3', 'LISTED': 'L', 'L': 'L', 'NO': '重賞(格付けなし)'}.get(g, g)
    cls = r.get('条件_クラス', '') or ''
    nm = (r.get('レース名_結果') or '') + ' ' + r.get('レース名', '')
    if g in ('G1', 'G2', 'G3', 'Jpn1', 'Jpn2', 'Jpn3', '重賞(格付けなし)'):
        return g
    if '新馬' in cls or '新馬' in nm:
        return '新馬'
    if '未勝利' in cls or '未勝利' in nm:
        return '未勝利'
    if re.search(r'1勝クラス|500万', cls):
        return '1勝クラス(500万)'
    if 'オープン' in cls:
        return 'OP(L)' if g == 'L' else 'OP'
    return ''


def fetch_one(key, horse_href, cutoff):
    hid = re.search(r'pw01dud\d0(\d{10})/', horse_href).group(1)
    p = j.get(horse_url_from_href(horse_href), f'jra_horse_{hid}.html')
    s = sp(p)
    prof = horse_profile(hid)
    allruns = parse_horse_runs(s)
    # 地方から JRA への転入は、戦績表に レース名=JRAへ転入 の行として出る(走ではないので除く。K: J-xx)
    runs = [r for r in allruns if r['日付'] < cutoff and r['レース名'] != 'JRAへ転入']
    out = []
    for r in runs:
        r.update(key); r['horse_id'] = hid
        r.update({k: prof.get(k, '') for k in ('父', '母父', '所属', '調教師_馬ページ')})
        r['JRA'] = bool(r['結果cname'])
        if r['結果cname']:
            cn = r['結果cname']
            rp = j.get(f'https://www.jra.go.jp/JRADB/accessS.html?CNAME={cn}', f'jra_res_{cn.split("/")[0]}.html')
            rs = sp(rp)
            rows = parse_result_page(rs)
            hdr = race_header(rs); cl = race_class(rs)
            r.update(cl); r['天候'] = hdr['天候']
            me = [x for x in rows if x['horse_id'] == hid]
            if len(me) != 1:
                r['備考'] = f'結果ページに本馬の行が {len(me)} 件'
            else:
                me = me[0]
                fin = [x for x in rows if re.fullmatch(r'\d+', x['着順'] or '')]
                ups = [float(x['上がり3F']) for x in fin if re.fullmatch(r'\d+\.\d', x['上がり3F'] or '')]
                u = me['上がり3F']
                rk = (1 + sum(v < float(u) for v in ups)) if re.fullmatch(r'\d+\.\d', u or '') else ''
                r.update({'枠': me['枠'], '馬番': me['馬番'], '着差': me['着差'] if me['着順'] != '1' else '',
                          '通過': me['通過'], '上がり3F': u, '上がり3F順位': rk, '上がり3F有効頭数': len(ups),
                          '増減': me['増減'], '着順_結果': me['着順'], '人気_結果': me['人気'], '騎手_結果': me['騎手']})
                # 勝ち馬とのタイム差(秒)。着差の補助
                win = [x for x in rows if x['着順'] == '1']
                def sec(tm):
                    m = re.fullmatch(r'(?:(\d+):)?(\d+)\.(\d)', tm or '')
                    return int(m.group(1) or 0) * 60 + int(m.group(2)) + int(m.group(3)) / 10 if m else None
                if win and sec(me['タイム']) is not None and sec(win[0]['タイム']) is not None:
                    r['勝ち馬とのタイム差'] = round(sec(me['タイム']) - sec(win[0]['タイム']), 1)
            r['結果URL'] = f'https://www.jra.go.jp/JRADB/accessS.html?CNAME={cn}'
        r['格'] = kaku(r)
        dm = re.match(r'(芝|ダ|障)\D*(\d+)', r['距離表記'])
        r['芝ダ'] = dm.group(1) if dm else ''
        r['距離'] = int(dm.group(2)) if dm else ''
        cm = re.search(r'[((]([^))]*)[))]', r.get('コース_結果', '') or '')
        r['回り内外'] = cm.group(1) if cm else ''
        r['馬ページURL'] = horse_url_from_href(horse_href)
        out.append(r)
    return out, prof, len(runs)


COLS = ['年', 'race_id_netkeiba形式', '馬名', 'horse_id', '日付', '場', 'レース名', '格', '芝ダ', '距離', '回り内外', '馬場状態', '頭数',
        '着順', '人気', '騎手', '斤量', '馬体重', '増減', 'タイム', '着差', '勝ち馬とのタイム差', '上がり3F', '上がり3F順位', '上がり3F有効頭数',
        '通過', '枠', '馬番', '1着馬(2着馬)', 'JRA', '父', '母父', '所属', '調教師_馬ページ',
        '条件_年齢', '条件_クラス', '条件_記号', '格_結果', '格_アイコン', 'レース名_結果', 'コース_結果', '距離表記', '天候',
        '着順_結果', '人気_結果', '騎手_結果', '備考', '結果URL', '馬ページURL']


def horse_links_from_result(y):
    s = sp(j.RAW + f'jra_result_{y}.html')
    return {int(t(tr.select_one('td.num'))): tr.select_one('td.horse a')['href'] for tr in s.select('table tbody tr') if tr.select_one('td.place')}


if __name__ == '__main__':
    mode = sys.argv[1]
    allr = []
    if mode == 'past':
        res = pd.read_csv(R + 'data/hjf_results_2006_2025.csv', dtype=str, encoding='utf-8-sig')
        for y, g in res.groupby('年'):
            links = horse_links_from_result(int(y))
            for _, x in g.iterrows():
                key = {'年': int(y), 'race_id_netkeiba形式': x['race_id_netkeiba形式'], '馬名': x['馬名']}
                rows, prof, n = fetch_one(key, links[int(x['馬番'])], x['開催日'])
                if n == 0:
                    allr.append({**key, 'horse_id': x['horse_id'], '備考': '阪神JFより前の走なし(馬ページ)'})
                allr.extend(rows)
            print(y, len(allr), flush=True)
        outp = R + 'data/hjf_history_2006_2025.csv'
    else:
        ent = pd.read_csv(R + 'data/hjf2026_entries.csv', dtype=str, encoding='utf-8-sig')
        for _, x in ent.iterrows():
            key = {'年': 2026, 'race_id_netkeiba形式': x['race_id_netkeiba形式'], '馬名': x['馬名']}
            rows, prof, n = fetch_one(key, x['馬ページhref'], '2026-12-13')
            if n == 0:
                allr.append({**key, 'horse_id': x['horse_id'], '備考': '阪神JFより前の走なし(馬ページ)'})
            allr.extend(rows)
        outp = R + 'data/hjf2026_history.csv'
    d = pd.DataFrame(allr)
    d = d[[c for c in COLS if c in d.columns] + [c for c in d.columns if c not in COLS and c != '結果cname']]
    d.to_csv(outp, index=False, encoding='utf-8-sig')
    print(outp, len(d))
