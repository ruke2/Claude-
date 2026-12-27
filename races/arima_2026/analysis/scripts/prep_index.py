"""AI指数CSV を post_race.py 用の最小の列に絞る(列の重複と、人気・単勝などの列が結果CSVの列とぶつかるのを防ぐ)。
python3 -I scripts/prep_index.py <AI指数CSV> <出力CSV>
阪神JF 2026 の AI指数CSV で、絞った版と元の版の post_race.py の出力(表・指標)が同じになることを確かめた(2026-12-14)。
"""
import sys
import pandas as pd
src, dst = sys.argv[1], sys.argv[2]
d = pd.read_csv(src, encoding='utf-8-sig', dtype={'horse_id': str})
need = ['馬番', '馬名', 'horse_id', 's', 'AI指数', 'AI順位', 'AI勝率', 'AI3着内率', 'jk_rate']
if 'jk_rate' not in d.columns:   # 有馬記念 2026: 古馬版の CSV に無いとき。E-004(上位騎手)は当てはまらなくなる。出力にそう書く
    d['jk_rate'] = float('nan'); print('注意: jk_rate が無いので欠損にした(E-004 は判定されない)')
miss = [c for c in need if c not in d.columns]
assert not miss, f'AI指数CSV に列が無い: {miss}'
assert d['馬番'].is_unique and d['horse_id'].notna().all()
assert abs(d['AI勝率'].sum() - 1) < 1e-6, d['AI勝率'].sum()
d[need].sort_values('馬番').to_csv(dst, index=False, encoding='utf-8-sig')
print(f'{len(d)}頭 → {dst}')
