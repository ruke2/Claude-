"""有馬記念 2026 の出走馬の戦績の事実表(README 3章、短評の材料。K-38)。JRA の結果ページ(runs_2yo.csv・runs_old.csv)だけから作る。
python3 -I scripts/facts_arima.py <タグ>  入力 data/entries_arima2026_<タグ>.json
出力: out/facts_arima2026_runs.csv(各馬の JRA の全走: 日付・レース・格・距離・馬場・着順/頭数・人気は載せない・通過・上がり3F(順位)・
      前半3F・後半3F・前半−後半・勝ち馬(負けたとき)/2着馬(勝ったとき)とタイム差・出典URL)
      out/facts_arima2026_summary.csv(各馬の通算・重賞成績・芝2200m以上・中山・前傾ラップ(前半−後半<0)での成績・直近の休み明け など)
人気・オッズは短評の材料に含めない(AI 指数と同じくオッズを使わない方針)。海外・地方の走は JRA の結果ページに無いので含まれない。
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from features import load_runs, per_run, R

tag = sys.argv[1]
E = json.load(open(R + f'data/entries_arima2026_{tag}.json', encoding='utf-8'))
ids = [h['horse_id'] for h in E['出走馬']]
runs = load_runs()
runs = runs[runs['日付'] < E['日付']]
d = per_run(runs)
# 前半3F・後半3F(per_run の pace と同じ計算: 600m 通過までを按分、後半は最後の3区間)
def f3l3(lap, dist):
    try:
        v = [float(x) for x in str(lap).split('-')]
    except ValueError:
        return np.nan, np.nan
    if len(v) < 4:
        return np.nan, np.nan
    seg = [dist - 200 * (len(v) - 1)] + [200] * (len(v) - 1)
    cd, ct = 0, 0.0
    for L, t in zip(seg, v):
        if cd + L >= 600:
            return round(ct + t * (600 - cd) / L, 1), round(sum(v[-3:]), 1)
        cd += L; ct += t
    return np.nan, np.nan
rr = d.drop_duplicates('race_key').set_index('race_key')
fl = {k: f3l3(a, b) for k, a, b in zip(rr.index, rr['ラップ'], rr['距離'])}
d['前半3F'] = d['race_key'].map(lambda k: fl[k][0]); d['後半3F'] = d['race_key'].map(lambda k: fl[k][1])
d['前半−後半'] = (d['前半3F'] - d['後半3F']).round(1)
d['上がり順位'] = d.groupby('race_key')['agari'].rank(method='min')
w1 = d[d['fin'] == 1].drop_duplicates('race_key').set_index('race_key')
w2 = d[d['fin'] == 2].drop_duplicates('race_key').set_index('race_key')
me = d[d['horse_id'].isin(ids)].sort_values(['horse_id', 'date']).copy()
me['相手'] = [(f"2着 {w2.loc[k, '馬名']}" if k in w2.index else '') if f == 1 else (f"1着 {w1.loc[k, '馬名']}" if k in w1.index else '')
            for k, f in zip(me['race_key'], me['fin'])]
me['タイム差'] = np.where(me['fin'] == 1, -me['winmargin'], me['tdiff']).round(1)
me['出典URL'] = 'https://www.jra.go.jp' + me['馬href'].astype(str).str.replace('accessU', 'accessU')
cols = ['馬名', '日付', '場', 'レース名', 'クラス', '芝ダ', '距離', '馬場', '着順', 'n', '騎手', '斤量', '通過', '上がり3F', '上がり順位',
        '前半3F', '後半3F', '前半−後半', '相手', 'タイム差', 'race_key']
out = me[cols].rename(columns={'n': '頭数', 'タイム差': 'タイム差(秒、勝ちは2着との差を負で)'})
out.to_csv(R + 'out/facts_arima2026_runs.csv', index=False, encoding='utf-8-sig')
S = []
for h in E['出走馬']:
    x = me[me['horse_id'] == h['horse_id']]
    t = x[x['芝ダ'] == '芝']
    gr = x[x['clv'] >= 4]
    lg = t[t['距離'] >= 2200]
    nk = x[(x['場'] == '中山') & (x['芝ダ'] == '芝')]
    fr = t[t['前半−後半'] < 0]
    rec = lambda z: f"{int((z['fin'] == 1).sum())}-{int((z['fin'] == 2).sum())}-{int((z['fin'] == 3).sum())}-{int(len(z) - (z['fin'] <= 3).sum())}"
    last = x.iloc[-1] if len(x) else None
    S.append({'馬名': h['馬名'], 'JRA通算': rec(x), '芝': rec(t), '重賞': rec(gr),
              '重賞の勝ち': ' / '.join(f"{r['日付'][:4]} {r['レース名']}" for _, r in gr[gr['fin'] == 1].iterrows()),
              'G1の3着内': ' / '.join(f"{r['日付'][:4]} {r['レース名']} {int(r['fin'])}着" for _, r in x[(x['clv'] >= 6) & (x['fin'] <= 3)].iterrows()),
              '芝2200以上': rec(lg), '中山芝': rec(nk), '有馬記念': ' / '.join(f"{r['日付'][:4]} {r['着順']}着" for _, r in x[x['レース名'].astype(str).str.contains('有馬記念')].iterrows()),
              '前傾ラップ(前半−後半<0)の芝': rec(fr), '前傾ラップでの最高着順': int(fr['fin'].min()) if len(fr) and fr['fin'].notna().any() else None,
              '芝の前半−後半の平均': round(t['前半−後半'].mean(), 2) if len(t) else None,
              '近3走の通過(4角)': ' / '.join(str(v).split('-')[-1] for v in x['通過'].tail(3)),
              '近3走の上がり順位': ' / '.join(str(int(v)) if v == v else '-' for v in x['上がり順位'].tail(3)),
              '前走': f"{last['日付']} {last['レース名']} {last['芝ダ']}{last['距離']} {last['着順']}着/{int(last['n'])}頭 {last['相手']}" if last is not None else '',
              '前走からの間隔(日)': (pd.Timestamp(E['日付']) - last['date']).days if last is not None else None,
              '注記': 'JRA の走のみ(海外・地方の走は含まない)'})
pd.DataFrame(S).to_csv(R + 'out/facts_arima2026_summary.csv', index=False, encoding='utf-8-sig')
pd.set_option('display.width', 300); pd.set_option('display.max_colwidth', 60)
print(pd.DataFrame(S).to_string(index=False))
