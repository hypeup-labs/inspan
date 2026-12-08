"""Hidden oracle: run in a fresh `python3 -I` process. Reads {root, features:[{module,name,sig,cases}]} on stdin,
imports app.<module> from root and writes per-feature results as JSON on stdout. Never shown to the agents."""
import importlib
import json
import signal
import sys
import traceback


class Timeout(Exception):
    pass


def _alarm(signum, frame):
    raise Timeout()


def norm(v):
    if isinstance(v, tuple):
        return [norm(x) for x in v]
    if isinstance(v, list):
        return [norm(x) for x in v]
    if isinstance(v, dict):
        return {str(k): norm(x) for k, x in v.items()}
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return round(v, 9)
    try:
        return json.loads(json.dumps(v))
    except Exception:
        return repr(v)


def same(a, b):
    a, b = norm(a), norm(b)
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-9 if (isinstance(a, float) or isinstance(b, float)) else a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


def call(fn, sig, args):
    try:
        return fn(**args)
    except TypeError as exc:
        if 'argument' not in str(exc):
            raise
        return fn(*[args[k] for k in sig])


def main():
    job = json.load(sys.stdin)
    sys.path.insert(0, job['root'])
    signal.signal(signal.SIGALRM, _alarm)
    out = {}
    catalog = None
    for feat in job['features']:
        res = {'passed': 0, 'total': len(feat['cases']), 'error': None, 'first_fail': None}
        out[feat['name']] = res
        if feat.get('copy'):
            if catalog is None:
                try:
                    with open(f'{job["root"]}/content/ko.json', encoding='utf-8') as fh:
                        catalog = json.load(fh)
                    if not isinstance(catalog, dict):
                        catalog = {}
                except Exception:  # noqa: BLE001
                    catalog = {}
            expected = feat['cases'][0]['expected']
            got = catalog.get(feat['copy'])
            if got == expected:
                res['passed'] = 1
            else:
                res['error'] = None if feat['copy'] in catalog else 'missing'
                res['first_fail'] = {'args': {'key': feat['copy']}, 'expected': expected, 'actual': got, 'size': 0}
            continue
        try:
            signal.alarm(10)
            mod = importlib.import_module(f'app.{feat["module"]}')
            fn = getattr(mod, feat['name'], None)
            signal.alarm(0)
        except BaseException as exc:  # noqa: BLE001 - agent code may raise anything
            signal.alarm(0)
            res['error'] = f'import: {type(exc).__name__}: {exc}'[:500]
            continue
        if fn is None:
            res['error'] = 'missing'
            continue
        for case in feat['cases']:
            try:
                signal.alarm(5)
                got = call(fn, feat['sig'], json.loads(json.dumps(case['args'])))
                signal.alarm(0)
            except BaseException as exc:  # noqa: BLE001
                signal.alarm(0)
                got = f'<raised {type(exc).__name__}: {str(exc)[:200]}>'
                if isinstance(exc, Timeout):
                    got = '<timeout>'
            if same(got, case['expected']):
                res['passed'] += 1
            else:
                size = len(json.dumps(case['args']))
                if res['first_fail'] is None or size < res['first_fail']['size']:
                    res['first_fail'] = {'args': case['args'], 'expected': case['expected'], 'actual': norm(got),
                                         'size': size}
    json.dump(out, sys.stdout, ensure_ascii=False)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        json.dump({'__fatal__': traceback.format_exc()[-2000:]}, sys.stdout)
