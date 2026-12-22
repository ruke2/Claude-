"""build_v3 の特徴量を一度 CSV に書いて読み直してから学習すると pred_test.csv と一致するか(丸めの差が原因かの確認)。"""
import sys, io, numpy as np, pandas as pd
WA, AI, PK = sys.argv[1:4]; sys.path.insert(0, AI + '/scripts')
from train_eval import train, FSET
F = FSET['v2ped']
pt = pd.read_csv(WA + '/out/pred_test.csv', dtype={'race_key': str}); pt = pt[pt['model'] == 'regression+v2+ped'].copy(); pt['rk'] = pt['race_key'].str.lstrip('0')
B = pd.read_pickle(PK)
B = B[[c for c in B.columns if c in set(F) | {'race_key', 'horse_id', '馬番', 'date', 'season', 'class', 'y_reg'}]]
buf = io.StringIO(); B.to_csv(buf, index=False); buf.seek(0)
B = pd.read_csv(buf, dtype={'race_key': str, 'horse_id': str}, low_memory=False)
B = B[B['class'] != '新馬'].copy(); B['place'] = B['place'].astype('category')
B = B.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)
tr, te = B[B['season'] <= 2022], B[B['season'].between(2023, 2025)].copy()
m, _ = train(tr, 'regression', rounds=255, feats=F); te['s_new'] = m.predict(te[F], raw_score=True)
te['rk'] = te['race_key'].astype(str).str.lstrip('0'); x = te.merge(pt[['rk', '馬番', 's']], on=['rk', '馬番'])
print('CSV 経由の build_v3: matched', len(x), 'max|diff|', float(np.abs(x['s_new'] - x['s']).max()))
