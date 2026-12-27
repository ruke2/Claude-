"""有馬記念 2026 の出走馬の入力(data/entries_arima2026.json)を作る(README 3章)。
python3 -I scripts/build_entries_arima.py <タグ> [出馬表CSV]
- 出馬表CSV が無い(登録段階): 登録馬(data/arima2026_toroku.csv)を全頭入れる。馬番は未定(位置は中央 0.5)、騎手は前走の騎手、馬体重は前走の値(増減0)、頭数は16(出走可能頭数)。
- 出馬表CSV(列: 馬名、枠、馬番、騎手、斤量、馬体重、増減。空欄可): 馬名で登録馬と全頭照合する(K-33)。
  1. 馬名・馬番の重複が無い 2. 全馬が登録馬に含まれる 3. 馬番があれば 1〜頭数 で重複なし。合わなければ何も書かずに止まる。
  騎手名は戦績の騎手名(空白を除く)から騎手ID に対応付ける(対応が無ければ名前を ID 代わりにする。features.fill_ids と同じ)。
  空欄の項目は登録段階と同じ方法で埋め、どの値で埋めたかを 由来 の列に書く。
"""
import os, sys, re, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
from features import load_runs, R

tag = sys.argv[1]
src = sys.argv[2] if len(sys.argv) > 2 else None
norm = lambda s: re.sub(r'\s+', '', str(s))
reg = pd.read_csv(R + 'data/arima2026_toroku.csv', dtype={'horse_id': str})
runs = load_runs()
runs = runs[runs['日付'] < '2026-12-27'].sort_values(['日付', 'race_key'])
last = runs.groupby('horse_id').tail(1).set_index('horse_id')
jk = runs.assign(k=runs['騎手'].map(norm)).groupby('k')['騎手ID'].last()
sh = None
if src:
    sh = pd.read_csv(src, dtype=str).fillna('')
    sh['馬名'] = sh['馬名'].map(norm)
    err = []
    if sh['馬名'].duplicated().any():
        err.append('馬名の重複 ' + str(sh.loc[sh['馬名'].duplicated(), '馬名'].tolist()))
    foreign = set(sh.loc[sh.get('所属', pd.Series('', index=sh.index)).str.contains('本会外'), '馬名'])  # 外国馬(JRA の戦績が無い、K-12)
    if 'horse_id' in sh:  # 登録表に無いが JRA の戦績がある馬(ゴリアット、2026-12-27)。出馬表の horse_id で結び付ける
        lk = sh[(sh['horse_id'] != '') & ~sh['馬名'].isin(set(reg['馬名'].map(norm)))]
        reg = pd.concat([reg, pd.DataFrame({'馬名': lk['馬名'], 'horse_id': lk['horse_id'], '負担重量': lk['斤量']})], ignore_index=True)
        if len(lk):
            print('horse_id で結び付けた馬:', lk[['馬名', 'horse_id']].values.tolist())
    extra = set(sh['馬名']) - set(reg['馬名'].map(norm)) - foreign
    if extra:
        err.append('登録馬に無い馬 ' + str(sorted(extra)))
    if '馬番' in sh and (sh['馬番'] != '').any():
        nb = pd.to_numeric(sh['馬番'], errors='coerce')
        if nb.isna().any() or nb.duplicated().any() or nb.min() < 1 or nb.max() > len(sh):
            err.append('馬番が不正(欠け・重複・範囲外) ' + str(sh['馬番'].tolist()))
    if err:
        print('照合NG(何も書かない):', *err, sep='\n'); sys.exit(1)
    print('照合OK', len(sh), '頭(登録', len(reg), '頭)。出走しない登録馬:', sorted(set(reg['馬名'].map(norm)) - set(sh['馬名'])))
if sh is not None:  # 外国馬は登録馬の表に無いので、出馬表の値で行を足す(horse_id は F:馬名 の仮ID)
    add = [{'馬名': r['馬名'], 'horse_id': 'F:' + r['馬名'], '負担重量': r['斤量'], '_foreign': True}
           for _, r in sh.iterrows() if r['馬名'] in foreign]
    reg = pd.concat([reg, pd.DataFrame(add)], ignore_index=True)
    if add:
        print('外国馬(戦績データ無し):', [a['馬名'] for a in add])
hs = []
nhead = len(sh) if sh is not None else 16
for i, x in reg.iterrows():
    hid = x['horse_id']
    if sh is not None and norm(x['馬名']) not in set(sh['馬名']):
        continue
    s = sh[sh['馬名'] == norm(x['馬名'])].iloc[0] if sh is not None else {}
    lr = last.loc[hid] if hid in last.index else None
    g = lambda k: (s.get(k, '') if sh is not None else '')
    h = {'馬名': x['馬名'], 'horse_id': hid, '斤量': float(g('斤量') or x['負担重量']),
         '性齢': (lr['性齢'][0] if lr is not None else '') + (str(int(re.sub(r'\D', '', lr['性齢'])) + (1 if lr['日付'][:4] < '2026' else 0)) if lr is not None else ''),
         '調教師': lr['調教師'] if lr is not None else '', '調教師ID': str(lr['調教師ID']) if lr is not None else ''}
    if g('馬番'):
        h['馬番'] = int(g('馬番')); h['枠'] = int(g('枠')) if g('枠') else None; h['馬番_由来'] = '出馬表'
    else:
        h['馬番'] = i + 1; h['枠'] = None; h['馬番_由来'] = '未定(位置は中央0.5で計算)'
    if g('騎手'):
        k = norm(g('騎手')); h['騎手'] = g('騎手'); h['騎手ID'] = str(jk.get(k, 'N:' + k)); h['騎手_由来'] = '出馬表'
    else:
        h['騎手'] = lr['騎手'] if lr is not None else ''; h['騎手ID'] = str(lr['騎手ID']) if lr is not None else ''; h['騎手_由来'] = '前走の騎手(仮定)'
    if g('馬体重'):
        m = re.match(r'(\d+)\s*\(?([+-]?\d+)?', g('馬体重'))
        zz = str(g('増減') or (m.group(2) or '')).replace('±', '').strip()  # 前計不・初出走・空欄は欠損(過去走の読み取りと同じ)
        h['馬体重'] = int(m.group(1)); h['増減'] = int(zz) if re.fullmatch(r'[+-]?\d+', zz) else None; h['馬体重_由来'] = '当日発表'
    else:
        h['馬体重'] = float(lr['馬体重']) if lr is not None and str(lr['馬体重']) not in ('', 'nan') else None; h['増減'] = 0; h['馬体重_由来'] = '前走の値(仮定、増減0)'
    if g('性齢'):
        h['性齢'] = g('性齢')
    if x.get('_foreign') == True:
        h.update({'外国馬': True, '調教師': g('所属'), '調教師ID': 'N:' + norm(g('所属')), '父': g('父') or None, '母父': g('母父') or None,
                  **({} if g('馬体重') else {'馬体重_由来': '不明(外国馬、前走データ無し)'})})
    hs.append(h)
fixed = all(h['馬番_由来'] == '出馬表' for h in hs)
E = {'日付': '2026-12-27', 'race_key': '06202605081120261227', '場': '中山', 'R': 11, 'レース名': '有馬記念', 'クラス': 'G1',
     '芝ダ': '芝', '距離': 2500, '回り': '右', '内外': '内', '馬場': '良', '条件_年齢': '3歳以上', '頭数': nhead, '馬番確定': fixed,
     'タグ': tag, '入力': src or 'data/arima2026_toroku.csv(登録段階)',
     '注記': '馬場は良を仮定(当日の発表で変える場合は --baba)。race_key は JRA 形式(場06・2026年・5回・8日・11R・日付)。', '出走馬': hs}
if '--baba' in sys.argv:
    E['馬場'] = sys.argv[sys.argv.index('--baba') + 1]
json.dump(E, open(R + f'data/entries_arima2026_{tag}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(pd.DataFrame(hs).to_string(index=False))
