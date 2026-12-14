# 朝日杯FS 2026 の AI 指数(AI指数担当)

- 対象: 2026-12-20(日) 5回阪神6日 11R 朝日杯フューチュリティステークス(芝1600外、2歳G1)。race_id 202609050611(根拠は ../config.json)。
- 担当: AI指数担当チャット(ブランチ claude/race-asahifs_2026-aiindex)。報告先はレース別チャット session_01MC3bAJtjJiY2gVadPBcQem。
- モデル: models/ai_index(ブランチ claude/model-ai-index、コミット 95ed902)の regression+v2+ped をそのまま使う。オッズ・人気は過去走も不使用。係数・特徴量・学習期間・model_choice.json は変えていない。評価(models/ai_index README 7章、共通ナレッジ K-29)では、どの対象でも人気順を超える情報は確認できていない。参考値として扱う。

## 1. このフォルダの中身
- scripts/: models/ai_index/scripts の複製(コミット 95ed902)。追加は scripts/build_entries.py(朝日杯の特別登録馬から入力を作る)だけ。他のファイルは変更していない。
- data/runs_2yo.csv・pedigree.csv・race_index_2026.csv、out/model_choice.json: models/ai_index の複製(同コミット)。runs_2yo.csv は 2015-06〜2026-12-13 の JRA 2歳戦 98,464行・7,590レース。2026-12-12・13 は各17レースで、開催日のレース一覧の2歳戦の数と一致(models/ai_index/data/daily_update.log)。12/14〜12/19 は JRA の開催が無いので、追加取得は不要。
- data/asahifs2026_toroku.csv: 特別登録19頭(馬名・horse_id・性齢・斤量・父・母父・調教師・JRA 2歳戦の出走数・勝利数・前走・前走騎手・前走馬体重・出典)。
- data/entries_asahifs2026.json: predict_race.py の入力(レース条件と出走馬)。entries_asahifs2026nojk.json は騎手を全頭欠損にした感度確認用。
- out/: AI 指数の出力(ai_index_*.csv・*_meta.json・shap_*.csv)と実行ログ。
- hjf2026 の既存ファイルは models/ai_index 側にあり、このフォルダでは触れていない(レース名のキーは asahifs2026)。

## 2. 出典
- 特別登録: JRA 特別レース登録馬 https://www.jra.go.jp/JRADB/accessT.html (POST cname=pw03tde000905061120261220/C4)、2026-12-14 取得。第1回特別登録19頭、出走可能頭数18頭。
- 各馬の性齢・父・母父・調教師: JRA 馬ページ(登録ページの馬名リンク、https://www.jra.go.jp/JRADB/accessU.html?CNAME=pw01dud10<horse_id>/..、href は asahifs2026_toroku.csv の 馬ページhref)。父・母父は data/pedigree.csv(models/ai_index が取得済み)と19頭すべて一致。
- 戦績: data/runs_2yo.csv(JRA 過去レース結果 https://www.jra.go.jp/JRADB/accessS.html から models/ai_index が取得)。19頭すべてに JRA 2歳戦の出走がある。
- netkeiba は使っていない(K-18)。

## 3. 手順
### 3.1 暫定(特別登録、12/14)
```
cd races/asahifs_2026/aiindex
python3 -I scripts/build_entries.py                      # 登録ページ・馬ページの取得(1.2秒間隔、data/raw に保存、コミットしない)→ toroku.csv・entries
python3 -I scripts/update_entries.py asahifs2026 data/asahifs2026_names_1214.csv --bwlast   # 馬体重を前走の値で埋める(増減0と仮定)。全頭照合を通す
python3 -I scripts/predict_race.py asahifs2026 - regression+v2+ped                         # 約10分
```
- 必要なもの: Python 3、pandas・lightgbm(4.7.0 で実行)・scipy・scikit-learn・beautifulsoup4。

### 3.2 出馬表(12/17ごろ)・枠順確定(12/18ごろ)・当日馬体重(12/20)での再計算(models/ai_index README 9章と同じ)
1. JRA 出馬表から CSV を作る。列: 馬名(必須)、枠、馬番、騎手、馬体重("466(-2)" の形)、増減。馬番で行を特定し、保存した HTML と全頭照合する(K-33・J-35)。
2. `python3 -I scripts/update_entries.py asahifs2026 <出馬表CSV> [--bwlast] --ref <基準の出馬表CSV> [--scratch 馬名,..]`
   - 登録19頭のうち出走しない馬は --scratch で外すか、entries を出走馬だけで作り直す(出走は最大18頭)。
   - 出馬表の段階(枠順未定)では馬番が無いので、馬名だけで照合する。枠順確定後は --ref に枠順確定の出馬表 CSV を付ける。
   - 出力の各行(枠・馬番・馬名・騎手・騎手ID・馬体重・増減・由来)を目で確認する。騎手ID が空の騎手は2歳戦の騎乗が無い騎手。
3. `python3 -I scripts/predict_race.py asahifs2026 - regression+v2+ped`。最後に AI勝率の合計=1・AI3着内率の合計=3 を assert で確かめる。
- 馬場状態は entries の 馬場(既定 良)。当日の馬場が違えば書き換える。
