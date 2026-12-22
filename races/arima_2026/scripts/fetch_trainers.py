"""有馬記念 2006〜2025年の結果ページの調教師リンク(accessC)から調教師ページを保存する(parse_results.py の 所属 用)。
馬ページの調教師は現在(転厩・引退後)の値で、出走時の所属と違う例がある(R-04)。cname は結果ページのリンクから取る。
python3 -I scripts/fetch_trainers.py
"""
import re, sys, os, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j

seen = set()
for r in csv.DictReader(open(j.R + 'data/race_ids.csv', encoding='utf-8-sig')):
    t = j.read(j.RAW + f"jra_result_{r['年']}.html")
    for cn in re.findall(r"accessC\.html', *'(pw05cmk\d+/[0-9A-F]{2})'", t):
        if cn in seen:
            continue
        seen.add(cn)
        j.post('/JRADB/accessC.html', cn, f'jra_trainer_{cn.split("/")[0]}.html')
    print(r['年'], len(seen), flush=True)
