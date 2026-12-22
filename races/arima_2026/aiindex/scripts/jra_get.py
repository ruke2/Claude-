"""JRA 公式からの取得(キャッシュ付き、1.2秒間隔、gzip で保存)。
元は races/hanshinjf_2026/scripts/jra_get.py(データ部)。保存を gzip にしただけで、取得の仕方は同じ。
- get(url, name) / post(path, cname, name): data/raw/<name>.gz に保存し、パスを返す。
- status 200 以外・本文が短い・エラーページは保存しない(K-18: 403 などは迂回・再試行しない)。
"""
import os, time, subprocess, sys, gzip
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
RAW = R + 'data/raw/'
LOG = RAW + 'fetch_log.tsv'
os.makedirs(RAW, exist_ok=True)
_last = [0.0]


class FetchError(RuntimeError):
    pass


def _wait():
    # 複数のプロセスで取得しても全体で1.2秒間隔になるよう、ファイルロックで最後の取得時刻を共有する(古馬版で追加)
    import fcntl
    with open(RAW + '.last_fetch', 'a+') as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        lf.seek(0)
        try:
            last = float(lf.read().strip() or 0)
        except ValueError:
            last = 0.0
        d = time.time() - last
        if d < 1.2:
            time.sleep(1.2 - d)
        lf.seek(0); lf.truncate(); lf.write(str(time.time())); lf.flush()
        fcntl.flock(lf, fcntl.LOCK_UN)
    _last[0] = time.time()


def _curl(args, out):
    tmp = out + '.part'
    r = subprocess.run(['curl', '-s', '-L', '--max-time', '60', '-A', 'Mozilla/5.0', '-o', tmp, '-w', '%{http_code}'] + args,
                       capture_output=True, text=True)
    code = r.stdout.strip()
    ok = code == '200' and os.path.exists(tmp) and os.path.getsize(tmp) > 2000
    if ok:
        raw = open(tmp, 'rb').read()
        b = raw.decode('cp932', errors='replace')
        if 'パラメータエラー' in b or 'ページが見つかりません' in b or 'システムエラー' in b:
            ok = False
    if ok:
        with gzip.open(out, 'wb') as f:
            f.write(raw)
    if os.path.exists(tmp):
        os.remove(tmp)
    with open(LOG, 'a') as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{code}\t{'ok' if ok else 'NG'}\t{' '.join(args)}\t{os.path.basename(out)}\n")
    return ok, code


def _retry(fn):
    # 一時的な失敗(503・接続切れ)だけ、30秒・90秒あけて最大2回まで取り直す
    for i, w in enumerate([0, 30, 90]):
        if w:
            time.sleep(w)
        _wait()
        ok, code = fn()
        if ok or code not in ('503', '000', '502', '504'):
            return ok, code
    return ok, code


def get(url, name, force=False):
    out = RAW + name + '.gz'
    if os.path.exists(out) and not force:
        return out
    ok, code = _retry(lambda: _curl([url], out))
    if not ok:
        raise FetchError(f'fetch failed {code} {url}')
    return out


def post(path, cname, name, force=False):
    out = RAW + name + '.gz'
    if os.path.exists(out) and not force:
        return out
    ok, code = _retry(lambda: _curl(['--data-urlencode', f'cname={cname}', 'https://www.jra.go.jp' + path], out))
    if not ok:
        raise FetchError(f'fetch failed {code} {path} {cname}')
    return out


def read(p):
    if p.endswith('.gz'):
        return gzip.open(p, 'rb').read().decode('cp932', errors='replace')
    return open(p, 'rb').read().decode('cp932', errors='replace')
