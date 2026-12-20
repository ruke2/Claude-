"""12/20 阪神の当日バイアス(芝・平地、11R より前に終わったレース)を JRA レース結果から計算する(K-18。CC の day_bias.py の芝版、定義は同じ)。
python3 -I scripts/day_bias_1220.py --hhmm 1320
- JRA 今週の開催 → レース結果(pw01sli00/AF)→ 阪神4日(pw01srl00092026050620261220/71)のリンクに出ているレース(=結果確定分)を取り直す。
- 1〜3着の 4角位置率 (4角順位−1)/(頭数−1)、馬番率 (馬番−1)/(頭数−1)。頭数は着順が数字の馬(中止・取消・除外を除く。day_bias.py と同じ)。
- 標準化: japancup/data/japancup_bias_1990_2026.csv の 当日4角率・当日馬番率 の平均・SD(ddof=1。東京芝・JC 当日の芝レース、1990〜2026年)。
  前残り度 = −(当日4角率−平均)/SD、内外度 = −(当日馬番率−平均)/SD、±2 で切る。参考に 0.5 基準の差も出す。
"""
import argparse, os, re, sys, time, html as H
import numpy as np, pandas as pd
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
sys.path.insert(0, R + 'scripts'); import jra_get as j
ap = argparse.ArgumentParser(); ap.add_argument('--hhmm', required=True); ap.add_argument('--upto', type=int, default=10)
A = ap.parse_args()
txt = lambda s: re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()
lst = j.read(j.post('/JRADB/accessS.html', 'pw01srl00092026050620261220/71', 'jra_result_list_hanshin6_1220.html', force=True))
cn = {int(m[1]): m[0] for m in re.finditer(r'pw01sde01092026050(?:6)(\d\d)20261220/\w\w', lst)}
rows, pts = [], []
for r in sorted(cn):
    if r > A.upto: continue
    fet = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(time.time() + 9 * 3600))
    b = j.read(j.post('/JRADB/accessS.html', cn[r], f'jra_result_hanshin_1220_{r:02d}R.html', force=True))
    t = txt(b)
    crs = re.search(r'コース： ([\d,]+) メートル （([^）]+)）', t)
    dist, surf = int(crs[1].replace(',', '')), crs[2]
    m = re.search(r'天候 (\S+) (芝|ダート|障害) (\S+)', t)
    wx, baba = m[1], m[3]
    if '芝' in surf and '障' not in surf and '障害' not in t[t.find('発走時刻'):t.find('コース：')]:
        cls = re.search(r'天候 \S+ \S+ \S+ (.+?) コース：', t)[1]
    else:
        cls = None
    lap = re.search(r'ハロンタイム ([\d. -]+?) 上り', t); lap = [float(x) for x in lap[1].split(' - ')] if lap else []
    up = re.search(r'上り 4F ([\d.]+) - 3F ([\d.]+)', t)
    tb = b[b.find('<tbody'):b.find('</tbody>')]
    hs = []
    for tr in re.findall(r'<tr>(.*?)</tr>', tb, re.S):
        c = dict((k, txt(v)) for k, v in re.findall(r'<td class="([^"]+)">(.*?)</td>', tr, re.S))
        if 'place' in c: hs.append(c)
    fin = [h for h in hs if re.fullmatch(r'\d+', h['place'])]
    n = len(fin)
    top = sorted([h for h in fin if int(h['place']) <= 3], key=lambda h: int(h['place']))
    full = bool(top) and '4コーナー' in t and all(re.search(r'\d', h.get('corner', '')) for h in top) and len(hs) >= 6
    if not full:  # 速報(上位5頭だけ、通過・上りが未掲載)は使わない
        cls = None
    rec = {'R': r, '発走': re.search(r'発走時刻： (\d+時\d+分)', t)[1], '条件': cls or '', 'コース': surf, '距離': dist, '馬場': baba, '天候': wx,
           '出走頭数': len(hs), '頭数(着順数字)': n, '勝ちタイム': fin[0]['time'] if fin else '', 'ラップ': '-'.join(map(str, lap)),
           '前半3F': round(sum(lap[:3]), 1) if lap else None, '後半3F': float(up[2]) if up else None,
           '勝ち馬上り': float(fin[0]['f_time']) if fin and fin[0].get('f_time') else None, '対象': bool(cls),
           '備考': '' if full else '速報(上位5頭のみ、通過・上り未掲載)のため集計から除外'}
    for i, h in enumerate(top, 1):
        ps = [int(x) for x in h['corner'].split() if x.isdigit()]
        rec[f'{i}着'] = f"{h['num']} {h['horse']}"; rec[f'{i}着通過'] = '-'.join(map(str, ps)); rec[f'{i}着上り'] = h['f_time']
        if not ps: continue
        rec[f'{i}着4角率'] = (ps[-1] - 1) / (n - 1); rec[f'{i}着馬番率'] = (int(h['num']) - 1) / (n - 1)
        if cls: pts.append((rec[f'{i}着4角率'], rec[f'{i}着馬番率']))
    rec['出典URL'] = f'https://www.jra.go.jp/JRADB/accessS.html (cname={cn[r]}、JRA 今週の開催→レース結果→阪神4日→{r}R)'
    rec['取得日時'] = fet + ' JST'
    rows.append(rec)
d = pd.DataFrame(rows)
b = pd.read_csv(R + '../../japancup/data/japancup_bias_1990_2026.csv', encoding='utf-8-sig')
m4, s4 = b['当日4角率'].mean(), b['当日4角率'].std(ddof=1); mu, su = b['当日馬番率'].mean(), b['当日馬番率'].std(ddof=1)
a4, au = float(np.mean([p[0] for p in pts])), float(np.mean([p[1] for p in pts]))
fb, io = float(np.clip(-(a4 - m4) / s4, -2, 2)), float(np.clip(-(au - mu) / su, -2, 2))
used = d.loc[d['対象'], 'R'].tolist()
assert len(pts) == 3 * len(used)
summ = {'R': '集計', '条件': f'芝平地 {",".join(map(str, used))}R の1〜3着 {len(pts)}頭', '1着4角率': a4, '1着馬番率': au,
        '備考': (f'当日4角率 {a4:.4f}・当日馬番率 {au:.4f}。基準 japancup_bias_1990_2026.csv 当日4角率 {m4:.4f}±{s4:.4f}・当日馬番率 {mu:.4f}±{su:.4f}'
               f'(ddof=1、n={len(b)}) → 前残り度 {fb:+.3f}・内外度 {io:+.3f}。0.5 基準の差: 4角率 {a4-0.5:+.4f}・馬番率 {au-0.5:+.4f}(負=前/内)')}
d = pd.concat([d, pd.DataFrame([summ])], ignore_index=True)
d.to_csv(R + f'data/bias_1220_{A.hhmm}.csv', index=False, encoding='utf-8-sig')
pd.set_option('display.width', 250)
print(d.drop(columns=['出典URL', 'ラップ', '備考']).iloc[:-1].to_string(index=False))
print(summ['条件']); print(summ['備考'])
