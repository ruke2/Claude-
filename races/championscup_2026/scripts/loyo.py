"""1年除外検証(README モデル候補と採用ルール)。
python3 scripts/loyo.py --from 2008 --lam 30 [--dirt-g1] [--no-bias] [--eval 2014-2025] [--out out/loyo_A.csv]
"""
import argparse, os, sys, json
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, H)
from cc.model import load, loyo, summarize, FEATS, BIAS

ap = argparse.ArgumentParser()
ap.add_argument('--data', default=os.path.join(H, 'data', 'cc_2000_2026_data.csv'))
ap.add_argument('--bias', default=os.path.join(H, 'data', 'cc_bias_2000_2025.csv'))
ap.add_argument('--from', dest='y0', type=int, default=2008); ap.add_argument('--to', dest='y1', type=int, default=2025)
ap.add_argument('--eval', default='2014-2025'); ap.add_argument('--lam', type=float, default=30.0)
ap.add_argument('--dirt-g1', action='store_true'); ap.add_argument('--no-bias', action='store_true'); ap.add_argument('--out')
A = ap.parse_args()
d = load(A.data, A.bias, dirt_g1=A.dirt_g1)
e0, e1 = map(int, A.eval.split('-'))
feats = FEATS + ([] if A.no_bias else BIAS)
r = loyo(d, list(range(e0, e1 + 1)), feats, A.lam, train_from=A.y0, train_to=A.y1)
print(json.dumps(summarize(r), ensure_ascii=False, indent=1))
if A.out:
    r.to_csv(A.out, index=False, encoding='utf-8-sig')
