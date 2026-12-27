"""専用版8候補の参考予測(aiindex a894e6d の out/race/ref_arima2026_1227_cands.csv)を結果と照らす。結果を見た後の比較で、採用の判断には使わない。
python3 scripts/score_cands.py <cands.csv> <ai_c4.csv> <result.csv> <out.md>"""
import sys, math, pandas as pd
from scipy.stats import spearmanr
cf, af, rf, out = sys.argv[1:5]
c = pd.read_csv(cf, encoding='utf-8-sig'); a = pd.read_csv(af, encoding='utf-8-sig'); r = pd.read_csv(rf, encoding='utf-8-sig')
d = r[['着順','馬番','馬名']].merge(c, on=['馬番','馬名']).merge(a[['馬番','AI順位','AI勝率']], on='馬番'); assert len(d) == 16
assert (d['C4_順位'] == d['AI順位']).all()
d['C4_勝率'] = d['AI勝率']
def pl(p):
    s = d.sort_values('着順'); rem = 1.0; ll = 0.0
    for _, x in s.head(3).iterrows(): ll += math.log(x[p] / rem); rem -= x[p]
    return ll
rows = []
for k in ['C4','R1','R2','R3','R4','R1b','R3b','R4b','R5']:
    assert abs(d[k+'_勝率'].sum() - 1) < 1e-6
    ex = d[d.馬名 != 'ゴリアット']
    rows.append({'候補': k, 'Spearman': round(spearmanr(d[k+'_順位'], d.着順)[0], 4), 'ゴリアット除く': round(spearmanr(ex[k+'_順位'], ex.着順)[0], 4),
                 '勝ち馬の順位': int(d.loc[d.着順 == 1, k+'_順位'].iloc[0]), '上位3頭の3着内': int(((d[k+'_順位'] <= 3) & (d.着順 <= 3)).sum()),
                 'PL(1〜3着)': round(pl(k+'_勝率'), 4)})
S = pd.DataFrame(rows); print(S.to_string(index=False))
h = '| ' + ' | '.join(S.columns) + ' |\n|' + '---|' * len(S.columns) + '\n' + ''.join('| ' + ' | '.join(map(str, x)) + ' |\n' for x in S.values)
with open(out, 'a') as f:
    f.write('\n## 参考: 有馬記念専用版8候補(結果を見た後の比較。採用の判断には使わない)\n\n- 出典: claude/race-arima_2026-aiindex a894e6d の out/race/ref_arima2026_1227_cands.csv(入力は umaban_1227_hid.csv・稍重。同じ経路の C4 は 1227 版と一致、最大差 5.6e-17)。scripts/score_cands.py で計算。\n- 8候補はどれも、事前に決めた正式の5条件を通っていない(out/special_model_summary_1226.md)。1レースの事後の当てはまりで扱いは変えない。\n\n' + h)
