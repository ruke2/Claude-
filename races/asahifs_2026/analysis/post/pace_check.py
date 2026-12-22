"""prereg_pace.md の A・B。python3 -I pace_check.py <runs_1220.csv> <models/error_analysis>"""
import sys, os, numpy as np, pandas as pd
RUNS, EA = sys.argv[1], os.path.abspath(sys.argv[2]) + '/'
H = os.path.dirname(os.path.abspath(__file__)) + '/'; AN = H + '../'
def pace_of(lap, dist):
    v = [float(x) for x in str(lap).split('-')]; seg = [dist - 200 * (len(v) - 1)] + [200] * (len(v) - 1); cd, ct = 0, 0.0
    for L, t in zip(seg, v):
        if cd + L >= 600: return ct + t * (600 - cd) / L - sum(v[-3:])
        cd += L; ct += t
# A
r = pd.read_csv(RUNS, dtype={'horse_id': str, 'race_key': str}, low_memory=False)
r = r[(r['日付'] < '2026-12-20') & ~r['着順'].astype(str).str.contains('取消|除外')].copy()
r['ag'] = pd.to_numeric(r['上がり3F'], errors='coerce'); r['f'] = pd.to_numeric(r['着順'], errors='coerce')
r['ag_rank'] = r.groupby('race_key')['ag'].rank(method='min')
r['c4pct'] = pd.to_numeric(r['通過'].astype(str).str.split('-').str[-1], errors='coerce') / r['頭数']
ix = pd.read_csv(AN + 'input/ai_index_final.csv', encoding='utf-8-sig', dtype={'horse_id': str})
rs = pd.read_csv(AN + 'input/result.csv', encoding='utf-8-sig'); fc = pd.read_csv(H + 'factors_1220.csv', encoding='utf-8-sig')
rows = []
for _, h in ix.iterrows():
    p = r[r['horse_id'] == h['horse_id']].sort_values('日付')
    if len(p) == 0: continue
    l = p.iloc[-1]
    rows.append({'馬番': h['馬番'], '馬名': h['馬名'], 'AI順位': h['AI順位'], '前走日': l['日付'], '前走': l['レース名'], '前走距離': l['距離'], '前走馬場': l['馬場'],
                 '前走ペース(前−後)': round(pace_of(l['ラップ'], int(l['距離'])), 2) if isinstance(l['ラップ'], str) else np.nan,
                 '前走通過': l['通過'], '前走4角率': round(l['c4pct'], 3), '前走上がり': l['ag'], '前走上がり順位': l['ag_rank'], '前走着順': l['f'], '出走数': len(p)})
A = pd.DataFrame(rows).merge(rs[['馬番', '着順', '人気', '通過', '上り3F']], on='馬番').merge(fc[['馬番', '時計', 'レースレベル', '展開・脚質', '成績', '適性', '血統', '騎手調教師', '枠', 'その他']], on='馬番')
assert len(A) == 18
A = A.sort_values('AI順位'); A.to_csv(H + 'pace_A_horses.csv', index=False, encoding='utf-8-sig')
pd.set_option('display.width', 300); pd.set_option('display.max_columns', 40); print(A.to_string(index=False))
# B
d = pd.read_csv(EA + 'out/horse_level.csv.gz', dtype={'race_key': str, 'horse_id': str}, low_memory=False)
f = pd.read_csv(EA + 'work/ai_index/data/features.csv', dtype={'race_key': str, 'horse_id': str}, usecols=['race_key', 'horse_id', 'l_agpct', 'l_c4'], low_memory=False)
f['race_key'] = f['race_key'].str.lstrip('0'); d['rk'] = d['race_key'].str.lstrip('0')
d = d.merge(f.rename(columns={'race_key': 'rk'}), on=['rk', 'horse_id'], how='left', suffixes=('', '_f'))
assert len(d) == 14114 and d['l_agpct'].notna().sum() > 0
hi, sl = d['race_pace'] <= -1, d['race_pace'] > 1; mid = ~hi & ~sl & d['race_pace'].notna()
lslow = d['l_pace'] > 1; agt = (d['l_agpct'] <= 0.2) & (d['l_c4'] > 0.5)
T = {'H1 前走スロー×今回ハイ': lslow & hi, 'H2 上がり型×今回ハイ': agt & hi, 'H3 上がり型×前走スロー×今回ハイ': agt & lslow & hi,
     '参考 上がり型×今回ミドル': agt & mid, '参考 上がり型×今回スロー': agt & sl, '参考 上がり型(全体)': agt, '参考 前走スロー(全体)': lslow}
out = []
for k, m in T.items():
    x = d[m]; df = x['ai_rank'] - x['pop_rank']
    out.append({'型': k, '頭数': len(x), '実際の3着内率': x['y_top3'].mean(), 'AI3着内率': x['q_ai'].mean(), '市場3着内率': x['q_mk'].mean(),
                'AI−人気 順位差': df.mean(), 'SE': df.std() / np.sqrt(len(x)), 'z(全体比)': (x['ll_diff'].mean() - d['ll_diff'].mean()) / (x['ll_diff'].std() / np.sqrt(len(x)))})
B = pd.DataFrame(out); B.to_csv(H + 'pace_B_types.csv', index=False, encoding='utf-8-sig'); print(B.round(3).to_string(index=False))
