"""有馬記念 2026 の答え合わせ。AI(C4 1227 稍重版)と人気(14:32・最終)の Spearman・勝ち馬の順位・上位3頭の3着内数・PL 対数尤度(上位3着)。
python3 scripts/score_result.py <ai.csv> <result.csv> <odds_1432.csv> <out.md>"""
import sys, math, pandas as pd
from scipy.stats import spearmanr
ai, rs, od, out = sys.argv[1:5]
a = pd.read_csv(ai, encoding='utf-8-sig'); r = pd.read_csv(rs, encoding='utf-8-sig'); o = pd.read_csv(od, encoding='utf-8-sig')
oc = [c for c in o.columns if '単勝' in c][0]
d = r[['着順','馬番','馬名','人気','最終単勝']].merge(a[['馬番','馬名','AI順位','AI指数','AI勝率']], on=['馬番','馬名']).merge(o[['馬番',oc]].rename(columns={oc:'単勝1432'}), on='馬番')
assert len(d) == 16
d['着順'] = d['着順'].astype(int)
d['人気1432'] = d['単勝1432'].rank(method='min').astype(int)
for c in ['最終単勝','単勝1432']: d['p_'+c] = (1/d[c]) / (1/d[c]).sum()
def pl(p, k=3):
    s = d.sort_values('着順'); rem = 1.0; ll = 0.0
    for _, x in s.head(k).iterrows(): ll += math.log(x[p] / rem); rem -= x[p]
    return ll
rows = []
for name, rk, p in [('AI(C4 1227 稍重)','AI順位','AI勝率'), ('人気(最終オッズ)','人気','p_最終単勝'), ('人気(14:32 表示時)','人気1432','p_単勝1432')]:
    for lab, dd in [('全16頭', d), ('ゴリアット除く15頭', d[d.馬名 != 'ゴリアット'])]:
        rho = spearmanr(dd[rk], dd['着順'])[0]
        rows.append({'並び': name, '対象': lab, 'Spearman(順位と着順)': round(rho, 4),
                     '勝ち馬の順位': int(d.loc[d.着順 == 1, rk].iloc[0]),
                     '上位3頭の3着内数': int(((d[rk] <= 3) & (d.着順 <= 3)).sum()),
                     '上位5頭の3着内数': int(((d[rk] <= 5) & (d.着順 <= 3)).sum()),
                     'PL対数尤度(1〜3着)': round(pl(p), 4) if lab == '全16頭' else ''})
S = pd.DataFrame(rows)
def md(df):
    h = '| ' + ' | '.join(map(str, df.columns)) + ' |\n|' + '---|' * len(df.columns) + '\n'
    return h + ''.join('| ' + ' | '.join(map(str, x)) + ' |\n' for x in df.values)
T = d.sort_values('着順')[['着順','馬番','馬名','人気','最終単勝','AI順位','AI指数','AI勝率']]
with open(out, 'w') as f:
    f.write('# 有馬記念 2026 答え合わせ(AI は C4 1227 稍重版、aiindex 2090a53)\n\n- 結果: data/result_2026.csv(JRA レース結果、速報版)。PL は上位3着の Plackett-Luce 対数尤度(大きいほど当てはまりがよい)。人気の確率は 1/単勝 を合計1に正規化。\n\n')
    f.write(md(S) + '\n' + md(T.round(3)))
print(S.to_string(index=False)); print(T.round(3).to_string(index=False))
print('AI勝率合計', round(d.AI勝率.sum(), 6))
