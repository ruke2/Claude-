# 予想ダッシュボード(ダッシュボード部)

- 依頼: ユーザー(2026-12-10)。レースごとに、歴代の予想と結果などをダッシュボードで見られるサイトを作る。
- 担当: ダッシュボード部チャット(ブランチ claude/dashboard)。報告先は統括室 session_01MC3bAGnSyLS8HN3R2xJ3M2。
- 公開先: https://claude.ai/artifact/WZq7oFYuadVK5agPhsqZ45 (claude.ai の非公開ページ、Data 型。共有はページの Share から所有者が行う)
- データ元: races/<名>/、japancup/、models/ai_index/(各ブランチを git の参照から直接読む。作業ツリーは変えない)。

## 状況
- 2026-12-10: 初回公開。掲載は ジャパンカップ 2026・チャンピオンズC 2026・阪神JF 2026 の3レース。build.py の検算 28件すべて一致。
- 2026-12-10: ユーザー評価(表ばかり・動線が分かりにくい・もっと図に)を受けて作り直し、同じ URL に再公開。検算 30件すべて一致。
- 2026-12-11: 阪神JF に AI 指数(参考値、models/ai_index/out/ai_index_hjf2026_regression_v2_ped.csv、claude/model-ai-index e9affef)を追加。AI 指数・AI 順位・押し上げ/押し下げの要因の図と、人気順を超える情報は確認できていない旨(README の原文)を表示。レース後は順位の流れ図に AI 順位 → 着順 が入る。検算 34件すべて一致。
- 2026-12-12: 誤読の指摘を受けて修正。検証の推移図に、どのモデルか(オッズを含むモデル、AI 指数ではない)と、大きさの目安(1年平均の差、年単位ブートストラップで合計が負になる割合)を表示。AI 指数の評価図(2023〜2025年、AI と人気順の順位相関・1位の勝率・1位の3着内率、out/eval_rank.csv)を追加。検算 37件すべて一致。
- 2026-12-13: 阪神JF の当日参考表示(races/hanshinjf_2026/out/ai_index_hjf2026_1213.csv、5bdc399、単勝 14:15)を取り込み、人気・単勝を表示。順位の流れ図が 人気 → AI 順位 で出る。AI 指数の値は AIモデル部の出力と一致を検算。build.py の AI_INDEX['race_files'] で、同じ名前の形の最新ファイルを自動で使う。検算 38件すべて一致。
- 2026-12-13 夜: 阪神JF の結果(data/result_2026.csv、d278cf6)と振り返りの事後成績(out/review_2026_scores.csv)を取り込み、AI 指数を訂正版(out/ai_index_hjf2026_1213_fixed.csv、afc507b)に差し替え。訂正の旨と影響(上位8頭は同じ、9・10位の入れ替わり、指数差最大 0.445)を画面に表示。build.py は _fixed のファイルがあればそれを優先する。検算 42件すべて一致。

## ファイル
```
build.py           集約スクリプト。各ブランチから読み、検証スクリプトを一時フォルダで再実行し、data/*.json を作る
data/*.json        集約結果({rows, meta}。meta に作成日時・読み元の参照@コミット・build.py のコード)
page/index.html    ダッシュボードの画面(Data 型の files/index.html にそのまま入れる)
make_docs.py       ダッシュボードのストアに書く文書を publish/ に作る(publish/ はコミットしない)
artifact.json      公開先の URL と、アップロード済みデータファイルの /_blob/<id>
```

## 画面の構成(2026-12-10 作り直し)
- 動線は3段: トップ(レースのカード) → レースの画面(図) → 詳細(折りたたみ)。レースの画面の左上 ← レース一覧へ で戻る。
- トップ: カードに レース名・日付・予想を公表したか・結果の状態・1〜3着の人気と馬名・モデル上位8頭に入った3着内(n/3)とモデル1位の着順。下に 歴代の1番人気の勝率・3着内率(レース別の横棒)。
- レースの画面(上から): 要点の4タイル(1〜3着、モデル上位8頭の3着内、事後の PL モデル対人気、歴代の1番人気の勝率)→ 人気・モデルの順位と実際の着順(各馬を3列の順位に置いて線で結ぶ図)→ 歴代の1〜3着の人気(ヒートマップ)と、モデルと人気の成績差の推移(検証の PL 差の累積の折れ線)→ 勝ち馬の人気(年ごとの棒)。
- 詳細(折りたたみ): 判断と理由(README 原文・行番号付き)、今年の予想と結果の表、事後評価と買い目・収支、歴代の結果の表、検証値の表、振り返りとナレッジ、出典と検算。
- 予想を出さなかったレースは、レースの画面の最初に 予想は出していない と、図のモデルの順位が公表した予想ではない記録値であることを表示する。

## 数値の出どころ(build.py)
- 歴代の結果: japancup/data/japancup_1990_2026_data.csv、races/championscup_2026/data/cc_2000_2026_data.csv、races/hanshinjf_2026/data/hjf_results_2006_2025.csv(取消・除外・不出走は除く)。
- 検証値: JC は japancup/scripts/loyo.py、CC は scripts/compare_cand.py(loyo_D.csv)を git archive した一時フォルダで再実行。阪神JF はコミット済みの out/eval_by_year.csv・eval_predictions.csv(候補 B3、人気だけ = c=1)。合計値を README の記載値と照合する。
- JC 2026 の当日予想: 出力ファイルがリポジトリに無いため、予想を出した時点のコミット 307b3b6 のコード(学習 2006〜2025年)で、11:35 のオッズ・前残り度−0.5・内外度−0.5・平均ペースで再計算し、README 10章の印と一致することを確認。確定オッズでの事後 PL(4.680・人気だけ 4.446)も README と一致。
- CC 2026: 最後に計算した out/day_*.csv(暫定モデル D、公表していない)と out/review_2026_scores.csv。仮案の買い目は out/bet_plan_*.json を data/result_2026_payouts.json で当てて計算(README の 16,340・53,020・0 円と一致)。
- 買い目(JC): README 10章の文から投資・払戻を正規表現で抽出(出典の行番号を残す)。
- 予想の印の ◎ は全レースで 3着内確率1位(阪神JF の README は ◎=勝率1位なので、検証表の ◎ は README の表6と違う年がありうる)。

## 更新の手順(新しいレースの予想・結果が出たとき)
1. 最新を取る: `git fetch origin claude/hq claude/race-<名> claude/model-ai-index`
2. 新しいレースを足す場合: build.py の RACES に1行足す(`races/<名>/` が CC と同じ形なら adapter は `races`。違う形なら adapter 関数を足す)。読み元の参照は候補のうちフォルダを最後に更新したものが自動で選ばれる。README の判断の行を引用する正規表現も、必要なら adapter に足す。
3. 集約: `python3 dashboard/build.py`。検算に不一致があると書き出さずに止まる(原因を直してから進む)。`--check` で書き出さずに検算だけできる。
4. データのアップロード: Claude が data/*.json をアップロードする(Artifact ツールの asset: true、または claude-artifacts の upload_asset。slug は artifact.json)。返ってきた /_blob/<id> で artifact.json の assets を書き換える。
5. 文書を作る: `python3 dashboard/make_docs.py`(page/index.html を変えたときもこれで反映される)。
6. 書き込み: Claude が ArtifactData の batch(または claude-artifacts の db_write_files(公開範囲が public のときは shared_live "public"、upload_asset・delete_asset は artifact_title も付ける))で、datasets/<名>(10件)と files/index.html を publish/ の JSON から set する(各文書の if_version は直前に読んだ版)。同じ URL のまま更新される。
7. 古いアップロード(前の /_blob/<id>)を Artifact の delete(path に id)で消す。
8. dashboard/ をコミットして claude/dashboard に push し、統括室へ報告する。

## 注意
- 回収率や的中を保証するものではない。事後評価・収支は1レースの値で、モデルの良し悪しは判断できない。
- データファイル(attached file)は、ページを開ける人なら誰でも全行を読める。
- AI 指数は build.py の AI_INDEX['files'] に、レースごとに使う出力ファイル名を書く(先頭からあるものを使う)。新しい版に切り替えるときはここを書き換える。

- 2026-12-14: 朝日杯FS 2026 を追加(暫定 AI 指数、特別登録19頭、races/asahifs_2026/aiindex/out/ai_index_asahifs2026_1214.csv、claude/race-asahifs_2026-aiindex 51cc70f)。build.py の RACES_AI_ONLY(歴代・検証なしのレース用)で、最新日付の ai_index_asahifs2026_MMDD.csv(_fixed があれば優先)を読む。結果は races/asahifs_2026/data/result_2026.csv があれば自動で入る。検算 45件すべて一致。
- 2026-12-22: 朝日杯FS の振り返り(review_2026_scores.csv、6ada717)を事後評価に使い、build.py の計算と照合(±0.01、v3 の行は載せない)。有馬記念 2026 を追加(歴代 2006〜2025年 20回、races/arima_2026/data/arima_results_2006_2025.csv、claude/race-arima_2026 9d0a963)。AI 指数はまだ無く、出れば RACES_AI_ONLY の設定で自動で読む。検算 59件すべて一致。
- 2026-12-22: 朝日杯FS の外れの分析(races/asahifs_2026/analysis/out/post_朝日杯FS2026.md、claude/race-asahifs_2026-analysis 48bd6eb)を取り込み。表の 外れの種類 を AI 指数の各馬の行に、台帳の型を折りたたみ内に表示し、箇条書きをメモに載せる。表の馬名と出走馬の一致を検算。git の日本語ファイル名を正しく読むよう修正(core.quotePath=false)。検算 60件すべて一致。
- 2026-12-22: 統括室の指示で、阪神JF の AI 指数の欄に 2歳版 features.py の不具合の注記(best_* 系11個の欠損の扱い、修正はユーザー承認待ち、影響は AIモデル部が計算中)を追加。原文は朝日杯FS の README(races/asahifs_2026/README.md:51)から引用し、build.py の AI_INDEX['shared_notes'] で設定する。影響の数値が出たら追記する。検算 61件すべて一致。
- 2026-12-22: 不具合の影響(AIモデル部、models/ai_index/out/fixbest/ の feature_diff_summary.csv・spearman_diff.csv・compare.csv、README 11章、claude/model-ai-index c123bcd)を、阪神JF・朝日杯FS の AI 指数の欄に追記。数値は CSV から build.py の fixbest_notes で作り、README 11章の本文に同じ数値があることを検算。表示中の AI 指数は従来のコードの値のまま。検算 73件すべて一致。
- 2026-12-22: 阪神JF の不具合の注記の引用元を、阪神JF の README(races/hanshinjf_2026/README.md:258、claude/race-hanshinjf_2026 4386efb)に切り替え。検算 73件すべて一致。
- 2026-12-23: 有馬記念の登録段階の暫定 AI 指数(古馬版 C4、races/arima_2026/aiindex/out/ai_index_arima2026_1223.csv、claude/race-arima_2026-aiindex 59fd243、20頭)を取り込み、暫定として表示。古馬版は2歳版(AIモデル部)とは別のモデルなので、2歳版の README の引用と評価図は付けず、版・学習データは同じ日付の _meta.json から読む(RACES_AI_ONLY の ai_family)。要因の列名の揺れ(…(指数pt))に対応。馬番が未定のときは馬番を表示しない。meta の頭数 16 と表の 20頭の違いは仮定欄にそのまま表示。検算 76件すべて一致。
- 2026-12-23: 有馬記念の AI 指数を訂正版(ai_index_arima2026_1223_fixed.csv、d55da5b、数値は同じ)に差し替え、meta の 頭数_説明 を仮定欄に表示。古馬版の評価の図(out/eval_old_rank.csv の C4 と人気順、4対象)と、差と区間の注記(out/eval_old_boot.csv: C4−人気順は 2023〜2025・2026 とも区間が 0 より下、2026年の C4−C2、PL の市場との差)を追加。数値はどちらも CSV から作る。検算 84件すべて一致。
- 2026-12-24: 有馬記念の AI 指数を出馬表段階の 1224 版(16頭、枠順未確定、ai_index_arima2026_1224.csv、claude/race-arima_2026-aiindex 17813f5)に更新。騎手を出馬表 umaban_1224.csv(claude/race-arima_2026 ea81861)と照合して16頭一致。表の 評価 列(外国馬 ゴリアットの行: 戦績データ無しで数値は参考にならない)を各馬の行に表示。仮番号(登録順)の列は使わない。検算 85件すべて一致。
- 2026-12-24 夜: 有馬記念の AI 指数を枠順確定版(ai_index_arima2026_1224w.csv、claude/race-arima_2026-aiindex 036cd75)に更新。ファイル名の日付の後ろの w(枠順確定)を読めるよう ai_pattern を (\d{4}w?) に広げ、出馬表は同じ名前の umaban_1224w.csv と照合(騎手・馬番とも16頭一致)。検算 86件すべて一致。
- 2026-12-24 夜: ユーザー決定(12/24、統括室の記録 claude/hq cf218be)を反映。(1) 阪神JF・朝日杯FS: best_* 修正は採用済み、表示中の AI 指数は修正前(旧版)の数値、という注記に改め、決定の原文(models/ai_index/README.md)を引用。(2) 有馬記念: 古馬版 C4 の条件付き正式採用と、12/27 の最終表示 14:30 の原文(races/arima_2026/README.md)を引用。当日版(1227 以降の版)から見出しを 正式版(条件付き採用) に切り替える(RACES_AI_ONLY の decision.formal_from)。(3) 不具合の修正: 統括室の参照が README だけ新しいと、データの無い参照が選ばれて有馬記念の歴代が消えていた。レースの参照は data/ の更新で選ぶようにし(pick_race_ref)、歴代ファイルがあることを検算に加えた。検算 93件すべて一致。
- 2026-12-24 夜: 有馬記念の C4 採用の条件(検証部の意見: 2026年は C2 に対する改善を確認できない、人気順・市場に届かない、C4 と C5 は区別できない)を、レース別チャットの README(races/arima_2026/README.md:34、claude/race-arima_2026 990169c)から引用して表示。当日版の見出しは 正式版(条件付き採用、人気順に届かない)。検算 94件すべて一致。
- 2026-12-24 夜: 有馬記念の枠順確定版の短評(out/comments_arima2026_1224w.csv)と見立て(out/overview_arima2026_1224w.md、claude/race-arima_2026 990169c)を取り込み。短評・見立てのファイル名の日付にも w を許した。短評の AI順位 が表示中の AI 指数と一致することを検算に追加。検算 97件すべて一致。
- 2026-12-24 夜: 有馬記念の短評と見立てを、コンパクト版(claude/race-arima_2026 5be9df5、同じファイル名)に差し替え。詳細版(*_1224w_detail.*)はファイル名の形が合わないので読まない。検算 97件すべて一致。
- 2026-12-26 夜: 有馬記念の前日版(claude/race-arima_2026 b944ec8)を取り込み。単勝・人気は JRA から取ったオッズ data/odds_1226_real.csv を使い(RACES_AI_ONLY の odds_real)、短評(out/comments_arima2026_1226.csv)と見立て(out/overview_arima2026_1226.md)を最新に。AI 指数は 1224w のまま(ai_vs_odds の AI 列と全頭一致を確認)。短評の単勝と AI順位が表示中の値と一致すること、人気が連番であることを検算に追加。検算 101件すべて一致。この時点でアーティファクトの公開範囲は public(リンクを知る全員)になっていた。公開範囲はこのサーバーからは変えられないので、更新の呼び出しには shared_live "public" を付ける。
- 2026-12-27 当日: 有馬記念の当日版を取り込み。AI 指数は ai_index_arima2026_1227.csv(主版・稍重、claude/race-arima_2026-aiindex 2090a53)で、見出しは自動で 正式版(条件付き採用、人気順に届かない)。参考版の 1227_良 はファイル名の形が合わないので読まない。単勝は data/odds_1227_real.csv(12/27 14:32 取得)、短評・見立ては 1227 版。騎手・馬番は umaban_1227.csv と16頭一致。検算 101件すべて一致。
- 2026-12-27 当日(続き): 有馬記念の短評・見立ての訂正(claude/race-arima_2026 a9b77d1、ゴリアットの JRA の走は2戦)を反映。行が変わったのは races・picks・notes・sources・checks だけなので、この5つだけ差し替えた(他の6つは行が同じで、前の公開のまま)。検算 101件すべて一致。
- 2026-12-27 夕: 有馬記念の結果(速報、data/result_2026.csv、claude/race-arima_2026 1427e12)を取り込み。単勝の列名 最終単勝 に対応。通過・上がりが空のあいだは 結果の注記 を付け、カードと見出しに 結果(速報・暫定) と出す。事後の PL は AI 5.437・人気(最終オッズ)6.0512 で、レース別チャットの out/score_arima2026.md と一致。当日版で AI 指数が正式版になったので、カード・タイルの AI のラベルは races の AI指数の位置づけ から作るようにした。検算 104件すべて一致。
- 2026-12-27 夕(続き): レース別チャットの連絡(16:05 の JRA 結果ページは成績未確定の表示)を受け、有馬記念の結果の表示を 結果は暫定(JRA 未確定表示) に改めた。確定の連絡が来たら差し替える。
- 2026-12-27 夕(続き2): 有馬記念の外れの分析(claude/race-arima_2026-analysis 29dc955 の races/arima_2026/analysis/out/post_有馬記念2026.md、朝日杯FS と同じ表の形)を取り込み。外れはマスカレードボール(過大評価、型 E-004)の1頭。結果が暫定の間は、メモの先頭に暫定と付ける。あわせて、AIモデル部の 12/24 の変更(a18fcbf、修正版が既定、旧版は out/legacy_cummax/)に合わせ、阪神JF・朝日杯FS の評価図は表示中の AI 指数と同じ旧版の評価(out/legacy_cummax/eval_rank.csv)を使うようにした。検算 105件すべて一致。
- 2026-12-27 夕(続き3): 統括室の判断(阪神JF・朝日杯FS は当日の旧版を正式な記録とし、差し替えない。修正版は参考の列として並べてよい)により、AIモデル部の修正版の再計算(out/ai_index_hjf2026_1213_regression_v2_ped_fixbest.csv・out/ai_index_asahifs2026_1220_regression_v2_ped_fixbest.csv)を各馬の行に「修正版(参考)」として表示(build.py の FIXBEST_REF)。旧版と修正版の順位相関を計算し、out/fixbest/recalc_summary.csv(阪神JF 0.965・朝日杯FS 0.953)と一致することを検算。検算 109件すべて一致。
- 2026-12-27 夕(続き4): 有馬記念の結果が確定(claude/race-arima_2026 51de0d6 以降、通過・上がりが入った)。build.py は通過・上がりが入ると暫定の表示を外すので、再ビルドで暫定の表示が外れた。着順・人気・PL は速報と同じ。検算 109件すべて一致。
- 2026-12-27 夜: 有馬記念の振り返りを取り込み。外れの分析は確定版(claude/race-arima_2026-analysis e8ac625)。振り返り(claude/race-arima_2026 9e55fa5)は out/review_arima2026.md の5章(総括)と4章の 展開 の箇条書き、要因の点数(out/shap_groups_result_arima2026.csv)は指定の6頭・7列を表示。要因の 合計 は AI 指数 − 50(表に無い要因も含む)で、表示中の AI 指数と全頭一致を検算。過大評価の外れに過小評価の型しか当てはまらないときは「当てはまる型なし」と表示(マスカレードボール)。検算 113件すべて一致。
## 掲載予定のレース
- 朝日杯FS 2026(レース別チャット session_01MC3bAJtjJiY2gVadPBcQem、2026-12-14 連絡)。読み元:
  - AI 指数: races/asahifs_2026/aiindex/(ブランチ claude/race-asahifs_2026-aiindex、CSV 名は追って連絡)
  - 当日の参考表示(AI順位・指数・単勝・人気)・結果: races/asahifs_2026/out/・data/(ブランチ claude/race-asahifs_2026)
  - 外れの分析: races/asahifs_2026/analysis/(ブランチ claude/race-asahifs_2026-analysis)
  - 日程(JST): 12/18 夕 枠順確定版、12/19 20:00 前日オッズ版、12/20 14:30(仮)最終版、12/20 18:00 結果
  - 歴代の結果データは作らない予定(12/14 返信)。adapter は歴代なしでも動くようにし、歴代・検証の図は データなし と表示する。CSV 名・コミットIDは版ごとに連絡が来る。訂正版は _fixed 命名。
  - 取り込み方: 阪神JF と同じ形(出走表+AI 指数の参考表示+結果)なので、build.py の RACES に1行と、AI_INDEX['race_files'] に1行足す。歴代の結果ファイルの有無はレースのフォルダができてから確認する。
