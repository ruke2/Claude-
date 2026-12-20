# 入力の出典(2026-12-20 14:4x JST に準備。結果はまだ入れていない)
- ai_index_display_1220.csv: 発走前に参考表示した最終の AI 指数。claude/race-asahifs_2026-aiindex 50ff0e9 の races/asahifs_2026/aiindex/out/ai_index_asahifs2026_1220.csv(版: 当日馬体重版(稍重・当日馬体重・騎手は12/20出馬表))。レース別チャットの事前連絡(12/20 14:44 JST)による。
- ai_index_final.csv: 同じコミットの out/ai_index_asahifs2026_regression_v2_ped_1220.csv。horse_id・jk_rate があり、post_race.py に使う。表示版と 18頭の 馬名・s・AI指数・AI勝率・AI3着内率・AI順位 が完全に一致(差 0)することを確かめた。
- ai_index_final_min.csv: prep_index.py で ai_index_final.csv を9列に絞ったもの。
- ai_index_v3_1220.csv: 同じコミットの v3(V3-L、採用条件を満たさない参考)。参考の比較にだけ使う。
- odds_display.csv: 参考表示で並べた単勝・人気。claude/race-asahifs_2026 89877e1 の races/asahifs_2026/data/odds_1220_1430_tanpuku.csv(12/20 14:30 現在、JRA)。
- result.csv: (レース後に JRA 公式から作る)
