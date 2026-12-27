"""有馬記念 2026 の確定結果を JRA レース結果ページ(保存 HTML、accessS)と最終オッズ(accessO 単勝)から読み、data/result_2026.csv・data/result_2026_meta.json を作る。
python3 scripts/parse_result_arima.py <result_html> <odds_html> <取得日時(結果)> <取得日時(オッズ)> <結果の cname> <オッズの cname>
- 着順・馬番・馬名・騎手・タイム・着差・通過(コーナーごと)・上がり3F・馬体重・人気(結果ページ)と、最終単勝(オッズページ)。
- ラップ(ハロンタイム)の合計 = 勝ちタイム、最終オッズの順位 = 結果ページの人気、馬名 = umaban_1227 を assert する。
"""
import sys, re, os, json, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
rh, oh, fr, fo, cr, co = sys.argv[1:7]
t = j.read(rh); o = j.read(oh)
txt = lambda s: re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', s)).strip()
body = t.split('<tbody', 1)[1].split('</tbody>', 1)[0]
rows = []
for tr in re.findall(r'<tr>(.*?)</tr>', body, re.S):
    g = lambda c: (lambda m: txt(m.group(1)) if m else '')(re.search(rf'<td class="{c}">(.*?)</td>', tr, re.S))
    cs = [int(x) for _, x in re.findall(r'<li title="(\d)コーナー通過順位">(\d+)</li>', tr)]
    rows.append(dict(着順=g('place'), 馬番=int(re.search(r'<td class="num">\s*(\d+)', tr).group(1)), 馬名=g('horse'), 騎手=g('jockey'),
                     タイム=g('time'), 着差=g('margin'), 通過='-'.join(map(str, cs)), 四角=cs[-1] if cs else '', 上がり3F=g('f_time'),
                     馬体重=g('h_weight'), 人気=g('pop')))
od = {}
for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', o, re.S):
    n = re.search(r'<td class="num">\s*(\d+)', tr); v = re.search(r"<td class=\"odds_tan\">(?:<[^>]+>)*\s*([\d.]+)", tr)
    if n and v: od[int(n.group(1))] = float(v.group(1))
for r in rows: r['最終単勝'] = od.get(r['馬番'], '')
um = {r['馬番']: r['馬名'] for r in csv.DictReader(open(R + 'data/umaban_1227.csv', encoding='utf-8-sig'))}
assert len(rows) == 16 and all(um[str(r['馬番'])] == r['馬名'] for r in rows), 'umaban_1227 と馬名が合わない'
tx = txt(t)
lm = re.search(r'ハロンタイム\s*([\d.\s\-]+)', tx)
lap = [float(x) for x in re.findall(r'\d+\.\d', lm.group(1))] if lm else []
def sec(s):
    m = re.match(r'(\d+):(\d+\.\d)', s); return int(m.group(1)) * 60 + float(m.group(2))
win = [r for r in rows if r['着順'] == '1'][0]
assert (not lap) or abs(sum(lap) - sec(win['タイム'])) < 0.05, (sum(lap), win['タイム'])  # 速報版はラップ・通過・上がりが未掲載
pops = sorted((v, k) for k, v in od.items())
fin = [r for r in rows if r['人気'].isdigit()]
assert all(int(r['人気']) == 1 + sum(1 for v, k in pops if v < r['最終単勝']) for r in fin), '最終オッズの順位と人気が合わない'
# 2500m は最初の区間が 100m(7.0 など)。前半3F は 100m 区間を除いた 2〜4 区間(600m)ではなく、比較しやすい 前半(最初の区間を含む 7 区間=1300m)と後半(残り 6 区間=1200m)も残す。
half = lap[0] < 10 if lap else False
f3, l3 = (round(sum(lap[:3]) + lap[3] / 2, 2) if half else round(sum(lap[:3]), 1), round(sum(lap[-3:]), 1)) if lap else (None, None)  # KNOWLEDGE R-03: 2500m は 1〜3本目 + 4本目の半分
fh, lh = (round(sum(lap[:len(lap)-6]), 1), round(sum(lap[-6:]), 1)) if lap else (None, None)
wx = re.search(r'<li class="weather">.*?<span class="txt">([^<]+)</span>', t, re.S); tf = re.search(r'<li class="turf">.*?<span class="txt">([^<]+)</span>', t, re.S)
meta = dict(版='確定(ラップあり)' if lap else '速報(ラップ・通過・上がり未掲載)', 天候=wx.group(1) if wx else '', 芝=tf.group(1) if tf else '', ラップ=lap, 前半3F=f3, 後半3F=l3, 前半3F_後半3F=round(f3 - l3, 2) if lap else None, 前半3F_注記='1〜3本目 + 4本目の半分(KNOWLEDGE R-03、2006〜2025 は 34.65〜37.6)' if half else '', 前半_距離m=(100 if half else 200)+200*(len(lap)-7) if lap else None, 前半=fh, 後半1200m=lh, 上り4F=round(sum(lap[-4:]), 1) if lap else None, 勝ちタイム=win['タイム'],
            出典_結果=f'https://www.jra.go.jp/JRADB/accessS.html (cname={cr}、JRA 今週の開催→レース結果(pw01sli00/AF)→中山8日(pw01srl00062026050820261227/D6)→11R)', 取得_結果=fr,
            出典_オッズ=f'https://www.jra.go.jp/JRADB/accessO.html (cname={co}、最終オッズ)', 取得_オッズ=fo)
with open(R + 'data/result_2026.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
json.dump(meta, open(R + 'data/result_2026_meta.json', 'w'), ensure_ascii=False, indent=1)
for r in rows: print(r['着順'], r['馬番'], r['馬名'], r['騎手'], r['タイム'], r['着差'], r['通過'], r['上がり3F'], r['人気'], r['最終単勝'])
print(json.dumps(meta, ensure_ascii=False))
