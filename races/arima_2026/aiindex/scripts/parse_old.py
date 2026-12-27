"""古馬版: 保存した 3歳・3歳以上の平地戦の結果ページ(data/raw/res_*.html.gz)とオッズページを読み、
data/runs_old.csv(1行=1頭1走)を作る。解析の部品は parse_results.py(models/ai_index)と同じで、クラスの判定だけ古馬のクラスに広げる。
python3 -I scripts/parse_old.py
"""
import re, sys, os, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
import parse_results as P
import pandas as pd
from concurrent.futures import ProcessPoolExecutor


def kaku(grade, cls, name):
    g = {'G1': 'G1', 'G2': 'G2', 'G3': 'G3', 'JPN1': 'G1', 'JPN2': 'G2', 'JPN3': 'G3', 'LISTED': 'L', 'NO': '重賞'}.get(grade, grade)
    if g in ('G1', 'G2', 'G3', '重賞', 'L'):
        return g
    s = cls + ' ' + name
    if '新馬' in s:
        return '新馬'
    if '未勝利' in s:
        return '未勝利'
    if re.search(r'1勝クラス|500万', s):
        return '1勝'
    if re.search(r'2勝クラス|1000万', s):
        return '2勝'
    if re.search(r'3勝クラス|1600万', s):
        return '3勝'
    if 'オープン' in s:
        return 'OP'
    return '?'


P.kaku = kaku


def one(p):
    try:
        return P.one(p)
    except Exception as e:
        print('PARSE NG', p, e, flush=True)
        return []


if __name__ == '__main__':
    files = sorted(glob.glob(j.RAW + 'res_*.html.gz'))
    with ProcessPoolExecutor(4) as ex:
        allr = [r for rs in ex.map(one, files, chunksize=20) for r in rs]
    d = pd.DataFrame(allr)
    ng = d['単勝オッズ'] == 'NG'
    print('odds name mismatch rows', int(ng.sum()))
    d.loc[ng, '単勝オッズ'] = ''
    d = d[~d['条件_年齢'].str.contains('2歳') & ~d['条件_年齢'].str.contains('障害') & d['芝ダ'].isin(['芝', 'ダ'])]
    first = ['race_key', '日付', '年', '場', 'R', 'レース名', 'クラス', '芝ダ', '距離', '回り', '内外', '馬場', '頭数', '着順', '枠', '馬番', '馬名', 'horse_id']
    d = d[first + [c for c in d.columns if c not in first]]
    d.to_csv(j.R + 'data/runs_old.csv', index=False, encoding='utf-8-sig')
    print(len(files), 'pages', len(d), 'rows', d.groupby(['年', '芝ダ']).race_key.nunique().unstack().to_dict())
    print(d.groupby('クラス').race_key.nunique().to_dict())
