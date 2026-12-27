"""有馬記念 2026 当日: 中山の 11R より前のレース結果(JRA accessS、data/raw/jra_result_nakayama_1227_XXR.html)から、芝のレースの3着内馬の 4角位置と馬番を集計する(K-39 で弱く扱う)。"""
import sys, re, os, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
import pandas as pd
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'raw')
rows = []
for p in sorted(glob.glob(R + '/jra_result_nakayama_1227_*R.html')):
    t = j.read(p); rn = int(re.search(r'_(\d+)R\.html', p).group(1))
    cc = re.search(r'<div class="cell course">(.*?)</div>', t, re.S)
    hd = re.sub(r'\s+', '', re.sub('<[^>]+>', '', cc.group(1))) if cc else ''
    m = re.search(r'([\d,]+)メートル[（(](芝|ダート|障害)', hd)
    course = (m.group(2), int(m.group(1).replace(',', ''))) if m else ('?', 0)
    bm = re.search(r'<li class="(?:turf|durt|dirt)">.*?<span class="txt">([^<]+)</span>', t, re.S)
    body = t.split('<tbody', 1)[1].split('</tbody>', 1)[0]
    trs = re.findall(r'<tr>(.*?)</tr>', body, re.S)
    n = len(trs)
    for tr in trs:
        pl = re.search(r'<td class="place">\s*(\d+)', tr)
        if not pl: continue
        um = int(re.search(r'<td class="num">\s*(\d+)', tr).group(1))
        cs = re.findall(r'<li title="(\d)コーナー通過順位">(\d+)</li>', tr)
        c4 = int(cs[-1][1]) if cs else None
        ag = re.search(r'<td class="f_time">\s*([\d.]+)', tr)
        rows.append(dict(R=rn, 芝ダ=course[0], 距離=course[1], コース=hd, 馬場=bm.group(1) if bm else '', 頭数=n, 着順=int(pl.group(1)), 馬番=um, 四角=c4, 上がり=float(ag.group(1)) if ag else None))
d = pd.DataFrame(rows)
print(d.groupby('R').agg(コース=('コース', 'first'), 芝ダ=('芝ダ', 'first'), 距離=('距離', 'first'), 馬場=('馬場', 'first'), 頭数=('頭数', 'first')).to_string())
s = d[(d['芝ダ'] == '芝') & (d['着順'] <= 3)].copy()
s['四角率'] = (s['四角'] - 1) / (s['頭数'] - 1)
s['馬番率'] = (s['馬番'] - 1) / (s['頭数'] - 1)
print(s[['R', '距離', '頭数', '着順', '馬番', '四角', '上がり']].to_string(index=False))
print('芝のレース数', s['R'].nunique(), '3着内', len(s), '四角率の平均', round(s['四角率'].mean(), 3), '馬番率の平均', round(s['馬番率'].mean(), 3),
      '4角5番手以内', int((s['四角'] <= 5).sum()), '/', len(s), '馬番1〜8', int((s['馬番'] <= 8).sum()), '/', len(s))
d.to_csv(os.path.join(R, '..', 'bias_nakayama_1227.csv'), index=False, encoding='utf-8-sig')
