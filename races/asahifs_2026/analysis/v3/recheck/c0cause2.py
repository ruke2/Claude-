import sys, numpy as np, pandas as pd
WA, AI, PK = sys.argv[1:4]; sys.path.insert(0, AI + '/scripts')
from train_eval import train, FSET
F = FSET['v2ped']
pt = pd.read_csv(WA + '/out/pred_test.csv', dtype={'race_key': str}); pt = pt[pt['model'] == 'regression+v2+ped'].copy(); pt['rk'] = pt['race_key'].str.lstrip('0')
A = pd.read_csv(WA + '/data/features.csv', dtype={'race_key': str, 'horse_id': str}, low_memory=False, usecols=['race_key', '馬番', 'date'])
B0 = pd.read_pickle(PK); print('B race_key dtype', B0['race_key'].dtype, B0['race_key'].iloc[:2].tolist(), 'A', A['race_key'].iloc[:2].tolist())
def run(B, nm):
    B = B[B['class'] != '新馬'].copy(); B['place'] = B['place'].astype('category')
    B = B.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)
    tr, te = B[B['season'] <= 2022], B[B['season'].between(2023, 2025)].copy()
    m, _ = train(tr, 'regression', rounds=255, feats=F); te['s_new'] = m.predict(te[F], raw_score=True)
    te['rk'] = te['race_key'].astype(str).str.lstrip('0'); x = te.merge(pt[['rk', '馬番', 's']], on=['rk', '馬番'])
    print(nm, 'matched', len(x), 'max|diff|', float(np.abs(x['s_new'] - x['s']).max()))
B1 = B0.copy(); B1['month'] = B1['month'].astype('int64'); run(B1, 'month int64 のみ')
B2 = B0.copy(); B2['race_key'] = B2['race_key'].astype(str).str.zfill(20); run(B2, 'race_key を20桁ゼロ埋め(features.csv と同じ並び)')
B3 = B2.copy(); B3['month'] = B3['month'].astype('int64'); run(B3, '両方')
