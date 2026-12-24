# 有馬記念 2026

- 2026年12月27日(日) 5回中山8日 11R 芝2500m G1(3歳以上)。race_id 202606050811(根拠は config.json)。発走時刻は出馬表で確認する。
- 担当: レース別チャット「有馬記念 2026」(セッション session_01MC3bAK8w5RRBRNQTnNbebo、ブランチ claude/race-arima_2026)。配下のチャット: AI指数担当 session_01MC3bAHJ4hx3EiMXwBKVGbM(claude/race-arima_2026-aiindex)、分析担当 session_01MC3bAJLJvPKc6KWwbx4C33(claude/race-arima_2026-analysis)。
- 統括室(報告先): session_01MC3bAGnSyLS8HN3R2xJ3M2(ブランチ claude/hq)。

## 前提
- 共通ナレッジ K-26〜K-39。予想の出し方は朝日杯FS 2026 と同じ(オッズを使わない AI 指数の参考表示、全体の見立てと各馬の短評は予想家のような文章、印・買い目は出さない)。
- 注意: 既存の AI 指数(models/ai_index)は2歳戦だけで学習している。古馬・3歳の G1 には、そのままでは使えない。

## 状況
(レース別チャットが更新する)

## ユーザー決定(2026-12-24)
- 古馬版 C4(v2 + 血統 + レースレベル・展開脚質・戦績)を、条件付きで正式モデルとして採用する。
- 12/27 の最終表示は 14:30 とする(発走 15:40)。
