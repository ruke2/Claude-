"""特徴量の日本語名(要因の表示用、README 2.10)。"""
NAMES = {
    'turf': '芝ダ', 'dist': '距離', 'place': '競馬場', 'baba': '馬場状態', 'clv': '今回の格', 'n': '頭数', 'umapos': '馬番の位置',
    'kinryo': '斤量', 'female': '牝馬', 'bw': '馬体重', 'bwdiff': '馬体重の増減', 'month': '月',
    'nrun': '出走数', 'nwin': '勝ち数', 'ntop3': '3着内数', 'top3rate': '3着内率',
    'l_finpct': '前走の着順率', 'l_tdiff': '前走の勝ち馬との差', 'l_agpct': '前走の上がり順位', 'l_agrel': '前走の上がり(平均との差)',
    'l_c4': '前走の4角位置', 'l_dist': '前走の距離', 'l_clv': '前走の格', 'l_fig': '前走スピード指数',
    'distdiff': '距離変更', 'l_sameturf': '前走と同じ芝ダ', 'interval': '間隔', 'samejockey': '騎手継続',
    'm3_finpct': '近3走の着順率', 'm3_tdiff': '近3走の勝ち馬との差', 'm3_agpct': '近3走の上がり順位', 'm3_fig': '近3走スピード指数',
    'best_tdiff': '最小の勝ち馬との差', 'best_agpct': '最高の上がり順位', 'best_fin': '最高着順', 'best_fig': '最高スピード指数',
    'best_clv_top3': '3着内の最高格', 'n_sameturf': '同じ芝ダの出走数', 'r_sameturf': '同じ芝ダの3着内率',
    'n_distband': '近い距離の出走数', 'r_distband': '近い距離の3着内率', 'n_sameplace': '同じ競馬場の出走数', 'r_samedir': '同じ回りの3着内率',
    'jk_rate': '騎手の3着内率', 'jk_n': '騎手の騎乗数', 'tr_rate': '調教師の3着内率', 'tr_n': '調教師の出走数',
    'l_var': '前走の馬場差', 'l_figadj': '前走補正スピード指数', 'm3_figadj': '近3走補正スピード指数', 'best_figadj': '最高補正スピード指数',
    'l_pace': '前走のペース(前半−後半)', 'm3_pace': '近3走のペース', 'l_agari': '前走の上がり3F', 'best_agari': '最速の上がり3F',
    'l_gain': '前走の追い上げ幅', 'm3_gain': '近3走の追い上げ幅', 'l_winmargin': '前走の2着との差(勝ったとき)', 'best_winmargin': '最大の2着との差',
    'l_field_fig': '前走の相手の強さ', 'l_field_win': '前走の相手の勝ち上がり割合', 'm3_field_fig': '近3走の相手の強さ',
    'best_top3_field_fig': '3着内だった走の相手の強さ(最大)', 'best_clv_win': '勝った最高格', 'op_best_finpct': 'OP以上の最高着順率',
    'n_graded': '重賞の出走数', 'placechange': '競馬場替わり',
    'sire_top3': '父の産駒3着内率', 'sire_n': '父の産駒出走数', 'sire_turf_top3': '父の産駒の同じ芝ダ3着内率', 'sire_finpct': '父の産駒の着順率', 'sire_tdiff': '父の産駒の勝ち馬との差',
    'bms_top3': '母父の産駒3着内率', 'bms_n': '母父の産駒出走数', 'bms_turf_top3': '母父の産駒の同じ芝ダ3着内率', 'bms_finpct': '母父の産駒の着順率', 'bms_tdiff': '母父の産駒の勝ち馬との差',
}
for c in ['best_fig', 'l_fig', 'l_tdiff', 'top3rate', 'jk_rate', 'best_figadj', 'l_figadj', 'l_field_fig']:
    NAMES[c + '_z'] = NAMES[c] + '(出走馬内z)'
    NAMES[c + '_rk'] = NAMES[c] + '(出走馬内順位)'


def name(c):
    return NAMES.get(c, c)
