"""2歳戦の候補レースの一覧を JRA 公式の過去レース結果検索から作る(data/race_index_<年>.csv)。
経路(races/hanshinjf_2026 の J-01・J-04 と同じ): 検索ページ(accessS pw01skl00999999/B3)の objParam
 → 月別一覧(pw01skl10YYYYMM/XX、当月は pw01skl00YYYYMM)→ 開催日のレース一覧(pw01srl...)→ 各レースの結果リンク・オッズリンク。
対象は 6〜12月。一覧のレース名欄に条件が入るので、2歳 を含むものを2歳戦とする。
python3 -I scripts/fetch_index.py 2026 2025 ...
"""
import re, sys, os, csv, unicodedata, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j

nf = lambda s: unicodedata.normalize('NFKC', s or '').strip()
TODAY = datetime.date.today().strftime('%Y%m%d')
# --through-today: 当日の分も入れる(結果が出た夜に回す。12/13〜 の追加取得用)。直近10日の開催日ページは取り直す(当日はオッズのリンクがまだ無いことがある)(途中で取ったページを使わない)
THROUGH = '--through-today' in sys.argv
RECENT = (datetime.date.today() - datetime.timedelta(days=10)).strftime('%Y%m%d')


def build(y):
    search = j.read(j.post('/JRADB/accessS.html', 'pw01skl00999999/B3', 'jra_kako_search.html'))
    objp = dict(re.findall(r'objParam\["(\d{4})"\]="([0-9A-F]{2})"', search))
    rows = []
    for mo in range(6, 13):
        ym = f'{y}{mo:02d}'
        if ym > TODAY[:6]:
            break
        # 当月は pw01skl00(J-04)。過去月は pw01skl10
        pre = 'pw01skl00' if ym == TODAY[:6] else 'pw01skl10'
        cn_month = f'{pre}{ym}/{objp[ym[2:]]}'
        try:
            mt = j.read(j.post('/JRADB/accessS.html', cn_month, f'month_{ym}.html', force=(ym == TODAY[:6])))
        except j.FetchError:
            # 当月の cname が違う場合は pw01skl10 も試す(1回だけ)
            cn_month = f'pw01skl10{ym}/{objp[ym[2:]]}'
            mt = j.read(j.post('/JRADB/accessS.html', cn_month, f'month_{ym}.html', force=True))
        days = re.findall(r"doAction\('/JRADB/accessS.html', *'(pw01srl\d+/[0-9A-F]{2})'\);\"><i[^>]*></i>([^<]*)<", mt)
        for cn_day, kaisai in days:
            core = cn_day.split('/')[0]
            date = core[-8:]
            if (date > TODAY if THROUGH else date >= TODAY) or not date.startswith(ym):
                continue
            dt = j.read(j.post('/JRADB/accessS.html', cn_day, f'day_{core}.html', force=(date >= RECENT)))
            for tr in re.findall(r'<tr>(.*?)</tr>', dt, flags=re.S):
                m = re.search(r'accessS\.html\?CNAME=(pw01sde\d+/[0-9A-F]{2})', tr)
                if not m:
                    continue
                res = m.group(1)
                od = re.search(r"accessO\.html', *'(pw151ou\d+Z/[0-9A-F]{2})'", tr)
                nm = re.search(r'class="race_name">(.*?)</td>', tr, flags=re.S)
                name = nf(re.sub(r'<[^>]+>', ' ', nm.group(1))) if nm else ''
                name = re.sub(r'\s+', ' ', name)
                dist = re.search(r'class="dist">([^<]*)<', tr)
                crs = re.search(r'class="course">([^<]*)<', tr)
                num = re.search(r'class="num">(\d+)<span>頭', tr)
                c = res.split('/')[0]  # pw01sde10 + 場2 + 年4 + 回2 + 日2 + R2 + 日付8
                # 一覧のレース名欄には条件(2歳新馬・2歳未勝利・2歳オープン など)も入る。2026年の一覧で、
                # 2歳 を含まない固有名だけのレース・2歳 を含む古馬戦が無いことを確認した(README データ章)
                kind = '2歳' if '2歳' in name else '対象外'
                rows.append({'年': y, '日付': f'{date[:4]}-{date[4:6]}-{date[6:]}', '開催': nf(kaisai), '場コード': c[9:11],
                             'R': int(c[19:21]), 'race_key': c[9:29], 'レース名_一覧': name,
                             '距離': int(re.sub(r'\D', '', dist.group(1))) if dist else None,
                             'コース_一覧': nf(crs.group(1)) if crs else '', '頭数_一覧': int(num.group(1)) if num else None,
                             '区分': kind, '結果cname': res, 'オッズcname': od.group(1) if od else '', 'レース一覧cname': cn_day})
        print(y, mo, len(rows), flush=True)
    out = j.R + f'data/race_index_{y}.csv'
    with open(out, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    return rows


if __name__ == '__main__':
    for y in [int(a) for a in sys.argv[1:] if a.isdigit()]:
        rs = build(y)
        from collections import Counter
        print(y, len(rs), Counter(r['区分'] for r in rs))
