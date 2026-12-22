"""取得データの件数・欠損・整合の検算(成績や特徴量は見ない)。python3 -I scripts/check_data.py"""
import os, sys, re
import pandas as pd
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
res = pd.read_csv(R + 'data/hjf_results_2006_2025.csv', dtype=str, encoding='utf-8-sig')
print('== 結果: 行数', len(res))
print('各年の頭数:', res.groupby('年').size().to_dict())
assert (res.groupby('年').size() == res.groupby('年')['頭数'].first().astype(int)).all()
# 馬番の連番
for y, g in res.groupby('年'):
    assert sorted(g['馬番'].astype(int)) == list(range(1, len(g) + 1)), y
# 人気と単勝オッズ順位の整合
odds = pd.to_numeric(res['単勝オッズ'], errors='coerce')
res['_o'] = odds
bad = []
for y, g in res.groupby('年'):
    rk = g['_o'].rank(method='min').astype(int)
    pop = g['人気'].astype(int)
    if not (rk == pop).all():
        bad.append((y, g.loc[rk != pop, ['馬番', '馬名', '単勝オッズ', '人気']].to_dict('records'), rk[rk != pop].tolist()))
print('人気≠オッズ順位(method=min) の年:', len(bad))
for b in bad:
    print('  ', b)
# 同じオッズの馬
dup = res.groupby(['年', '単勝オッズ']).size()
print('同じ単勝オッズの組:', dup[dup > 1].to_dict())
print('== 結果: 項目別の欠損率(%)')
cols = ['着順', '枠', '馬番', '馬名', '性齢', '斤量', '騎手', '所属', '馬体重', '単勝オッズ', '人気', '上がり3F', '通過', '父', '母父']
miss = {c: round(100 * (res[c].isna() | (res[c].astype(str).str.strip() == '')).mean(), 2) for c in cols if c in res.columns}
print(miss)
print('所属の値:', res['所属'].value_counts(dropna=False).to_dict() if '所属' in res else None)
print('取消・除外など(着順が数字以外):', res.loc[~res['着順'].str.fullmatch(r'\d+'), ['年', '馬名', '着順']].to_dict('records'))
# 単勝オッズの市場確率の合計(参考: 控除率の確認のみ)
print('Σ1/オッズ(年別、控除率の確認):', res.groupby('年')['_o'].apply(lambda s: round((1 / s).sum(), 3)).to_dict())

for name in ['hjf_history_2006_2025.csv', 'hjf2026_history.csv']:
    p = R + 'data/' + name
    if not os.path.exists(p):
        continue
    h = pd.read_csv(p, dtype=str, encoding='utf-8-sig')
    print(f'== {name}: 行数', len(h))
    runs = h[h['日付'].notna()]
    print('馬数', h[['年', '馬名']].drop_duplicates().shape[0], '走数', len(runs), '走なしの馬', (h['日付'].isna()).sum())
    print('1頭あたり走数の分布:', runs.groupby(['年', '馬名']).size().value_counts().sort_index().to_dict())
    jra = runs[runs['JRA'] == 'True']; non = runs[runs['JRA'] != 'True']
    print('JRA の走', len(jra), '地方・海外の走', len(non), '場:', non['場'].value_counts().to_dict())
    cols = ['日付', '場', 'レース名', '格', '芝ダ', '距離', '回り内外', '頭数', '着順', '人気', '騎手', 'タイム', '着差', '上がり3F',
            '上がり3F順位', '馬体重', '父', '母父', '所属']
    for lab, dd in [('全走', runs), ('JRA', jra), ('地方等', non)]:
        m = {c: round(100 * (dd[c].isna() | (dd[c].astype(str).str.strip() == '')).mean(), 1) for c in cols if c in dd.columns}
        print(f'  欠損率(%) {lab}:', m)
    # 着差は勝った走では空欄が正しい
    if len(jra):
        nw = jra[jra['着順'] != '1']
        print('  着差の欠損率(JRA・2着以下)', round(100 * (nw['着差'].isna()).mean(), 1), '%')
        # 前走(各馬の最新の走)の上がり順位の有無
        last = runs.sort_values('日付').groupby(['年', '馬名']).tail(1)
        print('  前走が JRA の割合', round(100 * (last['JRA'] == 'True').mean(), 1), '% 前走の上がり3F順位の欠損率',
              round(100 * last['上がり3F順位'].isna().mean(), 1), '%')
    print('  格の値:', runs['格'].value_counts(dropna=False).to_dict())
    print('  回り内外の値:', runs['回り内外'].value_counts(dropna=False).to_dict())
    print('  備考:', h['備考'].value_counts().to_dict() if '備考' in h else None)
    # 戦績の着順・人気 と 結果ページの値の一致
    if '着順_結果' in jra:
        ok = jra.dropna(subset=['着順_結果'])
        print('  馬ページと結果ページの一致: 着順', (ok['着順'] == ok['着順_結果']).mean(), '人気', (ok['人気'] == ok['人気_結果']).mean())
        mm = ok[(ok['着順'] != ok['着順_結果']) | (ok['人気'] != ok['人気_結果'])]
        print('  不一致', mm[['年', '馬名', '日付', 'レース名', '着順', '着順_結果', '人気', '人気_結果']].to_dict('records')[:10])
