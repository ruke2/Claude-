"""予想ダッシュボードのデータ集約(ダッシュボード部)。

使い方(リポジトリのどこからでも):
    git fetch origin claude/hq claude/race-championscup_2026 claude/race-hanshinjf_2026 claude/model-ai-index
    python3 dashboard/build.py            # dashboard/data/*.json を作り直す
    python3 dashboard/build.py --check    # 作り直さず、検算だけ行う

方針:
- 数値はすべてリポジトリのファイルから読む。手で書き写した数値は無い。
- 読み元は作業ツリーではなく git の参照(ブランチ)。レースごとに候補の参照のうち、そのフォルダを
  最後に更新した参照を使い、参照名・コミット・コミット日時を出典として残す(sources.json)。
- 1年除外などの検証値は、各レースのスクリプトを一時フォルダ(git archive)で再実行して得る。
  リポジトリの作業ツリーは変えない。再実行の合計値は README の記載値と照合する(assert)。
- README・KNOWLEDGE の文章(判断・理由・教訓)は、行をそのまま引用し、ファイルと行番号を残す。
"""
import argparse, io, json, os, re, shutil, subprocess, sys, tarfile, tempfile
from datetime import datetime, timezone, timedelta

import numpy as np
import pandas as pd

ROOT = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True,
                      cwd=os.path.dirname(os.path.abspath(__file__))).stdout.strip()
OUT = os.path.join(ROOT, 'dashboard', 'data')
JST = timezone(timedelta(hours=9))

# ---------------------------------------------------------------- 設定
# レースごとの読み元。refs は候補(先頭ほど優先ではなく、フォルダを最後に更新した参照を使う)。
RACES = [
    {'key': 'japancup_2026', 'adapter': 'japancup', 'dir': 'japancup',
     'refs': ['origin/claude/hq', 'HEAD'],
     # 当日予想を出した時点のコード(学習 2006〜2025年)。README 10章の当日11:35の印を再現する。
     'raceday_commit': '307b3b6'},
    {'key': 'championscup_2026', 'adapter': 'races', 'dir': 'races/championscup_2026',
     'refs': ['origin/claude/race-championscup_2026', 'origin/claude/hq', 'HEAD']},
    {'key': 'hanshinjf_2026', 'adapter': 'hanshinjf', 'dir': 'races/hanshinjf_2026',
     'refs': ['origin/claude/race-hanshinjf_2026', 'origin/claude/hq', 'HEAD']},
]
# 歴代の結果データの無いレース(AI 指数の参考表示と結果だけ)
RACES_AI_ONLY = [
    {'key': 'asahifs_2026', 'dir': 'races/asahifs_2026', 'refs': ['origin/claude/race-asahifs_2026', 'origin/claude/hq'],
     'ai_refs': ['origin/claude/race-asahifs_2026-aiindex'], 'ai_dir': 'races/asahifs_2026/aiindex/out',
     'ai_pattern': r'ai_index_asahifs2026_(\d{4}w?)(_fixed)?\.csv', 'history_file': 'data/afs_results_2006_2025.csv',
     # 短評(馬名・短評の CSV)と全体の見立て(Markdown)。AI 指数と同じ日付のものを使う。ファイル名は朝日杯FS チャットと調整中
     'comment_csv': r'comments_asahifs2026_(\d{4}w?)\.csv', 'comment_md': r'overview_asahifs2026_(\d{4}w?)\.md',
     'odds_csv': r'ai_odds_asahifs2026_(\d{4}(?:_\d{4})?)\.csv',  # いずれもレースのフォルダの out/(最新の日付を使う)
     'quotes': [(r'^- \d{4}-\d\d-\d\d\(統括室経由のユーザー決定\)', '判断'), (r'^- \d{4}-\d\d-\d\d \d\d:\d[\dx] JST AI指数担当', 'AI 指数の状況')],
     'analysis_refs': ['origin/claude/race-asahifs_2026-analysis'], 'analysis_dir': 'races/asahifs_2026/analysis/out', 'analysis_md': r'post_.*\.md'},
]
RACES_AI_ONLY.append(
    {'key': 'arima_2026', 'dir': 'races/arima_2026', 'refs': ['origin/claude/race-arima_2026', 'origin/claude/hq'],
     'ai_refs': ['origin/claude/race-arima_2026-aiindex'], 'ai_dir': 'races/arima_2026/aiindex/out',
     # 古馬版(C4)は2歳版とは別のモデル: 2歳版の README の引用・評価は付けない。版・学習データは表と同じ日付の _meta.json から
     'ai_family': 'old', 'ai_model_name': '古馬版 AI 指数',
     'analysis_refs': ['origin/claude/race-arima_2026-analysis'], 'analysis_dir': 'races/arima_2026/analysis/out', 'analysis_md': r'post_有馬記念2026\.md',
     # 振り返り(レース別チャット): 総括の章と、論点の章の 展開 の箇条書き。要因の点数は指定の6頭・列だけ
     'review_md': 'out/review_arima2026.md', 'review_sections': [r'^## 5\. 総括'], 'review_bullets': [(r'^## 4\. ', r'^- 展開')],
     'review_shap': ('out/shap_groups_result_arima2026.csv', ['クロワデュノール', 'バステール', 'ダノンデサイル', 'マスカレードボール', 'ゴリアット', 'ヴェルテンベルク'],
                     ['騎手', '3着内率系', '近走着差', '格', '馬場', '枠', '合計']),
     # ユーザー決定(2026-12-24): C4 を条件付きで正式採用。当日版(この日付以降の版)から正式版として表示する
     # 各行: (参照の候補, 行の形, 見出し)。統括室の記録と、レース別チャットの記録(条件=検証部の意見)
     'decision': {'path': 'races/arima_2026/README.md', 'formal_from': '1227',
                  'pats': [(['origin/claude/hq'], r'^- 古馬版 C4\(', 'adopt'),
                           (['origin/claude/race-arima_2026'], r'^- 2026-12-24 18:4x JST ユーザー決定', '採用の条件(検証部の意見、レース別チャットの記録)'),
                           (['origin/claude/hq'], r'^- 12/27 の最終表示は', '最終表示の時刻')]},
     'ai_eval': {'rank': 'eval_old_rank.csv', 'boot': 'eval_old_boot.csv', 'cand': 'C4',
                 'targets': ['主対象 2023〜2025', '主対象 2026(確認)', '芝 G1・G2 2000〜2500 2023〜2025', '中山芝2500 2020〜2026']},
     'ai_pattern': r'ai_index_arima2026_(\d{4}w?)(_fixed)?\.csv', 'history_file': 'data/arima_results_2006_2025.csv',
     'comment_csv': r'comments_arima2026_(\d{4}w?)\.csv', 'comment_md': r'overview_arima2026_(\d{4}w?)\.md',
     'odds_csv': r'ai_odds_arima2026_(\d{4}(?:_\d{4})?)\.csv',
     # JRA から取ったオッズそのもの(data/)。out/ の表より新しい日付ならこちらを使う
     'odds_real': r'odds_(\d{4})_real\.csv',
     'quotes': [(r'^- \d{4}-\d\d-\d\d\(統括室経由のユーザー決定\)', '判断')]})
AI_INDEX = {'dir': 'models/ai_index', 'refs': ['origin/claude/model-ai-index', 'origin/claude/hq', 'HEAD'],
            # レースごとに使う出力(先頭から、あるものを使う)。統括室の指示 12/11: 期限版 v2_ped
            'files': {'hanshinjf_2026': ['ai_index_hjf2026_regression_v2_ped.csv']},
            # レース別チャットが当日に作る参考表示(AI 指数+当日オッズ)。あれば最新のものでオッズ・人気を足し、AI 値の一致を検算する
            'race_files': {'hanshinjf_2026': ('races/hanshinjf_2026', r'ai_index_hjf2026_\d{4}\.csv')},
            # 参考値である旨・人気順を超える情報が確認できていない旨を README から引用する行
            'quotes': [r'^- 評価\(7章\)では人気順を超える情報は確認できていない', r'^- 結論: 血統と騎手ID の補正を入れても', r'^- 要因は SHAP 値'],
            # 他のレースの記録にある注記を、統括室の指示で載せるもの(レース, 参照の候補, ファイル, 行の形, 前置き)
            'shared_notes': [('hanshinjf_2026', ['origin/claude/race-hanshinjf_2026', 'origin/claude/hq'], 'races/hanshinjf_2026/README.md',
                              r'^- 注記\(2026-12-22、統括室経由\): ここの AI 指数', '阪神JF の AI 指数(表示中の値)は、修正前の2歳版 features.py で作った旧版の数値で、best_* 系11個の欠損の扱いの不具合を含む。修正は 2026-12-24 にユーザーが採用した(決定の原文と影響の数値は 影響 の段落)。以下は阪神JFの記録の原文(採用前の記述)。'),
                             ('asahifs_2026', ['origin/claude/race-asahifs_2026', 'origin/claude/hq'], 'races/asahifs_2026/README.md',
                              r'^- 2歳版 AI 指数の features\.py に不具合', '朝日杯FS の AI 指数(表示中の値)は、修正前の2歳版 features.py で作った旧版の数値で、best_* 系11個の欠損の扱いの不具合を含む。修正は 2026-12-24 にユーザーが採用した(決定の原文と影響の数値は 影響 の段落)。以下は朝日杯FSの記録の原文(採用前の記述)。')]}



# ---------------------------------------------------------------- git
def git(*a, binary=False):
    r = subprocess.run(['git', '-c', 'core.quotePath=false', *a], cwd=ROOT, capture_output=True, text=not binary)
    if r.returncode != 0:
        raise RuntimeError(f'git {" ".join(a)}: {r.stderr}')
    return r.stdout


def ref_ok(ref):
    return subprocess.run(['git', 'rev-parse', '--verify', '--quiet', ref + '^{commit}'], cwd=ROOT,
                          capture_output=True).returncode == 0


def pick_ref(refs, path):
    """path を最後に更新した参照(同時刻なら候補の先の方)。"""
    best = None
    for r in refs:
        if not ref_ok(r):
            continue
        ct = git('log', '-1', '--format=%ct', r, '--', path).strip()
        if not ct:
            continue
        if best is None or int(ct) > best[1]:
            best = (r, int(ct))
    if best is None:
        raise SystemExit(f'{path} を含む参照が見つからない: {refs}')
    r = best[0]
    sha = git('rev-parse', r).strip()
    last = git('log', '-1', '--format=%H %cI', r, '--', path).split()
    return {'参照': r, 'コミット': sha[:12], 'フォルダの最終更新コミット': last[0][:12], 'フォルダの最終更新日時': last[1]}


def pick_race_ref(refs, d):
    """レースのフォルダの参照。データ(出馬表・結果・歴代)を持つのはレース別チャットで、統括室の参照が README だけ新しいことがあるので、
    data/ があればその更新で選ぶ(無ければフォルダ全体の更新で選ぶ)。"""
    try:
        return pick_ref(refs, d + '/data')
    except SystemExit:
        return pick_ref(refs, d)


def exists(ref, path):
    return subprocess.run(['git', 'cat-file', '-e', f'{ref}:{path}'], cwd=ROOT, capture_output=True).returncode == 0


def show(ref, path):
    return git('show', f'{ref}:{path}', binary=True)


def csv(ref, path, **kw):
    return pd.read_csv(io.BytesIO(show(ref, path)), encoding='utf-8-sig', **kw)


def text(ref, path):
    return show(ref, path).decode('utf-8-sig')


def ls(ref, path):
    out = git('ls-tree', '--name-only', f'{ref}:{path}') if exists(ref, path) else ''
    return [x for x in out.splitlines() if x]


def archive(ref, path, dest):
    data = git('archive', ref, path, binary=True)
    tarfile.open(fileobj=io.BytesIO(data)).extractall(dest, filter='data')
    return os.path.join(dest, path)


def run(cmd, cwd):
    r = subprocess.run([sys.executable, '-I', *cmd], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f'{cmd} @ {cwd}\n{r.stdout[-2000:]}\n{r.stderr[-3000:]}')
    return r.stdout


# ---------------------------------------------------------------- 文章の引用
def quote_lines(ref, path, pattern, children=True):
    """pattern に合う箇条書きの行(と、その下の字下げされた行)を、そのまま返す。"""
    lines = text(ref, path).splitlines()
    out = []
    for i, ln in enumerate(lines):
        if re.search(pattern, ln):
            block = [ln]
            ind = len(ln) - len(ln.lstrip())
            j = i + 1
            while children and j < len(lines) and lines[j].strip() and (len(lines[j]) - len(lines[j].lstrip())) > ind:
                block.append(lines[j]); j += 1
            out.append({'本文': '\n'.join(block), '出典': f'{path}:{i + 1}'})
    return out


def knowledge_items(ref, path, prefix):
    """KNOWLEDGE.md の番号付き項目(- **K-11 ...** / - C-19 ... / - J-01 ...)。"""
    lines = text(ref, path).splitlines()
    out, sec = [], ''
    pat = re.compile(r'^- (?:\*\*)?(' + prefix + r'-\d+)(?:\s*→\s*更新[^*:]*)?\s*([^*:：]*)(?:\*\*)?[:：]?\s*(.*)$')
    for i, ln in enumerate(lines):
        if ln.startswith('## '):
            sec = ln[3:].strip()
        m = pat.match(ln)
        if m:
            body = [ln]
            j = i + 1
            while j < len(lines) and lines[j].startswith('  '):
                body.append(lines[j]); j += 1
            out.append({'番号': m.group(1), '見出し': m.group(2).strip(), '章': sec,
                        '本文': '\n'.join(body), '出典': f'{path}:{i + 1}'})
    return out


# ---------------------------------------------------------------- 評価の計算
def pl_nll(pw, top):
    """上位3着の Plackett-Luce 負対数尤度。pw: {馬: 勝率}、top: 1〜3着の馬。"""
    rem, s = 1.0, 0.0
    for h in top:
        s -= np.log(pw[h] / rem); rem -= pw[h]
    return float(s)


def ll3(p3, top):
    """3着内対数損失(頭数平均)。"""
    return float(-np.mean([np.log(p3[h]) if h in top else np.log(1 - p3[h]) for h in p3]))


def harville(w):
    w = np.asarray(w, float); w = w / w.sum(); n = len(w); p3 = w.copy()
    for i in range(n):
        for j in range(n):
            if j == i: continue
            pj = w[j] / (1 - w[i])
            p3[j] += w[i] * pj
            for k in range(n):
                if k in (i, j): continue
                p3[k] += w[i] * pj * w[k] / (1 - w[i] - w[j])
    assert abs(p3.sum() - 3) < 1e-9
    return w, p3


def market(odds):
    inv = 1 / np.asarray(odds, float)
    return harville(inv)


MARKS = ['◎', '○', '▲', '▲', '△', '△', '☆', '☆']


def marks_from(p3):
    order = np.argsort(-np.asarray(p3), kind='stable')
    out = [''] * len(p3)
    for r, i in enumerate(order[:8]):
        out[i] = MARKS[r]
    return out


def num(x):
    try:
        v = float(x)
        return None if np.isnan(v) else v
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- 出力の入れ物
class Out:
    def __init__(self):
        self.t = {k: [] for k in ['races', 'picks', 'history_races', 'history_runners', 'backtest',
                                  'live_eval', 'bets', 'notes', 'sources', 'checks', 'ai_eval']}

    def add(self, k, rows):
        self.t[k].extend(rows if isinstance(rows, list) else [rows])

    def check(self, race, item, expected, got, ok=None, note=''):
        ok = (expected == got) if ok is None else ok
        self.t['checks'].append({'race_key': race, '検算': item, '期待値': str(expected), '計算値': str(got),
                                 '結果': '一致' if ok else '不一致', '注記': note})
        if not ok:
            print(f'[検算 不一致] {race} {item}: 期待 {expected} / 計算 {got}', file=sys.stderr)
        return ok


def src_row(o, race, kind, ref, path, info, note=''):
    o.add('sources', {'race_key': race, '種類': kind, '参照': info['参照'], 'コミット': info['コミット'],
                      'ファイル': path, '注記': note})


def runner_rows(race, df, cols):
    rows = []
    for _, r in df.iterrows():
        rows.append({'race_key': race, **{k: (None if (isinstance(r.get(v), float) and np.isnan(r.get(v))) else
                                               (r.get(v).item() if hasattr(r.get(v), 'item') else r.get(v)))
                                           for k, v in cols.items() if v in df.columns}})
    return rows


def hist_race_rows(race, runners, meta_by_year):
    """歴代の各年の要約(勝ち馬・1番人気の着順・3着内の人気など)を、全頭データから計算する。"""
    out = []
    df = pd.DataFrame(runners)
    for y, g in df.groupby('年'):
        g = g[pd.to_numeric(g['着順'], errors='coerce').notna()].copy()
        if g.empty:
            continue
        g['着'] = pd.to_numeric(g['着順']); g = g.sort_values('着')
        top = g[g['着'] <= 3]
        fav = g[g['人気'] == 1]
        w = g[g['着'] == 1].iloc[0]
        row = {'race_key': race, '年': int(y), '頭数': int(len(g)),
               '1着': w['馬名'], '1着_人気': num(w['人気']), '1着_単勝': num(w.get('単勝オッズ')),
               '2着': ' / '.join(g[g['着'] == 2]['馬名']), '2着_人気': num(g[g['着'] == 2]['人気'].min()),
               '3着': ' / '.join(g[g['着'] == 3]['馬名']), '3着_人気': num(g[g['着'] == 3]['人気'].min()),
               '3着内の人気の合計': num(top['人気'].sum()),
               '1番人気の着順': int(fav['着'].iloc[0]) if len(fav) else None,
               '1番人気の馬名': fav['馬名'].iloc[0] if len(fav) else None,
               '馬場': g['馬場'].dropna().iloc[0] if '馬場' in g and g['馬場'].notna().any() else None}
        row.update(meta_by_year.get(int(y), {}))
        out.append(row)
    return out


# ---------------------------------------------------------------- ジャパンカップ
def jc(o, cfg, tmp):
    race, d = cfg['key'], cfg['dir']
    info = pick_race_ref(cfg['refs'], d); ref = info['参照']
    o.add('sources', {'race_key': race, '種類': 'レースのフォルダ', '参照': ref, 'コミット': info['コミット'],
                      'ファイル': d + '/', '注記': f"フォルダの最終更新 {info['フォルダの最終更新コミット']}({info['フォルダの最終更新日時']})"})
    readme = f'{d}/README.md'

    # 歴代の結果(全頭)
    data = csv(ref, f'{d}/data/japancup_1990_2026_data.csv')
    ids = csv(ref, f'{d}/data/race_ids.csv')
    bias = csv(ref, f'{d}/data/japancup_bias_1990_2026.csv')
    data = data[pd.to_numeric(data['着順'], errors='coerce').notna() | (data['年'] == 2026)]
    runners = runner_rows(race, data, {'年': '年', '着順': '着順', '枠': '枠', '馬番': '馬番', '馬名': '馬名',
                                       '性': '性', '齢': '齢', '騎手': '騎手', '人気': '人気', '単勝オッズ': '単勝オッズ',
                                       '複勝払戻': '複勝払戻', '馬場': '馬場', '外国馬': '外国馬'})
    o.add('history_runners', runners)
    pace = data.groupby('年')['展開_本番ペース'].first() if '展開_本番ペース' in data else {}
    meta = {}
    for _, r in ids.iterrows():
        y = int(r['年'])
        b = bias[bias['年'] == y]
        meta[y] = {'開催日': r['開催日'], 'race_id': str(r['race_id']), '競馬場': '東京', 'コース': '芝2400',
                   'レース名': r['レース名'], '出典URL': f"https://db.netkeiba.com/race/{r['race_id']}/",
                   '一覧URL': r['出典URL'],
                   '本番ペース(前半3F−後半3F)': num(pace.get(y)) if len(pace) else None,
                   '当日の前残り度': num(b['前残り度'].iloc[0]) if len(b) else None,
                   '当日の内外度': num(b['内外度'].iloc[0]) if len(b) else None}
    o.add('history_races', hist_race_rows(race, runners, meta))
    src_row(o, race, '歴代の結果(全頭)', ref, f'{d}/data/japancup_1990_2026_data.csv', info, '1990〜2026年。取消・除外は除く')
    src_row(o, race, 'race_id と出典', ref, f'{d}/data/race_ids.csv', info)
    src_row(o, race, '当日バイアス', ref, f'{d}/data/japancup_bias_1990_2026.csv', info)

    # 1年除外検証(採用モデル、2006〜2026年)を一時フォルダで再実行
    w = archive(ref, d, os.path.join(tmp, 'jc_now'))
    lo = os.path.join(tmp, 'jc_loyo.csv')
    summ = json.loads(run(['scripts/loyo.py', 'data/japancup_1990_2026_data.csv', '--out', lo], w))
    r = pd.read_csv(lo, encoding='utf-8-sig')
    o.check(race, '1年除外 PL合計(README 10.1)', 110.393, summ['PL負対数尤度'])
    o.check(race, '1年除外 人気だけ PL合計(README 10.1)', 111.732, summ['PL負対数尤度_人気だけ'])
    o.add('backtest', backtest_rows(race, r, 'p3', 'p3人気だけ', 'PL', 'PL人気だけ',
                                    'A0 採用モデル(学習2006〜2026年・λ=30・基本+当日バイアス)', '1年除外',
                                    f'{d}/scripts/loyo.py を {ref}({info["コミット"]})で再実行'))

    # 2026年の当日予想(11:35)を、予想を出した時点のコードで再現する
    rc = cfg['raceday_commit']
    w2 = archive(rc, d, os.path.join(tmp, 'jc_raceday'))
    run(['scripts/train.py', 'data/japancup_1990_2026_data.csv', '--year', '2026', '--outdir', 'out'], w2)
    res = csv(ref, f'{d}/data/result_2026.csv')
    fin = os.path.join(tmp, 'jc_final_odds.csv')
    res[['馬番', '馬名', '単勝オッズ']].to_csv(fin, index=False, encoding='utf-8-sig')
    ln = quote_lines(ref, readme, r'当日11:35時点の印', children=False)
    assert len(ln) == 1, ln
    m = re.search(r'前残り度([−\-+]?[\d.]+)・内外度([−\-+]?[\d.]+)', ln[0]['本文'])
    fb, io_ = [float(x.replace('−', '-')) for x in m.groups()]
    pub = re.search(r'[:：]\s*((?:[◎○▲△☆]\d+\s*)+)', ln[0]['本文']).group(1).split()

    def score(odds_csv, name):
        outp = os.path.join(w2, 'out', name)
        run(['scripts/score_day.py', 'out/model_2026.json', 'out/japancup_2026_tenkai.csv', odds_csv,
             '--fb', str(fb), '--io', str(io_), '--umaban', 'data/umaban_1126.csv', '--out', outp], w2)
        return pd.read_csv(outp, encoding='utf-8-sig')

    t = score('data/odds_1129_1135_real.csv', 'day_1129_1135.csv')
    got = [f"{mk}{int(u)}" for mk, u in zip(t['印'], t['馬番']) if isinstance(mk, str) and mk]
    o.check(race, '当日11:35の印の再現(README 10章)', ' '.join(pub), ' '.join(got),
            note=f'コミット {rc} のコードで学習2006〜2025年、平均ペース、前残り度{fb}・内外度{io_}')
    resd = res.set_index('馬名')
    for i, h in t.reset_index(drop=True).iterrows():
        rr = resd.loc[h['馬名']] if h['馬名'] in resd.index else None
        o.add('picks', {'race_key': race, '時点': '2026-11-29 11:35 当日オッズ', '公表': '公表した予想',
                        '馬番': int(h['馬番']), '馬名': h['馬名'], '印': h['印'] if isinstance(h['印'], str) else '',
                        '人気': int(h['人気']), '単勝オッズ': num(h['単勝オッズ']),
                        '3着内スコア': round(float(h['3着内スコア']), 3), '推定勝率%': round(float(h['推定勝率%']), 3),
                        '人気だけ3着内%': round(float(h['人気だけ3着内%']), 3), 'モデル/人気': num(h['モデル/人気']),
                        '着順': int(rr['着順']) if rr is not None else None,
                        '確定人気': int(rr['人気']) if rr is not None else None,
                        '確定単勝': num(rr['単勝オッズ']) if rr is not None else None,
                        'モデル順位': i + 1})
    o.add('sources', {'race_key': race, '種類': '2026年の当日予想(再現)', '参照': rc, 'コミット': git('rev-parse', rc).strip()[:12],
                      'ファイル': f'{d}/scripts/train.py → score_day.py(data/odds_1129_1135_real.csv)',
                      '注記': f'README 10章の印({" ".join(pub)})と一致を確認。出力ファイルはリポジトリに無いため再計算した'})
    src_row(o, race, '2026年の結果', ref, f'{d}/data/result_2026.csv', info)

    # 事後評価: 11:35 オッズ・確定オッズで、モデルと人気だけ
    top = res.sort_values('着順')['馬名'].head(3).tolist()
    tf = score(fin, 'day_final.csv')
    for label, tt, od in [('11:35 当日', t, dict(zip(t['馬名'], t['単勝オッズ']))), ('確定', tf, dict(zip(res['馬名'], res['単勝オッズ'])))]:
        pw = dict(zip(tt['馬名'], tt['推定勝率%'] / 100)); p3 = dict(zip(tt['馬名'], tt['3着内スコア'] / 100))
        names = list(od); mw, mp3 = market([od[n] for n in names])
        rows = [('モデル(当日予想の条件)', pw, p3), ('人気だけ', dict(zip(names, mw)), dict(zip(names, mp3)))]
        for mk, a, b in rows:
            o.add('live_eval', {'race_key': race, 'オッズ': label, '予想': mk, 'PL': round(pl_nll(a, top), 4),
                                '3着内LL': round(ll3(b, top), 4), '1着の推定勝率%': round(a[top[0]] * 100, 2),
                                '1〜3着の3着内順位': '・'.join(str(1 + sorted(b, key=lambda k: -b[k]).index(h)) for h in top),
                                '出典': f'コミット {rc} のコードで再計算(build.py)'})
    le = [x for x in o.t['live_eval'] if x['race_key'] == race and x['オッズ'] == '確定']
    o.check(race, '確定オッズの事後PL モデル(README 10章 予想バイアス入力)', 4.680, round(le[0]['PL'], 3))
    o.check(race, '確定オッズの事後PL 人気だけ(README 10章)', 4.446, round(le[1]['PL'], 3))

    # 買い目と収支(README 10章の文から抽出)
    b = quote_lines(ref, readme, r'^- 買い目\(scripts/bet_plan\.py', children=False)
    assert len(b) == 1
    plans = re.findall(r'案([ABC])(?:\(([^)]*)\))?\s*([\d,]+)円で(?:払戻)?([\d,]+)円', b[0]['本文'])
    assert len(plans) == 3, plans
    for p, desc, stake, pay in plans:
        st, pa = int(stake.replace(',', '')), int(pay.replace(',', ''))
        o.add('bets', {'race_key': race, '案': f'案{p}', '内容': desc or '(README に内容の記載なし)', '投資': st, '払戻': pa,
                       '収支': pa - st, '区分': '公表した配分案(馬券は購入していない)', 'オッズ時点': '13:35',
                       '出典': b[0]['出典']})
    o.add('notes', [{'race_key': race, '種類': '買い目の記録', **b[0]}])

    # 判断・振り返り・ナレッジ
    o.add('notes', [{'race_key': race, '種類': '予想の記録', **x} for x in ln])
    for pat, kind in [(r'^- 結果\(https://db.netkeiba', '結果'), (r'^- 見つかった問題', '振り返り'),
                      (r'^- 注意: 1レースの結果', '振り返り'), (r'^- 採用ルール\(全体の PL', 'モデルの判断')]:
        o.add('notes', [{'race_key': race, '種類': kind, **x} for x in quote_lines(ref, readme, pat)])
    o.add('notes', [{'race_key': race, '種類': 'ナレッジ', **x} for x in knowledge_items(ref, f'{d}/KNOWLEDGE.md', 'K')])

    win = res.sort_values('着順').iloc[0]
    o.add('races', {'race_key': race, 'レース名': 'ジャパンカップ', '年': 2026, 'グレード': 'G1', '開催日': '2026-11-29',
                    '競馬場': '東京', 'コース': '芝2400', 'race_id': '202605050812', '頭数': int(len(res)),
                    '状態': '結果確定', '予想': '出した', '予想の時点': '2026-11-29 11:35(当日オッズ)',
                    'モデル': 'A0(JC データで学習、Plackett-Luce)', 'モデルの扱い': '採用(2026-12-01 の再検証でも維持)',
                    '暫定': False, '1着': win['馬名'], '1着_人気': int(win['人気']),
                    '歴代の範囲': f"{int(min(meta))}〜{int(max(meta))}年", '歴代の年数': len(meta),
                    '検証': '1年除外 2006〜2026年(21年)', '人気だけの定義': '市場確率(1/単勝オッズを正規化)そのまま',
                    'README': f'{d}/README.md', '参照': ref, 'コミット': info['コミット']})


def backtest_rows(race, r, p3m, p3p, plm, plp, model, method, note):
    out = []
    for y, g in r.groupby('年'):
        g = g.copy(); g['着'] = pd.to_numeric(g['着順数値'], errors='coerce')
        top = g[g['着'] <= 3]
        mk = g['印'] if '印' in g else pd.Series(marks_from(g[p3m].values), index=g.index)
        hon = g[mk == '◎'].iloc[0]
        fav = g[g['人気'] == 1]
        yy = g['着'].notna()
        y3 = (g['着'] <= 3).astype(float)
        ll = lambda c: float(-np.mean(y3 * np.log(g[c]) + (1 - y3) * np.log(1 - g[c])))
        out.append({'race_key': race, '年': int(y), 'モデル': model, '方法': method,
                    'PL_モデル': round(float(g[plm].iloc[0]), 4), 'PL_人気だけ': round(float(g[plp].iloc[0]), 4),
                    'PL差(モデル−人気)': round(float(g[plm].iloc[0] - g[plp].iloc[0]), 4),
                    '3着内LL_モデル': round(ll(p3m), 4), '3着内LL_人気だけ': round(ll(p3p), 4),
                    '印8頭の3着内': int(((mk != '') & (g['着'] <= 3)).sum()),
                    '◎': hon['馬名'], '◎の着順': num(hon['着']), '◎の人気': num(hon['人気']),
                    '1番人気の着順': num(fav['着'].iloc[0]) if len(fav) else None,
                    '頭数': int(yy.sum()), '注記': note})
    return out


# ---------------------------------------------------------------- races/<名>(チャンピオンズC の形)
def races_adapter(o, cfg, tmp):
    race, d = cfg['key'], cfg['dir']
    info = pick_race_ref(cfg['refs'], d); ref = info['参照']
    o.add('sources', {'race_key': race, '種類': 'レースのフォルダ', '参照': ref, 'コミット': info['コミット'],
                      'ファイル': d + '/', '注記': f"フォルダの最終更新 {info['フォルダの最終更新コミット']}({info['フォルダの最終更新日時']})"})
    readme = f'{d}/README.md'
    conf = json.loads(text(ref, f'{d}/config.json'))
    ids = csv(ref, f'{d}/data/race_ids.csv')
    files = ls(ref, f'{d}/data')
    dataf = [f for f in files if re.match(r'cc_\d{4}_\d{4}_data\.csv', f)][0]
    data = csv(ref, f'{d}/data/{dataf}')
    data = data[pd.to_numeric(data['着順'], errors='coerce').notna()]
    runners = runner_rows(race, data, {'年': '年', '着順': '着順', '枠': '枠', '馬番': '馬番', '馬名': '馬名', '性': '性',
                                       '齢': '齢', '騎手': '騎手', '人気': '人気', '単勝オッズ': '単勝オッズ',
                                       '複勝払戻': '複勝払戻', '馬場': '馬場', '外国馬': '外国馬'})
    o.add('history_runners', runners)
    biasf = [f for f in files if re.match(r'cc_bias_\d{4}_\d{4}\.csv', f)]
    bias = csv(ref, f'{d}/data/{biasf[0]}') if biasf else pd.DataFrame(columns=['年'])
    pace = data.groupby('年')['展開_本番ペース'].first() if '展開_本番ペース' in data else {}
    meta = {}
    for _, r in ids.iterrows():
        y = int(r['年']); b = bias[bias['年'] == y]
        meta[y] = {'開催日': r['開催日'], 'race_id': str(r['race_id']), '競馬場': r['競馬場'], 'コース': r['距離'],
                   'レース名': r['レース名'], '出典URL': f"https://db.netkeiba.com/race/{r['race_id']}/", '一覧URL': r['出典URL'],
                   '本番ペース(前半3F−後半3F)': num(pace.get(y)) if len(pace) else None,
                   '当日の前残り度': num(b['前残り度'].iloc[0]) if len(b) else None,
                   '当日の内外度': num(b['内外度'].iloc[0]) if len(b) else None}
    o.add('history_races', hist_race_rows(race, runners, meta))
    src_row(o, race, '歴代の結果(全頭)', ref, f'{d}/data/{dataf}', info, '取消・除外・不出走は除く')
    src_row(o, race, 'race_id と出典', ref, f'{d}/data/race_ids.csv', info)

    # 1年除外検証(候補比較)を一時フォルダで再実行し、暫定モデル D の年ごとの値を使う
    w = archive(ref, d, os.path.join(tmp, race))
    run(['scripts/compare_cand.py'], w)
    cmp_ = pd.read_csv(os.path.join(w, 'out', 'compare_cand.csv'), encoding='utf-8-sig')
    dr = cmp_[cmp_['候補'] == 'D'].iloc[0]; pr = cmp_[cmp_['候補'] == '人気だけ'].iloc[0]
    o.check(race, '1年除外 D の PL合計 2014〜2025年(README 検証結果)', 85.853, round(float(dr['PL_2014-2025']), 3))
    o.check(race, '1年除外 人気だけ PL合計(README 検証結果)', 87.191, round(float(pr['PL_2014-2025']), 3))
    r = pd.read_csv(os.path.join(w, 'out', 'loyo_D.csv'), encoding='utf-8-sig')
    o.add('backtest', backtest_rows(race, r, 'p3', 'p3人気だけ', 'PL', 'PL人気だけ',
                                    'D 暫定モデル(学習2008〜2025年・λ=100・基本+当日バイアス)', '1年除外',
                                    f'{d}/scripts/compare_cand.py を {ref}({info["コミット"]})で再実行。D はユーザー承認待ちの暫定'))

    # 2026年: 最後に計算したスコア(印は公表していない)
    res = csv(ref, f'{d}/data/result_2026.csv') if 'result_2026.csv' in files else None
    outs = ls(ref, f'{d}/out')
    days = sorted([f for f in outs if re.match(r'day_\d{4}_\d{4}_(real|yoso)\.csv', f)])
    last = days[-1]
    t = csv(ref, f'{d}/out/{last}')
    tm = re.match(r'day_(\d\d)(\d\d)_(\d\d)(\d\d)_(real|yoso)', last)
    when = f"2026-{tm.group(1)}-{tm.group(2)} {tm.group(3)}:{tm.group(4)} {'前日発売の実オッズ' if tm.group(5) == 'real' else '予想オッズ'}"
    resd = res.set_index('馬名') if res is not None else None
    for i, h in t.reset_index(drop=True).iterrows():
        rr = resd.loc[h['馬名']] if resd is not None and h['馬名'] in resd.index else None
        o.add('picks', {'race_key': race, '時点': when, '公表': '公表していない(暫定モデルの記録値)',
                        '馬番': int(h['馬番']), '馬名': h['馬名'], '印': '', 'モデル順位': i + 1,
                        '人気': int(h['人気']), '単勝オッズ': num(h['単勝オッズ']),
                        '3着内スコア': num(h['3着内スコア']), '推定勝率%': num(h['推定勝率%']),
                        '人気だけ3着内%': num(h['人気だけ3着内%']), 'モデル/人気': num(h['モデル/人気']),
                        '着順': int(rr['着順']) if rr is not None else None,
                        '確定人気': int(rr['人気']) if rr is not None else None,
                        '確定単勝': num(rr['単勝オッズ']) if rr is not None else None})
    o.check(race, f'{last} の3着内スコア合計', 300.0, round(float(t['3着内スコア'].sum()), 0), ok=abs(t['3着内スコア'].sum() - 300) < 0.01,
            note='表示値の和(丸め誤差 0.01 以内)')
    src_row(o, race, '2026年の最後のスコア(暫定・非公表)', ref, f'{d}/out/{last}', info)
    if res is not None:
        src_row(o, race, '2026年の結果', ref, f'{d}/data/result_2026.csv', info)

    # 事後評価(review が出したもの)
    revs = [f for f in outs if re.match(r'review_\d{4}_scores\.csv', f)]
    if revs:
        rv = csv(ref, f'{d}/out/{revs[0]}')
        for _, x in rv.iterrows():
            ranks = '・'.join(str(int(x[c])) for c in rv.columns if c.endswith('の3着内順位'))
            o.add('live_eval', {'race_key': race, 'オッズ': x['オッズ'], '予想': x['モデル'], 'PL': round(float(x['PL']), 4),
                                '3着内LL': round(float(x['3着内LL']), 4), '1着の推定勝率%': round(float(x['1着の勝率%']), 2),
                                '1〜3着の3着内順位': ranks, '出典': f'{d}/out/{revs[0]}'})
        src_row(o, race, '事後評価', ref, f'{d}/out/{revs[0]}', info)

    # 買い目(仮案)を確定払戻で当てる(参考)
    pay = json.loads(text(ref, f'{d}/data/result_2026_payouts.json'))['payouts'] if 'result_2026_payouts.json' in files else {}
    def hit(kind, nums):
        for p in pay.get(kind, []):
            if sorted(int(x) for x in p['組'].split('-')) == sorted(nums):
                return p['払戻']
        return 0
    for f in sorted(x for x in outs if x.startswith('bet_plan_')):
        bp = json.loads(text(ref, f'{d}/out/{f}'))
        ex = bp.get('条件', {}).get('exclude')
        for plan, v in bp['結果'].items():
            ret = sum(hit(b['券種'], b['馬番']) * b['金額'] // 100 for b in v['買い目'])
            o.add('bets', {'race_key': race, '案': plan + (f'(馬番{ex}を除外)' if ex else ''),
                           '内容': ' / '.join(f"{b['券種']} {'-'.join(map(str, b['馬番']))} {b['金額']}円" for b in v['買い目']),
                           '投資': int(v['合計']), '払戻': int(ret), '収支': int(ret - v['合計']),
                           '区分': '参考: 前日オッズの仮案(使えないと判断。予想は出していない)', 'オッズ時点': f"前日 {bp.get('オッズ時刻', '')}",
                           '出典': f'{d}/out/{f} と data/result_2026_payouts.json(払戻は build.py で計算)'})
        assert sum(b['金額'] for v in bp['結果'].values() for b in v['買い目']) == sum(v['合計'] for v in bp['結果'].values())
    ref_line = quote_lines(ref, readme, r'^- 参考\(評価に使わない\): 12/5 の仮案', children=False)
    if ref_line:
        ex8 =[b['払戻'] for b in o.t['bets'] if b['race_key'] == race and '除外' in b['案']]
        o.check(race, '仮案(ペリエール除外版)の払戻 案A・B・C(README 買い目の収支)', [16340, 53020, 0], ex8)

    # 判断・状況・ナレッジ
    for pat, kind in [(r'^- \d{4}-\d\d-\d\d\(統括室経由のユーザー決定\)', '判断'), (r'^- モデル D の採用はユーザー承認待ち', 'モデルの判断'),
                      (r'^- 採用ルールの判定', 'モデルの判断'), (r'^- 予想・買い目配分案は出していない', '収支'),
                      (r'^- 読み方: 3つのオッズ時点', '振り返り'), (r'^- モデルの弱点', '振り返り'), (r'^- 当日の要因', '振り返り')]:
        o.add('notes', [{'race_key': race, '種類': kind, **x} for x in quote_lines(ref, readme, pat)])
    o.add('notes', [{'race_key': race, '種類': 'ナレッジ', **x} for x in knowledge_items(ref, f'{d}/KNOWLEDGE.md', 'C')])

    win = res.sort_values('着順').iloc[0] if res is not None else None
    o.add('races', {'race_key': race, 'レース名': conf['レース名'], '年': conf['年'], 'グレード': conf['グレード'],
                    '開催日': conf['開催日'], '競馬場': conf['競馬場'], 'コース': conf['コース'], 'race_id': conf['race_id'],
                    '頭数': int(len(res)) if res is not None else None, '状態': '結果確定' if res is not None else '発走前',
                    '予想': '出さない(ユーザー決定)', '予想の時点': when,
                    'モデル': 'D(CC データで学習、Plackett-Luce)', 'モデルの扱い': '暫定(ユーザー承認待ち)', '暫定': True,
                    '1着': win['馬名'] if win is not None else None, '1着_人気': int(win['人気']) if win is not None else None,
                    '歴代の範囲': f"{int(min(meta))}〜{int(max(meta))}年", '歴代の年数': len(meta),
                    '検証': '1年除外 2014〜2025年(中京12回)', '人気だけの定義': '市場確率(1/単勝オッズを正規化)そのまま',
                    'README': readme, '参照': ref, 'コミット': info['コミット']})


# ---------------------------------------------------------------- 阪神JF
def hanshinjf(o, cfg, tmp):
    race, d = cfg['key'], cfg['dir']
    info = pick_race_ref(cfg['refs'], d); ref = info['参照']
    o.add('sources', {'race_key': race, '種類': 'レースのフォルダ', '参照': ref, 'コミット': info['コミット'],
                      'ファイル': d + '/', '注記': f"フォルダの最終更新 {info['フォルダの最終更新コミット']}({info['フォルダの最終更新日時']})"})
    readme = f'{d}/README.md'
    conf = json.loads(text(ref, f'{d}/config.json'))
    res = csv(ref, f'{d}/data/hjf_results_2006_2025.csv')
    ids = csv(ref, f'{d}/data/race_ids.csv')
    res = res[pd.to_numeric(res['着順'], errors='coerce').notna()]
    runners = runner_rows(race, res, {'年': '年', '着順': '着順', '枠': '枠', '馬番': '馬番', '馬名': '馬名', '性齢': '性齢',
                                      '騎手': '騎手', '人気': '人気', '単勝オッズ': '単勝オッズ', '馬場': '馬場', '所属': '所属'})
    files = ls(ref, f'{d}/data')
    res26 = csv(ref, f'{d}/data/result_2026.csv') if 'result_2026.csv' in files else None
    if res26 is not None:
        r26 = res26[pd.to_numeric(res26['着順'], errors='coerce').notna()].copy(); r26['年'] = 2026
        runners += runner_rows(race, r26, {'年': '年', '着順': '着順', '枠': '枠', '馬番': '馬番', '馬名': '馬名', '性齢': '性齢',
                                           '騎手': '騎手', '人気': '人気', '単勝オッズ': '単勝オッズ', '馬場': '馬場'})
        res = pd.concat([res, r26], ignore_index=True)
    o.add('history_runners', runners)
    lap = res.groupby('年')['ラップ'].first()
    def pace_of(s):
        try:
            v = [float(x) for x in str(s).split('-')]
            return round(sum(v[:3]) - sum(v[-3:]), 2) if len(v) >= 6 else None
        except ValueError:
            return None
    meta = {}
    for _, r in ids.iterrows():
        y = int(r['年'])
        meta[y] = {'開催日': r['開催日'], 'race_id': str(r['race_id_netkeiba形式']), '競馬場': r['場'], 'コース': r['コース'],
                   'レース名': '阪神ジュベナイルフィリーズ', '出典URL': r['結果URL'], '一覧URL': r['G1過去成績URL'],
                   '本番ペース(前半3F−後半3F)': pace_of(lap.get(y)), '当日の前残り度': None, '当日の内外度': None}
    if res26 is not None:
        meta[2026] = {'開催日': conf['開催日'], 'race_id': conf['race_id'], '競馬場': conf['競馬場'], 'コース': '芝1600',
                      'レース名': '阪神ジュベナイルフィリーズ', '出典URL': str(res26['出典URL'].iloc[0]), '一覧URL': None,
                      '本番ペース(前半3F−後半3F)': pace_of(lap.get(2026)), '当日の前残り度': None, '当日の内外度': None}
    o.add('history_races', hist_race_rows(race, runners, meta))
    src_row(o, race, '歴代の結果(全頭)', ref, f'{d}/data/hjf_results_2006_2025.csv', info, 'JRA 公式。2006〜2025年')
    if res26 is not None:
        src_row(o, race, '2026年の結果', ref, f'{d}/data/result_2026.csv', info, 'JRA 公式(レース別チャットが取得)')
    src_row(o, race, 'race_id と出典', ref, f'{d}/data/race_ids.csv', info, 'race_id は netkeiba 形式で組んだ値(netkeiba では未照合)')

    # 検証値(コミット済みの出力)。B3 は選ばれたが採用ルールを満たさず不採用。人気だけ = c=1(市場確率そのまま)
    by = csv(ref, f'{d}/out/eval_by_year.csv'); pr = csv(ref, f'{d}/out/eval_predictions.csv')
    sm = csv(ref, f'{d}/out/eval_summary.csv')
    b3 = sm[sm['候補'] == 'B3'].iloc[0]
    o.check(race, 'B3 選択期間 PL合計(README 表1)', 86.349, round(float(b3['選択PL']), 3))
    rows = []
    for y in sorted(by['年'].unique()):
        g = pr[(pr['候補'] == 'B3') & (pr['年'] == y)].reset_index(drop=True)
        c1 = pr[(pr['候補'] == 'c=1') & (pr['年'] == y)].set_index('馬番').loc[g['馬番']].reset_index()
        x = pd.DataFrame({'年': y, '馬名': g['馬名'], '着順数値': g['着順'], '人気': g['人気'], 'p3': g['3着内確率'],
                          'p3人気だけ': c1['3着内確率'].values,
                          'PL': float(by[(by['候補'] == 'B3') & (by['年'] == y)]['PL'].iloc[0]),
                          'PL人気だけ': float(by[(by['候補'] == 'c=1') & (by['年'] == y)]['PL'].iloc[0])})
        rows.append(x)
    r = pd.concat(rows, ignore_index=True)
    bt = backtest_rows(race, r, 'p3', 'p3人気だけ', 'PL', 'PL人気だけ', 'B3 距離・コース経験(採用ルールを満たさず不採用)',
                       '2006〜2019年は1年除外、2020〜2025年は逐次', f'{d}/out/eval_by_year.csv・eval_predictions.csv(コミット済み)')
    ll_tot = float(by[by['候補'] == 'B3']['LL3'].sum())
    ll_mine = sum(b['3着内LL_モデル'] * b['頭数'] for b in bt)
    o.check(race, 'B3 3着内LL 20年合計(eval_by_year の合計 = 頭数平均×頭数の合計)', round(ll_tot, 2), round(ll_mine, 2),
            ok=abs(ll_tot - ll_mine) < 0.05, note='頭数平均を小数4桁に丸めているため 0.05 以内で一致とみなす')
    o.add('backtest', bt)
    src_row(o, race, '検証値', ref, f'{d}/out/eval_by_year.csv', info)

    # 2026年: 印なし。出走予定馬(確定出馬表があればそれ)
    files = ls(ref, f'{d}/data')
    um = sorted(f for f in files if re.match(r'umaban_\d{4}\.csv', f))
    if um:
        e = csv(ref, f'{d}/data/{um[-1]}'); when = f'確定出馬表 {um[-1]}'; src = f'{d}/data/{um[-1]}'
    else:
        e = csv(ref, f'{d}/data/hjf2026_entries.csv'); when = '特別登録(枠順確定前)'; src = f'{d}/data/hjf2026_entries.csv'
    for _, h in e.iterrows():
        o.add('picks', {'race_key': race, '時点': when, '公表': '印は作っていない(ユーザー決定)', '馬番': num(h.get('馬番')),
                        '馬名': h['馬名'], '印': '', 'モデル順位': None, '人気': None, '単勝オッズ': None, '3着内スコア': None,
                        '推定勝率%': None, '人気だけ3着内%': None, 'モデル/人気': None, '着順': None, '確定人気': None, '確定単勝': None,
                        '騎手': h.get('騎手'), '所属': h.get('所属'), '父': h.get('父')})
    src_row(o, race, '2026年の出走予定馬', ref, src, info)
    if res26 is not None:
        rd = res26.set_index('馬名')
        pk = [x for x in o.t['picks'] if x['race_key'] == race]
        o.check(race, '2026年の結果の馬名が出走表と一致', sorted(x['馬名'] for x in pk), sorted(rd.index))
        for x in pk:
            if x['馬名'] in rd.index:
                rr = rd.loc[x['馬名']]
                n = pd.to_numeric(rr['着順'], errors='coerce')
                x.update({'着順': int(n) if pd.notna(n) else None, '確定人気': int(rr['人気']) if pd.notna(rr['人気']) else None,
                          '確定単勝': num(rr['単勝オッズ'])})
        outs = ls(ref, f'{d}/out')
        if 'review_2026_scores.csv' in outs:
            rv = csv(ref, f'{d}/out/review_2026_scores.csv')
            rcols = [c for c in rv.columns if c.endswith('の順位') and '着' in c]
            for _, x in rv.iterrows():
                m = str(x['方法'])
                odds = '確定' if '確定' in m else ('14:50 直前' if '14:50' in m else ('14:15' if '14:15' in m else '(オッズ不使用)'))
                o.add('live_eval', {'race_key': race, 'オッズ': odds, '予想': m, 'PL': round(float(x['PL']), 4),
                                    '3着内LL': round(float(x['3着内LL(18頭平均)']), 4), '1着の推定勝率%': round(float(x['1着馬の勝率']) * 100, 2),
                                    '1〜3着の3着内順位': '・'.join(str(int(x[c])) for c in rcols), '出典': f'{d}/out/review_2026_scores.csv'})
            src_row(o, race, '事後評価', ref, f'{d}/out/review_2026_scores.csv', info, 'レース別チャットの振り返り')

    for pat, kind in [(r'^- \d{4}-\d\d-\d\d\(統括室経由のユーザー決定\)', '判断'), (r'^- \d{4}-\d\d-\d\d\(統括室の指示\)', '状況'),
                      (r'^- よって、どの候補も採用ルールを満たさない', 'モデルの判断'), (r'^結論: \*\*不採用', 'モデルの判断'),
                      (r'^- 事実として記録: M0', 'モデルの判断')]:
        o.add('notes', [{'race_key': race, '種類': kind, **x} for x in quote_lines(ref, readme, pat)])
    o.add('notes', [{'race_key': race, '種類': 'ナレッジ', **x} for x in knowledge_items(ref, f'{d}/KNOWLEDGE.md', 'J')])

    o.add('races', {'race_key': race, 'レース名': conf['レース名'], '年': conf['年'], 'グレード': conf['グレード'],
                    '開催日': conf['開催日'], '競馬場': conf['競馬場'], 'コース': conf['コース'], 'race_id': conf['race_id'],
                    '頭数': int(pd.to_numeric(res26['着順'], errors='coerce').notna().sum()) if res26 is not None else None,
                    '状態': '結果確定' if res26 is not None else '発走前', '予想': '出さない(ユーザー決定、当面)', '予想の時点': when,
                    'モデル': 'B3 ほか(事前登録の候補)', 'モデルの扱い': '不採用(採用ルールを満たす候補なし)', '暫定': False,
                    '1着': res26.sort_values('着順').iloc[0]['馬名'] if res26 is not None else None,
                    '1着_人気': int(res26.sort_values('着順').iloc[0]['人気']) if res26 is not None else None,
                    '歴代の範囲': f"{int(min(meta))}〜{int(max(meta))}年", '歴代の年数': len(meta),
                    '検証': '2006〜2019年 1年除外+2020〜2025年 逐次', '人気だけの定義': '市場確率(1/単勝オッズを正規化)そのまま(c=1)',
                    'README': readme, '参照': ref, 'コミット': info['コミット']})


def ai_index(o):
    info = pick_ref(AI_INDEX['refs'], AI_INDEX['dir']); ref = info['参照']
    d = AI_INDEX['dir']
    outs = ls(ref, d + '/out')
    for race, cands in AI_INDEX['files'].items():
        f = next((c for c in cands if c in outs), None)
        o.add('sources', {'race_key': race, '種類': 'AI 指数(AIモデル部、参考値)', '参照': ref, 'コミット': info['コミット'],
                          'ファイル': f'{d}/out/{f}' if f else d + '/out/', '注記': '参考値。オッズ・人気は特徴量に入れていない' if f else '未出力'})
        for pat in AI_INDEX['quotes']:
            q = quote_lines(ref, d + '/README.md', pat, children=False)
            o.add('notes', [{'race_key': race, '種類': 'AI 指数の扱い', **x} for x in q[-1:]])
        rc = next(x for x in o.t['races'] if x['race_key'] == race)
        if not f:
            rc['AI指数'] = None
            continue
        a = csv(ref, f'{d}/out/{f}')
        meta_f = f.replace('.csv', '_meta.json')
        meta = json.loads(text(ref, f'{d}/out/{meta_f}')) if meta_f in outs else {}
        o.check(race, 'AI勝率の合計 = 1', 1.0, round(float(a['AI勝率'].sum()), 6), ok=abs(a['AI勝率'].sum() - 1) < 1e-6)
        o.check(race, 'AI3着内率の合計 = 3', 3.0, round(float(a['AI3着内率'].sum()), 6), ok=abs(a['AI3着内率'].sum() - 3) < 1e-6)
        p = [x for x in o.t['picks'] if x['race_key'] == race]
        by = {x['馬名']: x for x in p}
        o.check(race, 'AI 指数の馬名が出走表と一致', sorted(by), sorted(a['馬名']))
        override = {}
        bad = [h['馬名'] for _, h in a.iterrows() if h['馬名'] in by and by[h['馬名']].get('馬番') is not None and int(by[h['馬名']]['馬番']) != int(h['馬番'])]
        o.check(race, 'AI 指数の馬番が出走表と一致', [], bad)
        for _, h in a.iterrows():
            x = by.get(h['馬名'])
            if x is None:
                continue
            x.update({'AI指数': round(float(h['AI指数']), 1), 'AI順位': int(h['AI順位']),
                      'AI勝率%': round(float(h['AI勝率']) * 100, 2), 'AI3着内率%': round(float(h['AI3着内率']) * 100, 2),
                      '押し上げた要因': h['押し上げた要因'], '押し下げた要因': h['押し下げた要因']})
        rc['AI指数'] = f'{d}/out/{f}'
        rf = AI_INDEX.get('race_files', {}).get(race)
        if rf:
            rinfo = pick_ref(next(c['refs'] for c in RACES if c['key'] == race), rf[0])
            allf = ls(rinfo['参照'], rf[0] + '/out')
            rfiles = sorted(x for x in allf if re.fullmatch(rf[1], x))
            fixed = sorted(x for x in allf if re.fullmatch(rf[1].replace(r'\.csv', r'_fixed\.csv'), x))
            if fixed:
                orig = fixed[-1].replace('_fixed', '')
                if orig in allf:
                    b0 = csv(rinfo['参照'], f"{rf[0]}/out/{orig}").set_index('馬名'); b1 = csv(rinfo['参照'], f"{rf[0]}/out/{fixed[-1]}").set_index('馬名')
                    dd = (b1['AI指数'] - b0.loc[b1.index, 'AI指数']).abs()
                    moved = [f"{h} {int(b0.loc[h, 'AI順位'])}位→{int(b1.loc[h, 'AI順位'])}位" for h in b1.index if b0.loc[h, 'AI順位'] != b1.loc[h, 'AI順位']]
                    top8 = set(b0[b0['AI順位'] <= 8].index) == set(b1[b1['AI順位'] <= 8].index)
                    o.add('notes', {'race_key': race, '種類': 'AI 指数の訂正', '出典': f"{rf[0]}/out/{fixed[-1]}",
                                    '本文': (f"訂正: 発走前に表示した当日馬体重版({orig})は馬体重の読み取り誤りを含んでいたため、訂正版({fixed[-1]})に差し替えた。"
                                             f"影響: 上位8頭は{'同じ' if top8 else '入れ替わりあり'}。順位が変わった馬: {'、'.join(moved) or 'なし'}。AI 指数の差は最大 {dd.max():.3f}。")})
                    rc_note = True
                rfiles = fixed
            if rfiles:
                rpath = f"{rf[0]}/out/{rfiles[-1]}"
                b = csv(rinfo['参照'], rpath)
                ver = str(b['版'].iloc[0])
                same = bool(np.allclose(b.set_index('馬名').loc[a['馬名'], 'AI指数'].values, a['AI指数'].values, atol=1e-6))
                if '期限版' in ver:
                    o.check(race, f'当日参考表示 {rfiles[-1]} の AI 指数 = AIモデル部の出力(期限版)', True, same)
                else:
                    # 再計算版(当日馬体重など): レース別チャットの値を使う。合計と馬名を検算する
                    o.check(race, f'当日参考表示({ver[:12]})の AI勝率の合計 = 1', 1.0, round(float(b['AI勝率'].sum()), 6), ok=abs(b['AI勝率'].sum() - 1) < 1e-6)
                    o.check(race, f'当日参考表示({ver[:12]})の AI3着内率の合計 = 3', 3.0, round(float(b['AI3着内率'].sum()), 6), ok=abs(b['AI3着内率'].sum() - 3) < 1e-6)
                    o.check(race, '当日参考表示の馬名が出走表と一致', sorted(by), sorted(b['馬名']))
                    for _, h in b.iterrows():
                        x = by.get(h['馬名'])
                        if x is not None:
                            x.update({'AI指数': round(float(h['AI指数']), 1), 'AI順位': int(h['AI順位']),
                                      'AI勝率%': round(float(h['AI勝率']) * 100, 2), 'AI3着内率%': round(float(h['AI3着内率']) * 100, 2),
                                      '押し上げた要因': h['押し上げた要因'], '押し下げた要因': h['押し下げた要因']})
                    override = {'AI指数': rpath, 'AI指数の版': ver, 'AI1位': b.sort_values('AI順位').iloc[0]['馬名'],
                                'AI指数の学習データ': '(レース別チャットの再計算版。モデルは AIモデル部と同じ)'}
                popcols = [c for c in ['人気', '人気_y', '人気_x'] if c in b.columns]
                if len(popcols) > 1:
                    o.check(race, f'当日参考表示の人気の列({"・".join(popcols)})が一致', True,
                            bool((b[popcols[0]].fillna(-1) == b[popcols[1]].fillna(-1)).all()))
                pc = popcols[0]
                odds = b.dropna(subset=['単勝'])
                mw, mp3 = market(odds['単勝'].values)
                mk = dict(zip(odds['馬名'], zip(mw, mp3)))
                when = str(b['オッズ時刻'].iloc[0])
                for _, h in b.iterrows():
                    x = by.get(h['馬名'])
                    if x is None:
                        continue
                    x.update({'人気': int(h[pc]) if pd.notna(h[pc]) else None, '単勝オッズ': num(h['単勝']),
                              '人気だけ3着内%': round(mk[h['馬名']][1] * 100, 3) if h['馬名'] in mk else None,
                              'AI単勝期待値': round(float(h['単勝期待値']), 3) if pd.notna(h.get('単勝期待値')) else None,
                              '時点': f'単勝 {when}・AI 指数 {h["版"]}'})
                rc['予想の時点'] = f'単勝 {when}(AI 指数は参考値、印は作っていない)'
                o.add('sources', {'race_key': race, '種類': '当日の参考表示(AI 指数+単勝)', '参照': rinfo['参照'], 'コミット': rinfo['コミット'],
                                  'ファイル': rpath, '注記': f'単勝 {when}。AI 指数は {ver}' + ('(AIモデル部の出力と一致を検算)' if '期限版' in ver else '(レース別チャットの再計算版を使用)')})
        rc['AI指数の版'] = meta.get('version')
        rc['AI指数の学習データ'] = f"{meta.get('train_rows')}頭(〜{str(meta.get('train_max_date', ''))[:10]})" if meta else None
        top = a.sort_values('AI順位').iloc[0]
        rc['AI1位'] = top['馬名']
        rc.update(override)
        if override:
            top = {'馬名': override['AI1位']}
        # AI 指数の評価(2023〜2025年、AIモデル部)。表示中の AI 指数は best_* 修正前(旧版)の値なので、旧版の評価
        # (12/24 に修正版が既定になってからは out/legacy_cummax/eval_rank.csv)を使う。この版と人気順の行だけ
        legacy = ls(ref, f'{d}/out/legacy_cummax') if 'legacy_cummax' in outs else []
        evp = f'{d}/out/legacy_cummax/eval_rank.csv' if 'eval_rank.csv' in legacy else (f'{d}/out/eval_rank.csv' if 'eval_rank.csv' in outs else None)
        if evp and meta.get('version'):
            ev = csv(ref, evp)
            ev = ev[ev['model'].isin([meta['version'], '人気順'])]
            lab = '(旧版=修正前、表示中の AI 指数と同じ版)' if 'legacy' in evp else ''
            for _, e in ev.iterrows():
                o.add('ai_eval', {'race_key': race, '並び': 'AI 指数' if e['model'] != '人気順' else '人気順', 'model': e['model'],
                                  '対象': e['対象'], 'レース数': int(e['レース数']), '順位相関(Spearman)': round(float(e['Spearman']), 4),
                                  '1位の勝率%': round(float(e['1位の勝率']) * 100, 1), '1位の3着内率%': round(float(e['1位の3着内率']) * 100, 1),
                                  '期間': '2023〜2025年', '出典': f'{evp}(README 7.2){lab}'})
            sel = [x for x in o.t['ai_eval'] if x['race_key'] == race and x['対象'] == '芝(主)' and x['並び'] == 'AI 指数']
            o.check(race, 'AI 評価 芝(主) Spearman(README 7.2 の 0.6043、旧版)', 0.6043, sel[0]['順位相関(Spearman)'] if sel else None)
            src_row(o, race, 'AI 指数の評価(2023〜2025年)', ref, evp, info, lab)
        fin = [x for x in p if x.get('着順') is not None]
        if fin:
            t3 = [x['馬名'] for x in sorted(fin, key=lambda x: x['着順'])[:3]]
            rc['AI上位8頭の3着内'] = sum(1 for x in p if x.get('AI順位') and x['AI順位'] <= 8 and x['馬名'] in t3)
            rc['AI1位の着順'] = by[top['馬名']].get('着順')
        else:
            rc['AI上位8頭の3着内'] = None; rc['AI1位の着順'] = None
    return outs


# ---------------------------------------------------------------- 出力
def code_meta():
    src = open(os.path.abspath(__file__), encoding='utf-8').read()
    return src


def ai_only(o, cfg, tmp):
    """歴代の結果・検証の無いレース(朝日杯FS など): 出走表は AI 指数の参考表示から作り、結果があれば足す。"""
    race, d = cfg['key'], cfg['dir']
    info = pick_race_ref(cfg['refs'], d); ref = info['参照']
    o.add('sources', {'race_key': race, '種類': 'レースのフォルダ', '参照': ref, 'コミット': info['コミット'],
                      'ファイル': d + '/', '注記': f"フォルダの最終更新 {info['フォルダの最終更新コミット']}({info['フォルダの最終更新日時']})"})
    conf = json.loads(text(ref, f'{d}/config.json'))
    readme = f'{d}/README.md'
    try:
        ainfo = pick_ref(cfg['ai_refs'], cfg['ai_dir']); aref = ainfo['参照']
        allf = ls(aref, cfg['ai_dir'])
    except SystemExit:
        ainfo, aref, allf = None, None, []
    cands = [(m.group(1), bool(m.group(2)), f) for f in allf for m in [re.fullmatch(cfg['ai_pattern'], f)] if m]
    rc = {'race_key': race, 'レース名': conf['レース名'], '年': conf['年'], 'グレード': conf['グレード'], '開催日': conf['開催日'],
          '競馬場': conf['競馬場'], 'コース': conf['コース'], 'race_id': conf['race_id'], '頭数': None, '状態': '発走前',
          '予想': '出さない(AI 指数の参考表示のみ)', '予想の時点': None, 'モデル': 'AI 指数(regression+v2+ped、参考値)',
          'モデルの扱い': '参考値(人気順を超える情報は確認できていない)', '暫定': False, '1着': None, '1着_人気': None,
          '歴代の範囲': '(歴代の結果データなし)', '歴代の年数': 0, '検証': '(このレース単独の検証なし)',
          '人気だけの定義': '市場確率(1/単勝オッズを正規化)そのまま', 'README': readme, '参照': ref, 'コミット': info['コミット']}
    o.add('races', rc)
    def _tail():
        pk = [x for x in o.t['picks'] if x['race_key'] == race]
        # 歴代の結果(あれば。阪神JF の hjf_results と同じ列)
        files = ls(ref, f'{d}/data')
        hf = cfg.get('history_file')
        if hf:
            o.check(race, f'歴代の結果ファイル {hf} が参照 {ref} にある', True, hf.split('/')[-1] in files)
        if hf and hf.split('/')[-1] in files:
            hist = csv(ref, f'{d}/{hf}')
            hist = hist[pd.to_numeric(hist['着順'], errors='coerce').notna()]
            cols = {'年': '年', '着順': '着順', '枠': '枠', '馬番': '馬番', '馬名': '馬名', '性齢': '性齢', '騎手': '騎手',
                    '人気': '人気', '単勝オッズ': '単勝オッズ', '馬場': '馬場'}
            runners = runner_rows(race, hist, cols)
            if 'result_2026.csv' in files:
                r26 = csv(ref, f'{d}/data/result_2026.csv'); r26 = r26[pd.to_numeric(r26['着順'], errors='coerce').notna()].copy(); r26['年'] = 2026
                if '単勝オッズ' not in r26.columns and '最終単勝' in r26.columns:
                    r26 = r26.rename(columns={'最終単勝': '単勝オッズ'})
                runners += runner_rows(race, r26, cols)
            o.add('history_runners', runners)
            def pace_of(v):
                try:
                    x = [float(t) for t in str(v).split('-')]
                    return round(sum(x[:3]) - sum(x[-3:]), 2) if len(x) >= 6 else None
                except ValueError:
                    return None
            meta = {}
            for y, g in hist.groupby('年'):
                r0 = g.iloc[0]
                place = re.search(r'(札幌|函館|福島|新潟|東京|中山|中京|京都|阪神|小倉)', str(r0.get('施行場') or r0.get('開催', '')))
                meta[int(y)] = {'開催日': r0.get('開催日'), 'race_id': str(r0.get('race_id_netkeiba形式', '')), '競馬場': place.group(1) if place else None,
                                'コース': r0.get('施行コース') if isinstance(r0.get('施行コース'), str) else re.sub(r'\(.*', '', conf['コース']), 'レース名': conf['レース名'], '出典URL': r0.get('出典URL'), '一覧URL': None,
                                '本番ペース(前半3F−後半3F)': pace_of(r0.get('ラップ')), '当日の前残り度': None, '当日の内外度': None}
            if 'result_2026.csv' in files:
                meta[2026] = {'開催日': conf['開催日'], 'race_id': conf['race_id'], '競馬場': conf['競馬場'], 'コース': re.sub(r'\(.*', '', conf['コース']),
                              'レース名': conf['レース名'], '出典URL': None, '一覧URL': None, '本番ペース(前半3F−後半3F)': None,
                              '当日の前残り度': None, '当日の内外度': None}
            o.add('history_races', hist_race_rows(race, runners, meta))
            rc.update({'歴代の範囲': f"{min(meta)}〜{max(meta)}年", '歴代の年数': len(meta)})
            src_row(o, race, '歴代の結果(全頭)', ref, f'{d}/{hf}', info)
        # 結果(あれば)
        if 'result_2026.csv' in files:
            res = csv(ref, f'{d}/data/result_2026.csv')
            if '単勝オッズ' not in res.columns and '最終単勝' in res.columns:
                res = res.rename(columns={'最終単勝': '単勝オッズ'})
            # 速報(通過・上がりが空)のうちは暫定として表示する
            sokuho = all(c in res.columns and res[c].isna().all() for c in ['通過', '上がり3F'])
            rd = res.set_index('馬名')
            pk = [x for x in o.t['picks'] if x['race_key'] == race]
            for x in pk:
                if x['馬名'] in rd.index:
                    rr = rd.loc[x['馬名']]; n = pd.to_numeric(rr['着順'], errors='coerce')
                    x.update({'着順': int(n) if pd.notna(n) else None, '確定人気': int(rr['人気']) if pd.notna(rr['人気']) else None,
                              '確定単勝': num(rr['単勝オッズ']), '馬番': num(rr['馬番'])})
            fin = sorted([x for x in pk if x['着順'] is not None], key=lambda x: x['着順'])
            o.check(race, '結果の馬名が AI 指数の出走馬と一致(着順のある馬が全員 AI 指数にいる)', True,
                    len(fin) == int(pd.to_numeric(res['着順'], errors='coerce').notna().sum()))
            t3 = [x['馬名'] for x in fin[:3]]
            if fin:
              if sokuho:
                  rc['結果の注記'] = '結果は暫定(JRA 未確定表示)。15:58 取得の速報で、16:05 の JRA 結果ページは成績未確定の表示だった(レース別チャットの連絡)。着順・答え合わせは確定後に差し替える'
              rc.update({'状態': '結果確定', '頭数': len(fin), '1着': fin[0]['馬名'], '1着_人気': fin[0]['確定人気'],
                       'AI上位8頭の3着内': sum(1 for x in pk if x['AI順位'] <= 8 and x['馬名'] in t3),
                       'AI1位の着順': next(x['着順'] for x in pk if x['AI順位'] == 1)})
            src_row(o, race, '2026年の結果', ref, f'{d}/data/result_2026.csv', info)
            # 外れの分析(分析担当)。馬ごとの表から 外れ・当てはまった型 を取り、残りの箇条書きをメモに載せる
            if cfg.get('analysis_refs'):
                try:
                    ainf = pick_ref(cfg['analysis_refs'], cfg['analysis_dir'])
                    mds = [f2 for f2 in ls(ainf['参照'], cfg['analysis_dir']) if re.fullmatch(cfg['analysis_md'], f2)]
                except SystemExit:
                    mds = []
                if mds:
                    path = f"{cfg['analysis_dir']}/{mds[-1]}"
                    lines = text(ainf['参照'], path).splitlines()
                    rows = [[c.strip() for c in ln.strip().strip('|').split('|')] for ln in lines if ln.startswith('|')]
                    head, body = rows[0], rows[2:]
                    byname = {x['馬名']: x for x in pk}
                    hit = 0
                    for r in body:
                        rec = dict(zip(head, r))
                        x = byname.get(rec.get('馬名'))
                        if x is not None:
                            hit += 1
                            x['外れ'] = rec.get('外れ') or None
                            ty = rec.get('当てはまった馬の型') or None
                            if ty and x['外れ'] == '過大評価' and all('過小評価' in t for t in ty.split('; ')):
                                ids = '・'.join(t.split(' ')[0] for t in ty.split('; '))
                                ty = f'当てはまる型なし({ids} は過小評価の型で、過大評価の説明にならない)'
                            x['当てはまった型'] = ty
                    o.check(race, f'外れの分析の表の馬名が出走馬と一致({mds[-1]})', len(pk), hit)
                    bullets = [ln for ln in lines if ln.startswith('- ')]
                    pre = ['- 暫定: JRA が成績を未確定と表示していた時点の結果による分析。確定版で計算し直される'] if rc.get('結果の注記') else []
                    o.add('notes', {'race_key': race, '種類': '外れの分析', '出典': path, '本文': '\n'.join(pre + bullets)})
                    o.add('sources', {'race_key': race, '種類': '外れの分析', '参照': ainf['参照'], 'コミット': ainf['コミット'],
                                      'ファイル': path, '注記': '分析担当。馬ごとの 外れ・型 は AI 指数の欄に表示'})
            if cfg.get('review_md') and cfg['review_md'].split('/')[-1] in ls(ref, f'{d}/out'):
                rpath = f"{d}/{cfg['review_md']}"
                lines = text(ref, rpath).splitlines()
                parts = []
                for pat in cfg.get('review_sections', []):
                    i = next((k for k, ln in enumerate(lines) if re.search(pat, ln)), None)
                    o.check(race, f'振り返りの章が見つかる: {pat}', True, i is not None)
                    if i is not None:
                        j = next((k for k in range(i + 1, len(lines)) if lines[k].startswith('## ')), len(lines))
                        parts.append('\n'.join(ln for ln in lines[i + 1:j] if ln.strip()))
                for sec, bpat in cfg.get('review_bullets', []):
                    i = next((k for k, ln in enumerate(lines) if re.search(sec, ln)), None)
                    j = next((k for k in range(i + 1, len(lines)) if lines[k].startswith('## ')), len(lines)) if i is not None else 0
                    b = next((k for k in range(i + 1, j) if re.search(bpat, lines[k])), None) if i is not None else None
                    o.check(race, f'振り返りの箇条書きが見つかる: {bpat}', True, b is not None)
                    if b is not None:
                        blk = [lines[b]]
                        k = b + 1
                        while k < j and lines[k].startswith('  '):
                            blk.append(lines[k]); k += 1
                        parts.append('\n'.join(blk))
                if parts:
                    o.add('notes', {'race_key': race, '種類': '振り返り', '出典': f'{rpath}({ref} {info["コミット"]})', '本文': '\n\n'.join(parts)})
                    src_row(o, race, '振り返り', ref, rpath, info, '総括の章と、展開の箇条書きを表示')
            if cfg.get('review_shap'):
                fs, names, cols = cfg['review_shap']
                if fs.split('/')[-1] in ls(ref, f'{d}/out'):
                    sh = csv(ref, f'{d}/{fs}'); sh = sh.rename(columns={sh.columns[0]: '馬名'}).set_index('馬名')
                    grp = [c for c in sh.columns if c not in ('合計', '着順', 'AI順位')]
                    byname = {x['馬名']: x for x in pk}
                    # 合計は AI 指数 − 50(表に無い要因も含む)。表示中の AI 指数と照合する(指数は小数1桁なので ±0.06)
                    o.check(race, f'{fs} の 合計 = 表示中の AI 指数 − 50(全頭)', [], [n for n in sh.index if n in byname and
                            abs(float(sh.loc[n, '合計']) - (byname[n]['AI指数'] - 50)) > 0.06])
                    o.check(race, f'{fs} の着順・AI順位が表示と一致', [], [n for n in sh.index if n in byname and
                            (int(sh.loc[n, '着順']) != byname[n].get('着順') or int(sh.loc[n, 'AI順位']) != byname[n].get('AI順位'))])
                    for n in names:
                        if n in sh.index and n in byname:
                            byname[n]['結果後の要因'] = '・'.join(f"{c if c != '合計' else '合計(指数−50、表に無い要因も含む)'} {float(sh.loc[n, c]):+.2f}".replace('-', '−') for c in cols)
                    src_row(o, race, '要因の点数(結果後、指数pt)', ref, f'{d}/{fs}', info, '指定の6頭・7列だけ表示')
            # 事後評価: 振り返りの値(review_2026_scores.csv)があればそれを表示し、build.py の計算と照合する。無ければ build.py の計算を表示
            mine = []
            if len(fin) >= 3:
                top = [x['馬名'] for x in fin[:3]]
                names = [x['馬名'] for x in pk if x.get('確定単勝')]
                mw, mp3 = market([next(x['確定単勝'] for x in pk if x['馬名'] == n) for n in names])
                aw = {x['馬名']: x.get('AI勝率_元', x['AI勝率%'] / 100) for x in pk}; ap = {x['馬名']: x.get('AI3着内率_元', x['AI3着内率%'] / 100) for x in pk}  # 丸める前の値で計算
                o.check(race, '事後評価: AI勝率の合計 = 1', True, abs(sum(aw.values()) - 1) < 1e-6)
                for label, odds, w, p3 in [('人気だけ(確定単勝)', '確定', dict(zip(names, mw)), dict(zip(names, mp3))),
                                           (f"AI指数({rc.get('AI指数の版') or ''})", '(オッズ不使用)', aw, ap)]:
                    rk = sorted(p3, key=lambda k: -p3[k])
                    mine.append({'race_key': race, 'オッズ': odds, '予想': label, 'PL': round(pl_nll(w, top), 4),
                                 '3着内LL': round(ll3(p3, top), 4), '1着の推定勝率%': round(w[top[0]] * 100, 2),
                                 '1〜3着の3着内順位': '・'.join(str(rk.index(h) + 1) for h in top),
                                 '出典': 'build.py で計算(result_2026.csv の確定単勝、AI 指数のファイル)'})
            if 'review_2026_scores.csv' in ls(ref, f'{d}/out'):
                rv = csv(ref, f'{d}/out/review_2026_scores.csv')
                rv = rv[~rv['予想'].astype(str).str.contains('v3')]  # v3(参考)はユーザーの判断待ちのため載せない
                for _, x in rv.iterrows():
                    m = str(x['予想'])
                    odds = '確定' if '確定' in m else ('(オッズ不使用)' if m.startswith('AI') else m[m.find('(') + 1:m.find(')')])
                    name = ('AI指数' + m[2:]) if m.startswith('AI') else (('人気だけ' + m[2:]) if m.startswith('人気') else m)
                    o.add('live_eval', {'race_key': race, 'オッズ': odds, '予想': name, 'PL': round(float(x['PL']), 4),
                                        '3着内LL': round(float(x['3着内LL']), 4), '1着の推定勝率%': round(float(x['1着馬の勝率']) * 100, 2),
                                        '1〜3着の3着内順位': f"{int(x['1着馬の順位'])}・{int(x['2着馬の順位'])}・{int(x['3着馬の順位'])}",
                                        '出典': f'{d}/out/review_2026_scores.csv'})
                for my in mine:
                    th = [r for _, r in rv.iterrows() if (('確定' in str(r['予想'])) if my['オッズ'] == '確定' else str(r['予想']).startswith('AI'))]
                    if th:
                        o.check(race, f"事後 PL の照合({my['予想']}: build.py の計算 = 振り返りの値 ±0.01)", round(float(th[0]['PL']), 3),
                                round(my['PL'], 3), ok=abs(float(th[0]['PL']) - my['PL']) <= 0.01)
                src_row(o, race, '事後評価', ref, f'{d}/out/review_2026_scores.csv', info, 'レース別チャットの振り返り(v3 の行は載せていない)')
            else:
                o.add('live_eval', mine)
        else:
            rc.update({'AI上位8頭の3着内': None, 'AI1位の着順': None})


    for pat, kind in cfg.get('quotes', []):
        o.add('notes', [{'race_key': race, '種類': kind, **x} for x in quote_lines(ref, readme, pat, children=False)])
    if not cands:
        rc.update({'AI指数': None, '予想': '未定(AI 指数・予想の出力はまだ無い)', 'モデル': '(未出力)', 'モデルの扱い': '(未出力)'})
        _tail()
        return
    day = max(c[0] for c in cands)
    fixed = [c for c in cands if c[0] == day and c[1]]
    f = (fixed or [c for c in cands if c[0] == day])[0][2]
    a = csv(aref, f"{cfg['ai_dir']}/{f}")
    o.check(race, 'AI勝率の合計 = 1', 1.0, round(float(a['AI勝率'].sum()), 6), ok=abs(a['AI勝率'].sum() - 1) < 1e-6)
    o.check(race, 'AI3着内率の合計 = 3', 3.0, round(float(a['AI3着内率'].sum()), 6), ok=abs(a['AI3着内率'].sum() - 3) < 1e-6)
    o.check(race, 'AI順位が1から頭数までの連番', list(range(1, len(a) + 1)), sorted(int(x) for x in a['AI順位']))
    if fixed:
        orig = f.replace('_fixed', '')
        if orig in allf:
            b0 = csv(aref, f"{cfg['ai_dir']}/{orig}").set_index('馬名'); b1 = a.set_index('馬名')
            dd = (b1['AI指数'] - b0.loc[b1.index, 'AI指数']).abs()
            moved = [f"{h} {int(b0.loc[h, 'AI順位'])}位→{int(b1.loc[h, 'AI順位'])}位" for h in b1.index if b0.loc[h, 'AI順位'] != b1.loc[h, 'AI順位']]
            top8 = set(b0[b0['AI順位'] <= 8].index) == set(b1[b1['AI順位'] <= 8].index)
            o.add('notes', {'race_key': race, '種類': 'AI 指数の訂正', '出典': f"{cfg['ai_dir']}/{f}",
                            '本文': f"訂正: 先に表示した版({orig})を訂正版({f})に差し替えた。影響: 上位8頭は{'同じ' if top8 else '入れ替わりあり'}。順位が変わった馬: {'、'.join(moved) or 'なし'}。AI 指数の差は最大 {dd.max():.3f}。"})
    assum = []
    for col in ['騎手_由来', '馬体重_由来']:
        if col in a.columns:
            vc = a[col].fillna('(空)').value_counts()
            assum.append(f"{col.replace('_由来', '')}: " + '、'.join(f'{k} {v}頭' for k, v in vc.items()))
    # 騎手を同じ日付の出馬表(data/umaban_MMDD.csv)と照合する。全頭一致なら、由来の列より照合結果を表示する
    um = f'umaban_{day}.csv'
    if um in ls(ref, f'{d}/data') and '騎手' in a.columns:
        u = csv(ref, f'{d}/data/{um}').set_index('馬名')
        same = all(h in u.index and str(u.loc[h, '騎手']).replace(' ', '') == str(j).replace(' ', '') for h, j in zip(a['馬名'], a['騎手']))
        o.check(race, f'AI 指数の騎手が出馬表 {um} と全頭一致', True, same)
        if a['馬番'].notna().all() and '馬番' in u.columns and u['馬番'].notna().all():
            o.check(race, f'AI 指数の馬番が出馬表 {um} と全頭一致', True,
                    all(h in u.index and int(u.loc[h, '馬番']) == int(n) for h, n in zip(a['馬名'], a['馬番'])))
        if same:
            assum = [x for x in assum if not x.startswith('騎手')]
            src_jk = a['騎手_由来'].iloc[0] if '騎手_由来' in a.columns else ''
            assum.insert(0, f"騎手: 出馬表 {um} と{len(a)}頭一致" + ('' if '出馬表' in str(src_jk) else f"(ファイルの由来列は「{src_jk}」と表示されているが、値は出馬表のもの)"))
    # 要因の列名の揺れ(「押し上げた要因(指数pt)」など)をそろえる
    for k in ['押し上げた要因', '押し下げた要因']:
        if k not in a.columns:
            c = next((c for c in a.columns if str(c).startswith(k)), None)
            if c:
                a = a.rename(columns={c: k})
    # 馬番が未定(登録段階)なら、馬番は表示しない
    if '馬番_由来' in a.columns and a['馬番_由来'].astype(str).str.contains('未定').all():
        assum.append(f"馬番: {a['馬番_由来'].iloc[0]}")
        a['馬番'] = np.nan
    if '馬場_仮定' in a.columns and a['馬場_仮定'].notna().all():
        assum.append('馬場: ' + '・'.join(sorted(set(a['馬場_仮定'].astype(str)))) + '(仮定)')
    if '注記' in a.columns and a['注記'].nunique() == 1:
        o.add('notes', {'race_key': race, '種類': 'AI 指数の扱い', '本文': str(a['注記'].iloc[0]), '出典': f"{cfg['ai_dir']}/{f} の 注記 列(全{len(a)}行同じ)"})
    meta_f = f.replace('.csv', '_meta.json')
    if meta_f in allf:
        mj = json.loads(text(aref, f"{cfg['ai_dir']}/{meta_f}"))
        # meta の頭数(フルゲート等の想定)と、表の行数(登録馬)が違うときは、そのまま表示する
        if '頭数' in mj and int(mj['頭数']) != len(a):
            assum.append(f"頭数: 表は{len(a)}頭(登録段階)、{meta_f} の 頭数 は {mj['頭数']}" + (f"({mj['頭数_説明']})" if mj.get('頭数_説明') else ''))
    has_odds = '単勝' in a.columns and a['単勝'].notna().any()
    pop = next((c for c in ['人気', '人気_y', '人気_x'] if c in a.columns), None)
    mk = {}
    if has_odds:
        od = a.dropna(subset=['単勝']); mw, mp3 = market(od['単勝'].values); mk = dict(zip(od['馬名'], mp3))
    when = f"AI 指数 {f}" + (f"・単勝 {a['オッズ時刻'].iloc[0]}" if has_odds and 'オッズ時刻' in a.columns else '')
    for _, h in a.sort_values('AI順位').iterrows():
        o.add('picks', {'race_key': race, '時点': when, '公表': 'AI 指数の参考表示(印は作っていない)', '馬番': num(h.get('馬番')),
                        '馬名': h['馬名'], '印': '', 'モデル順位': None,
                        '人気': int(h[pop]) if pop and pd.notna(h[pop]) else None, '単勝オッズ': num(h.get('単勝')),
                        '3着内スコア': None, '推定勝率%': None,
                        '人気だけ3着内%': round(mk[h['馬名']] * 100, 3) if h['馬名'] in mk else None, 'モデル/人気': None,
                        '着順': None, '確定人気': None, '確定単勝': None, '騎手': h.get('騎手'),
                        'AI指数': round(float(h['AI指数']), 1), 'AI順位': int(h['AI順位']),
                        'AI勝率%': round(float(h['AI勝率']) * 100, 2), 'AI勝率_元': float(h['AI勝率']), 'AI3着内率_元': float(h['AI3着内率']), 'AI3着内率%': round(float(h['AI3着内率']) * 100, 2),
                        '押し上げた要因': h['押し上げた要因'], '押し下げた要因': h['押し下げた要因'],
                        '評価': str(h['評価']) if '評価' in a.columns and pd.notna(h.get('評価')) and str(h['評価']).strip() else None})
    # レースのフォルダの out/: 前日・当日オッズと AI の表、各馬の短評、全体の見立て(どれも最新の日付を使う)
    rout = ls(ref, f'{d}/out')
    def latest(k):
        c = sorted((m.group(1), f2) for f2 in rout for m in [re.fullmatch(cfg.get(k, '^$'), f2)] if m)
        return c[-1][1] if c else None
    pk = {x['馬名']: x for x in o.t['picks'] if x['race_key'] == race}
    fo = latest('odds_csv')
    dfiles = ls(ref, f'{d}/data')
    fr = sorted((m.group(1), f2) for f2 in dfiles for m in [re.fullmatch(cfg.get('odds_real', '^$'), f2)] if m)
    if fr and (not fo or fr[-1][0] >= re.fullmatch(cfg['odds_csv'], fo).group(1)[:4]):
        fo = None
        fr = fr[-1][1]
        od = csv(ref, f'{d}/data/{fr}')
        o.check(race, f'{fr} の馬名が AI 指数の出走馬と一致', sorted(pk), sorted(od['馬名']))
        o.check(race, f'{fr} の人気が1から頭数までの連番', list(range(1, len(od) + 1)), sorted(int(x) for x in od['人気']))
        t = str(od['取得日時'].iloc[0])
        mt = re.match(r'(\d{4})-(\d\d)-(\d\d) (\d\d:\d\d)', t)
        when_o = (f"{int(mt.group(2))}/{int(mt.group(3))} {mt.group(4)} 取得" if mt else t) + '(JRA オッズ)'
        o2 = od.dropna(subset=['単勝オッズ']); _, mp3 = market(o2['単勝オッズ'].values); mk = dict(zip(o2['馬名'], mp3))
        for _, h in od.iterrows():
            x = pk.get(h['馬名'])
            if x is not None:
                x.update({'人気': int(h['人気']) if pd.notna(h['人気']) else None, '単勝オッズ': num(h['単勝オッズ']),
                          '人気だけ3着内%': round(mk[h['馬名']] * 100, 3) if h['馬名'] in mk else None,
                          '時点': f'AI 指数 {f}・単勝 {when_o}'})
        rc['予想の時点'] = f'AI 指数 {f}・単勝 {when_o}'
        src_row(o, race, '単勝オッズ(JRA)', ref, f'{d}/data/{fr}', info, f'単勝 {when_o}。取得日時の列の原文: {t}')
    if fo:
        od = csv(ref, f'{d}/out/{fo}')
        o.check(race, f'{fo} の馬名が AI 指数の出走馬と一致', sorted(pk), sorted(od['馬名']))
        if re.fullmatch(cfg['odds_csv'], fo).group(1)[:4] == day[:4]:  # 同じ日付の版どうしだけ値を照合する(当日のオッズ表の AI 列は前の版の値のことがある)
            o.check(race, f'{fo} の AI 指数が AI 指数のファイルと一致(小数1桁)', True,
                    all(round(float(h['AI指数']), 1) == pk[h['馬名']]['AI指数'] for _, h in od.iterrows() if h['馬名'] in pk))
        o2 = od.dropna(subset=['単勝']); _, mp3 = market(o2['単勝'].values); mk = dict(zip(o2['馬名'], mp3))
        when_o = str(od['オッズ時刻'].iloc[0])
        for _, h in od.iterrows():
            x = pk.get(h['馬名'])
            if x is not None:
                x.update({'人気': int(h['人気']) if pd.notna(h['人気']) else None, '単勝オッズ': num(h['単勝']),
                          '人気だけ3着内%': round(mk[h['馬名']] * 100, 3) if h['馬名'] in mk else None,
                          '時点': f'AI 指数 {f}・単勝 {when_o}'})
        rc['予想の時点'] = f'AI 指数 {f}・単勝 {when_o}'
        src_row(o, race, 'オッズと AI の表', ref, f'{d}/out/{fo}', info, f'単勝 {when_o}')
    fc = latest('comment_csv')
    if fc:
        cm = csv(ref, f'{d}/out/{fc}')
        o.check(race, f'短評 {fc} の馬名が AI 指数の出走馬と一致', sorted(pk), sorted(cm['馬名']))
        if 'AI順位' in cm.columns:  # 短評が前提にした AI 順位が、表示中の AI 指数と同じか
            o.check(race, f'短評 {fc} の AI順位が表示中の AI 指数と一致', [], [h['馬名'] for _, h in cm.iterrows()
                    if h['馬名'] in pk and pd.notna(h['AI順位']) and int(h['AI順位']) != pk[h['馬名']].get('AI順位')])
        if '単勝' in cm.columns and any(x.get('単勝オッズ') is not None for x in pk.values()):  # 短評が前提にした単勝が表示中のオッズと同じか
            o.check(race, f'短評 {fc} の単勝が表示中のオッズと一致', [], [h['馬名'] for _, h in cm.iterrows()
                    if h['馬名'] in pk and pd.notna(h['単勝']) and num(h['単勝']) != pk[h['馬名']].get('単勝オッズ')])
        for _, h in cm.iterrows():
            if h['馬名'] in pk and pd.notna(h['短評']):
                pk[h['馬名']]['短評'] = str(h['短評'])
        src_row(o, race, '各馬の短評', ref, f'{d}/out/{fc}', info, 'AI 指数と戦績をもとにした文章(参考)')
    fm = latest('comment_md')
    if fm:
        body = [ln for ln in text(ref, f'{d}/out/{fm}').splitlines() if not ln.startswith('#') and not ln.startswith('|')]
        o.add('notes', {'race_key': race, '種類': 'AI 指数の見立て', '出典': f'{d}/out/{fm}', '本文': '\n'.join(body).strip()})
        src_row(o, race, '全体の見立て', ref, f'{d}/out/{fm}', info, '見出しと表を除いて表示')
    old = cfg.get('ai_family') == 'old'
    if old:
        mf = f.replace('.csv', '_meta.json')
        mj = json.loads(text(aref, f"{cfg['ai_dir']}/{mf}")) if mf in allf else {}
        meta = {'version': f"{cfg['ai_model_name']} {mj.get('cand', '')}".strip(), 'train_rows': mj.get('train_rows'), 'train_max_date': mj.get('train_max_date', '')}
        dec = cfg.get('decision')
        formal = bool(dec) and day[:4] >= dec['formal_from']
        rc['モデル'] = f"{meta['version']}({'正式版、条件付き採用' if formal else '参考値'})"
        if formal:
            rc['予想'] = '出さない(AI 指数の表示のみ。印・買い目は無い)'
        rc['モデルの扱い'] = ('条件付きで正式採用(2026-12-24 ユーザー決定)。人気順の並びには届かない' if dec else
                          '参考値(人気順の並びに届かない。正式採用はユーザー承認待ち)')
        if dec:
            rc['AI指数の位置づけ'] = '正式版(条件付き採用、人気順に届かない)' if formal else '参考値(当日版から正式版)'
            for drefs, pat, lab in dec['pats']:
                dinfo = pick_ref(drefs, dec['path'].rsplit('/', 1)[0])
                q = quote_lines(dinfo['参照'], dec['path'], pat, children=False)
                o.check(race, f'ユーザー決定(12/24)の原文が見つかる: {pat}', 1, len(q))
                for x in q[-1:]:
                    o.add('notes', {'race_key': race, '種類': 'AI 指数の訂正', '出典': f"{x['出典']}({dinfo['参照']} {dinfo['コミット']})",
                                    '本文': ('ユーザー決定(2026-12-24): ' + ('この版は当日版で、C4 を正式版(条件付き採用)として表示している。人気順・市場には届かない。' if formal else
                                             'C4 は条件付きで正式採用された。この版は当日版より前のため、表示は参考値のまま。当日版から正式版として表示する。')
                                             if lab == 'adopt' else f'ユーザー決定(2026-12-24): {lab}') + '\n' + x['本文']})
        if mj.get('馬番確定') is False:
            rc['暫定'] = True
        rc['AI指数の評価'] = ('このレースのチャットが作った古馬版の AI 指数で、2歳版(AIモデル部)とは別のモデル。'
                            + ('2026-12-24 に条件付きで正式採用(ユーザー決定)。' if dec else '') + '人気順の並びに届かない点は評価の図と下の原文のとおり。')
    else:
        meta_files = [x for x in allf if x.endswith('_regression_v2_ped_meta.json') and 'nojk' not in x]
        meta = json.loads(text(aref, f"{cfg['ai_dir']}/{meta_files[0]}")) if meta_files else {}
    rc.update({'AI指数': f"{cfg['ai_dir']}/{f}", 'AI指数の版': meta.get('version'), 'AI1位': a.sort_values('AI順位').iloc[0]['馬名'],
               'AI指数の学習データ': (f"{meta.get('train_rows')}{'行' if old else '頭'}(〜{str(meta.get('train_max_date', ''))[:10]})" if meta else None),
               'AI指数の仮定': ' / '.join(assum) or None, '予想の時点': rc.get('予想の時点') or when, '頭数_登録': int(len(a))})
    o.add('sources', {'race_key': race, '種類': 'AI 指数(参考値)', '参照': aref, 'コミット': ainfo['コミット'],
                      'ファイル': f"{cfg['ai_dir']}/{f}", '注記': ('仮定: ' + ' / '.join(assum)) if assum else ''})
    # AI 指数の評価(同じ版のモデル。AIモデル部の評価をそのまま使う)。古馬版は2歳版の評価を付けない
    seen = set()
    ev = cfg.get('ai_eval')
    if old and ev and ev['rank'] in allf:
        rk = csv(aref, f"{cfg['ai_dir']}/{ev['rank']}"); rk.columns = [str(c).lstrip('\ufeff') for c in rk.columns]
        for t in ev['targets']:
            for who, lab in [(ev['cand'], 'AI 指数'), ('人気順', '人気順')]:
                r = rk[(rk['対象'] == t) & (rk['並び'] == who)]
                o.check(race, f'古馬版の評価 {t} {who} の行が1つ', 1, len(r))
                r = r.iloc[0]
                o.add('ai_eval', {'race_key': race, '並び': lab, 'model': who, '対象': t, 'レース数': int(r['レース数']),
                                  '順位相関(Spearman)': round(float(r['Spearman']), 4), '1位の勝率%': round(float(r['1位の勝率']) * 100, 1),
                                  '1位の3着内率%': round(float(r['1位の3着内率']) * 100, 1), '期間': t, '出典': f"{cfg['ai_dir']}/{ev['rank']}({aref} {ainfo['コミット']})"})
        if ev['boot'] in allf:
            bt = csv(aref, f"{cfg['ai_dir']}/{ev['boot']}"); bt.columns = [str(c).lstrip('\ufeff') for c in bt.columns]
            g = lambda t, m, c: bt[(bt['対象'] == t) & (bt['指標'] == m) & (bt['比較'] == c)].iloc[0]
            f4 = lambda x: f"{x:+.4f}".replace('-', '−')
            f3 = lambda x: f"{x:+.3f}".replace('-', '−')
            parts = []
            for t in ['主対象 2023〜2025', '主対象 2026(確認)']:
                r = g(t, 'Spearman', f"{ev['cand']}−人気順")
                parts.append(f"{t}({int(r['レース数'])}R)の Spearman 差({ev['cand']}−人気順)は {f4(r['差'])} [{f4(r['95%下'])}, {f4(r['95%上'])}]")
            below = all(g(t, 'Spearman', f"{ev['cand']}−人気順")['95%上'] < 0 for t in ['主対象 2023〜2025', '主対象 2026(確認)'])
            c2 = g('主対象 2026(確認)', 'Spearman', f"{ev['cand']}−C2")
            pl = g('主対象 2026(確認)', 'PL', f"{ev['cand']}−市場(オッズあり)")
            rc['AI評価の注記'] = ('、'.join(parts) + ('で、どちらも区間が 0 より下。人気順に届かない。' if below else '。')
                                + f"2026年の {ev['cand']}−C2 は {f4(c2['差'])} [{f4(c2['95%下'])}, {f4(c2['95%上'])}] で、{ev['cand']} が良いとは言えない。"
                                + f"確率の当てはまり(PL、小さいほど良い)も、2026年は市場より {f3(pl['差'])} [{f3(pl['95%下'])}, {f3(pl['95%上'])}] 悪い(オッズのある {int(pl['レース数'])}R)。"
                                + ('C4 は 2026-12-24 に条件付きで正式採用(ユーザー決定)されたが、この評価の結果は変わらない。' if cfg.get('decision') else '参考値で、正式採用はユーザー承認待ち。')
                                + f"出典: {cfg['ai_dir']}/{ev['boot']}・{ev['rank']}({ainfo['コミット']})。")
            rc['AI評価の説明'] = f"有馬記念チャットの評価(古馬版、対象ごと)。並びは {ev['cand']}(表示中の AI 指数)と人気順。順位相関 = 各レースの並びと着順の Spearman 相関の平均。1位の勝率・3着内率 = 並びの1位の馬が勝った・3着以内に入った割合。どれも大きいほど着順に近い。"
    for x in ([] if old else [y for y in o.t['ai_eval'] if y['model'] in (meta.get('version'), '人気順')]):
        k = (x['model'], x['対象'])
        if k in seen:
            continue
        seen.add(k); o.add('ai_eval', {**x, 'race_key': race})
    for pat in ([] if old else AI_INDEX['quotes']):
        q = quote_lines(pick_ref(AI_INDEX['refs'], AI_INDEX['dir'])['参照'], AI_INDEX['dir'] + '/README.md', pat, children=False)
        o.add('notes', [{'race_key': race, '種類': 'AI 指数の扱い', **x} for x in q[-1:]])
    _tail()


FIXBEST = {'races': ['hanshinjf_2026', 'asahifs_2026'], 'refs': ['origin/claude/model-ai-index'], 'dir': 'models/ai_index',
           'readme_pat': r'^## 11\. best_\* 系の特徴量の不具合',
           # ユーザー決定(2026-12-24、統括室の記録): 修正の採用
           'decision_refs': ['origin/claude/hq'], 'decision_pat': r'^- 2歳版 features\.py の best_\* 修正'}


# 統括室(12/27): 旧版の AI 指数を正式な記録として残し、修正版の再計算は参考の列として並べる
FIXBEST_REF = {'hanshinjf_2026': ('ai_index_hjf2026_1213_regression_v2_ped_fixbest.csv', '阪神JF 当日馬体重版(訂正)'),
               'asahifs_2026': ('ai_index_asahifs2026_1220_regression_v2_ped_fixbest.csv', '朝日杯FS 当日馬体重版')}


def fixbest_ref(o):
    info = pick_ref(FIXBEST['refs'], FIXBEST['dir']); ref = info['参照']; d = FIXBEST['dir'] + '/out'
    outs = ls(ref, d)
    summ = csv(ref, f'{d}/fixbest/recalc_summary.csv') if 'recalc_summary.csv' in ls(ref, f'{d}/fixbest') else None
    for race, (fname, label) in FIXBEST_REF.items():
        if fname not in outs:
            continue
        fx = csv(ref, f'{d}/{fname}')
        pk = {x['馬名']: x for x in o.t['picks'] if x['race_key'] == race and x.get('AI指数') is not None}
        o.check(race, f'修正版の再計算 {fname} の馬名が表示中の AI 指数と一致', sorted(pk), sorted(fx['馬名']))
        for _, h in fx.iterrows():
            x = pk.get(h['馬名'])
            if x is not None:
                x.update({'修正版AI順位': int(h['AI順位']), '修正版AI指数': round(float(h['AI指数']), 1)})
        if summ is not None:
            row = summ[summ['レース'] == label]
            if len(row):
                m = fx.set_index('馬名')['AI順位'].astype(float)
                mine = pd.Series({k: v['AI順位'] for k, v in pk.items()}).astype(float)
                rho = round(float(mine.corr(m.loc[mine.index], method='spearman')), 3)
                o.check(race, f'旧版と修正版の順位相関(recalc_summary.csv の {label})', float(row['順位の相関'].iloc[0]), rho,
                        ok=abs(rho - float(row['順位の相関'].iloc[0])) < 0.0015)
        o.add('sources', {'race_key': race, '種類': '修正版の AI 指数(参考、AIモデル部の再計算)', '参照': ref, 'コミット': info['コミット'],
                          'ファイル': f'{d}/{fname}', '注記': '正式な記録は当日に出した旧版。修正版は参考の列として並べる(統括室 12/27)。README 12章'})


def shared_notes(o):
    """他のレースの記録にある注記を、統括室の指示で載せる(前置き + 原文)。"""
    for (race, srefs, spath, spat, pre) in AI_INDEX.get('shared_notes', []):
        sinfo = pick_ref(srefs, spath.rsplit('/', 1)[0])
        q = quote_lines(sinfo['参照'], spath, spat, children=False)
        o.check(race, '共有の注記(features.py の不具合)の原文が見つかる', 1, len(q))
        for x in q[-1:]:
            o.add('notes', {'race_key': race, '種類': 'AI 指数の訂正', '出典': f"{x['出典']}({sinfo['参照']} {sinfo['コミット']})",
                            '本文': pre + '\n' + x['本文']})


def fixbest_notes(o):
    """2歳版 features.py の不具合(best_* 系)の影響を、AIモデル部の出力 CSV から注記にする。"""
    info = pick_ref(FIXBEST['refs'], FIXBEST['dir']); ref = info['参照']; d = FIXBEST['dir'] + '/out/fixbest'
    if 'feature_diff_summary.csv' not in ls(ref, d):
        return
    def kv(f):
        t = csv(ref, f'{d}/{f}'); t.columns = ['k', 'v']; return dict(zip(t['k'], t['v']))
    fd = kv('feature_diff_summary.csv'); sd = kv('spearman_diff.csv')
    cp = csv(ref, f'{d}/compare.csv')
    sp = {r['版']: float(r['Spearman']) for _, r in cp[cp['model'] == 'regression+v2+ped'].iterrows()}
    readme = text(ref, FIXBEST['dir'] + '/README.md')
    sec = next(i for i, ln in enumerate(readme.splitlines()) if re.search(FIXBEST['readme_pat'], ln)) + 1
    n = lambda x: f"{int(float(x)):,}"
    diff = f"{sd['差の平均']:+.4f}".replace('-', '−'); lo = f"{sd['95%下']:+.4f}".replace('-', '−'); hi = f"{sd['95%上']:+.4f}".replace('-', '−')
    # README の本文に同じ数値があるか(書き写しの食い違いの検出)
    for tok in [n(fd['新馬以外の変わった行']), n(fd['新馬以外の行']), f"{sp['現行']:.4f}", f"{sp['修正版']:.4f}", diff, f"[{lo}, {hi}]"]:
        for race in FIXBEST['races']:
            o.check(race, f'不具合の影響の数値 {tok} が README 11章にある', True, tok in readme)
    in_ci = sd['95%下'] < 0 < sd['95%上']
    body = (f"影響(AIモデル部、修正版との比較): 値が変わった行は 新馬以外 {n(fd['新馬以外の行'])}行中 {n(fd['新馬以外の変わった行'])}行、"
            f"2023〜2025年の評価期間は {n(fd['評価期間のレース'])}レース中 {n(fd['評価期間の変わったレース'])}レース。"
            f"評価(2023〜2025年 芝 {n(sd['レース数'])}R)の Spearman は 修正前 {sp["現行"]:.4f} / 修正後 {sp["修正版"]:.4f}、"
            f"差 {diff} [{lo}, {hi}]({'0 をまたぎ、誤差の範囲' if in_ci else '0 をまたがない'})。")
    dinfo = pick_ref(FIXBEST['decision_refs'], FIXBEST['dir'])
    dq = quote_lines(dinfo['参照'], FIXBEST['dir'] + '/README.md', FIXBEST['decision_pat'], children=False)
    for race in FIXBEST['races']:
        o.check(race, 'best_* 修正の採用の決定の原文が見つかる', 1, len(dq))
    if dq:
        body += '\n' + dq[-1]['本文']
    for race in FIXBEST['races']:
        o.add('notes', {'race_key': race, '種類': 'AI 指数の訂正', '本文': body,
                        '出典': f"{d}/feature_diff_summary.csv・spearman_diff.csv・compare.csv、{FIXBEST['dir']}/README.md:{sec}({ref} {info['コミット']})"
                                + (f"。決定: {dq[-1]['出典']}({dinfo['参照']} {dinfo['コミット']})" if dq else '')})
        o.add('sources', {'race_key': race, '種類': 'AI 指数の不具合の影響(AIモデル部)', '参照': ref, 'コミット': info['コミット'],
                          'ファイル': d + '/', '注記': '修正は 2026-12-24 に採用(ユーザー決定)。表示中の AI 指数は修正前(旧版)の値'})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true', help='書き出さず検算だけ')
    A = ap.parse_args()
    o = Out()
    tmp = tempfile.mkdtemp(prefix='dash_')
    try:
        for cfg in RACES:
            {'japancup': jc, 'races': races_adapter, 'hanshinjf': hanshinjf}[cfg['adapter']](o, cfg, tmp)
        ai_index(o)
        for cfg in RACES_AI_ONLY:
            ai_only(o, cfg, tmp)
        fixbest_notes(o)
        shared_notes(o)
        fixbest_ref(o)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # レース一覧のカード用: 2026年の1〜3着と、モデルの評価が当たったか(予想を出したかどうかに関わらず、記録値で)
    for rc in o.t['races']:
        race = rc['race_key']
        p = [x for x in o.t['picks'] if x['race_key'] == race]
        fin = sorted([x for x in p if x.get('着順') is not None], key=lambda x: x['着順'])
        rc['1〜3着'] = ' / '.join(f"{x['着順']}着 {x['馬名']}({x['確定人気']}人気)" for x in fin[:3]) or None
        sc = [x for x in p if x.get('モデル順位') is not None]
        if sc and fin:
            top8 = {x['馬名'] for x in sc if x['モデル順位'] <= 8}
            m1 = min(sc, key=lambda x: x['モデル順位'])
            rc['モデル上位8頭の3着内'] = sum(1 for x in fin[:3] if x['馬名'] in top8)
            rc['モデル1位'] = m1['馬名']; rc['モデル1位の着順'] = m1['着順']
        else:
            rc['モデル上位8頭の3着内'] = None; rc['モデル1位'] = sc[0]['馬名'] if sc else None; rc['モデル1位の着順'] = None
        le_all = [x for x in o.t['live_eval'] if x['race_key'] == race]
        le = [x for x in le_all if x['オッズ'] == '確定']
        po = [x for x in le if x['予想'].startswith('人気だけ')]
        mo = [x for x in le if not x['予想'].startswith('人気だけ')]
        rc['事後PL_モデルの名前'] = 'モデル'
        if not mo:  # 予想を出さずオッズを使うモデルが無いレース: AI 指数(訂正版を優先)
            ai = [x for x in le_all if 'AI指数' in x['予想']]
            mo = sorted(ai, key=lambda x: 0 if '訂正' in x['予想'] else 1)[:1]
            if mo:
                rc['事後PL_モデルの名前'] = 'AI'
        rc['事後PL_モデル'] = mo[0]['PL'] if mo else None
        rc['事後PL_モデルの条件'] = mo[0]['予想'] if mo else None
        rc['事後PL_人気だけ'] = po[0]['PL'] if po else None
        if mo and po:
            o.check(race, '一覧用の事後PL(確定オッズ)の行が1つに決まる', True, len(po) == 1)

    # 検証値の大きさの目安: 1年あたりの平均差と、年単位ブートストラップ(2万回、シード0)で合計が負になる割合
    for rc in o.t['races']:
        race = rc['race_key']
        diff = np.array([x['PL差(モデル−人気)'] for x in o.t['backtest'] if x['race_key'] == race])
        if not len(diff):
            continue
        rng = np.random.default_rng(0)
        bs = diff[rng.integers(0, len(diff), size=(20000, len(diff)))].sum(axis=1)
        rc['検証_年数'] = int(len(diff)); rc['検証_PL差合計'] = round(float(diff.sum()), 3)
        rc['検証_年平均差'] = round(float(diff.mean()), 3); rc['検証_負になる割合'] = round(float((bs < 0).mean()), 3)
        rc['検証_モデルが良かった年'] = int((diff < 0).sum())
        rc['検証_モデル'] = next(x['モデル'] for x in o.t['backtest'] if x['race_key'] == race)
    for race, exp in [('hanshinjf_2026', 0.517), ('championscup_2026', 0.76)]:
        got = next(x['検証_負になる割合'] for x in o.t['races'] if x['race_key'] == race)
        o.check(race, 'ブートストラップで合計が負になる割合(README の値と ±0.02)', exp, got, ok=abs(got - exp) <= 0.02,
                note='乱数の作り方が違うため小さな差はありうる')

    # 件数と整合の検算
    for race in [c['key'] for c in RACES + RACES_AI_ONLY]:
        hr = [x for x in o.t['history_races'] if x['race_key'] == race]
        rr = [x for x in o.t['history_runners'] if x['race_key'] == race]
        n = sum(x['頭数'] for x in hr)
        n2 = sum(1 for x in rr if pd.notna(pd.to_numeric(x['着順'], errors='coerce')))
        o.check(race, '歴代: 年ごとの頭数の合計 = 着順のある全頭の行数', n2, n)
        o.check(race, '歴代: 各年の1着がちょうど1頭', True, all(
            sum(1 for x in rr if x['年'] == h['年'] and str(x['着順']) == '1') == 1 for h in hr))
        p = [x for x in o.t['picks'] if x['race_key'] == race and x['推定勝率%'] is not None]
        if p:
            o.check(race, '2026年: 推定勝率の合計 ≒ 100', 100.0, round(sum(x['推定勝率%'] for x in p), 1),
                    ok=abs(sum(x['推定勝率%'] for x in p) - 100) < 0.02, note='表示値(小数3桁)の和')
        for b in [x for x in o.t['bets'] if x['race_key'] == race]:
            o.check(race, f"買い目 {b['案']}: 収支 = 払戻 − 投資", b['払戻'] - b['投資'], b['収支'])
    bad = [c for c in o.t['checks'] if c['結果'] != '一致']
    print(f"検算 {len(o.t['checks'])} 件、不一致 {len(bad)} 件")
    for k, v in o.t.items():
        print(f'  {k}: {len(v)} 行')
    if bad:
        raise SystemExit('検算に不一致があるため書き出さない')
    if A.check:
        return

    now = datetime.now(JST).isoformat(timespec='seconds')
    os.makedirs(OUT, exist_ok=True)
    code = code_meta()
    refs = sorted({(s['参照'], s['コミット']) for s in o.t['sources']})
    for k, rows in o.t.items():
        rows = json.loads(json.dumps(rows, ensure_ascii=False, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))
        meta = [{'label': '作成', 'value': now},
                {'label': '読み元(参照@コミット)', 'value': ', '.join(f'{r}@{c}' for r, c in refs)},
                {'label': 'dashboard/build.py', 'value': code, 'type': 'code', 'lang': 'python'}]
        with open(os.path.join(OUT, f'{k}.json'), 'w', encoding='utf-8') as f:
            json.dump({'rows': rows, 'meta': meta}, f, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    print('書き出し:', OUT)


if __name__ == '__main__':
    main()
