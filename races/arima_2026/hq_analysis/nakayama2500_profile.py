import pandas as pd, numpy as np, re, warnings; warnings.filterwarnings('ignore')
d=pd.read_csv('races/arima_2026/aiindex/data/runs_old.csv.gz',low_memory=False)
d['日付']=pd.to_datetime(d['日付']); d['着']=pd.to_numeric(d['着順'],errors='coerce')
d=d.sort_values(['horse_id','日付'])
def c4(s):
    p=str(s).split('-'); 
    try: return int(p[-1])
    except: return np.nan
d['c4']=d['通過'].map(c4)
d['ag']=pd.to_numeric(d['上がり3F'],errors='coerce')
d['agrk']=d.groupby('race_key')['ag'].rank(method='min')
d['c4pct']=d['c4']/d['頭数']
d['top3']=(d['着']<=3).astype(int)
nk=d[(d['場']=='中山')&(d['芝ダ']=='芝')&(d['距離']==2500)&d['着'].notna()].copy()
def rate(g): return f"{g.top3.sum()}/{len(g)} ({g.top3.mean():.3f})"
print("== 中山芝2500 全122R: 枠別3着内率")
for w,g in nk.groupby('枠'): print(w, rate(g))
nk['pos']=pd.cut(nk.c4pct,[0,0.2,0.4,0.6,0.8,1.01],labels=['先頭~2割','2~4割','4~6割','6~8割','後方2割'])
print("== 4角位置(頭数比)別"); 
for w,g in nk.groupby('pos'): print(w, rate(g))
print("== 上がり順位別")
nk['agb']=pd.cut(nk.agrk,[0,1,3,5,99],labels=['1位','2-3位','4-5位','6位以下'])
for w,g in nk.groupby('agb'): print(w, rate(g))
# pace: first 3 laps vs last 3 laps
def pace(l):
    try:
        x=[float(v) for v in str(l).split('-')]; return sum(x[:3])-sum(x[-3:])
    except: return np.nan
r=nk.groupby('race_key').first(); r['pace']=r['ラップ'].map(pace)
print("== 前半3F-後半3F: 全体", r.pace.describe()[['count','mean','50%','min','max']].round(2).to_dict())
print("   G1/G2", r[r['クラス'].isin(['G1','G2'])].pace.describe()[['count','mean','50%']].round(2).to_dict())
# horses with prior 中山芝2500 / 中山芝 experience
d['prev_nk2500']=d.groupby('horse_id').cumcount()  # placeholder
def pace2(row):
    try: x=[float(v) for v in str(row['ラップ']).split('-')]
    except: return np.nan
    if row['距離']%200==100: x=x[1:]
    return sum(x[:3])-sum(x[-3:])
r['pace']=r.apply(pace2,axis=1)
print("== 前半3F-後半3F(100m端数を除く): 全体", r.pace.describe()[['count','mean','50%','min','max']].round(2).to_dict())
print("   G1/G2", r[r['クラス'].isin(['G1','G2'])].pace.describe()[['count','mean','50%','min','max']].round(2).to_dict())
# experience features inside 中山芝2500 races (from 2017 to ensure history)
g=d.groupby('horse_id')
d['nak_turf']=((d['場']=='中山')&(d['芝ダ']=='芝')).astype(int)
d['nak_turf_top3']=d['nak_turf']*d['top3']
d['long']=((d['芝ダ']=='芝')&(d['距離']>=2400)).astype(int)
d['long_top3']=d['long']*d['top3']
for c in ['nak_turf','nak_turf_top3','long','long_top3']:
    d['p_'+c]=g[c].cumsum()-d[c]
nk2=d[(d['場']=='中山')&(d['芝ダ']=='芝')&(d['距離']==2500)&d['着'].notna()&(d['年']>=2017)]
print("== 中山芝2500(2017-): 過去の中山芝3着内の有無")
for k,gg in nk2.groupby(nk2.p_nak_turf_top3>0): print('あり' if k else 'なし', rate(gg))
print("== 過去の芝2400m以上3着内の有無")
for k,gg in nk2.groupby(nk2.p_long_top3>0): print('あり' if k else 'なし', rate(gg))
d['prev_name']=g['レース名'].shift(1); d['prev_fin']=g['着'].shift(1); d['prev_cls']=g['クラス'].shift(1)
d['prev_date']=g['日付'].shift(1); d['intv']=(d['日付']-d['prev_date']).dt.days
d['g1win']=((d['クラス']=='G1')&(d['着']==1)).astype(int); d['p_g1win']=g['g1win'].cumsum()-d['g1win']
d['g1t3']=((d['クラス']=='G1')&(d['着']<=3)).astype(int); d['p_g1t3']=g['g1t3'].cumsum()-d['g1t3']
d['age']=d['性齢'].str.extract(r'(\d+)').astype(float); d['sex']=d['性齢'].str[0]
ar=d[d['レース名'].str.contains('有馬記念',na=False)&d['着'].notna()].copy()
print("\n== 有馬記念 2015-2025 勝ち馬")
w=ar[ar['着']==1].sort_values('年')
print(w[['年','馬名','性齢','人気','prev_name','prev_fin','intv','c4','頭数','agrk','p_g1win']].to_string(index=False))
print("== 3着内 vs 4着以下")
ar['grp']=np.where(ar.top3==1,'3着内','4着以下')
def pp(col,bins,labels):
    ar['b']=pd.cut(ar[col],bins,labels=labels)
    print('--',col); print(pd.crosstab(ar['b'],ar['grp']).assign(率=lambda x:(x['3着内']/(x.sum(1))).round(3)))
pp('age',[0,3,4,5,6,99],['3歳','4歳','5歳','6歳','7歳以上'])
pp('prev_fin',[0,1,3,5,9,99],['1着','2-3着','4-5着','6-9着','10着以下'])
pp('intv',[0,35,56,70,120,999],['~35日(JC組等)','36-56日','57-70日(菊等)','71-120日','121日以上'])
pp('p_g1win',[-1,0,1,99],['G1勝ちなし','1勝','2勝以上'])
pp('p_g1t3',[-1,0,2,99],['G1 3着内なし','1-2回','3回以上'])
ar['c4p']=ar.c4/ar['頭数']; pp('c4p',[0,0.2,0.4,0.6,0.8,1.01],['先頭~2割','2~4割','4~6割','6~8割','後方2割'])
pp('agrk',[0,1,3,5,99],['上がり1位','2-3位','4-5位','6位以下'])
pp('p_nak_turf_top3',[-1,0,99],['中山芝3着内なし','あり'])
ar['pv']=ar.prev_name.fillna('').str.replace('サラ系','')
key=['ジャパンカップ','天皇賞','菊花賞','エリザベス','アルゼンチン','凱旋門','京都大賞典','オールカマー','金鯱','チャレンジ','ステイヤーズ']
ar['pvk']=ar.pv.map(lambda s: next((k for k in key if k in s),'その他'))
print(pd.crosstab(ar.pvk,ar.grp).assign(率=lambda x:(x['3着内']/x.sum(1)).round(3)))
print('sex'); print(pd.crosstab(ar.sex,ar.grp))
