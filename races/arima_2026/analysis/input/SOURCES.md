# 入力の出所(有馬記念 2026 のレース後の分析)
- input/ai_index_final.csv: aiindex の 2090a53(2026-12-27 05:40:15 UTC)にある races/arima_2026/aiindex/out/ai_index_arima2026_1227.csv の写し。C4 の当日版で、稍重を想定した主版。16頭。勝率の合計は1、3着内率の合計は3。
- input/ai_index_final_良.csv: aiindex の b63be7f(05:47:05 UTC)にある out/ai_index_arima2026_1227_良.csv の写し。良を想定した参考版。
- input/ai_index_final_min.csv・input/ai_index_final_良_min.csv: prep_index.py で作った。
- 過去走: aiindex の data/runs_old.csv.gz(日付は 2026-12-20 まで、461,697行)。ゴリアット(horse_id 2020190005)は2走で、2024-11-24 と 2026-11-29 のジャパンCである。
- 結果・参考表示時点のオッズ・ラップ: レース後に JRA 公式から取る(未取得)。
- input/odds_display.csv: claude/race-arima_2026 の 3e3ea60 にある races/arima_2026/data/odds_1227_real.csv(JRA 公式のオッズページ、2026-12-27 14:32 JST 現在)から、馬番・馬名・単勝・人気を抜き出した。馬名は AI指数CSV と16頭すべてで一致した。
- 当日の馬場は芝・稍重、天気は晴(data/umaban_1227.csv、JRA 出馬表 14:30 JST)。AI指数の主版の想定(稍重)と同じである。
- 海外の走が AI のデータに入っていない馬(レース別チャットの連絡): アドマイヤテラ・メイショウタバル(凱旋門賞)、マスカレードボール(香港 QE2世C、キングジョージ)、ヴェルテンベルク(キングジョージ)。ゴリアットもフランスでの走は入っていない。
