"""血統(父・母父)を JRA 公式の馬ページから取る(README 2.9)。1.2秒間隔、同じ馬は1回だけ(キャッシュ)。
優先順位: (1) 阪神JF 登録馬(data/entries_*.json)、(2) 2019〜2026年の芝・新馬以外の出走馬(新しい年から)、
(3) 2015〜2018年の同、(4) 残りの全2歳馬。
レーティング・総賞金・現在の調教師は本番より後の情報を含むので読まない。
python3 -I scripts/fetch_pedigree.py [--max-level 4]  → data/pedigree.csv(都度追記で更新)
"""
import os, sys, re, glob, json, unicodedata, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
import pandas as pd

nf = lambda x: unicodedata.normalize('NFKC', x or '').strip()


def parse(p):
    tx = nf(re.sub(r'<[^>]+>', ' ', j.read(p)))
    tx = re.sub(r'\s+', ' ', tx)
    def g(k):
        m = re.search(r' ' + k + r' (.+?) (?:性別|馬主名|母|馬齢|調教師名|母の父|生年月日|生産牧場|母の母|毛色|産地|産駒)', tx)
        return m.group(1).strip() if m else ''
    return {'父': g('父'), '母父': g('母の父')}


def queue():
    r = pd.read_csv(j.R + 'data/runs_2yo.csv', dtype={'horse_id': str}, usecols=['年', '芝ダ', 'クラス', 'horse_id', '馬href'])
    r = r[r['馬href'].notna() & (r['馬href'] != '')]
    q = []
    for f in glob.glob(j.R + 'data/entries_*.json'):
        for h in json.load(open(f, encoding='utf-8'))['出走馬']:
            if h.get('馬href'):
                q.append((1, str(h['horse_id']), h['馬href']))
    t = r[(r['芝ダ'] == '芝') & (r['クラス'] != '新馬')]
    for y in range(2026, 2018, -1):
        q += [(2, h, u) for h, u in t[t['年'] == y][['horse_id', '馬href']].drop_duplicates('horse_id').values]
    for y in range(2018, 2014, -1):
        q += [(3, h, u) for h, u in t[t['年'] == y][['horse_id', '馬href']].drop_duplicates('horse_id').values]
    for y in range(2026, 2014, -1):
        q += [(4, h, u) for h, u in r[r['年'] == y][['horse_id', '馬href']].drop_duplicates('horse_id').values]
    seen, out = set(), []
    for lv, h, u in q:
        if h not in seen:
            seen.add(h); out.append((lv, h, u))
    return out


if __name__ == '__main__':
    maxlv = int(sys.argv[sys.argv.index('--max-level') + 1]) if '--max-level' in sys.argv else 4
    q = [x for x in queue() if x[0] <= maxlv]
    print('queue', len(q), {lv: sum(1 for x in q if x[0] == lv) for lv in range(1, 5)}, flush=True)
    out = j.R + 'data/pedigree.csv'
    done = set(pd.read_csv(out, dtype={'horse_id': str})['horse_id']) if os.path.exists(out) else set()
    new = not os.path.exists(out)
    with open(out, 'a', newline='', encoding='utf-8') as fo:
        w = csv.DictWriter(fo, fieldnames=['horse_id', '父', '母父', '優先', '出典URL'])
        if new:
            w.writeheader()
        for k, (lv, h, u) in enumerate(q):
            if h in done:
                continue
            url = 'https://www.jra.go.jp' + u
            try:
                p = j.get(url, f'horse_{h}.html')
            except j.FetchError as e:
                print('NG', h, e, flush=True); continue
            w.writerow({'horse_id': h, **parse(p), '優先': lv, '出典URL': url}); fo.flush()
            if k % 200 == 0:
                print(lv, k, flush=True)
    print('PEDDONE', flush=True)
