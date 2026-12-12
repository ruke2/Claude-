"""ダッシュボード(claude.ai の Artifact、Data 型)に書く文書を dashboard/publish/ に作る。

使い方: python3 dashboard/make_docs.py
- dashboard/artifact.json の assets(データ名 → アップロード先 /_blob/<id>)と、page/index.html から、
  datasets/<名>.json・files_index.html.json・dash_meta.json・dash_params.json を作る。
- 書き込みは Claude が ArtifactData の batch(file_path 指定)で行う(README の更新手順)。
"""
import json, os
from datetime import datetime, timezone

H = os.path.dirname(os.path.abspath(__file__))
A = json.load(open(os.path.join(H, 'artifact.json'), encoding='utf-8'))
OUT = os.path.join(H, 'publish')
os.makedirs(OUT, exist_ok=True)
now = datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')

DESC = {
    'races': ('レース一覧', '掲載レースの日程・状態・予想を出したかどうか・モデルの扱い'),
    'picks': ('今年の予想(馬ごと)', '各レース2026年の印・3着内スコア・推定勝率・人気・オッズと着順。公表していない記録値は 公表 列に明記'),
    'history_races': ('歴代の結果(年ごと)', '各レースの年ごとの1〜3着・人気・1番人気の着順・馬場・ペース'),
    'history_runners': ('歴代の結果(全頭)', '各レースの年ごとの全出走馬の着順・人気・単勝オッズ'),
    'backtest': ('検証値(年ごと)', '各レースのモデルを、その年を学習に使わずに予測した検証値と人気だけとの比較'),
    'live_eval': ('今年の事後評価', '2026年の予想を結果に当てた PL・3着内LL(モデルと人気だけ)'),
    'bets': ('買い目案と収支', '買い目の配分案と確定払戻での収支(馬券は購入していない)'),
    'notes': ('判断とメモ', 'README・KNOWLEDGE の判断・振り返り・教訓を原文のまま引用(ファイルと行番号付き)'),
    'sources': ('出典', 'レースごとの読み元ファイル・ブランチ・コミット'),
    'checks': ('検算', 'build.py が行った検算(README の記載値との照合など)と結果'),
    'ai_eval': ('AI 指数の評価(2023〜2025年)', 'AIモデル部の評価のうち、この版の AI 指数と人気順の、着順との順位相関・1位の勝率・1位の3着内率'),
}
for k, url in A['assets'].items():
    t, d = DESC[k]
    doc = {'title': t, 'description': d,
           'source': {'kind': 'file', 'url': url, 'name': f'{k}.json', 'format': 'json'},
           'updated': {'at': now, 'by': 'dashboard/build.py(ダッシュボード部)'},
           'schedule': 'レースの予想・結果が出たら dashboard/build.py を回して差し替える(dashboard/README.md)'}
    json.dump(doc, open(os.path.join(OUT, f'dataset_{k}.json'), 'w', encoding='utf-8'), ensure_ascii=False)
html = open(os.path.join(H, 'page', 'index.html'), encoding='utf-8').read()
json.dump({'text': html}, open(os.path.join(OUT, 'files_index.html.json'), 'w', encoding='utf-8'), ensure_ascii=False)
json.dump({'title': '競馬予想ダッシュボード', 'lang': 'ja'}, open(os.path.join(OUT, 'dash_meta.json'), 'w', encoding='utf-8'), ensure_ascii=False)
json.dump({'race': ''}, open(os.path.join(OUT, 'dash_params.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print('作成:', sorted(os.listdir(OUT)))
