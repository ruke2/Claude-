"""古馬版: race_index の 3歳・3歳以上の平地戦(2歳戦・障害を除く)の結果ページを取る(README 1章)。
python3 -I scripts/fetch_results_all.py <芝|ダート> <年...> [--odds]   --odds: 芝の 3勝クラス(1600万)・オープン のオッズページも取る(評価の市場比較用)
"""
import sys, os, csv, glob, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j


def index_rows(y):
    rows = []
    for p in sorted(glob.glob(j.R + f'data/race_index_{y}*.csv')):
        rows += list(csv.DictReader(open(p, encoding='utf-8-sig')))
    seen, out = set(), []
    for r in rows:
        if r['race_key'] not in seen:
            seen.add(r['race_key']); out.append(r)
    return out


def target(r, surf):
    nm = r['レース名_一覧']
    return r['コース_一覧'] == surf and '2歳' not in nm and '障害' not in nm


def upper(r):
    return re.search(r'3勝クラス|1600万|オープン', r['レース名_一覧']) is not None


if __name__ == '__main__':
    surf = sys.argv[1]
    odds = '--odds' in sys.argv
    for y in [int(a) for a in sys.argv[2:] if a.isdigit()]:
        rs = [r for r in index_rows(y) if target(r, surf)]
        n = 0
        for r in rs:
            try:
                j.get('https://www.jra.go.jp/JRADB/accessS.html?CNAME=' + r['結果cname'], f"res_{r['race_key']}.html")
                n += 1
            except j.FetchError as e:
                print('NG', e, flush=True)
            if odds and upper(r) and r['オッズcname']:
                try:
                    j.post('/JRADB/accessO.html', r['オッズcname'], f"odds_{r['race_key']}.html")
                except j.FetchError as e:
                    print('NG odds', e, flush=True)
            if n % 200 == 0:
                print(surf, y, n, len(rs), flush=True)
        print('done', surf, y, n, len(rs), flush=True)
