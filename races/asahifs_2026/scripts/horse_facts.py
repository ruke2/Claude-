"""出走18頭の全戦績の事実表(レース前日までの学習データ runs_2yo.csv、aiindex ブランチ)。前半3F・後半3F はラップの最初と最後の3本の合計(1500m などは1本目が100m のため前半3F は使わない、K-17)。
python3 scripts/horse_facts.py <runs_2yo.csv と entries_asahifs2026.json を置いたフォルダ>(出力 horse_facts.csv も同じフォルダ)"""
import pandas as pd,json,re,sys
S=sys.argv[1]
r=pd.read_csv(f'{S}/runs.csv',dtype={'horse_id':str},low_memory=False)
e=json.load(open(f'{S}/entries.json'))['出走馬']
r=r[r['日付']<'2026-12-20']
def lap(l):
    try:
        x=[float(v) for v in str(l).split('-')]; return round(sum(x[:3]),1),round(sum(x[-3:]),1)
    except: return None,None
rows=[]
for h in e:
    m=r[r.horse_id==h['horse_id']].sort_values('日付')
    for _,x in m.iterrows():
        f,b=lap(x['ラップ'])
        g=r[r.race_key==x['race_key']]
        up=pd.to_numeric(g['上がり3F'],errors='coerce'); u=pd.to_numeric(pd.Series([x['上がり3F']]),errors='coerce')[0]
        uprank=int((up<u).sum()+1) if pd.notna(u) else None
        # 相手のその後(このレースより後、12/19 までの出走)
        later=r[(r.horse_id.isin(g.horse_id))&(r.horse_id!=h['horse_id'])&(r['日付']>x['日付'])]
        wins=later[pd.to_numeric(later['着順'],errors='coerce')==1]
        nw=wins.horse_id.nunique(); gw=wins[wins['クラス'].astype(str).str.contains('G')].レース名.unique().tolist()
        rows.append(dict(馬番=h['馬番'],馬名=h['馬名'],日付=x['日付'],場=x['場'],レース名=x['レース名'],クラス=x['クラス'],芝ダ=x['芝ダ'],距離=x['距離'],内外=x['内外'],馬場=x['馬場'],頭数=x['頭数'],枠=x['枠'],馬番_当時=x['馬番'],着順=x['着順'],着差=x['着差'],タイム=x['タイム'],前半3F=f,後半3F=b,通過=x['通過'],上がり3F=x['上がり3F'],上がり順位=uprank,騎手=x['騎手'],
          相手のその後の勝ち馬数=nw,相手のその後の重賞勝ち=';'.join(gw)))
d=pd.DataFrame(rows);d.to_csv(f'{S}/horse_facts.csv',index=False,encoding='utf-8-sig')
pd.set_option('display.width',250)
for b,g in d.groupby('馬番',sort=True):
    print('==',b,g.馬名.iloc[0]);print(g.drop(columns=['馬番','馬名','芝ダ']).to_string(index=False,header=False))
