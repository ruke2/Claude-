"""印の外(AI 順位6位以下)で3着内に来た馬の型(統括室 12/29 依頼3、README 10章)。
第2段の補正ルール(展開・馬場・データの抜け)の候補を出す。発走前に分かる情報だけで型を作る。
python3 -I scripts/mark_outside.py --ai <models/ai_index> [--hl out/mark/horse_level.csv.gz]
出力: out/mark/outside_types.csv
"""
import os, sys, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(); ap.add_argument('--ai', required=True)
ap.add_argument('--hl', default=os.path.join(HERE, '../out/mark/horse_level.csv.gz'))
ap.add_argument('--k', type=int, default=5, help='印の頭数')
a = ap.parse_args(); AI = os.path.abspath(a.ai) + '/'; OUT = os.path.dirname(os.path.abspath(a.hl)) + '/'
d = pd.read_csv(a.hl, dtype={'race_key': str}, low_memory=False)
f = pd.read_csv(AI + 'data/features.csv', dtype={'race_key': str}, low_memory=False,
                usecols=['race_key', '馬番', 'l_c4', 'm3_gain', 'best_figadj', 'l_figadj', 'jk_n', 'tr_n', 'l_agpct', 'best_agari', 'n_sameturf', 'n_distband', 'bw'])
d = d.merge(f, on=['race_key', '馬番'], how='left', suffixes=('', '_f'))
# レースの展開の見込み(発走前): 前走で4角25%以内だった馬の数
d['front'] = (d['l_c4'] <= 0.25).astype(int)
d['n_front'] = d.groupby('race_key')['front'].transform('sum')
out = d[d['ai_rank'] > a.k].copy()          # 印の外
base = out['y_top3'].mean()
T = {
    # 展開
    '展開: 先行馬(前走4角25%以内)': out['l_c4'] <= 0.25,
    '展開: 先行馬が2頭以下のレースの先行馬': (out['l_c4'] <= 0.25) & (out['n_front'] <= 2),
    '展開: 先行馬が5頭以上のレースの差し馬(前走4角60%より後ろ)': (out['l_c4'] > 0.6) & (out['n_front'] >= 5),
    '展開: 前走で上がり順位が上位25%': out['l_agpct'] <= 0.25,
    '展開: 近3走の追い上げ幅が大きい(0.2以上)': out['m3_gain'] >= 0.2,
    # 馬場
    '馬場: 稍重〜不良': out['baba'] >= 1,
    '馬場: 稍重〜不良の芝': (out['baba'] >= 1) & (out['turf'] == 1),
    '馬場: 稍重〜不良のダート': (out['baba'] >= 1) & (out['turf'] == 0),
    # データの抜け
    '抜け: キャリア1戦': out['nrun'] == 1,
    '抜け: スピード指数なし(補正指数が欠損)': out['best_figadj'].isna(),
    '抜け: 今回の芝ダが初めて': (out['n_sameturf'] == 0) & (out['nrun'] > 0),
    '抜け: 今回の距離帯(±200m)が初めて': (out['n_distband'] == 0) & (out['nrun'] > 0),
    '抜け: 騎手の2歳戦の騎乗が20未満': out['jk_n'] < 20,
    '抜け: 父の産駒の走が50未満': out['sire_n'].fillna(0) < 50,
    '抜け: 間隔71日以上': out['interval'] > 70,
    '抜け: 馬体重が欠損': out['bw'].isna(),
    # 条件別(ユーザー決定 12/29: 距離帯などの条件別の補正を候補にする)
    '条件: 芝〜1400m': (out['turf'] == 1) & (out['dist'] <= 1400),
    '条件: 芝1500〜1800m': (out['turf'] == 1) & out['dist'].between(1500, 1800),
    '条件: 芝1900m〜': (out['turf'] == 1) & (out['dist'] >= 1900),
    '条件: ダ〜1400m': (out['turf'] == 0) & (out['dist'] <= 1400),
    '条件: ダ1500m〜': (out['turf'] == 0) & (out['dist'] >= 1500),
    '条件: 未勝利': out['class'] == '未勝利',
    '条件: 1勝クラス': out['class'] == '1勝',
    '条件: OP・重賞': ~out['class'].isin(['未勝利', '1勝']),
    '条件: 9頭以下': out['nfield'] <= 9,
    '条件: 16頭以上': out['nfield'] >= 16,
    '条件: 6〜8月': out['month'].between(6, 8),
    '条件: 11〜12月': out['month'] >= 11,
    # 参考(人気を使う。ユーザー決定 12/29 で候補にしない。比較の参考として並べるだけ)
    '参考: 人気5位以内(印の外なのに人気)': out['pop_rank'] <= 5,
}
rows = []
for nm, m in T.items():
    m = m.fillna(False).values
    x = out[m]; n = len(x)
    if n == 0:
        continue
    p = x['y_top3'].mean(); se = np.sqrt(base * (1 - base) / n)
    rows.append({'型': nm, '頭数(印の外)': n, '3着内': int(x['y_top3'].sum()), '3着内率': p, '印の外全体の3着内率': base,
                 '倍率': p / base, 'z': (p - base) / se, 'AI3着内率の平均': x['q_ai'].mean(), '市場3着内率の平均': x['q_mk'].mean(),
                 '印の外の3着内に占める割合': x['y_top3'].sum() / out['y_top3'].sum(),
                 # 第2段の補正に効くのは、AI 自身の3着内率より実際が高い(低い)型。z_AI = (実際 − AI3着内率の和) / sqrt(Σq(1−q))
                 '実際−AI': p - x['q_ai'].mean(),
                 'z_AI': (x['y_top3'].sum() - x['q_ai'].sum()) / np.sqrt((x['q_ai'] * (1 - x['q_ai'])).sum())})
r = pd.DataFrame(rows).sort_values('z_AI', ascending=False)
r.to_csv(OUT + 'outside_types.csv', index=False, encoding='utf-8-sig')
tot_top3 = int(d.groupby('race_key')['y_top3'].sum().sum())
print('races', d['race_key'].nunique(), '印の外', len(out), '印の外の3着内', int(out['y_top3'].sum()), '/ 3着内 全体', tot_top3,
      '印内3着内率', round(d.loc[d['ai_rank'] <= a.k, 'y_top3'].sum() / tot_top3, 4))
print(r.round(3).to_string())
