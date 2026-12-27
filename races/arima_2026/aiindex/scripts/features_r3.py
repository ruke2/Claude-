"""有馬記念専用モデルの R3 特徴量(README 7.1)。すべて、その行の日付より前の走だけで作る。
r3_feats(per_run の出力) → race_key・horse_id と R3 の5特徴量。
build_race(runs, ped) = build_old + R3(漏れの点検用)。
python3 -I scripts/features_r3.py → data/features_r3.pkl(R3 の5特徴量と、重み用の m_turn(回り))
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from features import per_run, load_runs, load_ped, R
from features_old import build_old

FEATS_R3 = ['r_nak_tdiff', 'r_lgg_tdiff', 'r_g1_tdiff', 'r_jk_grade_rate', 'r_gen_gap3']
NAMES_R3 = {'r_nak_tdiff': '中山芝の勝ち馬との差(1kmあたり、平均)', 'r_lgg_tdiff': '芝2200m以上の重賞の勝ち馬との差(1kmあたり、平均)',
            'r_g1_tdiff': 'G1の勝ち馬との差(1kmあたり、平均)', 'r_jk_grade_rate': '騎手の重賞での3着内率',
            'r_gen_gap3': '3歳の世代差(同じ年の古馬混合戦、3歳のみ)'}


def asof_before(q, table, by, val_cols):
    """q(列 by・date)の各行に、table(列 by・date・val_cols、by ごとの累積)のうち日付が q より前の最後の行の値を付ける。行の順は q のまま。"""
    qq = q[[by, 'date']].reset_index(drop=True).reset_index().rename(columns={'index': '_i'})
    ok = qq[by].notna()
    m = pd.merge_asof(qq[ok].sort_values('date'), table[[by, 'date'] + val_cols].sort_values('date'), on='date', by=by,
                      allow_exact_matches=False)
    out = pd.DataFrame(np.nan, index=range(len(qq)), columns=val_cols)
    out.loc[m['_i'].values, val_cols] = m[val_cols].values
    return out


def r3_feats(d):
    d = d.sort_values(['horse_id', 'date', 'race_key']).reset_index(drop=True)
    h = d['horse_id']
    out = pd.DataFrame({'race_key': d['race_key'], 'horse_id': h})
    turf = d['芝ダ'] == '芝'
    tk = d['tdiff'] / d['距離'] * 1000  # 勝ち馬との差(秒、3秒打ち切り、中止などは3秒)の 1km あたり

    def pmean(mask):
        v = tk.where(mask)
        s = v.fillna(0).groupby(h).cumsum() - v.fillna(0)
        n = v.notna().astype(float).groupby(h).cumsum() - v.notna().astype(float)
        return (s / n.replace(0, np.nan)).values

    out['r_nak_tdiff'] = pmean(turf & (d['場'] == '中山'))
    out['r_lgg_tdiff'] = pmean(turf & (d['距離'] >= 2200) & (d['clv'] >= 4))
    out['r_g1_tdiff'] = pmean(d['clv'] >= 6)
    # 騎手の重賞(G3 以上)での3着内率: 日付より前の重賞の騎乗の累積を merge_asof で引く(自分の行が重賞かどうかに関係なく値を入れる)
    gr = d[(d['clv'] >= 4) & d['騎手ID'].notna()]
    dl = gr.groupby(['騎手ID', 'date'])['top3'].agg(['size', 'sum']).reset_index().sort_values(['騎手ID', 'date'])
    g = dl.groupby('騎手ID'); dl['cn'] = g['size'].cumsum(); dl['cs'] = g['sum'].cumsum()
    gd = gr.groupby('date')['top3'].agg(['size', 'sum']).sort_index()
    gm = pd.DataFrame({'date': gd.index, 'gm': (gd['sum'].cumsum() / gd['size'].cumsum()).values, 'one': 1})
    jj = asof_before(d, dl, '騎手ID', ['cn', 'cs'])
    gq = d[['date']].assign(one=1)
    mm = asof_before(gq, gm, 'one', ['gm'])
    rate = (jj['cs'] + 30 * mm['gm']) / (jj['cn'] + 30)
    out['r_jk_grade_rate'] = np.where(jj['cn'].fillna(0) > 0, rate, np.nan)
    # 3歳の世代差: 同じ年の、日付より前の芝の3歳以上の混合戦で、レースごとに(4歳以上の平均 − 3歳の平均)。0 へ縮小 k=20
    age = pd.to_numeric(d['性齢'].astype(str).str.extract(r'(\d+)')[0], errors='coerce')
    mix = turf & d['条件_年齢'].astype(str).str.contains('以上') & d['fin'].notna()
    x = pd.DataFrame({'race_key': d['race_key'], 'date': d['date'], 'season': d['season'], 'tk': tk, 'a3': age == 3})[mix.values]
    rg = x.groupby(['race_key', 'a3'])['tk'].mean().unstack()
    rg = rg.dropna(subset=[False, True]) if (True in rg.columns and False in rg.columns) else rg.iloc[0:0]
    rr = x.drop_duplicates('race_key').set_index('race_key').loc[rg.index, ['date', 'season']]
    rr['gap'] = (rg[False] - rg[True]).values
    dg = rr.groupby(['season', 'date'])['gap'].agg(['size', 'sum']).reset_index().sort_values(['season', 'date'])
    g = dg.groupby('season'); dg['cn'] = g['size'].cumsum(); dg['cs'] = g['sum'].cumsum()
    sq = d[['season', 'date']]
    v = asof_before(sq, dg, 'season', ['cn', 'cs'])
    gap = (v['cs'].fillna(0) / (v['cn'].fillna(0) + 20)).values
    out['r_gen_gap3'] = np.where(age.values == 3, gap, 0.0)
    out['m_turn'] = d['回り'].astype(str).values if '回り' in d.columns else ''
    return out


def build_race(runs, ped=None):
    f = build_old(runs, ped)
    r = r3_feats(per_run(runs))
    n0 = len(f)
    f = f.merge(r, on=['race_key', 'horse_id'], how='left', validate='one_to_one')
    assert len(f) == n0
    return f


if __name__ == '__main__':
    t0 = time.time()
    pr = per_run(load_runs())
    r = r3_feats(pr)
    r.to_pickle(R + 'data/features_r3.pkl')
    print(r.shape, round(time.time() - t0), 's')
    print(r[FEATS_R3].describe().T.round(4).to_string())
    print('m_turn', r['m_turn'].value_counts().head().to_dict())
