# 有馬記念 2026 分析担当(古馬版 AI 指数の点検・独立再計算・外れの分析)

- 担当: 分析担当チャット(ブランチ claude/race-arima_2026-analysis、作業フォルダ races/arima_2026/analysis/)。報告先はレース別チャット「有馬記念 2026」(session_01MC3bAK8w5RRBRNQTnNbebo)。
- 相手: AI指数担当(session_01MC3bAHJ4hx3EiMXwBKVGbM、ブランチ claude/race-arima_2026-aiindex、races/arima_2026/aiindex/)。
- 対象: 2026-12-27(日) 5回中山8日 11R 第71回有馬記念(芝2500、3歳以上G1、race_id 202606050811。根拠は ../config.json)。
- 手順の出典: claude/model-error-analysis 0077fe4 の models/error_analysis(README 0・3・4・9章、LEDGER.md、scripts/run_cycle.sh・post_race.py)、claude/race-asahifs_2026-analysis 10b0a4d の races/asahifs_2026/analysis(README、scripts/compare.py・prep_index.py、v3/review_prereg.md・recheck/recompute.py・AUDIT_v3.md)。
- このブランチの models/error_analysis/ は 0077fe4 からの写し(コードは変えていない)。
- 採否は決めない。点検・再計算の結果を AI指数担当とレース別チャットに送る。モデルの採用はユーザーが決める。1レースの結果だけで台帳の型を足したり、モデルを変えたりしない(models/error_analysis README 4章)。

## 状況
- 2026-12-22: 準備。共通ナレッジ K-29〜K-39、先例(朝日杯FS の分析担当)を読んだ。点検項目(1章)、独立再計算のスクリプト(2章)、レース後の手順(3章)を用意した。AI指数担当の事前登録はまだ push されていない(git ls-remote で claude/race-arima_2026-aiindex なし、12/22 確認)。
- 2026-12-22: AI指数担当の事前登録(569c608、10:10 JST)を点検した(review_prereg.md)。必須5・推奨6。AI指数担当とレース別チャットへ送付。
- 2026-12-23: 2回目の評価(aiindex b63a8fa)を独立に再計算し、選択 C4 と条件 (a)〜(e) の判定が一致した(recompute_run2.md)。
- 2026-12-23: 3回目(aiindex 45b0eeb、馬体重の解析の修正後)も独立に再計算し、選択 C4 と条件の判定が一致した(recompute_run3.md)。

## 1. 事前登録の点検項目(AI指数担当の aiindex/README.md を、学習・評価の前に点検する)
- 根拠: CLAUDE.md(候補と採用ルールを結果を見る前に決める、1年除外検証と選択に使っていない年での確認)、共通ナレッジ C 章・K-32・K-37、先例 v3/review_prereg.md(必須2・推奨5)と AUDIT_v3.md(中1〜中4、軽2)。
- 必須(欠けていれば学習前に足してもらう):
  - P1 順序: 候補・採用ルール・期間・主指標を、どの候補の評価値も見る前にコミットする。動作確認(SMOKE)でも評価期間の値を出力しない(先例 軽2 では基準モデルの値を先に見た可能性があった)。順序はコミット時刻で確かめる。
  - P2 時系列: 学習・選択(早期打ち切り・温度 a・候補選択)・評価・最終確認の年を分ける。評価年の値で選択しない。最終確認の年(例 2026年1月〜12月20日)は、選択が終わるまで見ない。2026年の行は 2026-12-27 より前のレースだけ。
  - P3 検証の形: 選択は前進検証(過去年で学習→次の年で評価)か1年除外。CLAUDE.md の 選択に使っていない年での確認 を、どの年で行うかを書く。
  - P4 主指標と採用条件: 主はレースごとの Spearman(スコアと −着順、中止は最下位)の平均。副に PL・3着内LL を人気(確定オッズ)と並べる(K-32)。NDCG@3・上位3頭の3着内数は参考。条件は数値で書く(例: 基準との差の 95% 区間の下限 > 0、評価3年のうち2年以上で差 > 0、PL と 3着内LL が悪化しない)。
  - P5 揺れ(K-37、AUDIT_v3 中1・中2): 複数シード(3以上)の平均で選択・評価する。読み込み経路(CSV 経由かメモリ上か)を全候補で同じにする。採用条件に、候補間の差がシードの揺れの幅を超えることを入れる(例: シードごとの差がすべて同じ符号)。
  - P6 データ漏れ: 過去走の集計は 日付 < 予測日(同じ日の他レースも除く)。騎手・調教師・種牡馬の成績、レースレベル(相手のその後の成績)も予測日より前だけ。オッズ・人気は過去走も使わない。切り詰め点検(評価レースの日以降を消して特徴量を作り直し、全データでの値と一致を確かめる)は、結果の列に加えてラップも消し、OP・重賞を10レース以上含める(AUDIT_v3 中3)。年をまたぐ点検(ある年末で切ったデータで、それ以前の行が一致)も行う。
  - P7 対象の行: 学習・評価の行の条件(芝・平地・3歳以上、障害・新馬・未勝利・地方・海外の扱い、取消・除外)を書く。海外・地方の過去走が欠ける馬の扱いを書く(古馬 G1 では海外帰りの馬が出る。推測)。
  - P8 出力: 2章の形の予測ファイル(評価期間の全頭、候補ごとの s・p・q)を出す。分析担当が独立に再計算するため。
- 推奨:
  - R1 比較相手に単純な基準を入れる(例: 前走の補正タイムだけの順位)。AI が単純な指標より良いかを見る。
  - R2 有馬記念に近い部分集合(芝2000m以上・G1/G2・中山 など)を参考指標として事前に決める。件数が少ないので選択には使わない。
  - R3 3歳限定戦と古馬混合戦、牝馬限定戦を分けた参考値。
  - R4 温度 a は選択の年で推定し、評価年で推定しない(先例 必須2)。
  - R5 出走馬への適用時に、学習データの最終日・特徴量の作成日・コミットを出力ファイルに書く。

## 2. 判定の独立再計算(AI指数担当の結果が出たら)
- スクリプト: scripts/recompute_eval.py。AI指数担当のコードを import せず、models/ai_index の rank_metrics・common.py と同じ定義で、Spearman・NDCG@3・上位3頭の3着内数・1位の勝率・PL・3着内LL と、レース単位のブートストラップ(2,000回、シード0)・年別の差を出す。
- 定義の検算(2026-12-22、scratchpad の合成データ 300レース): models/ai_index common.py の pl_top3_nll・harville_top3 と train_eval.py の NDCG@3、scipy の spearmanr で計算した値と、Spearman・NDCG@3・PL・3着内LL が一致した(例 PL 1168.6732、3着内LL 1049.6943、NDCG@3 0.6153、Spearman 0.5684)。
- 入力の形(予測CSV、1行1頭、評価期間の全頭。取消・除外は入れない):
| 列 | 必須 | 内容 |
|---|---|---|
| race_key | 必須 | レースの ID |
| year または date | 必須 | 年(評価の区切り) |
| fin | 必須 | 着順(数値。中止は空 = 最下位扱い) |
| s_<候補名> | 必須 | スコア(大きいほど良い)。候補ごとに1列 |
| p_<候補名> | 任意 | AI勝率(無いときは --temp で softmax(a·s)) |
| q_<候補名> | 任意 | AI3着内率(無いときは Harville) |
| 人気, 単勝オッズ | 人気と比べるとき | 確定の人気・単勝オッズ |
| turf, class など | 任意 | --filter で絞る列 |
- 実行例: `python3 -I scripts/recompute_eval.py --pred <予測CSV> --cands C0,C1 --base 人気 --filter 'turf==1' --years 2023-2025 --out out/recompute_<名>`(人気との比較)。候補間は `--base C0`。
- 再計算で一致を確かめる項目: 各候補・人気の指標の水準、候補 − 基準の差・95% 区間・改善割合、年別の差、採用条件への当てはめ。データ漏れの点検は、AI指数担当の点検スクリプトのコードを読み、必要なら検証部(validation サブエージェント)に監査させる。

## 3. レース後の外れの分析(12/27 18:00 以降、レース別チャットの依頼で)
### 3.1 入力(input/ に置き、元ファイルとコミット・取得時刻を input/SOURCES.md に書く)
| 入力 | 置き場所 | 作り方・出典 | 必要な列 |
|---|---|---|---|
| 最終の AI 指数(古馬版) | input/ai_index_final.csv | AI指数担当が出した、発走前の最終の参考表示に使った版(ブランチ claude/race-arima_2026-aiindex のパスとコミットをレース別チャットに確認する) | 馬番, 馬名, horse_id, s, AI指数, AI順位, AI勝率, AI3着内率, jk_rate |
| post 用の AI 指数 | input/ai_index_final_min.csv | `python3 -I scripts/prep_index.py input/ai_index_final.csv input/ai_index_final_min.csv` | 上の9列だけ |
| 過去走 | AI指数担当の学習データ(runs のCSV) | 古馬版の過去走CSV(列 horse_id, race_key, 日付, 着順, 馬番, 距離, 芝ダ, 人気)。パスはレース別チャットに確認する | 同左 |
| 結果 | input/result.csv | JRA 公式のレース結果ページと最終オッズ。netkeiba が 403 なら迂回しない | 着順, 馬番, 馬名, 人気(確定), 単勝オッズ(確定), 通過, タイム |
| 参考表示時点のオッズ | input/odds_display.csv | レース別チャットが最終の参考表示に並べた単勝・人気。取得時刻を書く | 馬番, 馬名, 単勝, 人気, オッズ時刻 |
| ラップ | コマンドの --lap | JRA 結果ページのラップ(合計が勝ちタイムと一致することを確かめる) | 例 6.9-11.4-… |
- 結果CSV の 人気・単勝オッズ は確定の値。参考表示時点の人気は compare.py で別に出す(J-33)。取消・除外は 着順 を空や文字にする(除いて計算。中止は最下位扱い)。
- 芝2500m のラップは最初の区間が 100m(2500 = 100 + 200×12)。post_race の pace の計算は最初の区間を 距離 − 200×(区間数−1) とするので、13区間なら正しく扱える。

### 3.2 コマンド
```bash
cd races/arima_2026/analysis
python3 -I scripts/prep_index.py input/ai_index_final.csv input/ai_index_final_min.csv
# 外れの分析(post_race_arima.py は post_race.py の写し。変更は --runs、市場の Harville を自前に、LEDGER へは書かず追記案を出す、の3点)
python3 -I scripts/post_race_arima.py --ai ../../../models/error_analysis/work/ai_index \
  --runs <古馬版の過去走CSV> --index input/ai_index_final_min.csv --result input/result.csv \
  --date 2026-12-27 --race 有馬記念2026 --turf 芝 --dist 2500 --cls G1 --lap <ラップ> --out out/ --append
# 順位と確率を AI・人気(確定)・人気(参考表示時点)で並べる
python3 -I scripts/compare.py --index input/ai_index_final.csv --result input/result.csv \
  --odds input/odds_display.csv --odds-label '<時刻>' --out out/compare_有馬記念2026
```
- --ai は ledger_rules 以外では使わない(--runs を渡すとき)。work/ai_index は `bash models/error_analysis/scripts/run_cycle.sh setup` で作る(2026-12-22 実行済み、約2分。work/ はコミットしない)。
- 動作確認(2026-12-22): 阪神JF 2026 の入力(origin/claude/race-hanshinjf_2026 の out/ai_index_hjf2026_1213.csv、models/error_analysis/out/result_阪神JF2026.csv)で、元の post_race.py と post_race_arima.py の出力CSV が一致し、表示の値も LEDGER の値(Spearman AI 0.6450 / 人気 0.3849、上位3頭の3着内 2 / 2、AI PL 6.734・3着内LL 6.160)と同じだった。単勝オッズ列を足した結果CSVでも、市場の PL 5.039・3着内LL 4.544 が元と一致した(オッズは動作確認用の仮の値)。
- LEDGER の扱い(レース別チャットの決定 2026-12-22): 古馬版の外れは models/error_analysis/LEDGER.md に 古馬版 の別の節を作って記録する(台帳の型の根拠は2歳戦なので混ぜない)。追記案は out/ledger_row_有馬記念2026.txt。 節の見出しに、古馬版 C4 は条件付きで正式採用(ユーザー決定 2026-12-24、1227 版から正式版)と書き添える。

### 3.2b 戦績データの無い馬(外国馬ゴリアット)の扱い(2026-12-24 決定、結果を見る前)
- AI指数担当の 1224 版(17813f5、out/ai_index_arima2026_1224.csv、16頭)で、ゴリアットは horse_id が F:ゴリアット、評価 列に 数値は参考にならない とある(JRA の戦績データが無い)。
- 主の結果は、除かない全頭(AI が実際に出した勝率・3着内率のまま)で出す。参考として、ゴリアットを除いた値を並べる: `python3 -I scripts/exclude_horse.py --umaban <ゴリアットの馬番> --index input/ai_index_final.csv --result input/result.csv --odds input/odds_display.csv --outdir input/excl/`。AI勝率は残りで合計1に正規化、AI3着内率は Harville で計算し直す。着順は元のまま(詰めない)。人気だけの勝率は compare.py が残りの単勝オッズで正規化する。
- 外れの判定では、ゴリアットは過去走が無いので台帳の馬の型(E-xxx)にほぼ当てはまらない(post_race の nrun = 0)。外れになっても型の検討には使わず、戦績データが無い馬 と書く。
- 1224 版は枠順の前で馬番が空なので、prep_index.py は止まる(想定どおり)。レース後に使うのは当日の版(馬番あり)。
- 1224 版の jk_rate: あり(fadf362 以降)。
- 1227 版(2090a53)では、ゴリアットは horse_id 2020190005 に結び付けられ、2024年と2026年のジャパンCの2走が指数に入った(海外の走は入らない)。この版では過去走の数が0ではないので、型の検討の対象になりうる。ただし、海外の走が入らないことで特徴量がずれる。そのため、外れになったら型を当てはめたうえで、海外の走が入っていないと注記する。除いた値を参考に並べるという決定(結果を見る前)は変えない。

### 3.3 指標の定義(結果に必ず書く、J-33)
- Spearman: AI は s と −着順、人気は −人気 と −着順(同率は平均順位)。
- 上位3頭・上位8頭の3着内数、上位3着 PL 負対数尤度、3着内LL(合計と頭数平均)、ペース(前半3F − 後半3F)は朝日杯FS の分析担当 README 4章と同じ。
- 古馬に当てはまらない型がある: E-005(未勝利)・E-006(キャリア1戦)・E-009(初芝)は古馬 G1 ではほぼ当てはまらない。E-004 の騎手の3着内率 0.4 の基準は2歳戦で決めたもの。

## 4. 古馬版の外れの型の下調べ(時間があれば)
- AI指数担当の評価期間の予測ファイル(2章の形)と、古馬版の過去走CSVから、台帳の型(E-001 人気1〜3位を AI が4位以下、E-010、E-003、E-007、R-001 スローペース、R-003 1900m以上 など)の頭数・実際の3着内率・AI・市場・3着内LL差の z を、models/error_analysis/scripts/ledger_evidence.py と同じ定義で出す。
- K-35(前走重賞1着の馬を市場が過大評価)・K-36(無敗馬を市場が過大評価)も同じ形で見る。結果は参考(古馬版の評価期間で型を確かめるだけで、型を足すのは models/error_analysis README 4章の基準による)。
