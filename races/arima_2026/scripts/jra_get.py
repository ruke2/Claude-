"""JRA 公式からの取得(キャッシュ付き、1.2秒間隔)。
- get(url, name): GET。data/raw/<name> に保存。
- post(path, cname, name): doAction('/JRADB/accessX.html', cname) と同じ POST。
status 200 以外・本文が短い・エラーページは保存しない(K-18、C-14)。
"""
import os, time, subprocess, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..') + '/'
RAW = R + 'data/raw/'
LOG = RAW + 'fetch_log.tsv'
_last = [0.0]


def _wait():
    d = time.time() - _last[0]
    if d < 1.2:
        time.sleep(1.2 - d)
    _last[0] = time.time()


def _curl(args, out):
    tmp = out + '.part'
    r = subprocess.run(['curl', '-s', '-L', '-A', 'Mozilla/5.0', '-o', tmp, '-w', '%{http_code}'] + args,
                       capture_output=True, text=True)
    code = r.stdout.strip()
    ok = code == '200' and os.path.exists(tmp) and os.path.getsize(tmp) > 2000
    if ok:
        b = open(tmp, 'rb').read().decode('cp932', errors='replace')
        if 'パラメータエラー' in b or 'ページが見つかりません' in b or 'システムエラー' in b:
            ok = False
    if ok:
        os.replace(tmp, out)
    elif os.path.exists(tmp):
        os.remove(tmp)
    with open(LOG, 'a') as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{code}\t{'ok' if ok else 'NG'}\t{' '.join(args)}\t{os.path.basename(out)}\n")
    return ok, code


def get(url, name, force=False):
    out = RAW + name
    if os.path.exists(out) and not force:
        return out
    _wait()
    ok, code = _curl([url], out)
    if not ok:
        raise RuntimeError(f'fetch failed {code} {url}')
    return out


def post(path, cname, name, force=False):
    out = RAW + name
    if os.path.exists(out) and not force:
        return out
    _wait()
    ok, code = _curl(['--data-urlencode', f'cname={cname}', 'https://www.jra.go.jp' + path], out)
    if not ok:
        raise RuntimeError(f'fetch failed {code} {path} {cname}')
    return out


def read(p):
    return open(p, 'rb').read().decode('cp932', errors='replace')


if __name__ == '__main__':
    print(get(sys.argv[1], sys.argv[2]))
