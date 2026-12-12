"""外れの型(LEDGER.md の E-xxx)を、馬ごとの状況に当てはめる規則。
各規則: id、名前、向き(AI過小 = AI が低く見て外す、AI過大 = AI が高く見て外す)、条件(馬の状況 dict → bool)。
状況のキー(post_race.py・analyze_errors.py が作る):
  nrun 出走数, nwin 勝ち数, interval 間隔日数, distdiff 距離の変化(m), first_surface 今回の芝ダが初めて(1/0),
  jk_rate 騎手の3着内率, l_pop 前走の人気(参考), l_finpct 前走の着順率, pop 今回の人気, ai_rank, pop_rank
新しい型は LEDGER.md に根拠を書いてから、ここに足す。
注意: pop_rank(今回の人気)を条件にする型(E-001・E-002・E-010)は、オッズが出た後(発走前)にしか当てはまらない。
R-001・R-005 は事後に分かる状況(ペース・勝ち馬の位置)なので、レース後の分析にだけ使う。
"""
RULES = [
    ('E-001', '本命の過小評価(人気1〜3位を AI が4位以下)', 'AI過小', lambda h: h.get('pop_rank', 99) <= 3 and h.get('ai_rank', 0) >= 4),
    ('E-002', '大穴の過大評価(人気10位以下を AI が5位以内)', 'AI過大', lambda h: h.get('pop_rank', 0) >= 10 and h.get('ai_rank', 99) <= 5),
    ('E-003', '前走で人気だった馬の過小評価(前走1〜3番人気)', 'AI過小', lambda h: h.get('l_pop', 99) <= 3),
    ('E-004', '上位騎手の馬の過小評価(騎手の3着内率0.4以上)', 'AI過小', lambda h: h.get('jk_rate', 0) >= 0.4),
    ('E-005', '使い込まれた未勝利馬の過大評価(5戦以上で未勝利)', 'AI過大', lambda h: h.get('nrun', 0) >= 5 and h.get('nwin', 1) == 0),
    ('E-006', 'キャリア1戦の馬の過小評価', 'AI過小', lambda h: h.get('nrun', 0) == 1),
    ('E-007', '間隔を空けた馬の過小評価(36〜70日)', 'AI過小', lambda h: 36 <= h.get('interval', -1) <= 70),
    ('E-008', '詰めて使う馬の過大評価(14日以内)', 'AI過大', lambda h: 0 < h.get('interval', -1) <= 14),
    ('E-009', '初芝・初ダートの過小評価', 'AI過小', lambda h: h.get('first_surface', 0) == 1),
    ('E-010', '前走の時計が悪い人気馬の過小評価(前走の着順率0.25以上で人気1〜3位)', 'AI過小', lambda h: h.get('l_finpct', 0) >= 0.25 and h.get('pop_rank', 99) <= 3),
]
# レース単位の型(事後に分かる状況を含む)
RACE_RULES = [
    ('R-001', 'スローペース(前半3F−後半3F>1秒)で AI が人気に負けやすい', lambda r: r.get('pace', 0) > 1.0),
    ('R-002', '1勝クラスで AI が人気に負けやすい', lambda r: r.get('class') == '1勝'),
    ('R-003', '1900m 以上で AI が人気に負けやすい', lambda r: r.get('dist', 0) >= 1900),
    ('R-004', '9頭以下で AI が人気に負けやすい', lambda r: r.get('n', 99) <= 9),
    ('R-005', '勝ち馬が4角後方(60%より後ろ)だと AI と人気の差が小さい', lambda r: r.get('win_c4pct', 0) > 0.6),
]


def tag(h):
    return [(rid, nm, dr) for rid, nm, dr, fn in RULES if _safe(fn, h)]


def tag_race(r):
    return [(rid, nm) for rid, nm, fn in RACE_RULES if _safe(fn, r)]


def _safe(fn, x):
    try:
        return bool(fn(x))
    except (TypeError, ValueError):
        return False
