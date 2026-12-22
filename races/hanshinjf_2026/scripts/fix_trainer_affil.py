"""所属(美浦/栗東)を、出走時の調教師(各年の阪神JF 結果ページの調教師リンク accessC)の調教師ページから取り直す(統括室 12/22 の指示、有馬記念チャットの指摘)。
python3 -I scripts/fix_trainer_affil.py
- 結果ページ data/raw/jra_result_YYYY.html の td.trainer の doAction('/JRADB/accessC.html', cname) を馬番ごとに読む(cname はページのリンクから。推測しない)。
- 調教師ページを POST で取得(data/raw/jra_trainer_<cname の英数字>.html)、本文の 所属 を読む。
- data/hjf_results_2006_2025.csv に 所属_出走時・調教師_出走時cname を足し、所属 を 所属_出走時 で置き換える(元の値は 所属_馬ページ に残す)。
  data/hjf_history_2006_2025.csv の 所属 も、その馬のその年の 所属_出走時 で置き換える(元の値は 所属_馬ページ)。
- 注意: 調教師ページの所属は現在(引退調教師は最終)の所属。調教師の美浦⇔栗東の移籍があれば誤る可能性がある(記録する)。
"""
import os, re, sys, html as H
import pandas as pd
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
sys.path.insert(0, R + 'scripts'); import jra_get as j
txt = lambda s: re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()
res = pd.read_csv(R + 'data/hjf_results_2006_2025.csv', encoding='utf-8-sig')
rows = []
for y in sorted(res['年'].unique()):
    b = open(R + f'data/raw/jra_result_{y}.html', 'rb').read().decode('cp932', 'replace')
    for tr in re.split(r'<tr[ >]', b):
        n = re.search(r'<td class="num">\s*(\d+)\s*</td>', tr)
        t = re.search(r'<td class="trainer"><a [^>]*doAction\(\'/JRADB/accessC\.html\', \'([^\']+)\'\);">(.*?)</a>', tr, re.S)
        if n and t:
            rows.append({'年': y, '馬番': int(n[1]), 'cname': t[1], '調教師_結果': txt(t[2])})
        elif n and re.search(r'<td class="trainer">([^<]+)</td>', tr):
            # 調教師ページのリンクが無い(外国調教師。2024年 J.リー)
            rows.append({'年': y, '馬番': int(n[1]), 'cname': '', '調教師_結果': txt(re.search(r'<td class="trainer">([^<]+)</td>', tr)[1])})
tc = pd.DataFrame(rows)
assert len(tc) == len(res), (len(tc), len(res))
aff = {}
aff[''] = '外国'
for c in sorted(x for x in tc['cname'].unique() if x):
    name = 'jra_trainer_' + re.sub(r'\W', '_', c) + '.html'
    for k in range(4):
        try:
            p = j.post('/JRADB/accessC.html', c, name); break
        except RuntimeError:
            import time; time.sleep(5 * (k + 1))
    else:
        raise RuntimeError(c)
    t = txt(j.read(p))
    m = re.search(r'所属\s*[:：]?\s*(美浦|栗東)', t)
    aff[c] = m[1] if m else ('外国' if '外国' in t[:3000] else '')
tc['所属_出走時'] = tc['cname'].map(aff)
m = res.merge(tc, on=['年', '馬番'], how='left')
assert (m['調教師'].str.replace(' ', '').str.replace('\u3000', '') == m['調教師_結果'].str.replace(' ', '').str.replace('\u3000', '')).all()
m['所属_馬ページ'] = m['所属']
m['所属'] = m['所属_出走時'].where(m['所属_出走時'] != '', m['所属_馬ページ'])
m = m.rename(columns={'cname': '調教師_出走時cname'}).drop(columns=['調教師_結果'])
chg = m[m['所属'] != m['所属_馬ページ']]
print('所属が変わった馬', len(chg)); print(chg[['年', '馬名', '着順', '調教師', '調教師_馬ページ', '所属_馬ページ', '所属']].to_string(index=False))
print('所属が取れなかった調教師', [c for c, v in aff.items() if v == ''])
print('調教師の数', len(aff) - 1, '所属の内訳', pd.Series(list(aff.values())).value_counts().to_dict())
m.to_csv(R + 'data/hjf_results_2006_2025.csv', index=False, encoding='utf-8-sig')
h = pd.read_csv(R + 'data/hjf_history_2006_2025.csv', encoding='utf-8-sig')
mp = dict(zip(zip(m['年'], m['horse_id'].astype(str)), m['所属']))
h['所属_馬ページ'] = h['所属']
h['所属'] = [mp.get((y, str(i)), a) for y, i, a in zip(h['年'], h['horse_id'], h['所属'])]
print('history で所属が変わった行', int((h['所属'] != h['所属_馬ページ']).sum()))
h.to_csv(R + 'data/hjf_history_2006_2025.csv', index=False, encoding='utf-8-sig')
