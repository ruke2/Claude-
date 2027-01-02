"""17.3 同値の点検: 海外の走 0 件で作り直した D1 の特徴量が、今の C4 の特徴量(features_old.pkl)と全行で一致するか。"""
import sys, time
sys.path.insert(0, '/home/user/Claude-/races/arima_2026/aiindex/scripts'); sys.path.insert(1, '/home/user/Claude-/models/ai_index/scripts')
import numpy as np, pandas as pd
import features as F
from d1feats import apply_d1, REDO, REDO_REL
t0 = time.time()
feat = pd.read_pickle('/home/user/Claude-/races/arima_2026/aiindex/data/features_old.pkl')
pr = F.per_run(F.load_runs())
new = apply_d1(feat, pr, None)
a = feat.set_index(['race_key', 'horse_id']); b = new.set_index(['race_key', 'horse_id']).loc[a.index]
bad = {}
for c in REDO + REDO_REL:
    x, y = a[c].astype(float).values, b[c].astype(float).values
    m = int((~np.isclose(x, y, equal_nan=True, rtol=0, atol=1e-9)).sum())
    bad[c] = m
print('rows', len(a), 'mismatch total', sum(bad.values()), {k: v for k, v in bad.items() if v}, round(time.time() - t0), 's')
