"""阪神JF 2026(12/13 阪神11R)の確定結果を JRA レース結果・最終オッズ(保存 HTML、scripts/fetch_result_1213.py が取得)から読み、
data/result_2026.csv・data/result_2026_payouts.json・data/hjf_results_2026.csv(hjf_results_2006_2025.csv と同じ列)を作る(review 2026-12-13)。
python3 -I scripts/parse_result_2026.py
"""
import os, re, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
import parse_results as pr
import pandas as pd
R = j.R
t, sp, nf = pr.t, pr.sp, pr.nf
res_html, odds_html = j.RAW + 'jra_result_hanshin_1213_11R.html', j.RAW + 'jra_odds_tanpuku_1213_final.html'
cn = open(j.RAW + 'cname_result_1213.txt').read().split()
log = [l.split('\t') for l in open(j.RAW + 'fetch_log.tsv') if l.rstrip().endswith(('jra_result_hanshin_1213_11R.html', 'jra_odds_tanpuku_1213_final.html'))]
def fet(name):  # fetch_log は UTC → JST
    ts = [l[0] for l in log if l[-1].strip() == name and l[2] == 'ok'][-1]
    return (pd.Timestamp(ts) + pd.Timedelta(hours=9)).strftime('%Y-%m-%d %H:%M:%S') + ' JST'
FET_R, FET_O = fet('jra_result_hanshin_1213_11R.html'), fet('jra_odds_tanpuku_1213_final.html')
URL_R = (f'https://www.jra.go.jp/JRADB/accessS.html (cname={cn[2]}、JRA 今週の開催 https://www.jra.go.jp/keiba/thisweek/ → レース結果({cn[0]})'
         f' → 阪神4日({cn[1]}) → 11R)')
URL_O = f'https://www.jra.go.jp/JRADB/accessO.html (cname={cn[5]}、今週の開催 → オッズ({cn[3]}) → 阪神4日({cn[4]}) → 11R 単勝・複勝、最終オッズ)'
s, o = sp(res_html), sp(odds_html)
assert '最終オッズ' in o.get_text(), '最終オッズの表示が無い'
assert '阪神ジュベナイルフィリーズ' in s.get_text() and '2026年12月13日' in s.get_text()
# 最終オッズ(単勝・複勝の幅)
odds = {}
for tr in o.select('table.tanpuku tbody tr'):
    n = tr.select_one('td.num')
    if n:
        odds[int(t(n))] = (float(t(tr.select_one('td.odds_tan'))), t(tr.select_one('td.horse')),
                           float(t(tr.select_one('td.odds_fuku span.min'))), float(t(tr.select_one('td.odds_fuku span.max'))))
hd = pr.race_header(s)
lap = [float(x) for x in hd['ラップ'].split('-')]
f3, l3 = round(sum(lap[:3]), 1), round(sum(lap[-3:]), 1)
txt = nf(s.get_text(' ', strip=True))
up = re.search(r'上り 4F ([\d.]+) - 3F ([\d.]+)', txt)
assert float(up[2]) == l3, (up[2], l3)
# 払戻
pay = {}
for li in s.select('div.refund_area li'):
    k = t(li.select_one('dt'))
    if not k: continue
    pay[k] = [{'組': t(x.select_one('.num')), '払戻': int(t(x.select_one('.yen')).replace(',', '').replace('円', '').strip()),
               '人気': int(re.sub(r'\D', '', t(x.select_one('.pop'))))} for x in li.select('div.line')]
fuku = {int(x['組']): x['払戻'] for x in pay['複勝']}
rows = pr.parse_result_page(s)
assert len(rows) == 18 and sorted(r['馬番'] for r in rows) == list(range(1, 19))
assert [int(r['着順']) for r in rows] == list(range(1, 19)), '同着・中止・取消があれば要確認'
out = []
for x in rows:
    b = x['馬番']
    assert odds[b][1] == x['馬名'], (b, x['馬名'])
    out.append({'着順': int(x['着順']), '枠': x['枠'], '馬番': b, '馬名': x['馬名'], '性齢': x['性齢'], '斤量': float(x['斤量']),
                '騎手': x['騎手'], 'タイム': x['タイム'], '着差': x['着差'], '人気': int(x['人気']), '単勝オッズ': odds[b][0],
                '複勝オッズ下限': odds[b][2], '複勝オッズ上限': odds[b][3], '複勝払戻': fuku.get(b, 0),
                '通過': x['通過'], '上り3F': float(x['上がり3F']), '馬体重': int(x['馬体重']), '増減': int(x['増減']),
                '馬場': hd['馬場'], '天候': hd['天候'], 'ラップ': hd['ラップ'], '前半3F': f3, '後半3F': l3,
                '出典URL': URL_R, '取得日時': FET_R, 'オッズ出典': URL_O, 'オッズ取得日時': FET_O})
d = pd.DataFrame(out)
# 検算: 人気 = 確定単勝の順位(method=min)
assert (d['単勝オッズ'].rank(method='min').astype(int) == d['人気']).all()
assert d['人気'].is_unique
# 検算: 単勝・複勝の払戻と最終オッズ
w = d[d['着順'] == 1].iloc[0]
assert pay['単勝'][0]['組'] == str(w['馬番']) and pay['単勝'][0]['払戻'] == round(w['単勝オッズ'] * 100)
for _, r in d[d['着順'] <= 3].iterrows():
    assert r['複勝オッズ下限'] * 100 <= r['複勝払戻'] <= r['複勝オッズ上限'] * 100, r['馬名']
assert sorted(fuku) == sorted(d.loc[d['着順'] <= 3, '馬番'])
# 検算: ラップ合計 = 勝ちタイム
mm, ss = w['タイム'].split(':'); assert abs(round(sum(lap), 1) - (int(mm) * 60 + float(ss))) < 0.05
# 照合: data/umaban_1213.csv(当日 14:33 の出馬表)
um = pd.read_csv(R + 'data/umaban_1213.csv', encoding='utf-8-sig')
assert dict(zip(um['馬番'], um['馬名'])) == dict(zip(d['馬番'], d['馬名']))
assert dict(zip(um['馬番'], um['枠'])) == dict(zip(d['馬番'], d['枠']))
assert dict(zip(um['馬番'], um['騎手'])) == dict(zip(d['馬番'], d['騎手']))
# 馬体重: 結果ページの値と、当日出馬表の保存 HTML(jra_shutuba_hjf2026_20261213_weight.html)の値は全頭一致するはず(assert)。
# umaban_1213.csv の 馬体重 列は一部の馬で別の馬の値が入っていた(2026-12-13 review で発見、J-31)→ 不一致を記録するだけにする。
rw = {b: f'{hw}({"+" if dz > 0 else ""}{dz})' for b, hw, dz in zip(d['馬番'], d['馬体重'], d['増減'])}
shu = j.read(j.RAW + 'jra_shutuba_hjf2026_20261213_weight.html'); shu = shu[shu.find('<tbody'):shu.find('</tbody>')]
sw = {}
for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', shu, re.S):
    n = re.search(r'<td class="num">(.*?)</td>', tr, re.S); wt = re.search(r'weight[^>]*>(.*?)</div>', tr, re.S)
    if n and wt: sw[int(re.sub(r'<[^>]+>|\s', '', n[1]))] = re.sub(r'<[^>]+>|\s|kg', '', wt[1])
assert sw == rw, '当日出馬表の保存HTMLと結果ページの馬体重が違う'
bad = [(b, um.set_index('馬番').loc[b, '馬名'], um.set_index('馬番').loc[b, '馬体重'], rw[b]) for b in rw if um.set_index('馬番').loc[b, '馬体重'] != rw[b]]
pd.DataFrame(bad, columns=['馬番', '馬名', 'umaban_1213の馬体重', '結果・出馬表HTMLの馬体重']).to_csv(R + 'data/weight_mismatch_umaban_1213.csv', index=False, encoding='utf-8-sig')
print('umaban_1213.csv の馬体重の不一致:', bad)
d.to_csv(R + 'data/result_2026.csv', index=False, encoding='utf-8-sig')
json.dump({'payouts': pay, 'lap': lap, '前半3F': f3, '後半3F': l3, '上り4F': float(up[1]), '馬場': hd['馬場'], '天候': hd['天候'],
           'コース表記': hd['コース表記'], '出典URL': URL_R, '取得日時': FET_R},
          open(R + 'data/result_2026_payouts.json', 'w'), ensure_ascii=False, indent=1)
# 学習データ: hjf_results_2006_2025.csv と同じ列
old = pd.read_csv(R + 'data/hjf_results_2006_2025.csv', encoding='utf-8-sig', dtype=str)
en = pd.read_csv(R + 'data/hjf2026_entries.csv', encoding='utf-8-sig', dtype=str).set_index('馬名')
h = []
for x in rows:
    e = en.loc[x['馬名']]
    assert e['horse_id'] == x['horse_id'], x['馬名']
    h.append({'年': 2026, 'race_id_netkeiba形式': e['race_id_netkeiba形式'], '開催日': '2026-12-13', '開催': '5回阪神4日', '頭数': len(rows),
              '着順': x['着順'], '枠': x['枠'], '馬番': x['馬番'], '馬名': x['馬名'], 'horse_id': x['horse_id'], '馬記号': x['馬記号'],
              '性齢': x['性齢'], '斤量': x['斤量'], '騎手': x['騎手'], '調教師': x['調教師'], '所属': e['所属'], '馬体重': x['馬体重'],
              '増減': x['増減'], '単勝オッズ': odds[x['馬番']][0], '人気': x['人気'], '上がり3F': x['上がり3F'], '通過': x['通過'],
              'タイム': x['タイム'], '着差': '' if x['着順'] == '1' else x['着差'], '備考': x['着差'] if x['着順'] == '1' else '',
              '天候': hd['天候'], '馬場': hd['馬場'], 'コース表記': hd['コース表記'], 'ラップ': hd['ラップ'], '父': e['父'], '母父': e['母父'],
              '調教師_馬ページ': e['調教師_馬ページ'], '生年月日': e['生年月日'], '出典URL': URL_R, 'オッズ出典': URL_O})
H = pd.DataFrame(h)
assert list(H.columns) == list(old.columns), set(H.columns) ^ set(old.columns)
# 調教師(結果ページ)と馬ページの調教師(12/8)の一致
assert all(a == b.split(' (')[0] for a, b in zip(H['調教師'], H['調教師_馬ページ']))
H.to_csv(R + 'data/hjf_results_2026.csv', index=False, encoding='utf-8-sig')
emp = {c: int((H[c].astype(str).str.strip().isin(['', 'nan'])).sum()) for c in H.columns}
print('hjf_results_2026 空欄:', {k: v for k, v in emp.items() if v})
pd.set_option('display.width', 250)
print(d.drop(columns=['出典URL', 'オッズ出典', '取得日時', 'オッズ取得日時', 'ラップ', '馬場', '天候']).to_string(index=False))
print(lap, '前半3F', f3, '後半3F', l3, '前半−後半', round(f3 - l3, 1), hd, FET_R, FET_O)
print(json.dumps(pay, ensure_ascii=False))
