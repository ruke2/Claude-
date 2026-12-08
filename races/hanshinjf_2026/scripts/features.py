"""阪神JF の特徴量(README 事前登録 B1〜B5・B7・B8、補足・実装上の定義)。
各年の本番より前の走だけを使うことを assert する。
python3 -I scripts/features.py で out/hjf_features_2006_2025.csv と out/hjf2026_features.csv を作る。
"""
import os
import numpy as np
import pandas as pd

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'

BLOCKS = {
    'B1': ['前走着順log', '前走着差', '前走重賞', '前走人気log', '前走1着'],
    'B2': ['前走上がり順位率', '近2走上がり最小順位率'],
    'B3': ['芝1600以上出走', '芝1600以上勝利', '本番場芝出走', '前走距離差'],
    'B4': ['出走数', '勝利数', '無敗', '間隔log'],
    'B5': ['父HJF3着内率'],
    'B7': ['馬体重', '美浦'],
    'B8': ['枠位置'],
}
BLOCKS['B9'] = sum((BLOCKS[k] for k in ['B1', 'B2', 'B3', 'B4', 'B5', 'B7', 'B8']), [])
ALL_FEATS = BLOCKS['B9']
GRADED = {'G1', 'G2', 'G3', 'Jpn1', 'Jpn2', 'Jpn3', '重賞(格付けなし)'}


def venue(year):
    return '京都' if int(year) == 2024 else '阪神'  # J-02、補足


def horse_feats(runs, race_date, year):
    """runs: その馬の戦績(本番より前)。race_date: 本番の日付(Timestamp)"""
    r = runs.copy()
    r['日付'] = pd.to_datetime(r['日付'])
    assert (r['日付'] < race_date).all(), '本番以降の走が混入'
    r = r[pd.to_numeric(r['着順'], errors='coerce').notna()]  # 取消・除外を除く
    r = r.sort_values('日付', ascending=False).reset_index(drop=True)
    f = {k: np.nan for k in ALL_FEATS}
    n = len(r)
    f['出走数'] = n
    if n == 0:
        return f
    fin = pd.to_numeric(r['着順']).astype(float)
    f['勝利数'] = float((fin == 1).sum())
    f['無敗'] = float(f['勝利数'] == n)
    last = r.iloc[0]
    f['前走着順log'] = np.log(fin.iloc[0])
    td = pd.to_numeric(last['勝ち馬とのタイム差'], errors='coerce')
    f['前走着差'] = min(td, 2.0) if pd.notna(td) else np.nan
    f['前走重賞'] = float(last['格'] in GRADED)
    pop = pd.to_numeric(last['人気'], errors='coerce')
    f['前走人気log'] = np.log(pop) if pd.notna(pop) else np.nan
    f['前走1着'] = float(fin.iloc[0] == 1)
    rk = pd.to_numeric(r['上がり3F順位'], errors='coerce')
    nn = pd.to_numeric(r['上がり3F有効頭数'], errors='coerce')
    rate = (rk - 1) / (nn - 1)
    rate = rate.where(nn > 1)
    f['前走上がり順位率'] = rate.iloc[0]
    f['近2走上がり最小順位率'] = rate.iloc[:2].min()  # 欠損は除いて最小、両方欠損なら NaN
    turf = r['芝ダ'] == '芝'
    dist = pd.to_numeric(r['距離'])
    f['芝1600以上出走'] = float((turf & (dist >= 1600)).any())
    f['芝1600以上勝利'] = float((turf & (dist >= 1600) & (fin == 1)).any())
    f['本番場芝出走'] = float((turf & (r['場'] == venue(year))).any())
    f['前走距離差'] = abs(dist.iloc[0] - 1600)
    f['間隔log'] = np.log((race_date - last['日付']).days)
    return f


def sire_rate(res, sire, year, k=5):
    past = res[res['年'] < year]
    if len(past) == 0:
        return np.nan
    m = (past['着順'] <= 3).mean()
    s = past[past['父'] == sire]
    return ((s['着順'] <= 3).sum() + k * m) / (len(s) + k)


def build_past():
    res = pd.read_csv(R + 'data/hjf_results_2006_2025.csv', encoding='utf-8-sig')
    his = pd.read_csv(R + 'data/hjf_history_2006_2025.csv', encoding='utf-8-sig')
    res['着順'] = pd.to_numeric(res['着順'])
    rows = []
    for _, h in res.iterrows():
        y = int(h['年'])
        rd = pd.Timestamp(h['開催日'])
        runs = his[(his['年'] == y) & (his['馬名'] == h['馬名'])]
        f = horse_feats(runs, rd, y)
        f['父HJF3着内率'] = sire_rate(res, h['父'], y)
        f['馬体重'] = float(h['馬体重'])
        f['美浦'] = float(h['所属'] == '美浦')  # 外国は0(補足)
        f['枠位置'] = (h['馬番'] - 1) / (h['頭数'] - 1)
        rows.append({'年': y, '馬番': int(h['馬番']), '馬名': h['馬名'], '着順': int(h['着順']),
                     '単勝オッズ': float(h['単勝オッズ']), '人気': int(h['人気']), **f})
    d = pd.DataFrame(rows)
    # 全馬に戦績がある(新馬戦未出走の馬はいない)ことの確認
    assert (d['出走数'] >= 1).all()
    p = 1 / d['単勝オッズ']
    d['市場確率'] = p / p.groupby(d['年']).transform('sum')
    assert np.allclose(d.groupby('年')['市場確率'].sum(), 1)
    return d, res


def build_2026(res):
    ent = pd.read_csv(R + 'data/hjf2026_entries.csv', encoding='utf-8-sig')
    his = pd.read_csv(R + 'data/hjf2026_history.csv', encoding='utf-8-sig')
    rd = pd.Timestamp('2026-12-13')
    rows = []
    for _, e in ent.iterrows():
        runs = his[his['馬名'] == e['馬名']]
        f = horse_feats(runs, rd, 2026)
        f['父HJF3着内率'] = sire_rate(res, e['父'], 2026)
        f['馬体重'] = np.nan  # 当日発表
        f['美浦'] = float(e['所属'] == '美浦')
        f['枠位置'] = np.nan  # 枠順確定前
        rows.append({'年': 2026, '馬名': e['馬名'], '父': e['父'], '所属': e['所属'], **f})
    return pd.DataFrame(rows)


if __name__ == '__main__':
    os.makedirs(R + 'out', exist_ok=True)
    d, res = build_past()
    d.to_csv(R + 'out/hjf_features_2006_2025.csv', index=False, encoding='utf-8-sig')
    print('過去:', len(d), '行 欠損率(%):', (d[ALL_FEATS].isna().mean() * 100).round(1).to_dict())
    e = build_2026(res)
    e.to_csv(R + 'out/hjf2026_features.csv', index=False, encoding='utf-8-sig')
    print('2026:', len(e), '頭 欠損率(%):', (e[ALL_FEATS].isna().mean() * 100).round(1).to_dict())
