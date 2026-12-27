"""JRA のオッズページ(保存した HTML、Shift_JIS)から 単勝・馬連・ワイド・3連複 を読む(netkeiba API が 403 のときの代替。C-16)。

python3 scripts/parse_jra_odds.py --tanpuku data/raw/jra_odds_tanpuku_MMDD_HHMM.html --umaban data/umaban_1203.csv \
    --fetched "2026-12-05 20:01:41" --out data/odds_MMDD_HHMM_real.csv \
    [--umaren ... --wide ... --trio ... --combo-out data/odds_MMDD_HHMM_combo.json]

- 単勝表(table.tanpuku): td.num=馬番、td.horse=馬名、td.odds_tan=単勝。取消は単勝が 取消 などの文字になるので空欄にする。
- 馬連・ワイド・3連複: table の caption が軸(馬連・ワイドは 1頭、3連複は 2頭 a-b)、th が相手の馬番、td がオッズ(ワイドは span.min/span.max)。
- 馬名は umaban CSV の馬番と突き合わせ、1頭でも違えば止める。
- combo JSON は netkeiba API の data.odds と同じ形(キーは馬番2桁を連結、値は [オッズ, 上限 or ''])。bet_plan.py がそのまま読める。
"""
import argparse, json, re
import pandas as pd
from bs4 import BeautifulSoup


def soup(p):
    return BeautifulSoup(open(p, 'rb').read().decode('cp932', errors='replace'), 'html.parser')


def asof(s):
    m = re.search(r'(\d+)時(\d+)分現在', s.get_text(' ', strip=True))
    return f'{int(m.group(1)):02d}:{int(m.group(2)):02d}' if m else None


def num(x):
    x = x.replace(',', '').strip()
    return float(x) if re.fullmatch(r'\d+(\.\d+)?', x) else None


def combos(p, cls, n):
    s = soup(p)
    out = {}
    for tb in s.select(f'table.{cls}'):
        axis = [int(v) for v in tb.caption.get_text(strip=True).split('-')]
        for tr in tb.select('tbody tr'):
            k = sorted(axis + [int(tr.th.get_text(strip=True))])
            assert len(set(k)) == n, k
            td = tr.td
            if td.select_one('span.min'):
                v = [num(td.select_one('span.min').get_text()), num(td.select_one('span.max').get_text())]
            else:
                v = [num(td.get_text()), None]
            out[''.join(f'{i:02d}' for i in k)] = v
    return out, asof(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tanpuku', required=True); ap.add_argument('--umaban', required=True)
    ap.add_argument('--fetched', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--umaren'); ap.add_argument('--wide'); ap.add_argument('--trio'); ap.add_argument('--combo-out')
    ap.add_argument('--fetched-combo', default='')
    ap.add_argument('--url', default='https://www.jra.go.jp/JRADB/accessO.html (cname=pw151ouS307202604021120261206Z/6C、JRA 今週の開催→オッズ→中京2日→11R)')
    A = ap.parse_args()
    s = soup(A.tanpuku)
    ts = asof(s)
    um = pd.read_csv(A.umaban, encoding='utf-8-sig')
    name = dict(zip(um['馬番'].astype(int), um['馬名']))
    rows = []
    for tr in s.select('table.tanpuku tbody tr'):
        n = tr.select_one('td.num')
        if n is None:
            continue
        b = int(n.get_text(strip=True))
        h = tr.select_one('td.horse').get_text(strip=True)
        if name.get(b) != h:
            raise SystemExit(f'馬番 {b} の馬名が違う: JRA {h} / umaban {name.get(b)}')
        o = num(tr.select_one('td.odds_tan').get_text())
        fk = tr.select_one('td.odds_fuku')
        lo = num(fk.select_one('span.min').get_text()) if fk and fk.select_one('span.min') else None
        hi = num(fk.select_one('span.max').get_text()) if fk and fk.select_one('span.max') else None
        rows.append({'馬番': b, '馬名': h, '単勝オッズ': o, '複勝下限': lo, '複勝上限': hi,
                     '単勝の表示': tr.select_one('td.odds_tan').get_text(strip=True)})
    if len(rows) != len(name):
        raise SystemExit(f'頭数が違う: JRA {len(rows)} / umaban {len(name)}')
    d = pd.DataFrame(rows)
    d['人気'] = d['単勝オッズ'].rank(method='min').astype('Int64')
    d['取得日時'] = f'{A.fetched} JST 取得、JRA オッズページ表示 {int(A.fetched[5:7])}/{int(A.fetched[8:10])} {ts}現在'  # 有馬記念 2026: 日付の固定文言(12/5)を取得日から作るよう修正
    d['出典URL'] = A.url
    d['備考'] = f'JRA 公式から取得(netkeiba は使っていない)。馬番・馬名は JRA 出馬表({A.umaban})と全頭一致'
    d = d.sort_values(['単勝オッズ', '馬番'])
    d.to_csv(A.out, index=False, encoding='utf-8-sig')
    print(f'単勝 {ts}現在 {len(d)}頭 → {A.out}')
    print(d[['馬番', '馬名', '単勝オッズ', '人気', '複勝下限', '複勝上限']].to_string(index=False))
    if A.combo_out:
        res = {'単勝': {f'{r.馬番:02d}': [r.単勝オッズ, None] for r in d.itertuples()}}
        meta = {'単勝': ts}
        for lab, p, cls, n in [('馬連', A.umaren, 'umaren', 2), ('ワイド', A.wide, 'wide', 2), ('3連複', A.trio, 'fuku3', 3)]:
            if p:
                res[lab], meta[lab] = combos(p, cls, n)
                print(f'{lab} {meta[lab]}現在 {len(res[lab])}点')
        json.dump({'現在時刻(JRA表示)': meta, '取得': A.fetched_combo or A.fetched, '出典': A.url + '(単勝・複勝の cname。馬連・ワイド等は同じ一覧の式別リンク)',  # 有馬記念 2026: 中京の固定文言を --url に置き換え
                   'odds': res}, open(A.combo_out, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)


if __name__ == '__main__':
    main()
