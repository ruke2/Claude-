"""朝日杯FS 2006〜2025年(阪神JF 版 races/hanshinjf_2026/scripts/build_race_ids.py を直したもの)のレースを JRA 公式で特定し、data/race_ids.csv を作る。
経路: G1 過去成績(datafile/seiseki/g1/afs/result/afsYYYY.html(コード afs は https://www.jra.go.jp/datafile/seiseki/replay/2026/g1.html のリンクで確認))で開催日・開催を確認
 → 過去のレース結果検索(accessS pw01skl00999999/B3)のページ内 objParam から月別一覧の cname
 → 月別一覧の開催日リンク(pw01srl...)→ レース一覧の 朝日杯フューチュリティS の行の結果リンク(pw01sde...)・オッズリンク(pw151ou...)。
cname はすべてページのリンクから取る。python3 -I scripts/build_race_ids.py
"""
import re, sys, os, csv, unicodedata, html
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j

R = j.R
ACC = {'01': '札幌', '02': '函館', '03': '福島', '04': '新潟', '05': '東京', '06': '中山', '07': '中京', '08': '京都', '09': '阪神', '10': '小倉'}
PLACE2CODE = {v: k for k, v in ACC.items()}
search = j.read(j.post('/JRADB/accessS.html', 'pw01skl00999999/B3', 'jra_kako_search.html'))
objp = dict(re.findall(r'objParam\["(\d{4})"\]="([0-9A-F]{2})"', search))
rows = []
for y in range(2006, 2026):
    df_url = f'https://www.jra.go.jp/datafile/seiseki/g1/afs/result/afs{y}.html'
    t = unicodedata.normalize('NFKC', html.unescape(j.read(j.get(df_url, f'datafile_afs{y}.html'))))  # 2017年以降は (日曜)&nbsp;5回阪神6日 の形
    m = re.search(r'(\d{4})年\s*(\d+)月(\d+)日\s*[((][^))]*[))]\s*(\d+)回(\S\S)(\d+)日', t)
    yy, mo, dd, kai, place, nichi = m.groups()
    assert int(yy) == y
    date = f'{y}{int(mo):02d}{int(dd):02d}'
    # 月別一覧
    ym = f'{y}{int(mo):02d}'
    cn_month = f'pw01skl10{ym}/{objp[ym[2:]]}'
    mt = j.read(j.post('/JRADB/accessS.html', cn_month, f'jra_kako_{ym}.html'))
    days = re.findall(r"doAction\('/JRADB/accessS.html', *'(pw01srl\d+/[0-9A-F]{2})'\);\"><i[^>]*></i>([^<]*)<", mt)
    want = f'{int(kai)}回{place}{int(nichi)}日'
    cn_day = [c for c, n in days if n.strip() == want and c[13:21] != '' and c.split('/')[0].endswith(date)]
    assert len(cn_day) == 1, (y, want, days)
    cn_day = cn_day[0]
    dt = j.read(j.post('/JRADB/accessS.html', cn_day, f'jra_kako_day_{date}_{place}.html'))
    # レース行(tr)ごとに分ける
    trs = re.findall(r'<tr>(.*?)</tr>', dt, flags=re.S)
    hit = [tr for tr in trs if '朝日' in tr and 'フューチュリティ' in tr]  # 一覧の表記は 朝日フューチュリティ(2006年)など略称
    assert len(hit) == 1, (y, len(hit))
    tr = hit[0]
    res = re.search(r'accessS\.html\?CNAME=(pw01sde\d+/[0-9A-F]{2})', tr).group(1)
    odd = re.search(r"accessO\.html', *'(pw151ou\d+Z/[0-9A-F]{2})'", tr).group(1)
    rn = int(re.search(r'alt="(\d+)レース"', tr).group(1))
    dist = re.sub(r'\D', '', re.search(r'class="dist">([^<]*)<', tr).group(1))
    course = re.search(r'class="course">([^<]*)<', tr).group(1).strip()
    nhead = int(re.search(r'class="num">(\d+)<span>頭', tr).group(1))
    # datafile ページのコース表記(内外)
    cm = re.search(r'芝\s*・\s*右\s*(外|内)?', t)
    gai = cm.group(1) if cm else ''
    rid = f'{y}{PLACE2CODE[place]}{int(kai):02d}{int(nichi):02d}{rn:02d}'
    # cname の中の場・回・日・R と照合
    core = res.split('/')[0]  # pw01sde10 + 場2 + 年4 + 回2 + 日2 + R2 + 日付8
    assert core[9:11] == PLACE2CODE[place] and core[11:15] == str(y) and core[15:17] == f'{int(kai):02d}' and core[17:19] == f'{int(nichi):02d}' and core[19:21] == f'{rn:02d}' and core[21:29] == date, core
    rows.append({'年': y, '開催日': f'{y}-{int(mo):02d}-{int(dd):02d}', '開催': want, '場': place, 'R': rn,
                 'コース': f'{course}{dist}', '回り内外': f'右・{gai}' if gai else '右(内外表記なし)', '頭数_一覧': nhead,
                 'race_id_netkeiba形式': rid, 'netkeiba照合': '未照合(netkeiba 403、2026-12-14)',
                 '結果cname': res, '結果URL': f'https://www.jra.go.jp/JRADB/accessS.html?CNAME={res}',
                 'オッズcname': odd, 'オッズURL': 'https://www.jra.go.jp/JRADB/accessO.html (POST cname)',
                 'レース一覧cname': cn_day, '月別一覧cname': cn_month, 'G1過去成績URL': df_url})
    # 結果・オッズページを保存(parse_results.py が読む)
    j.get(f'https://www.jra.go.jp/JRADB/accessS.html?CNAME={res}', f'jra_result_{y}.html')
    j.post('/JRADB/accessO.html', odd, f'jra_odds_{y}.html')
    print(y, want, rn, course, dist, gai, nhead, rid)
with open(R + 'data/race_ids.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
print(len(rows))
