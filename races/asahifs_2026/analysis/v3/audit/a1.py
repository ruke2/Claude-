"""監査用: (1) 切り詰め点検の40レースでの v3 特徴量の非欠損・非0の行数 (2) CSV 往復(1e-16 の丸め)で C0・V3-L の 2023-2025 芝 Spearman がどれだけ動くか"""
import sys, io, os, json, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
AI = sys.argv[1]; OUTD = sys.argv[2]
sys.path.insert(0, AI + '/v3'); sys.path.insert(0, AI + '/scripts')
from features import load_runs, load_ped
from features_v3 import build_v3, FSET3, FEATS_L, FEATS_P, FEATS_W
from train_eval import train
from scipy.stats import spearmanr
PK = OUTD + '/f.pkl'
if os.path.exists(PK): full = pd.read_pickle(PK)
else: full = build_v3(load_runs(), load_ped()); full.to_pickle(PK)
# (1) 切り詰め点検と同じ抽出
base = full[(full['season'].between(2023, 2025)) & (full['class'] != '新馬')].drop_duplicates('race_key')
rng = np.random.default_rng(0)
op = np.sort(base.loc[base['clv'] >= 3, 'race_key'].unique()); p1 = rng.choice(op, 10, replace=False)
rest = np.sort(np.setdiff1d(base['race_key'].unique(), p1)); p2 = rng.choice(rest, 30, replace=False)
sub = full[full['race_key'].isin(np.concatenate([p1, p2]))]
cov = {c: {'nonnan': int(sub[c].notna().sum()), 'nonzero': int((sub[c].fillna(0) != 0).sum())} for c in FEATS_L + FEATS_P + FEATS_W}
print('leak rows', len(sub)); print(pd.DataFrame(cov).T.to_string())
# (2) CSV 往復の影響
def prep(f):
    f = f[f['class'] != '新馬'].copy(); f['place'] = f['place'].astype('category')
    f['odds'] = pd.to_numeric(f['単勝オッズ'], errors='coerce')
    return f.sort_values(['date', 'race_key', '馬番']).reset_index(drop=True)
cols = sorted(set(FSET3['V3-all']) | {'race_key', 'horse_id', '馬番', 'date', 'season', 'class', 'y_reg', 'turf', 'fin', '単勝オッズ', 'clv'})
A = prep(full[cols])
buf = io.StringIO(); full[cols].to_csv(buf, index=False); buf.seek(0)
Bc = pd.read_csv(buf, dtype={'race_key': str, 'horse_id': str}, low_memory=False); Bc['date'] = pd.to_datetime(Bc['date'])
Bc = prep(Bc)
print('same order', (A['race_key'].astype(str).values == Bc['race_key'].values).all())
def sp(f, feats, it):
    tr, te = f[f['season'] <= 2022], f[f['season'].between(2023, 2025)]
    ho = te.groupby('race_key')['odds'].transform(lambda x: x.notna().all()).values
    m, _ = train(tr, 'regression', rounds=it, feats=feats); s = m.predict(te[feats], raw_score=True)
    x = te.assign(s=s)[(te['turf'] == 1).values & ho]
    r = [spearmanr(g['s'], -g['fin'].fillna(len(g)).values).statistic for _, g in x.groupby('race_key') if len(g) > 2]
    return float(np.nanmean(r)), s
res = {}
for c, it in [('C0', 209), ('V3-L', 251)]:
    a, sa = sp(A, FSET3[c], it); b, sb = sp(Bc, FSET3[c], it)
    res[c] = {'mem': a, 'csv': b, 'diff': b - a, 'max_abs_s': float(np.abs(sa - sb).max())}
    print(c, res[c], flush=True)
json.dump({'coverage': cov, 'csv_roundtrip': res}, open(OUTD + '/a1.json', 'w'), ensure_ascii=False, indent=1)
