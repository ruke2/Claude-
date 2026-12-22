"""改善案の追加特徴量(README 3.2 の F1・F2)。すべて、その行の日付より前の走だけから作る(同じ日の走は使わない)。
build_extra(runs, feat) は feat(AIモデル部の features.build の出力)と同じ行順・同じキー(race_key, 馬番)の DataFrame を返す。
"""
import numpy as np
import pandas as pd

K_P = 50     # 騎手・調教師の率の縮小
K_C = 20     # 騎手×調教師の縮小
F1 = ['jk_win', 'jk_rate365', 'tr_win', 'jt_rate', 'jt_n', 'jk_up']
F2 = ['noplace_streak', 'figadj_gap', 'finpct_trend', 'maiden_runs', 'interval_cls', 'first_surface']


def build_extra(d):
    """d: features.per_run(runs) の出力を馬・日付順に並べたもの(features.build と同じ並び)。"""
    d = d.sort_values(['horse_id', 'date', 'race_key']).reset_index(drop=True)
    x = pd.DataFrame({'race_key': d['race_key'].values, '馬番': d['馬番'].values})
    g = d.groupby('horse_id')
    # ---- F1 人の要素 ----
    d['win_f'] = d['win'].astype(float); d['top3_f'] = d['top3'].astype(float)
    # 勝率の全体平均は 3着内率と違うので、縮小先は日ごとの全体の勝率
    def rate(keys, val, k, w=None):
        xx = d[keys + ['date', val]].copy()
        ok = xx[keys].notna().all(axis=1) & (xx[keys].astype(str) != '').all(axis=1) & (xx[keys].astype(str) != 'nan').all(axis=1)
        daily = xx[ok].groupby(keys + ['date'])[val].agg(['size', 'sum']).reset_index().sort_values(keys + ['date']).reset_index(drop=True)
        gk = daily.groupby(keys)
        if w is None:
            daily['cn'] = gk['size'].cumsum() - daily['size']; daily['cs'] = gk['sum'].cumsum() - daily['sum']
        else:
            cn_o, cs_o = np.zeros(len(daily)), np.zeros(len(daily))
            for _, idx in gk.indices.items():
                dt = daily['date'].values[idx]; sz = daily['size'].values[idx]; sm = daily['sum'].values[idx]
                cn = np.concatenate([[0], np.cumsum(sz)]); cs = np.concatenate([[0], np.cumsum(sm)])
                lo = np.searchsorted(dt, dt - np.timedelta64(w, 'D'), side='left'); hi = np.arange(len(idx))
                cn_o[idx] = cn[hi] - cn[lo]; cs_o[idx] = cs[hi] - cs[lo]
            daily['cn'], daily['cs'] = cn_o, cs_o
        gd = xx.groupby('date')[val].agg(['size', 'sum']).sort_index()
        gm = ((gd['sum'].cumsum() - gd['sum']) / (gd['size'].cumsum() - gd['size']).replace(0, np.nan))
        gm = gm.fillna(gm.dropna().iloc[0] if gm.notna().any() else 0.0)
        daily['m'] = daily['date'].map(gm)
        daily['rate'] = (daily['cs'] + k * daily['m']) / (daily['cn'] + k)
        m = xx[keys + ['date']].merge(daily[keys + ['date', 'rate', 'cn']], on=keys + ['date'], how='left')
        m.loc[~ok.values, ['rate', 'cn']] = np.nan
        return m['rate'].values, m['cn'].values
    x['jk_win'], _ = rate(['騎手ID'], 'win_f', K_P)
    x['jk_rate365'], _ = rate(['騎手ID'], 'top3_f', K_P, w=365)
    x['tr_win'], _ = rate(['調教師ID'], 'win_f', K_P)
    x['jt_rate'], x['jt_n'] = rate(['騎手ID', '調教師ID'], 'top3_f', K_C)
    jk3, _ = rate(['騎手ID'], 'top3_f', K_P)
    d['jk3'] = jk3
    x['jk_up'] = d['jk3'] - g['jk3'].shift(1)   # 前走の騎手の、前走時点の率との差
    # ---- F2 キャリアと上がり下がり ----
    # 3着内に入っていない連続の走数(その走より前)
    t3 = d['top3'].values
    streak = np.zeros(len(d))
    for _, idx in g.indices.items():
        s = 0
        for i in idx:
            streak[i] = s
            s = 0 if t3[i] == 1 else s + 1
    x['noplace_streak'] = streak
    l_figadj = g['figadj'].shift(1)
    best_figadj = g['figadj'].transform(lambda s: s.shift(1).cummax())
    x['figadj_gap'] = (l_figadj - best_figadj).values
    l_finpct = g['finpct'].shift(1)
    m3 = g['finpct'].transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    x['finpct_trend'] = (l_finpct - m3).values
    nrun = g.cumcount().values
    nwin = (g['win'].cumsum() - d['win']).values
    x['maiden_runs'] = np.where(nwin == 0, nrun, 0)
    iv = (d['date'] - g['date'].shift(1)).dt.days
    x['interval_cls'] = pd.cut(iv, [0, 14, 35, 70, 99999], labels=[0, 1, 2, 3]).astype(float).values
    seen = np.zeros(len(d))
    tf = d['芝ダ'].values
    for _, idx in g.indices.items():
        for k, i in enumerate(idx):
            seen[i] = float(not (tf[idx[:k]] == tf[i]).any()) if k > 0 else np.nan
    x['first_surface'] = seen
    return x
