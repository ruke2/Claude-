# 朝日杯FS 2026 分析担当(AI 指数の外れの分析)

- 担当: 分析担当チャット(ブランチ claude/race-asahifs_2026-analysis)。報告先はレース別チャット「朝日杯FS 2026」(session_01MC3bAJtjJiY2gVadPBcQem)。
- 対象: 2026-12-20(日) 5回阪神6日 11R 朝日杯フューチュリティステークス(芝1600外、2歳G1、race_id 202609050611。根拠は ../config.json)。
- 手順の出典: ブランチ claude/model-error-analysis(コミット 0077fe4)の models/error_analysis(README 0章・4章・8章・9章、scripts/run_cycle.sh・post_race.py、LEDGER.md、out/post_阪神JF2026.md)。このブランチの models/error_analysis/ はそのコミットからの写し(コードは変えていない)。
- 1レースの結果だけで台帳の型を足したり、モデルを変えたりしない(README 4章)。モデルの変更案は親に報告するだけで、採用はユーザーが決める。

## 状況
- 2026-12-14: 準備が終わった(下の 1章)。レース後(12/20 18:00 以降)に親から依頼を受けて 3章を実行する。

## 1. 準備で確かめたこと(2026-12-14)
- `bash scripts/run_cycle.sh setup`(models/error_analysis で実行): origin/claude/model-ai-index を展開し features.py で特徴量を作り直した。98,118行・112列、約100秒(setup の出力の年別件数で 2026年は 580)。work/ はコミットしない(.gitignore)。
- post の動作: 阪神JF 2026 の入力(AI指数 = origin/claude/race-hanshinjf_2026 の races/hanshinjf_2026/out/ai_index_hjf2026_1213.csv、結果 = models/error_analysis/out/result_阪神JF2026.csv)で、scratchpad に出力して実行し、LEDGER の値(Spearman AI 0.6450 / 人気 0.3849、上位3頭の3着内 2 / 2、AI 上位3着PL 6.734・3着内LL 6.160)を再現した。LEDGER には追記していない。
- AI指数CSV を scripts/prep_index.py で最小の列に絞ると、post_race.py の列重複の警告(nrun・nwin・l_finpct が AI指数CSV と post_race.py の両方で作られる)が消え、出力(表・指標)は絞らない版と同じだった。
- scripts/compare.py(このフォルダ)は、阪神JF 2026 の振り返り(races/hanshinjf_2026/README.md の事後成績、KNOWLEDGE J-30)の値を再現した: AI PL 6.734・3着内LL 0.342(頭数平均)・Spearman 0.645、人気だけ(確定)4.938・0.234・0.385、人気だけ(14:50)5.195・0.248・0.317、上位3頭・上位8頭の3着内はどれも 2・3。

## 2. 入力ファイル(予定の場所)
| 入力 | 置き場所(このフォルダ) | 作り方・出典 | 必要な列 |
|---|---|---|---|
| 最終の AI 指数 | input/ai_index_final.csv(元ファイルとコミットを input/SOURCES.md に記録) | AI指数担当(ブランチ claude/race-asahifs_2026-aiindex、races/asahifs_2026/aiindex/)が出した、発走前に最終の参考表示に使った版。ファイル名は親に確認する | 馬番, 馬名, horse_id, s, AI指数, AI順位, AI勝率, AI3着内率, jk_rate |
| post 用の AI 指数 | input/ai_index_final_min.csv | `python3 -I scripts/prep_index.py input/ai_index_final.csv input/ai_index_final_min.csv` | 上の9列だけ |
| 結果 | input/result.csv | JRA 公式のレース結果ページ(今週の開催 → レース結果 → 阪神6日 → 11R)と最終オッズページ。netkeiba は 403 なら迂回しない。出典 URL・取得日時を列か SOURCES.md に書く | 着順, 馬番, 馬名, 人気(確定), 単勝オッズ(確定), 通過, タイム |
| 参考表示時点のオッズ | input/odds_display.csv | 親(レース別チャット)が最終の参考表示で並べた単勝・人気(時刻を記録)。AI指数CSV に 単勝・人気 の列があればそこから作る | 馬番, 馬名, 単勝, 人気, オッズ時刻 |
| ラップ | コマンドの --lap | JRA 結果ページのラップ(合計が勝ちタイムと一致することを確かめる) | 例 12.4-10.9-… |

- 結果CSV の 人気 は確定人気、単勝オッズ は確定オッズにする。post_race.py の 人気 Spearman は確定人気で計算される(J-33)。参考表示時点の人気は compare.py で別に出す。
- 取消・除外の馬は 着順 を空や文字にする(post_race.py・compare.py は除いて計算する。中止は最下位扱い)。取消があったとき、compare.py は AI勝率を出走馬だけで合計1に正規化する(AI3着内率はそのまま。この扱いは結果に書く)。

## 3. レース後に実行するコマンド(12/20 18:00 以降、親の依頼で)
```bash
cd races/asahifs_2026/analysis
# (1) 入力を作り、照合する(馬番・馬名の全頭照合は compare.py が assert で行う)
python3 -I scripts/prep_index.py input/ai_index_final.csv input/ai_index_final_min.csv
# (2) 外れの分析と LEDGER への追記(models/error_analysis/LEDGER.md の 3章に1行)
cd ../../../models/error_analysis
bash scripts/run_cycle.sh setup      # work/ が無いとき、または AIモデル部のデータが更新されたとき
bash scripts/run_cycle.sh post \
  --index ../../races/asahifs_2026/analysis/input/ai_index_final_min.csv \
  --result ../../races/asahifs_2026/analysis/input/result.csv \
  --date 2026-12-20 --race 朝日杯FS2026 --turf 芝 --dist 1600 --cls G1 \
  --lap <ラップ> --out ../../races/asahifs_2026/analysis/out/ --append
cp ../../races/asahifs_2026/analysis/out/post_朝日杯FS2026.{md,csv} out/   # LEDGER の行が指す out/post_朝日杯FS2026.md を置く
cp ../../races/asahifs_2026/analysis/input/result.csv out/result_朝日杯FS2026.csv
# (3) 順位と確率を AI・人気(確定)・人気(参考表示時点)で並べる
cd ../../races/asahifs_2026/analysis
python3 -I scripts/compare.py --index input/ai_index_final.csv --result input/result.csv \
  --odds input/odds_display.csv --odds-label '<時刻>' --out out/compare_朝日杯FS2026
```
- 出力: out/post_朝日杯FS2026.md・.csv(着順・AI順位・人気・外れの種類・台帳の型)、out/compare_朝日杯FS2026_scores.csv(方法ごとの指標)・_horses.csv(馬ごとの順位と勝率)。結果のまとめは 4章に書く。

## 4. 指標の定義(結果に必ず書く、J-33)
- 人気: post_race.py と compare.py の 人気だけ(確定) は確定人気・確定単勝オッズ。人気だけ(時点) は最終の参考表示に並べたオッズとその人気(時刻を書く)。
- Spearman: AI は s と −着順、人気は −人気 と −着順(post_race.py と同じ、同率は平均順位)。compare.py は勝率と −着順 も参考に出す。
- 上位3頭・上位8頭の3着内数: 各方法の1〜3位・1〜8位のうち3着以内の頭数(AI は s の降順、人気は人気順)。
- 上位3着 PL 負対数尤度: 勝率 p から −Σ_{1〜3着} log(p /(1 − 前の着の p の和))。人気だけの勝率は 1/単勝オッズ を合計1に正規化したもの。小さいほど良い。
- 3着内LL: 3着内確率の二値対数損失。AI は AI3着内率(Harville)、人気だけは正規化勝率の Harville。post_race.py は合計、阪神JF の振り返りは頭数平均なので、compare.py は両方出す。
- 勝ち馬の4角位置(post_race.py の win_c4pct): 通過 の最後の数字(4角の順位)/ 頭数。阪神JF の振り返り部の 4角率 は (順位−1)/(頭数−1) で定義が違う(J-33)。
- ペース(pace): 前半3F − 後半3F(秒)。ラップから post_race.py が計算する。
