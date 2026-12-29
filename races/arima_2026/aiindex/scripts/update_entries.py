"""阪神JF などの出走表(JRA 出馬表から作った CSV)で data/entries_<名>.json を更新する(README 9章)。
python3 -I scripts/update_entries.py <名> <出馬表CSV> [--bwlast] [--ref <基準の出馬表CSV>] [--scratch 馬名,馬名]
- 入力の検査(全頭照合、1つでも合わなければ何も書き換えずに止める。統括室の指示 12/13、当日の馬体重の取り違えの再発防止):
  1. 入力の馬名・馬番に重複が無い。
  2. 入力の馬名の集合が、基準の出走馬と完全に一致する(足りない馬・余分な馬を全部表示)。--scratch で出走取消の馬を基準から外せる。
  3. 入力の各馬の馬番が、基準の馬番と一致する。基準は --ref の CSV(列: 馬名・馬番)、無ければ entries の馬番が確定済み(馬番確定)のときはその馬番。
  4. 馬体重を入れる行には馬番が必要(馬名と馬番の両方で照合するため)。
- CSV の列: 馬名(必須)、枠・馬番・騎手(任意)、馬体重(任意。"466(-2)" または 数値)、増減(任意)。馬名で entries の馬と対応付ける。
- 馬体重が空の馬は、--bwlast のとき前走の馬体重で埋め、増減は 0 とする(仮定)。--bwlast が無ければ欠損のまま。
- 騎手名は data/runs_2yo.csv の騎手名(空白を除く)から騎手ID に対応付ける。対応が無い騎手は ID 空欄(騎手の特徴量は欠損)。
"""
import os, sys, re, json
import pandas as pd
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
name, src = sys.argv[1], sys.argv[2]
bwlast = '--bwlast' in sys.argv
E = json.load(open(R + f'data/entries_{name}.json', encoding='utf-8'))
u = pd.read_csv(src, dtype=str).fillna('')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import fill_ids
r = fill_ids(pd.read_csv(R + 'data/runs_2yo.csv', low_memory=False, dtype={'horse_id': str, '騎手ID': str, '調教師ID': str}))
norm = lambda s: re.sub(r'\s+', '', str(s))
jk = r.sort_values('日付').assign(k=r['騎手'].map(norm)).groupby('k')['騎手ID'].last()
last = r.sort_values('日付').groupby('horse_id').tail(1).set_index('horse_id')
by = {h['馬名']: h for h in E['出走馬']}
# --- 入力の検査(全頭照合) ---
def argval(flag):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else None
scratch = set(filter(None, (argval('--scratch') or '').split(',')))
ref_path = argval('--ref')
if ref_path:
    rf = pd.read_csv(ref_path, dtype=str).fillna('')
    ref = {x['馬名']: int(float(x['馬番'])) for _, x in rf.iterrows() if x['馬番'] != ''}
    ref_names = set(rf['馬名'])
    ref_src = ref_path
elif E.get('馬番確定'):
    ref = {h['馬名']: int(h['馬番']) for h in E['出走馬']}; ref_names = set(ref); ref_src = 'entries(馬番確定)'
else:
    ref = {}; ref_names = set(by); ref_src = 'entries(馬番未確定、馬名のみ照合)'
ref_names -= scratch
errs = []
if u['馬名'].duplicated().any():
    errs.append(f"入力の馬名が重複: {sorted(u.loc[u['馬名'].duplicated(), '馬名'])}")
um = u['馬番'] if '馬番' in u else pd.Series([''] * len(u))
if um[um != ''].duplicated().any():
    errs.append(f"入力の馬番が重複: {sorted(um[um != ''][um[um != ''].duplicated()])}")
if set(u['馬名']) - set(by):
    errs.append(f"entries に無い馬: {sorted(set(u['馬名']) - set(by))}")
if ref_names - set(u['馬名']):
    errs.append(f"入力に無い馬(基準 {ref_src} にはいる): {sorted(ref_names - set(u['馬名']))}")
if set(u['馬名']) - ref_names:
    errs.append(f"入力の余分な馬(基準 {ref_src} にいない、または --scratch 指定): {sorted(set(u['馬名']) - ref_names)}")
for _, x in u.iterrows():
    n = str(x.get('馬番', '')).strip()
    if x.get('馬体重', '') and not n:
        errs.append(f"{x['馬名']}: 馬体重があるのに馬番が空")
    if n and x['馬名'] in ref and int(float(n)) != ref[x['馬名']]:
        errs.append(f"{x['馬名']}: 入力の馬番 {int(float(n))} ≠ 基準の馬番 {ref[x['馬名']]}")
if errs:
    print('入力の検査で不一致(何も書き換えていない):'); print('\n'.join('  - ' + e for e in errs))
    sys.exit(1)
print(f'入力の検査: 全{len(u)}頭の馬名・馬番が基準({ref_src})と一致')
hs = []
for i, x in u.iterrows():
    h = dict(by[x['馬名']])
    if x.get('馬番', ''): h['馬番'] = int(float(x['馬番']))
    if x.get('枠', ''): h['枠'] = int(float(x['枠']))
    if x.get('騎手', ''):
        h['騎手'] = x['騎手']; h['騎手ID'] = str(jk[norm(x['騎手'])]) if norm(x['騎手']) in jk.index else ''
        h['騎手_由来'] = '出馬表'  # 朝日杯 2026 で追加: build_entries.py の 前走の騎手(仮定) が残らないようにする(12/17 の表示誤りの修正)
    bw, dbw = None, None
    m = re.match(r'\s*(\d+)\s*(?:\(([+-]?\d+)\))?', x.get('馬体重', ''))
    if m:
        bw = int(m.group(1)); dbw = int(m.group(2)) if m.group(2) else None
    if x.get('増減', '') not in ('', None):
        dbw = int(float(x['増減']))
    h['馬体重_由来'] = '出馬表'
    if bw is None:
        if bwlast:
            bw = int(last.loc[h['horse_id'], '馬体重']); dbw = 0; h['馬体重_由来'] = '前走の値(増減0と仮定)'
        else:
            h['馬体重_由来'] = '欠損'
    h['馬体重'] = bw; h['増減'] = dbw
    hs.append(h)
assert len({h['馬番'] for h in hs}) == len(hs), '馬番が重複'
if all(str(x.get('馬番', '')).strip() for _, x in u.iterrows()):
    E['馬番確定'] = True
E['出走馬'] = sorted(hs, key=lambda h: h['馬番'])
E['注記'] = f"{os.path.basename(src)} で更新(--bwlast={bwlast})。"
json.dump(E, open(R + f'data/entries_{name}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for h in E['出走馬']:
    print(h.get('枠'), h['馬番'], h['馬名'], h.get('騎手'), h['騎手ID'], h['馬体重'], h['増減'], h['馬体重_由来'])
