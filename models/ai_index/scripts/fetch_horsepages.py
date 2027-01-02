"""古馬版の対象馬の JRA 馬ページを取る(README 17章、海外の走)。python3 -I scripts/fetch_horsepages.py
- 未取得の馬: data/raw/horse_<id>.html.gz(血統の取得と同じ名前。既にあれば取らない)
- 2026-09-01 以降に出走した取得済みの馬: 取り直して data/raw/horse2_<id>.html.gz(古い控えは残す)
1.2秒間隔(jra_get)。順番は最後の出走日が新しい馬から。
"""
import os, sys, glob, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
import jra_get as j
r = pd.read_csv('/home/user/Claude-/races/arima_2026/aiindex/data/runs_old.csv.gz', dtype={'horse_id': str}, usecols=['horse_id', '日付', '馬href'], low_memory=False)
last = r.sort_values('日付').groupby('horse_id').agg(d=('日付', 'last'), href=('馬href', 'last'))
cached = {os.path.basename(f)[6:-8] for f in glob.glob(j.RAW + 'horse_*.html.gz')}
new = last[~last.index.isin(cached)].sort_values('d', ascending=False)
ref = last[last.index.isin(cached) & (last['d'] >= '2026-09-01')].sort_values('d', ascending=False)
print('new', len(new), 'refetch', len(ref), flush=True)
n = ng = 0
for kind, df in [('refetch', ref), ('new', new)]:
    for hid, x in df.iterrows():
        if not isinstance(x['href'], str) or not x['href']:
            continue
        name = f'horse2_{hid}.html' if kind == 'refetch' else f'horse_{hid}.html'
        try:
            j.get('https://www.jra.go.jp' + x['href'], name)
        except j.FetchError as e:
            ng += 1; print('NG', hid, e, flush=True)
        n += 1
        if n % 500 == 0:
            print(kind, n, 'NG', ng, time.strftime('%H:%M'), flush=True)
print('HORSEPAGES_DONE', n, 'NG', ng, flush=True)
