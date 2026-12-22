"""歴代結果(data/afs_results_2006_2025.csv)の 所属 を、出走時の調教師(結果ページの調教師欄)から取り直す(統括室 12/22、有馬記念チャットの指摘)。
- 結果ページ(data/raw/jra_result_YYYY.html)の td.trainer のリンク(accessC)から調教師ページを取り、プロフィールの 所属 を読む。
- 調教師ページは取得時点の所属(東西の移籍はまれ)。リンクが無い調教師(引退等)は、調教師名が馬ページの調教師と同じなら馬ページの所属をそのまま使い、
  違えば 不明 とする。外国・地方の馬(馬記号・元の所属が 外国・地方)は元の所属を残す。
- 元の値は 所属_馬ページ 列に残す。列 調教師_所属の出典 を足す。
python3 -I scripts/fix_trainer_division.py
"""
import re, sys, os, html as H
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import jra_get as j
txt = lambda s: re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()
d = pd.read_csv('data/afs_results_2006_2025.csv', dtype=str, encoding='utf-8-sig')
link = {}
for y in sorted(d['年'].unique()):
    b = j.read(f'data/raw/jra_result_{y}.html'); tb = b[b.find('<tbody'):b.find('</tbody>')]
    for tr in re.findall(r'<tr>(.*?)</tr>', tb, re.S):
        n = re.search(r'<td class="num">(.*?)</td>', tr, re.S); tc = re.search(r'<td class="trainer">(.*?)</td>', tr, re.S)
        if not (n and tc): continue
        cn = re.search(r"accessC\.html',\s*'(pw\w+/\w\w)'", tc[1])
        link[(y, txt(n[1]))] = (txt(tc[1]), cn[1] if cn else None)
div = {}
def division(cn):
    if cn not in div:
        t = None
        for k in range(2):
            try:
                t = txt(j.read(j.post('/JRADB/accessC.html', cn, f'jra_trainer_{cn.split("/")[0][-6:]}.html'))); break
            except RuntimeError as e:
                print('取得失敗', cn, e); import time; time.sleep(5)
        m = re.search(r'所属 (美浦|栗東)', t) if t else None; div[cn] = m[1] if m else None
    return div[cn]
new, src = [], []
for _, r in d.iterrows():
    nm, cn = link[(r['年'], r['馬番'])]
    assert nm.replace(' ', '') == r['調教師'].replace(' ', ''), (r['年'], r['馬名'], nm, r['調教師'])
    if r['所属'] in ('外国', '地方'):
        new.append(r['所属']); src.append('元の値(外国・地方)'); continue
    v = division(cn) if cn else None
    if v:
        new.append(v); src.append(f'調教師ページ accessC {cn}(取得時点の所属)'); continue
    why = 'リンク無し' if not cn else f'ページ取得不可 {cn}'
    hp = re.sub(r'\s*\(.*\)', '', str(r['調教師_馬ページ'])).replace(' ', '')
    if hp == r['調教師'].replace(' ', ''):
        new.append(r['所属']); src.append(f'馬ページ(調教師ページ{why}、調教師は同じ)')
    else:
        new.append('不明'); src.append(f'不明(調教師ページ{why}、馬ページの調教師と違う)')
d.insert(d.columns.get_loc('所属') + 1, '所属_馬ページ', d['所属'])
d['所属'] = new; d['調教師_所属の出典'] = src
ch = d[d['所属'] != d['所属_馬ページ']]
print('所属が変わった行', len(ch)); print(ch[['年', '着順', '馬名', '調教師', '調教師_馬ページ', '所属_馬ページ', '所属']].to_string(index=False))
print(d['調教師_所属の出典'].str[:12].value_counts())
d.to_csv('data/afs_results_2006_2025.csv', index=False, encoding='utf-8-sig')
