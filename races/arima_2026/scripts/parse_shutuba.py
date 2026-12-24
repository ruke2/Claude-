"""JRA 出馬表(accessD pw01dde…)を読んで data/umaban_MMDD.csv を作る。
使い方: python3 scripts/parse_shutuba.py data/raw/jra_shutuba_hjf2026_20261210.html data/umaban_1210.csv "<出典URL>" "<取得日時>"
枠(td.waku img alt)・馬番(td.num のテキスト)が空なら 枠順未確定 として備考に書く(C-14)。
"""
import sys, re, csv, html as H
sys.path.insert(0, __file__.rsplit('/', 1)[0])
import jra_get as j

src, out, url, ts = sys.argv[1:5]
b = j.read(src)
txt = lambda s: re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', '', s))).strip()
m = re.search(r'発走時刻：\s*(?:<[^>]+>\s*)*([0-9]+時[0-9]+分)', b) or re.search(r'発走時刻：\s*([0-9]+時[0-9]+分)', txt(b))
start = m.group(1)
tb = b[b.find('<tbody'):b.find('</tbody>')]
rows = []
for tr in re.findall(r'<tr>(.*?)</tr>', tb, re.S):
    waku_td = re.search(r'<td class="waku">(.*?)</td>', tr, re.S).group(1)
    wa = re.search(r'alt="([^"]*)"', waku_td)
    waku = re.search(r'枠(\d)', wa.group(1)).group(1) if wa else ''
    num_td = re.search(r'<td class="num">(.*?)</td>', tr, re.S).group(1)
    num = txt(re.sub(r'<span class="horse_icon.*?</span>', '', num_td, flags=re.S))
    icons = re.findall(r'alt="([^"]*)"', num_td)
    hz = re.search(r'<div class="name">(.*?)</div>', tr, re.S).group(1)
    hicons = re.findall(r'alt="([^"]*)"', hz)  # 馬名欄の記号(カクガイ=外国馬 など、有馬記念 2026 で追加)
    name = txt(re.sub(r'<span class="horse_icon">.*?</span>', '', hz, flags=re.S))
    hm = re.search(r'href="([^"]+)"', hz)
    href = hm.group(1) if hm else ''  # 外国馬は JRA の馬ページへのリンクが無い
    trainer = txt(re.search(r'<p class="trainer">(.*?)</p>', tr, re.S).group(1))
    sire = txt(re.search(r'<li class="sire">(.*?)</li>', tr, re.S).group(1)).replace('父：', '').strip()
    mare_li = re.search(r'<li class="mare">(.*?)</li>', tr, re.S).group(1)
    bms = re.search(r'母の父：([^)）<]*)', mare_li)
    mare = txt(re.sub(r'<span class="bloodmare">.*?</span>', '', mare_li, flags=re.S)).replace('母：', '').strip()
    jk = re.search(r'<td class="jockey">(.*?)</td>', tr, re.S).group(1)
    age = txt(re.search(r'<p class="age">(.*?)</p>', jk, re.S).group(1))
    wt = txt(re.search(r'<p class="weight">(.*?)</p>', jk, re.S).group(1)).replace('kg', '').strip()
    jockey = txt(re.search(r'<p class="jockey">(.*?)</p>', jk, re.S).group(1))
    note = []
    if not waku or not num:
        note.append('枠順未確定(枠・馬番が空欄)')
    if icons or hicons:
        note.append('記号:' + '/'.join(icons + hicons))
    for k in ['取消', '除外', '中止']:
        if k in txt(tr)[:200]:
            note.append(k)
    rows.append(dict(枠=waku, 馬番=num, 馬名=name, 性齢=age.split('/')[0], 斤量=wt, 騎手=jockey,
                     所属=trainer, 父=sire, 母=mare, 母父=bms.group(1).strip() if bms else '',
                     発走時刻=start, 出典URL=url, 取得日時=ts, 備考=';'.join(note + ['毛色:' + age.split('/')[1] if '/' in age else ''] ).strip(';'),
                     _href=href))
with open(out, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=[k for k in rows[0] if not k.startswith('_')], extrasaction='ignore')
    w.writeheader(); w.writerows(rows)
for r in rows:
    print(r['枠'] or '-', r['馬番'] or '-', r['馬名'], r['性齢'], r['斤量'], r['騎手'], r['所属'], r['父'], r['母父'], r['備考'], r['_href'])
print(len(rows), start)
