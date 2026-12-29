"""AIモデル部の印のモデルの判定(models/ai_index README 13.4)を、同じ乱数列で計算し直す(分析部 README 10章 依頼2)。
python3 -I scripts/recheck_marks.py --marks <AIモデル部の out/marks/ のレース単位の M5 の CSV> --cand <選んだ候補> [--base A0]
入力の CSV: 列 year, race_key, 候補ごとの M5(列名は候補名)。AIモデル部の出力の形に合わせて、読み込みだけ直す。
"""
import argparse, json
import numpy as np, pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument('--marks', required=True); ap.add_argument('--cand', required=True); ap.add_argument('--base', default='A0')
ap.add_argument('--years', default='2023-2025')
a = ap.parse_args()
y0, y1 = [int(x) for x in a.years.split('-')]
d = pd.read_csv(a.marks, dtype={'race_key': str})
d = d[d['year'].between(y0, y1)].sort_values('race_key', key=lambda s: s.astype(str)).reset_index(drop=True)  # race_key の文字列の昇順
dr = (d[a.cand] - d[a.base]).values
n = len(dr); rng = np.random.default_rng(0)
means = np.array([dr[rng.integers(0, n, n)].mean() for _ in range(2000)])
res = {'races': n, f'M5 {a.cand}': float(d[a.cand].mean()), f'M5 {a.base}': float(d[a.base].mean()), '差の平均': float(dr.mean()),
       '改善する割合': float((means > 0).mean()), '95%区間': [float(x) for x in np.percentile(means, [2.5, 97.5])],
       '年ごとの差': {int(k): float(v) for k, v in (d[a.cand] - d[a.base]).groupby(d['year']).mean().items()}}
print(json.dumps(res, ensure_ascii=False, indent=1))
