"""前日発売の JRA 実オッズ(全券種)を読み、単勝の歪み(K-19・C-17)と AI 指数との期待値を出す(当日運用部 2026-12-12)。

python3 -I scripts/odds_ai_1212.py --hhmm 1957 --fetched "2026-12-12 20:0x JST" --ai <AI指数CSV>

入力(data/raw/、JRA 今週の開催→オッズ→阪神4日→11R の各式別ページ、Shift_JIS):
  jra_odds_{tanpuku,wakuren,umaren,wide,umatan,trio,trifecta}_1212_<HHMM>.html
出力:
  data/odds_1212_<HHMM>_tanpuku.csv  馬番・馬名・単勝・複勝下限・複勝上限・人気
  data/odds_1212_<HHMM>_combo.json   枠連・馬連・ワイド・馬単・3連複・3連単(キーは馬番2桁の連結。馬単・3連単は着順の順、
                                      馬連・ワイド・3連複は昇順。枠連は 枠-枠)
  out/distortion_1212_<HHMM>.csv     単勝シェア ÷ (馬連絡みシェア/2) ほか
  out/ev_1212_<HHMM>.csv             AI 指数との突き合わせ・期待値(定義は AIモデル部 README 2.5 章と同じ)
"""
import argparse, json, re, sys
import numpy as np
import pandas as pd
from bs4 import BeautifulSoup
from scipy.stats import spearmanr

R = __file__.rsplit('/scripts/', 1)[0] + '/'
SRC = ('https://www.jra.go.jp/JRADB/accessO.html(JRA 今週の開催 https://www.jra.go.jp/keiba/thisweek/ → オッズ → 阪神4日 '
       'cname=pw15orl00092026050420261213/A2 → 11R 単勝・複勝 cname=pw151ouS309202605041120261213Z/3A、各式別のリンク)')
CN = {'tanpuku': 'pw151ouS309202605041120261213Z/3A', 'wakuren': 'pw153ouS309202605041120261213Z/42',
      'umaren': 'pw154ouS309202605041120261213Z/C6', 'wide': 'pw155ouS309202605041120261213Z/4A',
      'umatan': 'pw156ouS309202605041120261213Z/CE', 'trio': 'pw157ouS309202605041120261213Z99/B4',
      'trifecta': 'pw158ouS309202605041120261213Z/D6'}


def soup(p):
    return BeautifulSoup(open(p, 'rb').read().decode('cp932', errors='replace'), 'html.parser')


def asof(s):
    m = re.search(r'(\d+)時(\d+)分現在', s.get_text(' ', strip=True))
    return f'{int(m.group(1)):02d}:{int(m.group(2)):02d}'


def num(x):
    x = x.replace(',', '').strip()
    return float(x) if re.fullmatch(r'\d+(\.\d+)?', x) else None


def cell(td):
    if td.select_one('span.min'):
        return [num(td.select_one('span.min').get_text()), num(td.select_one('span.max').get_text())]
    return [num(td.get_text()), None]


def key(*a):
    return ''.join(f'{i:02d}' for i in a)


def parse_simple(s, cls, n, ordered):
    """caption が軸(馬連・ワイド・馬単は1頭、3連複は a-b)、th が相手。"""
    out = {}
    for tb in s.select(f'table.{cls}'):
        axis = [int(v) for v in tb.caption.get_text(strip=True).split('-')]
        for tr in tb.select('tbody tr'):
            o = int(tr.th.get_text(strip=True))
            k = axis + [o] if ordered else sorted(axis + [o])
            if len(set(k)) < n:      # 馬単の同じ馬(空欄)
                continue
            out[key(*k)] = cell(tr.td)
    return out


def parse_waku(s):
    out = {}
    for tb in s.select('table.waku'):
        a = int(re.search(r'枠(\d)', tb.caption.img['alt']).group(1))
        for tr in tb.select('tbody tr'):
            b = int(tr.th.get_text(strip=True))
            out[f'{min(a, b)}-{max(a, b)}'] = cell(tr.td)
    return out


def parse_tan3(s):
    out = {}
    for li in s.select('ul.tan3_list > li'):
        pl = [int(d.get_text(strip=True)) for d in li.select('div.p_line div.num')]
        assert len(pl) == 2, pl
        for tr in li.select('table.tan3 tbody tr'):
            c = int(tr.th.get_text(strip=True))
            if c in pl:
                continue
            out[key(pl[0], pl[1], c)] = cell(tr.td)
    return out


def harville_top3(q):
    """AIモデル部 scripts/common.py harville_top3 と同じ式。"""
    q = np.asarray(q, float); n = len(q); r = q.copy()
    for j in range(n):
        d1 = 1 - q[j]
        m = np.ones(n, bool); m[j] = False
        r[m] += q[j] * q[m] / d1
        for k in range(n):
            if k == j:
                continue
            d2 = 1 - q[j] - q[k]
            m2 = m.copy(); m2[k] = False
            r[m2] += q[j] * q[k] / d1 * q[m2] / d2
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--hhmm', required=True); ap.add_argument('--fetched', required=True)
    ap.add_argument('--umaban', default=R + 'data/umaban_1212.csv'); ap.add_argument('--ai', required=True)
    A = ap.parse_args()
    raw = lambda k: R + f'data/raw/jra_odds_{k}_1212_{A.hhmm}.html'
    um = pd.read_csv(A.umaban, encoding='utf-8-sig')
    name = dict(zip(um['馬番'].astype(int), um['馬名']))
    waku = dict(zip(um['馬番'].astype(int), um['枠'].astype(int)))
    N = len(name)

    # 単勝・複勝
    s = soup(raw('tanpuku')); ts = {'単勝・複勝': asof(s)}
    rows = []
    for tr in s.select('table.tanpuku tbody tr'):
        b = int(tr.select_one('td.num').get_text(strip=True))
        h = tr.select_one('td.horse').get_text(strip=True)
        assert name.get(b) == h, (b, h, name.get(b))
        lo, hi = cell(tr.select_one('td.odds_fuku'))
        rows.append({'馬番': b, '馬名': h, '単勝': num(tr.select_one('td.odds_tan').get_text()), '複勝下限': lo, '複勝上限': hi})
    d = pd.DataFrame(rows)
    assert len(d) == N and d['単勝'].notna().all() and d['複勝下限'].notna().all(), '取消・空欄あり'
    d['人気'] = d['単勝'].rank(method='min').astype(int)
    d['オッズ時刻'] = f'12/12 {ts["単勝・複勝"]}現在(JRA 表示、前日発売)'
    d['取得日時'] = A.fetched
    d['出典'] = SRC
    d.to_csv(R + f'data/odds_1212_{A.hhmm}_tanpuku.csv', index=False, encoding='utf-8-sig')

    # 他の券種
    from itertools import combinations, permutations
    odds, cnt = {}, {}
    spec = [('枠連', 'wakuren', None), ('馬連', 'umaren', ('umaren', 2, False)), ('ワイド', 'wide', ('wide', 2, False)),
            ('馬単', 'umatan', ('umatan', 2, True)), ('3連複', 'trio', ('fuku3', 3, False)), ('3連単', 'trifecta', None)]
    for lab, f, arg in spec:
        s = soup(raw(f)); ts[lab] = asof(s)
        assert '阪神ジュベナイルフィリーズ' in s.get_text(), f
        odds[lab] = parse_waku(s) if f == 'wakuren' else parse_tan3(s) if f == 'trifecta' else parse_simple(s, *arg)
        cnt[lab] = len(odds[lab])
    # 点数の検算(全組み合わせがそろっているか)
    from collections import Counter
    wc = Counter(waku.values())
    nwaku = sum(1 for a in range(1, 9) for b in range(a, 9) if (wc[a] >= 2 if a == b else wc[a] and wc[b]))
    exp = {'枠連': nwaku, '馬連': len(list(combinations(range(N), 2))), 'ワイド': len(list(combinations(range(N), 2))),
           '馬単': len(list(permutations(range(N), 2))), '3連複': len(list(combinations(range(N), 3))),
           '3連単': len(list(permutations(range(N), 3)))}
    for lab in exp:
        assert cnt[lab] == exp[lab], (lab, cnt[lab], exp[lab])
        nn = sum(v[0] is None for v in odds[lab].values())
        assert nn == 0, (lab, '空欄', nn)
    for k, v in odds['ワイド'].items():
        assert v[0] <= v[1], k
    json.dump({'現在時刻(JRA表示)': ts, '取得': A.fetched, '出典': SRC, 'cname': CN, '点数': cnt,
               'odds': {'単勝': {key(r.馬番): [r.単勝, None] for r in d.itertuples()},
                        '複勝': {key(r.馬番): [r.複勝下限, r.複勝上限] for r in d.itertuples()}, **odds}},
              open(R + f'data/odds_1212_{A.hhmm}_combo.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('時刻', ts); print('点数', cnt)

    # 単勝の歪み(C-17): 単勝シェア ÷ (馬連絡みシェア/2)。参考にワイド・3連複も
    d['単勝シェア'] = (1 / d['単勝']) / (1 / d['単勝']).sum()
    def involve(lab, n):
        inv = {k: 1 / v[0] for k, v in odds[lab].items()}
        tot = sum(inv.values()); sh = {b: 0.0 for b in name}
        for k, v in inv.items():
            for i in range(n):
                sh[int(k[2 * i:2 * i + 2])] += v / tot
        assert abs(sum(sh.values()) - n) < 1e-9
        return d['馬番'].map(sh)
    d['馬連絡みシェア'] = involve('馬連', 2)
    d['ワイド絡みシェア'] = involve('ワイド', 2)
    d['3連複絡みシェア'] = involve('3連複', 3)
    d['比_馬連'] = d['単勝シェア'] / (d['馬連絡みシェア'] / 2)
    d['比_ワイド'] = d['単勝シェア'] / (d['ワイド絡みシェア'] / 2)
    d['比_3連複'] = d['単勝シェア'] / (d['3連複絡みシェア'] / 3)
    d['馬連絡み順位'] = d['馬連絡みシェア'].rank(ascending=False, method='min').astype(int)
    # 外れの判定(この実行の前に決めた規則): log(比_馬連) の中央値からの差が MAD の3倍を超える馬
    lr = np.log(d['比_馬連']); med = lr.median(); mad = (lr - med).abs().median()
    d['比_馬連_ロバストz'] = (lr - med) / (1.4826 * mad)
    d['外れ'] = d['比_馬連_ロバストz'].abs() > 3
    dist = d[['馬番', '馬名', '単勝', '人気', '馬連絡み順位', '単勝シェア', '馬連絡みシェア', 'ワイド絡みシェア', '3連複絡みシェア',
              '比_馬連', '比_ワイド', '比_3連複', '比_馬連_ロバストz', '外れ']].sort_values('人気')
    dist.to_csv(R + f'out/distortion_1212_{A.hhmm}.csv', index=False, encoding='utf-8-sig')
    print(dist.round(3).to_string(index=False))

    # AI 指数との突き合わせ
    ai = pd.read_csv(A.ai, encoding='utf-8-sig')
    assert len(ai) == N == 18
    m = d.merge(ai[['馬番', '馬名', 'AI指数', 'AI順位', 'AI勝率', 'AI3着内率']], on='馬番', suffixes=('', '_ai'))
    assert len(m) == 18 and (m['馬名'] == m['馬名_ai']).all(), '馬番・馬名が一致しない'
    inv = 1 / m['単勝']
    m['市場勝率'] = inv / inv.sum()
    m['市場3着内率'] = harville_top3(m['市場勝率'].values)
    assert np.allclose(harville_top3(m['AI勝率'].values), m['AI3着内率'], atol=1e-9), 'AI3着内率が Harville と合わない'
    m['単勝期待値'] = m['AI勝率'] * m['単勝']
    m['複勝期待値'] = m['AI3着内率'] * m['複勝下限']
    m['エッジ'] = m['AI勝率'] - m['市場勝率']
    for c, t in [('AI勝率', 1), ('AI3着内率', 3), ('市場勝率', 1), ('市場3着内率', 3)]:
        assert abs(m[c].sum() - t) < 1e-6, (c, m[c].sum())
    ev = m[['馬番', '馬名', '人気', '単勝', '複勝下限', '市場勝率', '市場3着内率', 'AI指数', 'AI順位', 'AI勝率', 'AI3着内率',
            '単勝期待値', '複勝期待値', 'エッジ']].sort_values('AI順位')
    ev['オッズ時刻'] = f'12/12 {ts["単勝・複勝"]}現在(JRA 前日発売)'
    ev['AI指数の版'] = 'claude/model-ai-index out/ai_index_hjf2026_regression_v2_ped.csv(期限版 12/11 18:10 JST、馬体重は前走の値)'
    ev.to_csv(R + f'out/ev_1212_{A.hhmm}.csv', index=False, encoding='utf-8-sig')
    print(ev.drop(columns=['オッズ時刻', 'AI指数の版']).round(4).to_string(index=False))
    print('合計 AI勝率 %.6f AI3着内率 %.6f 市場勝率 %.6f 市場3着内率 %.6f' % tuple(m[c].sum() for c in ['AI勝率', 'AI3着内率', '市場勝率', '市場3着内率']))
    rho, p = spearmanr(m['AI順位'], m['人気'])
    top_ai = set(m.nsmallest(8, 'AI順位')['馬番']); top_pop = set(m.sort_values(['人気', '馬番']).head(8)['馬番'])
    print(f'Spearman(AI順位, 人気) = {rho:.4f}  p = {p:.4g}')
    print(f'AI上位8と人気上位8の一致 {len(top_ai & top_pop)} 頭: {sorted(top_ai & top_pop)}  人気8位の同率 {sorted(m.loc[m["人気"] <= 8, "人気"].tolist())}')
    print('単勝期待値 上位5'); print(m.nlargest(5, '単勝期待値')[['馬番', '馬名', '人気', '単勝', 'AI勝率', '単勝期待値']].round(3).to_string(index=False))
    print('複勝期待値 上位5'); print(m.nlargest(5, '複勝期待値')[['馬番', '馬名', '人気', '複勝下限', 'AI3着内率', '複勝期待値']].round(3).to_string(index=False))


if __name__ == '__main__':
    main()
