# 有馬記念 2026: AI 指数(1224w、C4)と前日オッズの比較。AI CSV は aiindex 036cd75 の out/ai_index_arima2026_1224w.csv の写し。races/arima_2026 で実行。
import pandas as pd, json, numpy as np
from scipy.stats import spearmanr
ai=pd.read_csv('/tmp/claude-0/s/745510218876/scratchpad/ai1224w.csv',encoding='utf-8-sig')
od=pd.read_csv('data/odds_1226_real.csv',encoding='utf-8-sig')
cb=json.load(open('data/odds_1226_combo.json'))
m=ai[['馬番','馬名','AI順位','AI指数','AI勝率','AI3着内率']].merge(od[['馬番','馬名','単勝オッズ','人気','複勝下限','複勝上限']],on='馬番',suffixes=('','_o'))
assert (m['馬名']==m['馬名_o']).all() and len(m)==16
inv=1/m['単勝オッズ']; m['単勝シェア']=inv/inv.sum()
for typ in ['馬連','ワイド']:
    d=cb['odds'][typ]; s={i:0.0 for i in m['馬番']}
    tot=0
    for k,v in d.items():
        o=float(v[0]); a,b=int(k[:2]),int(k[2:4]); s[a]+=1/o; s[b]+=1/o; tot+=1/o
    m[typ+'シェア']=m['馬番'].map(lambda i:s[i]/(2*tot))
m['単勝/馬連']=m['単勝シェア']/m['馬連シェア']
rho=spearmanr(m['AI順位'],m['人気']).correlation
x=m[m['馬名']!='ゴリアット']; rho2=spearmanr(x['AI順位'],x['人気']).correlation
top8=set(m.nsmallest(8,'AI順位')['馬名'])&set(m.nsmallest(8,'人気')['馬名'])
m['差(人気−AI)']=m['人気']-m['AI順位']
print(m.sort_values('人気')[['馬番','馬名','人気','単勝オッズ','AI順位','AI指数','差(人気−AI)','単勝シェア','馬連シェア','ワイドシェア','単勝/馬連','AI勝率']].round(3).to_string(index=False))
print('Spearman 全16',round(rho,4),'ゴリアット除く15',round(rho2,4))
print('上位8一致',len(top8),sorted(top8))
print('単勝シェア合計',round(m['単勝シェア'].sum(),6),'AI勝率合計',round(m['AI勝率'].sum(),6),'馬連シェア合計',round(m['馬連シェア'].sum(),6))
m.to_csv('out/ai_vs_odds_arima2026_1226.csv',index=False,encoding='utf-8-sig')
