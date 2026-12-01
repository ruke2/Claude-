"""生の列(netkeiba から取得した 通算・G1成績・前走_* など)から 特徴_* 列を作る。
japancup/jc/features.py をチャンピオンズカップ(ダート)用に直したもの。定義は JC 版と同じで、列名だけ読み替える:
- 東京芝成績 → 中京ダ成績(特徴_中京ダ3着内率)、前走東京 → 前走中京、距離帯は ダ1600-2000成績
- G1中長距離成績 → ダG1距離帯成績、東京G1成績 → 中京G1成績
- ダート用の追加候補(列がある場合だけ): 特徴_ダ3着内率・特徴_ダG1_3着内率・特徴_初ダート・特徴_前走ダート・特徴_前走地方
- 前走G1・近3走G1G2最小着差 は JC 版と同じく 格 が G1(G2)のものだけを数える(JpnI は Jpn1 で、含めない)。
  JpnI を G1 とみなすかはモデル部が1年除外検証で決める(dirt_g1=True で G1・Jpn1、G2・Jpn2 を同列に扱う)
"""
import re
import numpy as np
import pandas as pd

ABROAD_EXCLUDE = ['門別', '帯広', '旭川', '岩見沢', '北見', '盛岡', '水沢', '上山', '三条', '足利', '宇都宮', '高崎', '浦和', '船橋', '大井',
                  '川崎', '金沢', '笠松', '名古屋', '園田', '姫路', '福山', '益田', '高知', '佐賀', '荒尾', '中津', '紀三井寺']
JRA = ['札幌', '函館', '福島', '新潟', '東京', '中山', '中京', '京都', '阪神', '小倉']
PREV = ['前走', '前々走', '3走前']


def split_record(s):
    """'18/5/10' → (出走, 勝, 3着内)"""
    m = re.match(r'^\s*(\d+)/(\d+)/(\d+)\s*$', str(s))
    return tuple(float(x) for x in m.groups()) if m else (np.nan, np.nan, np.nan)


def pace_diff(s):
    """'35.4-35.6' → 前半3F − 後半3F = −0.2(正ほどスロー)"""
    m = re.match(r'^\s*([\d.]+)\s*-\s*([\d.]+)\s*$', str(s))
    return float(m.group(1)) - float(m.group(2)) if m else np.nan


def add_record_columns(d, dist_col):
    for c in ['通算', 'G1成績', '中京ダ成績', dist_col, 'ダG1距離帯成績', '中京G1成績', '海外G1成績', 'ダ成績', '芝成績', 'ダG1成績', 'JpnI成績', '地方成績']:
        if c in d and f'{c}_出走' not in d:
            r = d[c].map(split_record)
            d[f'{c}_出走'], d[f'{c}_勝'], d[f'{c}_3着内'] = zip(*r) if len(r) else ([], [], [])
    return d


def margin(d, p):
    """着差。海外などで着差が無い走は着順から補う(1着 −0.1、2着以下 0.15×(着順−1))。上限3.0"""
    g = pd.to_numeric(d[f'{p}_着差'], errors='coerce')
    r = pd.to_numeric(d[f'{p}_着順'], errors='coerce')
    g = g.fillna(pd.Series(np.where(r == 1, -0.1, 0.15 * (r - 1)), index=d.index))
    return g.clip(upper=3.0)


def build(d, dist_col='ダ1600-2000成績', overwrite=False, foreign_unknown=True, foreign_tokyo_nan=False, dirt_g1=False):
    d = add_record_columns(d.copy(), dist_col)
    f = {}
    rate = lambda a, b: np.where(d[b] > 0, d[a] / d[b].where(d[b] > 0, 1), 0.0)
    f['前走着差'] = margin(d, '前走')
    G1S = ['G1', 'Jpn1'] if dirt_g1 else ['G1']
    f['前走G1'] = d['前走_格'].isin(G1S).astype(float)
    gaps = []
    for p in PREV:
        g = margin(d, p)
        gaps.append(g.where(d[f'{p}_格'].isin(G1S + (['G2', 'Jpn2'] if dirt_g1 else ['G2']))))
    f['近3走G1G2最小着差'] = pd.concat(gaps, axis=1).min(axis=1).fillna(3.0).clip(-1.0, 3.0)  # G1・G2なしは3.0
    f['G1勝利数'] = d['G1成績_勝'].clip(upper=5)
    f['G1連対圏率'] = rate('G1成績_3着内', 'G1成績_出走')
    f['G1出走なし'] = (d['G1成績_出走'] == 0).astype(float)
    f['中京ダ3着内率'] = rate('中京ダ成績_3着内', '中京ダ成績_出走')
    f['通算勝率'] = rate('通算_勝', '通算_出走')
    f['3歳'] = (d['齢'] == 3).astype(float)
    f['6歳以上'] = (d['齢'] >= 6).astype(float)
    f['牝馬'] = (d['性'] == '牝').astype(float)
    f['前走人気'] = pd.to_numeric(d['前走_人気'], errors='coerce')
    f['近3走平均着順'] = pd.concat([pd.to_numeric(d[f'{p}_着順'], errors='coerce') for p in PREV], axis=1).fillna(18).clip(upper=18).mean(axis=1)  # 欠損は18、上限18
    f['美浦所属'] = (d['所属'] == '東').astype(float)
    place = d['前走_場'].astype(str)
    f['前走海外'] = (~place.isin(JRA) & ~place.isin(ABROAD_EXCLUDE) & ~place.str.contains('(地)', regex=False)
                    & d['前走_場'].notna()).astype(float)
    f['前走中京'] = (place == '中京').astype(float)
    f['上がり差'] = d['展開_上がり差']
    f['初角率'] = d['展開_初角率']
    # JC 用の追加候補(scripts/fetch_netkeiba.py の追加列がある場合だけ。README 5.2)
    if '前走から同騎手' in d:
        f['乗替'] = 1 - pd.to_numeric(d['前走から同騎手'], errors='coerce')
        f['ダG1距離帯3着内率'] = rate('ダG1距離帯成績_3着内', 'ダG1距離帯成績_出走')
        f['中京G1_3着内率'] = rate('中京G1成績_3着内', '中京G1成績_出走')
        f['海外G1_3着内率'] = rate('海外G1成績_3着内', '海外G1成績_出走')
        # 前走脚余し: 前走でレースの後半3Fより速く上がった分(秒、0未満は0)× 前走の4角率(後ろにいたほど大きい)
        f['前走脚余し'] = ((pd.to_numeric(d['前走_後半3F'], errors='coerce') - pd.to_numeric(d['前走_上り'], errors='coerce'))
                       .clip(lower=0, upper=2.0) * pd.to_numeric(d['前走_4角率'], errors='coerce'))  # 上限2秒
        f['間隔日数log'] = np.log(pd.to_numeric(d['間隔日数'], errors='coerce').clip(lower=7))
    if 'ダ成績' in d:
        f['ダ3着内率'] = rate('ダ成績_3着内', 'ダ成績_出走')
        f['ダG1_3着内率'] = rate('ダG1成績_3着内', 'ダG1成績_出走')
        f['初ダート'] = pd.to_numeric(d['初ダート'], errors='coerce').fillna(0).astype(float)
        f['前走ダート'] = pd.to_numeric(d['前走ダート'], errors='coerce').fillna(0).astype(float)
        f['前走地方'] = pd.to_numeric(d['前走地方'], errors='coerce').fillna(0).astype(float)
    if '外国馬' not in d:
        d['外国馬'] = 0.0
    if foreign_unknown:
        # netkeiba に戦績が1走も無い外国馬は、成績の項目を 0 ではなく欠損にする(model.fit が学習年の平均で補う)。
        # 前走が海外であることは確定しているので 前走海外=1・前走中京=0 とする
        unk = (pd.to_numeric(d['外国馬'], errors='coerce') == 1) & ~(d['通算_出走'] > 0)
        if unk.any():
            for k in f:
                if k not in ('3歳', '6歳以上', '牝馬', '美浦所属', '前走海外', '前走中京', '前走ダート', '前走地方', '初ダート'):
                    f[k] = pd.Series(f[k], index=d.index).astype(float).mask(unk)
            f['前走海外'] = pd.Series(f['前走海外'], index=d.index).mask(unk, 1.0)
            f['前走中京'] = pd.Series(f['前走中京'], index=d.index).mask(unk, 0.0)
    if foreign_tokyo_nan:
        # 中京ダートを走ったことのない外国馬は、中京ダ3着内率を 0 ではなく欠損にする(学習年の平均で補う。共通 K-12 の読み替え)
        nt = (pd.to_numeric(d['外国馬'], errors='coerce') == 1) & ~(d['中京ダ成績_出走'] > 0)
        f['中京ダ3着内率'] = pd.Series(f['中京ダ3着内率'], index=d.index).astype(float).mask(nt)
    for k, v in f.items():
        col = '特徴_' + k
        if overwrite or col not in d or d[col].isna().all():
            d[col] = v
    return d
