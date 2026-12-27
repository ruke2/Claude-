# 有馬記念 2026: 専用モデルの結果表(aiindex の out/race/*.csv を git show で W に書き出してから実行。リポジトリのルートで実行)。
import pandas as pd
def md(df,index=True):
    d=df.reset_index() if index else df
    h='| '+' | '.join(map(str,d.columns))+' |\n|'+'---|'*len(d.columns)+'\n'
    return h+''.join('| '+' | '.join(map(str,r))+' |\n' for r in d.values)

W='/tmp/claude-0/s/745510218876/scratchpad/w/'
r=pd.read_csv(W+'rank.csv',encoding='utf-8-sig'); b=pd.read_csv(W+'boot.csv',encoding='utf-8-sig'); s=pd.read_csv(W+'seeds.csv',encoding='utf-8-sig')
cols=['主対象 2023〜2025','主対象 2023','主対象 2024','主対象 2025','2026 同条件(確認)','有馬記念 2018〜2025(参考)']
p=r.pivot(index='並び',columns='対象',values='Spearman')[cols]
order=['C4','R1','R2','R3','R4','R1b','R3b','R4b','R5','人気順']; p=p.loc[order]
rows=[]
for k in order[1:-1]:
    d=p.loc[k]-p.loc['C4']; bb=b[b['比較']==f'{k}−C4'].iloc[0]; ss=s[s['候補']==k].iloc[0,1:].astype(float).values
    c=[d[cols[0]]>0, bb['改善する割合']>=0.975, (d[cols[1:4]]>0).sum()>=2, (ss>0).all(), d[cols[4]]>=0]
    rows.append(dict(候補=k,主対象差=round(d[cols[0]],4),改善割合=bb['改善する割合'],年で正=int((d[cols[1:4]]>0).sum()),seed差='/'.join(f'{x:+.4f}' for x in ss),差2026=round(d[cols[4]],4),
                     条件='・'.join('○' if x else '×' for x in c),通過='○' if all(c) else '×'))
J=pd.DataFrame(rows)
print(p.round(4).to_string()); print(J.to_string(index=False))
with open('races/arima_2026/out/special_model_summary_1226.md','w') as f:
    f.write('# 有馬記念専用モデルの検証結果(C4・第1弾 R1〜R4・第2弾 R1b・R3b・R4b・R5・人気順)\n\n')
    f.write('- 出典: branch claude/race-arima_2026-aiindex の out/race/eval_race_rank.csv・eval_race_boot.csv・eval_race_seeds.csv(aiindex cbf9483 以降)。この表はレース別チャットがそのファイルから作り直した。\n')
    f.write('- 主対象: 2023〜2025年の芝 G1・G2 2200〜2600m と中山芝2200m以上の OP 以上(57レース)。2026年は同じ条件の18レースで、選択に使っていない唯一の独立した確認。\n')
    f.write('- 正式の5条件: (1)主対象で C4 超 (2)レース単位ブートストラップの改善割合 0.975 以上 (3)3年のうち2年以上で差が正 (4)シード 0・1・2 単独でも差がすべて正 (5)2026年で C4 以上。\n\n')
    f.write('## Spearman(レースごとの平均)\n\n'+md(p.round(4))+'\n\n## 判定\n\n'+md(J,False)+'\n\n')
    f.write('- 結論: 通過した候補なし。AI 指数は C4(条件付き正式採用)のまま。分析担当の再計算(analysis 6d8bf6f・3aa0b4a)と判定は一致。改善割合は乱数の使い方で少し揺れる(R3 .9505 / 分析担当 .968、R4b .6195 / .6495)が、どちらでも 0.975 に届かない。\n')
    f.write('- 漏れ点検(aiindex ec096f9): R3b の全182特徴量で、切り落とし 306行・年越し 375,183行とも不一致0。x_cur_speed_cls はどの候補にも入っていない(feats_race.json)。\n')
