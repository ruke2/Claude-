"""有馬記念 2026 当日: JRA 出馬表(当日)から馬体重・増減・馬場を読み、umaban_1224w と照合して data/umaban_MMDD.csv を作る。
python3 scripts/parse_raceday.py <html> <umaban_base.csv> <out.csv> <取得日時>
- 行は馬番で特定する(td.num)。馬体重は div.cell.weight の NNNkg と span.transition の (±N)。前走の馬体重は過去走欄の最初の p.h_weight。
- 増減 = 当日 − 前走 を assert(K-33)。ゴリアット(外国馬)は前走が JRA に無いので照合しない。
"""
import sys, re, csv, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jra_get as j
src, base, out, ts = sys.argv[1:5]
t = j.read(src)
txt = lambda s: re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', s)).strip()
rows = re.findall(r'<tr>(.*?)</tr>', t.split('<tbody>',1)[1], re.S)
W = {}
for r in rows:
    m = re.search(r'<td class="num">\s*(\d+)', r)  # ブリンカーの記号が馬番の後ろに付く行がある
    w = re.search(r'<div class="cell weight">\s*(\d+)kg\s*(?:<span class="transition">\(([^)]*)\)</span>)?\s*</div>', r)
    if not m or not w: continue
    pw = re.search(r'<p class="h_weight">\s*(\d+)\s*kg', r)
    W[int(m.group(1))] = (int(w.group(1)), (w.group(2) or '').strip(), int(pw.group(1)) if pw else None)  # 増減の表示が無い馬は空欄
bm = re.search(r'<li class="turf">.*?<span class="txt">(良|稍重|重|不良)</span>', t, re.S)  # div.cell.baba の 芝 の欄
wm = re.search(r'<li class="weather">.*?<span class="txt">([^<]+)</span>', t, re.S)
baba = bm.group(1) if bm else ''
print('天候', wm.group(1) if wm else '(読めず)')
B = list(csv.DictReader(open(base, encoding='utf-8-sig')))
assert len(W) == len(B) == 16, (len(W), len(B))
for b in B:
    n = int(b['馬番']); w, d, pw = W[n]
    b['馬体重'], b['増減'] = w, d
    if pw is not None and re.fullmatch(r'[+\-]?\d+', d):
        assert w - pw == int(d), (b['馬名'], w, pw, d)
    b['馬場'] = baba; b['取得日時'] = ts + ' JST(JRA 出馬表 当日)'
cols = ['枠', '馬番', '馬名', '騎手', '斤量', '馬体重', '増減', '馬場', '取得日時']
with open(out, 'w', newline='', encoding='utf-8-sig') as f:
    wr = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); wr.writeheader(); wr.writerows(B)
print('馬場', baba or '(読めず)'); [print(b['馬番'], b['馬名'], b['馬体重'], b['増減']) for b in B]
