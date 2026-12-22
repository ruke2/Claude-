"""AI 指数の SHAP を要素別に合計する(レース別チャット経由のユーザー指示 12/19 の A。モデルは変えず、集計の仕方だけ)。
python3 -I scripts/factors.py <entries名> <版タグ>   例: python3 -I scripts/factors.py asahifs2026 1218
入力: out/shap_<名>_regression_v2_ped_<版タグ>.csv(出走馬内で中心化した SHAP、単位はスコア s)、out/ai_index_<名>_<版タグ>.csv、
      out/ai_index_<名>_regression_v2_ped_meta_<版タグ>.json(σ)
出力: out/factors_<名>_<版タグ>.csv(馬番・馬名・AI順位・AI指数・要素別の寄与)、out/factor_map.csv(特徴量→要素の対応表)
- 単位は AI 指数のポイント(= SHAP × 10 / σ)。要素の合計 = AI指数 − 50(0〜100 の切り捨てが無い限り)。出走馬の平均からの差で、因果ではない。
- 要素(依頼の8つに 成績 を足した9つ。着順・勝ち数は依頼のどれにも当たらず、その他に入れると大きくて見えなくなるため):
  時計 / レースレベル / 展開・脚質 / 成績 / 適性 / 血統 / 騎手調教師 / 枠 / その他(今回の条件・馬体・間隔)
"""
import os, sys, json
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from feat_names import name as jname
from train_eval import FSET

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
Z = lambda cs: [c + s for c in cs for s in ['', '_z', '_rk']]
GROUP = {
    '時計': ['l_tdiff', 'l_tdiff_z', 'l_tdiff_rk', 'm3_tdiff', 'best_tdiff', 'l_fig', 'l_fig_z', 'l_fig_rk', 'm3_fig',
             'best_fig', 'best_fig_z', 'best_fig_rk', 'l_var', 'l_figadj', 'l_figadj_z', 'l_figadj_rk', 'm3_figadj',
             'best_figadj', 'best_figadj_z', 'best_figadj_rk', 'l_winmargin', 'best_winmargin'],
    'レースレベル': ['l_clv', 'best_clv_top3', 'best_clv_win', 'op_best_finpct', 'n_graded', 'l_field_fig', 'l_field_fig_z',
                 'l_field_fig_rk', 'l_field_win', 'm3_field_fig', 'best_top3_field_fig'],
    '展開・脚質': ['l_agpct', 'm3_agpct', 'best_agpct', 'l_agrel', 'l_agari', 'best_agari', 'l_c4', 'l_pace', 'm3_pace', 'l_gain', 'm3_gain'],
    '成績': ['nrun', 'nwin', 'ntop3', 'top3rate', 'top3rate_z', 'top3rate_rk', 'l_finpct', 'm3_finpct', 'best_fin'],
    '適性': ['l_dist', 'distdiff', 'l_sameturf', 'n_sameturf', 'r_sameturf', 'n_distband', 'r_distband', 'n_sameplace', 'r_samedir', 'placechange'],
    '血統': [p + s for p in ['sire', 'bms'] for s in ['_top3', '_n', '_turf_top3', '_finpct', '_tdiff']],
    '騎手調教師': ['jk_rate', 'jk_rate_z', 'jk_rate_rk', 'jk_n', 'tr_rate', 'tr_n', 'samejockey'],
    '枠': ['umapos'],
    'その他': ['turf', 'dist', 'place', 'baba', 'clv', 'n', 'kinryo', 'female', 'bw', 'bwdiff', 'month', 'interval'],
}
ORDER = list(GROUP)
f2g = {f: g for g, fs in GROUP.items() for f in fs}
feats = FSET['v2ped']
# 対応表の検査: 使っている特徴量が漏れなく1つの要素に入る
assert len(f2g) == sum(len(v) for v in GROUP.values()), '重複'
assert set(f2g) == set(feats), (set(feats) - set(f2g), set(f2g) - set(feats))
assert len({jname(f) for f in feats}) == len(feats), '日本語名の重複'

if __name__ == '__main__':
    name, tag = sys.argv[1], sys.argv[2]
    sh = pd.read_csv(R + f'out/shap_{name}_regression_v2_ped_{tag}.csv', index_col=0)
    meta = json.load(open(R + f'out/ai_index_{name}_regression_v2_ped_meta_{tag}.json'))
    ai = pd.read_csv(R + f'out/ai_index_{name}_{tag}.csv')
    j2g = {jname(f): f2g[f] for f in feats}
    assert set(sh.columns) == set(j2g), set(sh.columns) ^ set(j2g)
    k = 10 / meta['sigma']
    g = sh.T.groupby(sh.columns.map(j2g)).sum().T[ORDER] * k
    g['合計'] = g.sum(axis=1)
    out = ai[['馬番', '馬名', 'AI順位', 'AI指数']].merge(g, left_on='馬名', right_index=True, how='left', validate='one_to_one')
    assert out[ORDER].notna().all().all() and len(out) == len(sh)
    # 検算: 要素の合計 = AI指数 − 50(切り捨てが無い範囲で)。shap CSV は小数4桁に丸めてあるので、96特徴量分の丸めで 0.03 程度ずれうる(許容 0.05)
    ok = out['AI指数'].between(0.01, 99.99)
    assert (out.loc[ok, '合計'] - (out.loc[ok, 'AI指数'] - 50)).abs().max() < 0.05, (out['合計'] - (out['AI指数'] - 50)).abs().max()
    out = out.sort_values('AI順位')
    out[ORDER + ['合計']] = out[ORDER + ['合計']].round(2)
    out.to_csv(R + f'out/factors_{name}_{tag}.csv', index=False, encoding='utf-8-sig')
    pd.DataFrame([{'要素': f2g[f], '特徴量': f, '日本語名': jname(f)} for f in feats]).sort_values('要素', key=lambda s: s.map(ORDER.index), kind='stable') \
        .to_csv(R + 'out/factor_map.csv', index=False, encoding='utf-8-sig')
    pd.set_option('display.width', 250)
    print(out.to_string(index=False))
    print('σ', meta['sigma'], '係数 10/σ', round(k, 3), '要素の合計と AI指数−50 の差の最大', round((out['合計'] - (out['AI指数'] - 50)).abs().max(), 4))
