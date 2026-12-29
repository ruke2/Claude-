"""古馬版: data/pedigree.csv に無い馬の父・母父を JRA の馬ページから足す(README 1章)。
優先: (1) 主対象(芝1800〜3000の3勝クラス以上)の出走馬(新しい年から)、(2) 残りの芝の出走馬、(3) その他。
python3 -I scripts/fetch_pedigree_old.py [--max-level 2]
"""
import os, sys, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
import pandas as pd
from fetch_pedigree import parse

r = pd.read_csv(j.R + 'data/runs_old.csv', dtype={'horse_id': str}, usecols=['年', '芝ダ', 'クラス', '距離', 'horse_id', '馬href'], low_memory=False)
r = r[r['馬href'].notna() & (r['馬href'] != '')]
maxlv = int(sys.argv[sys.argv.index('--max-level') + 1]) if '--max-level' in sys.argv else 3
main = (r['芝ダ'] == '芝') & r['クラス'].isin(['3勝', 'OP', 'L', 'G3', 'G2', 'G1', '重賞']) & r['距離'].between(1800, 3000)
q = []
for lv, m in [(1, main), (2, r['芝ダ'] == '芝'), (3, r['芝ダ'].notna())]:
    for y in range(2026, 2014, -1):
        q += [(lv, h, u) for h, u in r[m & (r['年'] == y)][['horse_id', '馬href']].drop_duplicates('horse_id').values]
# 取得中は data/pedigree_add.csv(gitignore)に書き、完了後に --merge で pedigree.csv に足す(取得中の未コミット変更を避けるため)
out = j.R + 'data/pedigree_add.csv'
base = j.R + 'data/pedigree.csv'
if '--merge' in sys.argv:
    a = pd.read_csv(out, dtype=str); b = pd.read_csv(base, dtype=str)
    m = pd.concat([b, a[~a['horse_id'].isin(b['horse_id'])]]); m.to_csv(base, index=False)
    print('merged', len(b), '->', len(m)); sys.exit()
if not os.path.exists(out):
    open(out, 'w', encoding='utf-8').write('horse_id,父,母父,優先,出典URL\n')
done = set(pd.read_csv(base, dtype={'horse_id': str})['horse_id']) | set(pd.read_csv(out, dtype={'horse_id': str})['horse_id'])
seen, qq = set(done), []
for lv, h, u in q:
    if h not in seen and lv <= maxlv:
        seen.add(h); qq.append((lv, h, u))
print('queue', len(qq), {lv: sum(1 for x in qq if x[0] == lv) for lv in (1, 2, 3)}, flush=True)
with open(out, 'a', newline='', encoding='utf-8') as fo:
    w = csv.DictWriter(fo, fieldnames=['horse_id', '父', '母父', '優先', '出典URL'])
    for k, (lv, h, u) in enumerate(qq):
        url = 'https://www.jra.go.jp' + u
        try:
            p = j.get(url, f'horse_{h}.html')
        except j.FetchError as e:
            print('NG', h, e, flush=True); continue
        w.writerow({'horse_id': h, **parse(p), '優先': f'古馬{lv}', '出典URL': url}); fo.flush()
        if k % 200 == 0:
            print(lv, k, flush=True)
print('PEDOLDDONE', flush=True)
