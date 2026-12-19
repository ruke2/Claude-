"""C0 の再現の不一致の切り分け。A: features.csv(models/ai_index)で学習、B: build_v3 の pkl で学習。どちらも v2ped・255回・2015〜2022年。"""
import sys, numpy as np, pandas as pd
WA, AI, PK = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, AI + '/scripts'); sys.path.insert(0, AI + '/v3')
from train_eval import train, FSET
F = FSET['v2ped']
pt = pd.read_csv(WA + '/out/pred_test.csv', dtype={'race_key': str, 'horse_id': str}); pt = pt[pt['model'] == 'regression+v2+ped'].copy(); pt['rk'] = pt['race_key'].str.lstrip('0')
def prep(f):
    f = f[f['class'] != '新馬'].copy(); f['place'] = f['place'].astype('category')
    return f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)
A = prep(pd.read_csv(WA + '/data/features.csv', dtype={'race_key': str, 'horse_id': str}, low_memory=False))
B = prep(pd.read_pickle(PK)); B['race_key'] = B['race_key'].astype(str); B['horse_id'] = B['horse_id'].astype(str)
print('dtypes differ:', [(c, str(A[c].dtype), str(B[c].dtype)) for c in F if str(A[c].dtype) != str(B[c].dtype)])
print('place categories same:', list(A['place'].cat.categories) == list(B['place'].cat.categories))
for nm, f in [('A features.csv', A), ('B build_v3', B)]:
    tr, te = f[f['season'] <= 2022], f[f['season'].between(2023, 2025)].copy()
    m, _ = train(tr, 'regression', rounds=255, feats=F); te['s_new'] = m.predict(te[F], raw_score=True)
    te['rk'] = te['race_key'].astype(str).str.lstrip('0'); x = te.merge(pt[['rk', '馬番', 's']], on=['rk', '馬番'])
    print(nm, 'train rows', len(tr), 'matched', len(x), 'max|diff|', float(np.abs(x['s_new'] - x['s']).max()))
j = A[A['season'] <= 2025].merge(B[B['season'] <= 2025], on=['race_key', 'horse_id'], suffixes=('_a', '_b'))
print('rows A,B,joined', (A['season'] <= 2025).sum(), (B['season'] <= 2025).sum(), len(j))
for c in F:
    if c == 'place': bad = (j[c + '_a'].astype(str) != j[c + '_b'].astype(str))
    else: bad = ~np.isclose(j[c + '_a'].astype(float), j[c + '_b'].astype(float), equal_nan=True, rtol=0, atol=1e-9)
    if bad.sum(): print('feature diff', c, int(bad.sum()))
