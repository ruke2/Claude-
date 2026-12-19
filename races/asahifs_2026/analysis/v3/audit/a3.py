import sys, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
AI, OUTD, PT = sys.argv[1:4]
sys.path.insert(0, AI + '/scripts')
from train_eval import rank_metrics
f = pd.read_pickle(OUTD + '/f.pkl')
f = f[(f['class'] != '新馬') & f['season'].between(2023, 2025)].copy()
f['odds'] = pd.to_numeric(f['単勝オッズ'], errors='coerce')
f = f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)
ho = f.groupby('race_key')['odds'].transform(lambda x: x.notna().all()).values
x = f[(f['turf'] == 1).values & ho].copy(); x['rk'] = x['race_key'].astype(str).str.lstrip('0')
pt = pd.read_csv(PT, dtype={'race_key': str}); pt = pt[pt['model'] == 'regression+v2+ped']; pt['rk'] = pt['race_key'].str.lstrip('0')
j = x.merge(pt[['rk', '馬番', 's']], on=['rk', '馬番'], how='left')
print('rows', len(x), 'matched', j['s'].notna().sum(), 'races', j['race_key'].nunique(), 'pred_test Spearman', rank_metrics(j, 's')['Spearman'])
