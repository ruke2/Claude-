"""12/13 阪神11R(朝日杯FS)の確定結果と最終オッズを JRA 公式から取る(review 2026-12-13)。K-10 のとおりキャッシュは使わず取り直す(force=True)。
経路: 今週の開催 https://www.jra.go.jp/keiba/thisweek/ → レース結果 → 阪神6日 → 11R、同じく オッズ → 阪神6日 → 11R 単勝・複勝。
python3 -I scripts/fetch_result_1220.py
"""
import os, re, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
sys.path.insert(0, R + 'scripts'); import jra_get as j
tw = j.read(j.get('https://www.jra.go.jp/keiba/thisweek/', 'jra_thisweek_1220_review.html', force=True))
def pick(pat, s, what):
    m = re.findall(pat, s)
    assert m, what
    print(what, sorted(set(m)))
    return m[0]
# レース結果
c_sli = pick(r"accessS\.html'\s*,\s*'(pw01sli00/\w\w)'", tw, 'レース結果の入口')
sli = j.read(j.post('/JRADB/accessS.html', c_sli, 'jra_result_top_1220_review.html', force=True))
c_srl = pick(r"(pw01srl00092026050620261220/\w\w)", sli, '阪神6日 結果一覧')
srl = j.read(j.post('/JRADB/accessS.html', c_srl, 'jra_result_list_hanshin6_1220_review.html', force=True))
c_sde = pick(r"(pw01sde0109202605061120261220/\w\w)", srl, '11R 結果')
j.post('/JRADB/accessS.html', c_sde, 'jra_result_hanshin_1220_11R.html', force=True)
# オッズ
c_oli = pick(r"accessO\.html'\s*,\s*'(pw15oli00/\w\w)'", tw, 'オッズの入口')
oli = j.read(j.post('/JRADB/accessO.html', c_oli, 'jra_odds_top_1220_review.html', force=True))
c_orl = pick(r"(pw15orl00092026050620261220/\w\w)", oli, '阪神6日 オッズ一覧')
orl = j.read(j.post('/JRADB/accessO.html', c_orl, 'jra_odds_list_hanshin6_1220_review.html', force=True))
c_ou = pick(r"(pw151ou\w*09202605061120261220Z/\w\w)", orl, '11R 単勝・複勝')
j.post('/JRADB/accessO.html', c_ou, 'jra_odds_tanpuku_1220_final.html', force=True)
open(R + 'data/raw/cname_result_1220.txt', 'w').write('\n'.join([c_sli, c_srl, c_sde, c_oli, c_orl, c_ou]) + '\n')
