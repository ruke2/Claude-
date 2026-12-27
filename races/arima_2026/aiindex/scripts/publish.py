"""predict_race.py の出力から、ダッシュボード部向けの公開用 CSV を作る(レース別チャットの依頼 12/14)。
python3 -I scripts/publish.py <entries名> <版タグ>   例: python3 -I scripts/publish.py asahifs2026 1214
→ out/ai_index_<entries名>_<版タグ>.csv
- 列: AI順位・馬番・馬名・AI指数・AI勝率・AI3着内率・押し上げた要因・押し下げた要因(阪神JF と同じ)の後に、仮番・騎手・騎手_由来・馬体重・増減・馬体重_由来・s。
- 馬番: entries の 馬番確定 が False のときは空(入力の馬番は仮の通し番号なので 仮番 に入れる)。
- 既存のファイルは上書きしない(訂正版は版タグに _fixed を付ける)。
- 検算: AI勝率の合計=1、AI3着内率の合計=min(3, 頭数)、AI順位が1..N、馬名の集合が entries と一致。
"""
import os, sys, json
import pandas as pd
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
name, tag = sys.argv[1], sys.argv[2]
out_path = R + f'out/ai_index_{name}_{tag}.csv'
assert not os.path.exists(out_path), f'既にある(上書きしない): {out_path}'
E = json.load(open(R + f'data/entries_{name}.json', encoding='utf-8'))
a = pd.read_csv(R + f'out/ai_index_{name}_regression_v2_ped.csv')
meta = json.load(open(R + f'out/ai_index_{name}_regression_v2_ped_meta.json'))
eh = pd.DataFrame(E['出走馬'])
for c in ['騎手', '騎手_由来', '馬体重', '増減', '馬体重_由来', '枠']:
    if c not in eh:
        eh[c] = ''
eh = eh[['馬名', '馬番', '枠', '騎手', '騎手_由来', '馬体重', '増減', '馬体重_由来']].rename(columns={'馬番': '入力の馬番'})
d = a.drop(columns=['馬番']).merge(eh, on='馬名', how='left', validate='one_to_one')
assert set(d['馬名']) == set(eh['馬名']) and len(d) == len(eh)
if E.get('馬番確定'):
    d['馬番'] = d['入力の馬番'].astype(int); d['仮番'] = ''
else:
    d['馬番'] = ''; d['仮番'] = d['入力の馬番'].astype(int); d['枠'] = ''
d['騎手_由来'] = d['騎手_由来'].fillna('出馬表')
cols = ['AI順位', '馬番', '馬名', 'AI指数', 'AI勝率', 'AI3着内率', '押し上げた要因', '押し下げた要因',
        '枠', '仮番', '騎手', '騎手_由来', '馬体重', '増減', '馬体重_由来', 's']
d = d.sort_values('AI順位')[cols]
n = len(d)
assert abs(d['AI勝率'].sum() - 1) < 1e-9, d['AI勝率'].sum()
assert abs(d['AI3着内率'].sum() - min(3, n)) < 1e-6, d['AI3着内率'].sum()
assert sorted(d['AI順位']) == list(range(1, n + 1))
d.to_csv(out_path, index=False, encoding='utf-8-sig')
print(out_path, n, '頭', 'AI勝率の合計', round(d['AI勝率'].sum(), 9), 'AI3着内率の合計', round(d['AI3着内率'].sum(), 9), meta)
