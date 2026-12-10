"""race_index_<年>.csv の 2歳・要確認 のレースの結果ページを取る。odds 指定の年はオッズページも取る。
python3 -I scripts/fetch_results.py 2026 2025 ... [--odds 2023,2024,2025]
"""
import sys, os, csv, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j

args = [a for a in sys.argv[1:] if not a.startswith('--')]
odds_years = set()
if '--odds' in sys.argv:
    odds_years = set(map(int, sys.argv[sys.argv.index('--odds') + 1].split(',')))
    args = [a for a in args if a != sys.argv[sys.argv.index('--odds') + 1]]
for y in map(int, args):
    rows = list(csv.DictReader(open(j.R + f'data/race_index_{y}.csv', encoding='utf-8-sig')))
    n = 0
    for r in rows:
        if '2歳' not in r['レース名_一覧']:
            continue
        try:
            p = j.get('https://www.jra.go.jp/JRADB/accessS.html?CNAME=' + r['結果cname'], f"res_{r['race_key']}.html")
        except j.FetchError as e:
            print('NG', e, flush=True); continue
        n += 1
        if y in odds_years and r['オッズcname']:
            try:
                j.post('/JRADB/accessO.html', r['オッズcname'], f"odds_{r['race_key']}.html")
            except j.FetchError as e:
                print('NG odds', e, flush=True)
        if n % 100 == 0:
            print(y, n, flush=True)
    print('done', y, n, flush=True)
