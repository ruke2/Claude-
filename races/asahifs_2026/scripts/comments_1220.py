"""当日版(12/20)の見立てと短評。12/19 版の短評(out/comments_asahifs2026_1219.csv)を元に、当日の人気・馬場(稍重)・当日バイアス・AI 指数(_1220)を反映する。
python3 -I scripts/comments_1220.py <AI指数CSV(_1220)> <オッズ表 out/ai_odds_asahifs2026_1220_HHMM.csv> <ラベル>
"""
import sys, pandas as pd
from scipy.stats import spearmanr
ai_p, od_p, label = sys.argv[1:4]
c = pd.read_csv('out/comments_asahifs2026_1219.csv', encoding='utf-8-sig')
ai = pd.read_csv(sys.argv[4] if len(sys.argv) > 4 else ai_p, encoding='utf-8-sig'); ai['馬番'] = ai['馬番'].astype(int)
od = pd.read_csv(od_p, encoding='utf-8-sig')[['馬番', '単勝', '人気', 'オッズ時刻']]
assert abs(ai['AI勝率'].sum() - 1) < 1e-6 and abs(ai['AI3着内率'].sum() - 3) < 1e-6
m = ai[['馬番', '馬名', 'AI順位', 'AI指数', 'AI勝率']].merge(od, on='馬番').merge(c[['馬番', '馬名', '短評']], on=['馬番', '馬名'])
assert len(m) == 18
REP = {  # 人気の書き換え(12/19 → 当日)と、道悪の経験(horse_facts の事実)
    4: [('2番人気に推されている。', '{p}番人気に推されている。')],
    5: [('人気は10番人気で', '人気は{p}番人気で')],
    8: [('人気は9番人気で', '人気は{p}番人気で'), ('2連勝。', '2連勝。萩S は稍重での勝利。')],
    7: [('15番人気で', '{p}番人気で')],
    13: [('4番人気だが', '{p}番人気だが')],
    11: [('人気(1番人気)', '人気({p}番人気)')],
    2: [('勝ち方はどれも僅差。', '勝ち方はどれも僅差。新馬は稍重で勝っている。')],
    17: [('2戦2勝。', '2戦2勝(新馬は稍重)。')],
    6: [('距離延長も課題とみる。', '距離延長も課題とみる。当日、斎藤新から川田将雅に騎手が替わり(JRA 出馬表)、AI の騎手・厩舎の評価は加点に転じたが、順位は15位にとどまる。')],
    9: [('減点が重なり10位。', '減点が重なり{r}位。')],
    12: [('評価の幅が大きい馬とみる。', '評価の幅が大きい馬とみる。当日の馬体重は10kg減。')],
}
pop = dict(zip(m['馬番'], m['人気']))
def fix(r):
    t = r['短評']
    for a, b in REP.get(r['馬番'], []):
        assert t.count(a) == 1, (r['馬番'], a); t = t.replace(a, b.format(p=pop[r['馬番']], r=int(r['AI順位'])))
    return t
m['短評'] = m.apply(fix, axis=1)
m = m.sort_values('AI順位')
m[['馬番', '馬名', 'AI順位', 'AI指数', '人気', '単勝', '短評']].round({'AI指数': 1}).to_csv('out/comments_asahifs2026_1220.csv', index=False, encoding='utf-8-sig')
rho = spearmanr(m['AI順位'], m['人気'])[0]
top = m.head(4); d4 = top['AI指数'].max() - top['AI指数'].min()
p1 = m.sort_values('人気').head(4)
rows = '\n'.join(f"| {r.AI順位} | {r.馬番} | {r.馬名} | {r.AI指数:.1f} | {r.人気} | {r.単勝} |" for r in m.itertuples())
ts = m['オッズ時刻'].iloc[0]
t = f"""# 朝日杯FS 2026 全体の見立て(当日 12/20 版、{label})

- 阪神芝1600m外回り、18頭。雨で芝は稍重(JRA 出馬表 14:30)。単勝({ts})は {'、'.join(f'{r.馬名} {r.単勝}倍' for r in p1.itertuples())}の順。
- 当日の芝(3・5・6・7R の1〜3着)は、前後の偏りは小さく(前残り度 −0.20)、内寄りの馬番が上位に来ている(内外度 +1.32、JC 当日芝の基準での値)。4レースだけで、本番の流れが違えば当てはまらない(K-13)。
- 展開: 3戦すべて逃げ切ったブラッドバローズがハナを取りにいくとみる。ほかに逃げ・2番手の経験があるのは ロンドンガーズ、ブルージェイ、シェフザーデ、イッペイなど。ペースの予測は過去の検証で当たりにくく(K-24)、推測にとどまる。
- 道悪: 稍重・重の芝で勝ったことがあるのは サトノハクマイ(重)、ブルージェイ・レッチュベルク・イッペイ・ティフォシ・ニシノフランケン(稍重)。AI の入力は稍重にしているが、道悪の巧拙をどこまで捉えているかは分からない。
- AI(オッズを使わない AI 指数、{label})の上位は {'、'.join(top['馬名'])}で、4頭の指数差は {d4:.1f}。新潟2歳Sの1・2着を上位に置き、主に上がりの速さを評価した(レッチュベルク・ブルージェイは無敗の成績も加点)。ブルージェイは騎手・厩舎の評価が大きい。
- 人気と最も分かれたのは、デイリー杯2歳Sの1・2着の ブラッドバローズ({pop[11]}番人気・AI {int(m.set_index('馬番').loc[11,'AI順位'])}位)と シェフザーデ({pop[13]}番人気・AI {int(m.set_index('馬番').loc[13,'AI順位'])}位)。AI は時計と展開・脚質で減点しており、レースレベルを足した改良版 v3 でも低評価は変わらなかった(v3 は採用条件を満たさない参考)。
- AI 順位と人気の順位相関(Spearman)は {rho:.2f}。AI 指数は参考値で、過去の検証では人気順を超える情報は確認できていない(K-29)。印・買い目は出さない。

| AI順位 | 馬番 | 馬名 | AI指数 | 人気 | 単勝 |
|---|---|---|---|---|---|
{rows}

- 出典: AI 指数 {ai_p}(ブランチ claude/race-asahifs_2026-aiindex)、戦績 data/horse_facts_asahifs2026_1219.csv、オッズ JRA 公式(data/odds_1220_*_tanpuku.csv)、当日バイアス data/bias_1220_*.csv、馬場 JRA 出馬表。各馬の短評は out/comments_asahifs2026_1220.csv。
"""
open('out/overview_asahifs2026_1220.md', 'w').write(t)
print(t)
