"""古馬版の候補レース一覧を JRA 公式の過去レース結果検索から作る(README 1章)。
経路は models/ai_index の fetch_index.py と同じ(検索ページの objParam → 月別一覧 → 開催日のレース一覧)。
6〜12月の一覧は models/ai_index・朝日杯FS AI指数担当の race_index_<年>.csv(全レースの行を含む)を使い、
ここでは 1〜5月と 2026年12月(当月、取り直し)を取る。出力: data/race_index_<年>_m<開始>-<終了>.csv
python3 -I scripts/fetch_index_all.py <年> <開始月> <終了月>
"""
import re, sys, os, csv, unicodedata, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j

nf = lambda s: unicodedata.normalize('NFKC', s or '').strip()
TODAY = datetime.date.today().strftime('%Y%m%d')
RECENT = (datetime.date.today() - datetime.timedelta(days=10)).strftime('%Y%m%d')


def build(y, m0, m1):
    search = j.read(j.post('/JRADB/accessS.html', 'pw01skl00999999/B3', 'jra_kako_search.html'))
    objp = dict(re.findall(r'objParam\["(\d{4})"\]="([0-9A-F]{2})"', search))
    rows = []
    for mo in range(m0, m1 + 1):
        ym = f'{y}{mo:02d}'
        if ym > TODAY[:6]:
            break
        pre = 'pw01skl00' if ym == TODAY[:6] else 'pw01skl10'
        try:
            mt = j.read(j.post('/JRADB/accessS.html', f'{pre}{ym}/{objp[ym[2:]]}', f'month_{ym}.html', force=(ym == TODAY[:6])))
        except j.FetchError:
            mt = j.read(j.post('/JRADB/accessS.html', f'pw01skl10{ym}/{objp[ym[2:]]}', f'month_{ym}.html', force=True))
        days = re.findall(r"doAction\('/JRADB/accessS.html', *'(pw01srl\d+/[0-9A-F]{2})'\);\"><i[^>]*></i>([^<]*)<", mt)
        for cn_day, kaisai in days:
            core = cn_day.split('/')[0]
            date = core[-8:]
            if date >= TODAY or not date.startswith(ym):
                continue
            dt = j.read(j.post('/JRADB/accessS.html', cn_day, f'day_{core}.html', force=(date >= RECENT)))
            for tr in re.findall(r'<tr>(.*?)</tr>', dt, flags=re.S):
                m = re.search(r'accessS\.html\?CNAME=(pw01sde\d+/[0-9A-F]{2})', tr)
                if not m:
                    continue
                res = m.group(1)
                od = re.search(r"accessO\.html', *'(pw151ou\d+Z/[0-9A-F]{2})'", tr)
                nm = re.search(r'class="race_name">(.*?)</td>', tr, flags=re.S)
                name = re.sub(r'\s+', ' ', nf(re.sub(r'<[^>]+>', ' ', nm.group(1)))) if nm else ''
                dist = re.search(r'class="dist">([^<]*)<', tr)
                crs = re.search(r'class="course">([^<]*)<', tr)
                num = re.search(r'class="num">(\d+)<span>頭', tr)
                c = res.split('/')[0]
                kind = '2歳' if '2歳' in name else '対象外'
                rows.append({'年': y, '日付': f'{date[:4]}-{date[4:6]}-{date[6:]}', '開催': nf(kaisai), '場コード': c[9:11],
                             'R': int(c[19:21]), 'race_key': c[9:29], 'レース名_一覧': name,
                             '距離': int(re.sub(r'\D', '', dist.group(1))) if dist else None,
                             'コース_一覧': nf(crs.group(1)) if crs else '', '頭数_一覧': int(num.group(1)) if num else None,
                             '区分': kind, '結果cname': res, 'オッズcname': od.group(1) if od else '', 'レース一覧cname': cn_day})
        print(y, mo, len(rows), flush=True)
    out = j.R + f'data/race_index_{y}_m{m0}-{m1}.csv'
    with open(out, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    return rows


if __name__ == '__main__':
    y, m0, m1 = map(int, sys.argv[1:4])
    rs = build(y, m0, m1)
    from collections import Counter
    print('INDEXDONE', y, m0, m1, len(rs), Counter((r['区分'], r['コース_一覧']) for r in rs))
