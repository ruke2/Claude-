"""参考計算用: 指定した馬番を AI指数CSV・結果CSV・時点オッズCSV から除き、AI勝率を残りで合計1に正規化し、AI3着内率を Harville で計算し直す。
有馬記念 2026 では、戦績データが無い外国馬(ゴリアット、AI指数担当 17813f5 の 評価 列に 数値は参考にならない)を除いた値を参考に出すために使う。
主の結果は除かない全頭の値とし、これは参考として並べる。着順は残りの馬で詰めず元のまま使う(順位相関・3着内は元の着順で数える)。
python3 -I scripts/exclude_horse.py --umaban 16 --index in.csv --result res.csv --odds odds.csv --outdir input/excl/
"""
import argparse, os
import numpy as np, pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument('--umaban', type=int, nargs='+', required=True)
ap.add_argument('--index', required=True); ap.add_argument('--result', required=True); ap.add_argument('--odds', default=None)
ap.add_argument('--outdir', required=True)
a = ap.parse_args()
os.makedirs(a.outdir, exist_ok=True)


def harville(p):
    n = len(p); q = p.astype(float).copy()
    for j in range(n):
        for k in range(n):
            if k == j: continue
            p2 = p[j] * p[k] / (1 - p[j]); q[k] += p2
            for i in range(n):
                if i in (j, k): continue
                q[i] += p2 * p[i] / (1 - p[j] - p[k])
    return q


rd = lambda f: pd.read_csv(f, encoding='utf-8-sig', dtype={'horse_id': str})
ix = rd(a.index)
assert set(a.umaban) <= set(ix['馬番'].astype(int)), '除く馬番が AI指数CSV に無い'
print('除く馬:', ix.loc[ix['馬番'].isin(a.umaban), ['馬番', '馬名']].to_dict('records'))
ix = ix[~ix['馬番'].isin(a.umaban)].copy()
ix['AI勝率'] = ix['AI勝率'] / ix['AI勝率'].sum()
ix['AI3着内率'] = harville(ix['AI勝率'].values)
ix['AI順位'] = ix['s'].rank(ascending=False, method='first').astype(int)
assert abs(ix['AI勝率'].sum() - 1) < 1e-9 and abs(ix['AI3着内率'].sum() - min(3, len(ix))) < 1e-6
ix.to_csv(os.path.join(a.outdir, os.path.basename(a.index)), index=False, encoding='utf-8-sig')
for f in [a.result, a.odds]:
    if f:
        d = rd(f); d[~d['馬番'].isin(a.umaban)].to_csv(os.path.join(a.outdir, os.path.basename(f)), index=False, encoding='utf-8-sig')
print(f'{len(ix)}頭 → {a.outdir}')
