# 朝日杯フューチュリティステークス 2026

- 2026年12月20日(日) 5回阪神6日 11R 芝1600m(外回り) G1、2歳(牡・牝)。race_id 202609050611(根拠は config.json)。発走時刻は出馬表で確認する。
- 担当: レース別チャット「朝日杯FS 2026」(ブランチ claude/race-asahifs_2026、セッション session_01MC3bAJtjJiY2gVadPBcQem)。配下に AI指数担当・分析担当などのチャットを置く(ユーザー指示 2026-12-14)。
- 統括室(報告先): session_01MC3bAGnSyLS8HN3R2xJ3M2(ブランチ claude/hq)。

## 前提
- 共通ナレッジ K-26〜K-35。予想の出し方は阪神JF 2026 と同じく、オッズを使わない AI 指数(models/ai_index、ブランチ claude/model-ai-index)を参考表示する。印・買い目は出さない(ユーザーの指示があれば変える)。

## 配下のチャット(ユーザー指示 2026-12-14。報告先はレース別チャット session_01MC3bAJtjJiY2gVadPBcQem)
| 役割 | セッション | ブランチ | 内容 |
|---|---|---|---|
| AI指数担当 | session_01MC3bAH4D26kcnpPUQheNYL | claude/race-asahifs_2026-aiindex | 既存の AI 指数(regression+v2+ped、オッズ・人気は過去走も不使用)を登録馬・出馬表に適用し、AI 指数と押し上げ・押し下げの要因を出す。登録馬の戦績・血統の追加取得を含む。モデル自体は変えない |
| 分析担当 | session_01MC3bAGZjzfKUJRSchnkEf9 | claude/race-asahifs_2026-analysis | レース後に models/error_analysis の手順(run_cycle.sh・post_race.py)で AI 指数の外れを分析し、LEDGER に追記。順位(Spearman 等)と確率(PL・3着内LL)を並べる |

- 当日運用・振り返りはレース別チャットが raceday・review サブエージェントで行う(阪神JF 2026 と同じ)。
- 予想の出し方: オッズを使わない AI 指数を参考表示する。印・買い目は出さない(ユーザーの指示があれば変える)。

## 日程(時刻は日本時間、予定タスクはこのセッションに設定)
| 日時 | 内容 | 予定タスクID |
|---|---|---|
| 12/14〜 | AI指数担当: 登録馬19頭のデータ取得と暫定の AI 指数 | (手動) |
| 12/17(木) 18:00 | 出馬表(枠順未定)の確認、出走馬の確定、AI 指数の更新依頼 | trig_01BZ6b9uaVsGJt9quG5n9fR1 |
| 12/18(金) 18:00 | 枠順確定の確認(JRA)、AI 指数の再計算依頼、発走時刻の確認 | trig_01TDow8HvXHwy15DbX6ycp5F |
| 12/19(土) 20:00 | 前日オッズの取得、AI 指数と並べて参考表示 | trig_017gzxWAtvCfpw4PwxqgGNiW |
| 12/20(日) 14:30(仮) | 当日馬体重(出馬表と全頭照合、K-33)で再計算、最終の参考表示。時刻は統括室経由でユーザーの都合を確認して決める | trig_01DSHpNnVceb34BG8FPDmEZt |
| 12/20(日) 18:00 | 結果の取り込み、振り返り、分析担当へ外れの分析を依頼 | trig_01B8qNSEyoYbiWur15CDSPQp |

## 状況
(レース別チャットが更新する)
- 2026-12-18 18:0x JST 枠順確定: JRA 出馬表(同じ URL、pw01dde0109202605061120261220/A0)で枠・馬番が確定。data/umaban_1218.csv(18頭)。保存 HTML の18行と馬番・馬名・騎手を全頭 assert、馬番1〜18・枠の頭数(1〜6枠 2頭、7・8枠 3頭)を確認。出走馬・騎手は 12/17 と同じ。発走 15時40分(変更なし)。AI指数担当へ再計算を依頼。
- 2026-12-17 18:0x JST AI指数担当: 出馬表版 AI 指数(18頭・出馬表の騎手、馬体重は前走値、馬番は仮番)。races/asahifs_2026/aiindex/out/ai_index_asahifs2026_1217.csv(aiindex ブランチ e119584)。上位: 1 トウシンマジック 56.2(勝率 .097)、2 レッチュベルク 56.1、3 ブルージェイ 55.6、4 イッペイ 55.4、5 ブレイクソロ 53.0。上位4頭の差は 0.8 以内。12/14 版(18頭内)との順位の Spearman 0.920、大きく動いたのは ブレイクソロ +5(騎手 斎藤新→横山武史)、カレンハウ −5(松山→松若)。レース別チャットで検算: 18頭が出馬表と一致、騎手一致、勝率合計 1.000・3着内率合計 3.000。
- 2026-12-17 18:0x JST 出馬表(枠順未確定): JRA 出馬表 https://www.jra.go.jp/JRADB/accessD.html?CNAME=pw01dde0109202605061120261220/A0 を保存(data/raw/jra_shutuba_afs2026_20261217.html、.gitignore で除外)し data/umaban_1217.csv(18頭、scripts/parse_shutuba.py は阪神JF 版の複製)を作成。保存 HTML の行(18)と馬名の並びを assert で全頭照合。発走 15時40分。特別登録19頭との差: フィリオソラーレ(暫定 AI 1位)が出馬表に無い。回避か除外かは JRA のページで確認できていない(登録ページは締切時点の19頭のまま)。騎手は暫定版の仮定(前走騎手)と9頭で違う(レッチュベルク 坂井瑠星、トウシンマジック 武豊、ブレイクソロ 横山武史 など)。記号: ホウキフジ ブリンカー着用。AI指数担当へ 18頭・実際の騎手での更新を依頼。
- 2026-12-14 17:3x JST データ部: 歴代結果 data/afs_results_2006_2025.csv(321行・20回、JRA 公式)、data/race_ids.csv。施行場は 2006〜2013年 中山芝1600外、2014年〜 阪神芝1600外、2024年のみ京都芝1600外(KNOWLEDGE A-01)。race_id は未照合。
- 2026-12-14 17:1x JST AI指数担当: 暫定 AI 指数(特別登録19頭、regression+v2+ped、モデル不変)。races/asahifs_2026/aiindex/out/ai_index_asahifs2026_1214.csv(claude/race-asahifs_2026-aiindex 51cc70f)。上位5: フィリオソラーレ 57.6(勝率 .110)、レッチュベルク 55.7、イッペイ 55.1、ブルージェイ 54.3、トウシンマジック 54.2。レース別チャットで検算: 19頭・AI勝率合計 1.000・AI3着内率合計 3.000。仮定: 馬番は仮番、騎手は前走騎手、馬体重は前走値、馬場は良。騎手を全頭欠損にした感度確認で順位の Spearman 0.926。人気順を超える情報は確認されていない(K-29)ので参考値。
- 2026-12-14 17:0x JST 分析担当: 準備完了(claude/race-asahifs_2026-analysis 8eac333)。手順は races/asahifs_2026/analysis/README.md、比較は analysis/scripts/compare.py(阪神JF J-30 の数値を再現)。レース後に、最終参考表示の AI指数CSV(パス・コミット)と、並べた単勝・人気の CSV(時刻)を渡す。
- 2026-12-14 17:0x JST 立ち上げ: ブランチ claude/race-asahifs_2026 を作成。配下に AI指数担当・分析担当のチャットを立て、予定タスク5件を設定。出力の場所: AI 指数は races/asahifs_2026/aiindex/(ブランチ claude/race-asahifs_2026-aiindex)、外れの分析は races/asahifs_2026/analysis/(ブランチ claude/race-asahifs_2026-analysis)、当日の参考表示・結果は races/asahifs_2026/data・out(このブランチ)。
