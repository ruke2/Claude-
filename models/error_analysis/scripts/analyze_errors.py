"""外れの分析(分析部、README 2章)。
AIモデル部の評価期間の予測(out/pred_test.csv)と特徴量(data/features.csv)、結果(data/runs_2yo.csv)を結合し、
状況ごとに AI と人気の成績差を集計する。

使い方:
  python3 -I scripts/analyze_errors.py --ai <models/ai_index のパス> [--model regression+v2+ped] [--years 2023-2025] [--out out/]
出力(out/):
  situ_horse.csv   馬単位の状況別: 3着内対数損失(AI・市場・差)、帯内AUC(AI)、頭数
  situ_race.csv    レース単位の状況別: Spearman(AI・人気順・差)
  big_miss.csv     AI が人気より大きく外した馬(見逃し・過大評価)の一覧
  miss_lift.csv    大きな外れの中で多い状況(全体比の倍率)
  residual_corr.csv 人気と AI の差(残差)と各量の相関
  residual_model.json 残差を特徴量で説明できる割合(交差検証 R2)
"""
import os, sys, json, argparse
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

ap = argparse.ArgumentParser()
ap.add_argument('--ai', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../ai_index'))
ap.add_argument('--model', default='regression+v2+ped')
ap.add_argument('--years', default='2023-2025')
ap.add_argument('--pred', default=None, help='予測ファイル(既定は <ai>/out/pred_test.csv)')
ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '../out/'))
args = ap.parse_args()
AI = os.path.abspath(args.ai) + '/'
OUT = os.path.abspath(args.out) + '/'
os.makedirs(OUT, exist_ok=True)
y0, y1 = [int(x) for x in args.years.split('-')]
BANDS = [1, 3, 6, 10, 20, 50, np.inf]


def ll(y, q):
    q = np.clip(q, 1e-6, 1 - 1e-6)
    return -(y * np.log(q) + (1 - y) * np.log(1 - q))


def pace_of(lap, dist):
    """前半3F − 後半3F(正ならスロー)。features.py の pace と同じ按分。"""
    try:
        v = [float(x) for x in str(lap).split('-')]
    except ValueError:
        return np.nan
    if len(v) < 4:
        return np.nan
    seg = [dist - 200 * (len(v) - 1)] + [200] * (len(v) - 1)
    cd, ct = 0, 0.0
    for L, t in zip(seg, v):
        if cd + L >= 600:
            return ct + t * (600 - cd) / L - sum(v[-3:])
        cd += L; ct += t
    return np.nan


# ---- 読み込み ----
pred = pd.read_csv(args.pred or AI + 'out/pred_test.csv', dtype={'race_key': str})
pred = pred[pred['model'] == args.model].copy()
pred['year'] = pred['date'].str[:4].astype(int)
pred = pred[pred['year'].between(y0, y1)]
feat = pd.read_csv(AI + 'data/features.csv', dtype={'race_key': str, 'horse_id': str}, low_memory=False)
runs = pd.read_csv(AI + 'data/runs_2yo.csv', dtype={'race_key': str, 'horse_id': str, '騎手ID': str}, low_memory=False)
fc = ['race_key', '馬番', 'horse_id', 'nrun', 'nwin', 'distdiff', 'l_dist', 'clv', 'l_clv', 'interval', 'l_sameturf', 'n_sameturf',
      'n_sameplace', 'n_distband', 'n', 'umapos', 'baba', 'samejockey', 'jk_rate', 'tr_rate', 'jk_n', 'female', 'month', 'sire_n',
      'bms_n', 'l_finpct', 'best_figadj', 'l_figadj', 'has_ped', 'place', 'placechange', 'bwdiff', 'kinryo', 'n_graded', 'top3rate',
      'l_pace', 'best_clv_win', 'l_fig', 'best_fig']
d = pred.merge(feat[fc], on=['race_key', '馬番'], how='left', validate='1:1')
assert d['nrun'].notna().all(), '特徴量の結合に失敗'
# 結果ページの補助(対象レースの事後情報: ペース・勝ち馬の4角位置・前走の人気)
r = runs[~runs["着順"].astype(str).str.contains("取消|除外")].copy()  # 取消・除外は前走に数えない(監査 L-8)
r['fin'] = pd.to_numeric(r['着順'], errors='coerce')
r = r.sort_values(['horse_id', '日付', 'race_key'])
r['人気'] = pd.to_numeric(r['人気'], errors='coerce'); r['単勝オッズ'] = pd.to_numeric(r['単勝オッズ'], errors='coerce')
r['l_pop'] = r.groupby('horse_id')['人気'].shift(1)   # 前走の人気(特徴量には使っていない。残差の説明にだけ使う)
r['l_odds'] = r.groupby('horse_id')['単勝オッズ'].shift(1)
r['l_jk'] = r.groupby('horse_id')['騎手ID'].shift(1)
r['c4'] = pd.to_numeric(r['通過'].astype(str).str.split('-').str[-1], errors='coerce')
d = d.merge(r[['race_key', '馬番', 'l_pop', 'l_odds', 'c4', '騎手', '騎手ID', '調教師', '馬場', '場', '頭数']], on=['race_key', '馬番'], how='left')
rr = runs.drop_duplicates('race_key').set_index('race_key')
d['race_pace'] = d['race_key'].map({k: pace_of(a, b) for k, a, b in zip(rr.index, rr['ラップ'], rr['距離'])})
win_c4 = r[r['fin'] == 1].groupby('race_key').apply(lambda g: (g['c4'] / g['頭数']).min())
d['win_c4pct'] = d['race_key'].map(win_c4)

# ---- 馬ごとの量 ----
d['ll_ai'] = ll(d['y_top3'], d['q_ai']); d['ll_mk'] = ll(d['y_top3'], d['q_mk'])
d['ll_diff'] = d['ll_ai'] - d['ll_mk']   # 正なら AI が人気より悪い
d['ai_rank'] = d.groupby('race_key')['s'].rank(ascending=False, method='first')
d['pop_rank'] = d.groupby('race_key')['odds'].rank(method='first')
d['nfield'] = d.groupby('race_key')['馬番'].transform('size')
# 残差: 市場の対数勝率 − AI の対数勝率(正なら人気が AI より高く評価)
d['resid'] = np.log(d['p_mk']) - np.log(d['p_ai'])
d['band'] = pd.cut(d['odds'], BANDS, right=False).astype(str)

# ---- 状況(馬単位)----
def cut(x, b, lab):
    return pd.cut(x, b, labels=lab, right=True).astype(str)

S = {}
S['距離変化'] = np.select([d['nrun'] == 0, d['distdiff'] <= -200, d['distdiff'] < 0, d['distdiff'] == 0, d['distdiff'] < 200],
                       ['初出走', '短縮200m以上', '短縮', '同距離', '延長200m未満'], '延長200m以上')
d['clv_up'] = d['clv'] - d['l_clv']
S['クラス変化'] = np.select([d['l_clv'].isna(), d['clv_up'] > 0, d['clv_up'] == 0], ['前走なし', '昇級', '同級'], '降級')
S['前走が新馬'] = np.where(d['l_clv'] == 0, '前走新馬', '前走新馬以外')
S['間隔'] = cut(d['interval'], [0, 14, 35, 70, 9999], ['〜14日', '15〜35日', '36〜70日', '71日〜'])
S['芝ダ替わり'] = np.select([d['n_sameturf'] == 0, d['l_sameturf'] == 0], ['今回の芝ダ初', '前走と芝ダ違い(経験あり)'], '芝ダ同じ')
S['初コース'] = np.where(d['n_sameplace'] == 0, '初の競馬場', '経験あり')
S['頭数'] = cut(d['nfield'], [0, 9, 13, 16, 18], ['〜9頭', '10〜13頭', '14〜16頭', '17〜18頭'])
S['馬場'] = d['馬場'].astype(str)
S['枠'] = cut(d['umapos'], [-0.01, 0.33, 0.67, 1.01], ['内', '中', '外'])
S['騎手'] = np.select([d['samejockey'].isna(), d['samejockey'] == 1], ['前走なし', '継続'], '乗り替わり')
S['キャリア'] = cut(d['nrun'], [-1, 1, 2, 4, 99], ['1戦', '2戦', '3〜4戦', '5戦〜'])
S['勝ち上がり'] = np.where(d['nwin'] > 0, '勝ち上がり済み', '未勝利')
S['騎手の格'] = cut(d['jk_rate'], [0, 0.2, 0.3, 0.4, 1], ['〜0.2', '0.2〜0.3', '0.3〜0.4', '0.4〜'])
S['父の産駒数'] = cut(d['sire_n'].fillna(0), [-1, 50, 300, 1e9], ['〜50走', '51〜300走', '300走〜'])
S['月'] = d['month'].astype(int).astype(str)
S['クラス'] = d['class'].astype(str)
S['芝ダ'] = np.where(d['turf'] == 1, '芝', 'ダ')
S['距離帯'] = cut(d['dist'], [0, 1400, 1800, 9999], ['〜1400', '1500〜1800', '1900〜'])
S['人気帯(単勝)'] = d['band']
S['馬体重増減'] = cut(d['bwdiff'], [-99, -8, 7, 99], ['−8kg以上減', '±6kg以内', '+8kg以上増'])
S['今回のペース(事後)'] = cut(d['race_pace'], [-99, -1.0, 1.0, 99], ['ハイ(前−後≦−1)', 'ミドル', 'スロー(前−後>1)'])
S['勝ち馬の4角(事後)'] = cut(d['win_c4pct'], [-0.01, 0.25, 0.6, 1.01], ['前(〜25%)', '中団', '後方(60%〜)'])
S['前走の人気(参考)'] = np.select([d['l_pop'].isna(), d['l_pop'] <= 1, d['l_pop'] <= 3, d['l_pop'] <= 6], ['前走なし', '1番人気', '2〜3番人気', '4〜6番人気'], '7番人気以下')
for k, v in S.items():
    d['S_' + k] = v


def band_auc(x):
    """帯内 AUC(ペア数重み)。帯の中でのスコアの識別力。"""
    num, den = 0.0, 0.0
    for _, b in x.groupby('band'):
        y = b['y_top3'].values
        p = y.sum(); n = len(y) - p
        if p and n:
            num += roc_auc_score(y, b['s']) * p * n; den += p * n
    return num / den if den else np.nan


rows = []
for k in S:
    for lv, x in d.groupby('S_' + k):
        rows.append({'切り口': k, '水準': lv, '頭数': len(x), '3着内': int(x['y_top3'].sum()),
                     'LL_AI平均': x['ll_ai'].mean(), 'LL_市場平均': x['ll_mk'].mean(), 'LL差(AI−市場)平均': x['ll_diff'].mean(),
                     'LL差の合計': x['ll_diff'].sum(), '帯内AUC_AI': band_auc(x),
                     '残差平均(log市場−logAI)': x['resid'].mean(), 'AI3着内率平均': x['q_ai'].mean(), '市場3着内率平均': x['q_mk'].mean(),
                     '実際の3着内率': x['y_top3'].mean()})
sh = pd.DataFrame(rows)
tot = d['ll_diff'].mean()
sh['全体比(LL差平均−全体)'] = sh['LL差(AI−市場)平均'] - tot
sh.to_csv(OUT + 'situ_horse.csv', index=False, encoding='utf-8-sig')

# ---- レース単位 ----
def race_sp(g):
    fin = g['fin'].fillna(len(g)).values
    if len(g) <= 2:
        return pd.Series({'sp_ai': np.nan, 'sp_pop': np.nan})
    return pd.Series({'sp_ai': spearmanr(g['s'], -fin).statistic, 'sp_pop': spearmanr(-g['odds'], -fin).statistic,
                      'ai1_win': float(fin[np.argmax(g['s'].values)] == 1), 'pop1_win': float(fin[np.argmin(g['odds'].values)] == 1)})
R = d.groupby('race_key').apply(race_sp)
rinfo = d.groupby('race_key').agg(year=('year', 'first'), turf=('turf', 'first'), dist=('dist', 'first'), cls=('class', 'first'), n=('nfield', 'first'),
                                  baba=('馬場', 'first'), place=('場', 'first'), pace=('race_pace', 'first'), win_c4=('win_c4pct', 'first'),
                                  month=('month', 'first'), fav_odds=('odds', 'min'), mean_nrun=('nrun', 'mean'),
                                  share_1run=('nrun', lambda x: (x <= 1).mean()), sp_ai_mk=('resid', lambda x: np.nan))
R = R.join(rinfo)
R['sp_diff'] = R['sp_ai'] - R['sp_pop']
RS = {
    '芝ダ': np.where(R['turf'] == 1, '芝', 'ダ'),
    '距離帯': cut(R['dist'], [0, 1400, 1800, 9999], ['〜1400', '1500〜1800', '1900〜']),
    'クラス': R['cls'].astype(str),
    '頭数': cut(R['n'], [0, 9, 13, 16, 18], ['〜9頭', '10〜13頭', '14〜16頭', '17〜18頭']),
    '馬場': R['baba'].astype(str),
    '月': R['month'].astype(int).astype(str),
    '1番人気の単勝': cut(R['fav_odds'], [0, 2, 3, 5, 999], ['〜2.0倍', '2.0〜3.0倍', '3.0〜5.0倍', '5.0倍〜']),
    'キャリア1戦の馬の割合': cut(R['share_1run'], [-0.01, 0.25, 0.5, 1.01], ['〜25%', '25〜50%', '50%〜']),
    '今回のペース(事後)': cut(R['pace'], [-99, -1.0, 1.0, 99], ['ハイ', 'ミドル', 'スロー']),
    '勝ち馬の4角(事後)': cut(R['win_c4'], [-0.01, 0.25, 0.6, 1.01], ['前', '中団', '後方']),
    '年': R['year'].astype(str),
}
rows = []
for k, v in RS.items():
    for lv, x in R.groupby(v):
        rows.append({'切り口': k, '水準': lv, 'レース数': len(x), 'Spearman_AI': x['sp_ai'].mean(), 'Spearman_人気': x['sp_pop'].mean(),
                     '差(AI−人気)': x['sp_diff'].mean(), '差の標準誤差': x['sp_diff'].std() / np.sqrt(len(x)),
                     'AI1位の勝率': x['ai1_win'].mean(), '1番人気の勝率': x['pop1_win'].mean()})
rows.append({'切り口': '全体', '水準': '全体', 'レース数': len(R), 'Spearman_AI': R['sp_ai'].mean(), 'Spearman_人気': R['sp_pop'].mean(),
             '差(AI−人気)': R['sp_diff'].mean(), '差の標準誤差': R['sp_diff'].std() / np.sqrt(len(R)), 'AI1位の勝率': R['ai1_win'].mean(), '1番人気の勝率': R['pop1_win'].mean()})
pd.DataFrame(rows).to_csv(OUT + 'situ_race.csv', index=False, encoding='utf-8-sig')
R.to_csv(OUT + 'race_level.csv', encoding='utf-8-sig')

# ---- 大きな外れ ----
# 見逃し: 3着内に来たのに、AI 順位が人気順位より 5 以上低い(人気は見ていた)
# 過大評価: AI 1〜3位なのに4着以下、かつ人気順位が AI より 5 以上低い(人気は見限っていた)
d['miss_type'] = np.select([(d['y_top3'] == 1) & (d['ai_rank'] - d['pop_rank'] >= 5),
                            (d['y_top3'] == 0) & (d['ai_rank'] <= 3) & (d['pop_rank'] - d['ai_rank'] >= 5)], ['見逃し', '過大評価'], '')
bm = d[d['miss_type'] != ''].sort_values(['miss_type', 'll_diff'], ascending=[True, False])
bm[['miss_type', 'race_key', 'date', 'race_name', 'class', 'turf', 'dist', '馬番', '馬名', 'fin', 'odds', 'pop_rank', 'ai_rank', 'AI指数',
    'll_diff', 'nrun', 'distdiff', 'interval', 'samejockey', 'clv_up', 'l_pop', 'jk_rate', '騎手', '調教師']].to_csv(OUT + 'big_miss.csv', index=False, encoding='utf-8-sig')
rows = []
for mt in ['見逃し', '過大評価']:
    base = d if mt == '過大評価' else d
    m = d['miss_type'] == mt
    for k in S:
        vc_all = d['S_' + k].value_counts(normalize=True)
        vc_m = d.loc[m, 'S_' + k].value_counts(normalize=True)
        for lv in vc_all.index:
            rows.append({'外れ': mt, '件数': int(m.sum()), '切り口': k, '水準': lv, '外れの中の割合': vc_m.get(lv, 0.0), '全体の割合': vc_all[lv],
                         '倍率': vc_m.get(lv, 0.0) / vc_all[lv], '該当頭数': int((d['S_' + k] == lv).sum()),
                         '該当の中の外れ率': (m & (d['S_' + k] == lv)).sum() / (d['S_' + k] == lv).sum()})
pd.DataFrame(rows).to_csv(OUT + 'miss_lift.csv', index=False, encoding='utf-8-sig')

# ---- 残差: 人気が知っていて AI が知らないもの ----
num = ['nrun', 'nwin', 'distdiff', 'interval', 'jk_rate', 'tr_rate', 'jk_n', 'sire_n', 'bms_n', 'l_finpct', 'best_figadj', 'l_figadj',
       'umapos', 'bwdiff', 'kinryo', 'top3rate', 'l_pop', 'l_odds', 'clv_up', 'samejockey', 'n_sameplace', 'n_sameturf', 'l_pace', 'AI指数']
rows = []
for c in num:
    x = d[[c, 'resid']].apply(pd.to_numeric, errors='coerce').dropna()
    rows.append({'量': c, 'n': len(x), 'Spearman(残差)': spearmanr(x[c], x['resid']).statistic})
# 残差は、AI が過小評価した馬で正。結果への寄与: 残差が AI の順位を補えるか(3着内との相関、AI 3着内率を固定した上で)
d['y_minus_qai'] = d['y_top3'] - d['q_ai']
for c in num + ['resid']:
    x = d[[c, 'y_minus_qai']].apply(pd.to_numeric, errors='coerce').dropna()
    rows.append({'量': c + ' →(実際−AI3着内率)', 'n': len(x), 'Spearman(残差)': spearmanr(x[c], x['y_minus_qai']).statistic})
pd.DataFrame(rows).to_csv(OUT + 'residual_corr.csv', index=False, encoding='utf-8-sig')

# 残差を、AI の特徴量(同じ特徴量)と前走の人気で説明できるか: LightGBM 5分割(レース単位)交差検証 R2
import lightgbm as lgb
sys.path.insert(0, AI + 'scripts')
from features import FEATS, FEATS_V2, FEATS_PED
FE = FEATS + FEATS_V2 + FEATS_PED
X = d[['race_key', '馬番']].merge(feat[['race_key', '馬番'] + FE], on=['race_key', '馬番'], how='left')
X['place'] = X['place'].astype('category')
races = d['race_key'].unique()
rng = np.random.default_rng(0)
fold = dict(zip(races, rng.integers(0, 5, len(races))))
fid = d['race_key'].map(fold).values
res = {}
P = dict(learning_rate=0.05, num_leaves=31, min_data_in_leaf=100, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, seed=0, verbose=-1, num_threads=4)
for name, cols in [('AIの特徴量だけ', FE), ('AIの特徴量+前走の人気・オッズ', FE + ['l_pop', 'l_odds'])]:
    XX = X[FE].copy()
    if 'l_pop' in cols:
        XX['l_pop'] = d['l_pop'].values; XX['l_odds'] = d['l_odds'].values
    XX['ai_s'] = d['s'].values
    yv = d['resid'].values
    pr = np.zeros(len(d))
    imp = np.zeros(XX.shape[1])
    for k in range(5):
        tr, te = fid != k, fid == k
        m = lgb.train(P, lgb.Dataset(XX[tr], yv[tr]), 300)
        pr[te] = m.predict(XX[te]); imp += m.feature_importance('gain')
    r2 = 1 - ((yv - pr) ** 2).sum() / ((yv - yv.mean()) ** 2).sum()
    top = pd.Series(imp, index=XX.columns).sort_values(ascending=False)
    res[name] = {'R2': float(r2), '重要度上位': {k: float(v / imp.sum()) for k, v in top.head(12).items()}}
res['残差の分散'] = float(d['resid'].var())
json.dump(res, open(OUT + 'residual_model.json', 'w'), ensure_ascii=False, indent=1)
d.to_csv(OUT + 'horse_level.csv.gz', index=False, encoding='utf-8-sig', compression='gzip')
print('rows', len(d), 'races', d['race_key'].nunique(), 'model', args.model, 'years', args.years)
print('LL_AI', d['ll_ai'].sum(), 'LL_mk', d['ll_mk'].sum(), 'Spearman AI', R['sp_ai'].mean(), 'pop', R['sp_pop'].mean())
print(json.dumps(res, ensure_ascii=False, indent=1))
