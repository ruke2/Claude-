"""阪神JF などの出走表(JRA 出馬表から作った CSV)で data/entries_<名>.json を更新する(README 9章)。
python3 -I scripts/update_entries.py <名> <出馬表CSV> [--bwlast]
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
assert set(u['馬名']) <= set(by), f"entries に無い馬: {set(u['馬名']) - set(by)}"
hs = []
for i, x in u.iterrows():
    h = dict(by[x['馬名']])
    if x.get('馬番', ''): h['馬番'] = int(float(x['馬番']))
    if x.get('枠', ''): h['枠'] = int(float(x['枠']))
    if x.get('騎手', ''):
        h['騎手'] = x['騎手']; h['騎手ID'] = str(jk[norm(x['騎手'])]) if norm(x['騎手']) in jk.index else ''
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
E['出走馬'] = sorted(hs, key=lambda h: h['馬番'])
E['注記'] = f"{os.path.basename(src)} で更新(--bwlast={bwlast})。"
json.dump(E, open(R + f'data/entries_{name}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for h in E['出走馬']:
    print(h.get('枠'), h['馬番'], h['馬名'], h.get('騎手'), h['騎手ID'], h['馬体重'], h['増減'], h['馬体重_由来'])
