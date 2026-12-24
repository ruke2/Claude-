import pandas as pd, numpy as np, json, warnings; warnings.filterwarnings('ignore')
B='/tmp/claude-0/-home-user-Claude-/fd1b2c7e-3fa1-5653-9fdf-7c7090f636e9/scratchpad/ai/races/arima_2026/aiindex/'
d=pd.read_csv(B+'data/runs_old.csv.gz',low_memory=False,dtype={'horse_id':str})
p=pd.read_csv(B+'data/pedigree.csv',dtype={'horse_id':str})
d=d.merge(p[['horse_id','父','母父']],on='horse_id',how='left')
d['着']=pd.to_numeric(d['着順'],errors='coerce'); d=d[d['着'].notna()&(d['芝ダ']=='芝')]
d['t3']=(d['着']<=3)
print('血統の付いた芝の行の割合', d['父'].notna().mean().round(3))
u=pd.read_csv(B+'data/umaban_1224w.csv',dtype=str); print(u.columns.tolist())
hi=d[d['クラス'].isin(['3勝','OP','L','G3','G2','G1'])]
cond={'中山芝2200+':(hi['場']=='中山')&(hi['距離']>=2200),'芝2400+':hi['距離']>=2400,'芝全体(3勝以上)':hi['距離']>0}
def st(col,name):
    out=[]
    for k,m in cond.items():
        g=hi[m&(hi[col]==name)]; out.append(f"{k} {int(g.t3.sum())}/{len(g)}" + (f"({g.t3.mean():.2f})" if len(g)>=20 else "(少)"))
    return ' / '.join(out)
base={k:hi[m].t3.mean().round(3) for k,m in cond.items()}; print('全体平均',base)
for _,r in u.iterrows():
    print(f"{r['馬番']} {r['馬名']} 父{r['父']}: {st('父',r['父'])}\n     母父{r['母父']}: {st('母父',r['母父'])}")
