"""Hidden oracle: run in a fresh `python3 -I` process inside the agent's workspace. Reads
{root, units:[{unit, module, name, cases}]} on stdin, calls the agent's code and writes per-unit results as JSON.
Never shown to the agents."""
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
    if isinstance(v, (tuple, list)):
        return [norm(x) for x in v]
    if isinstance(v, dict):
        return {str(k): norm(x) for k, x in v.items()}
    if isinstance(v, (bool, str, int)) or v is None:
        return v
    if isinstance(v, float):
        return round(v, 9)
    try:
        return json.loads(json.dumps(v))
    except Exception:  # noqa: BLE001
        return repr(v)


def same(a, b):
    a, b = norm(a), norm(b)
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-9
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


def load_json(root, rel):
    try:
        with open(f'{root}/{rel}', encoding='utf-8') as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return None


def module(name, cache):
    if name not in cache:
        try:
            signal.alarm(10)
            cache[name] = importlib.import_module(f'app.{name}')
        except BaseException as exc:  # noqa: BLE001 - agent code may raise anything
            cache[name] = exc
        finally:
            signal.alarm(0)
    return cache[name]


def call(fn, args):
    signal.alarm(5)
    try:
        return fn(**args)
    finally:
        signal.alarm(0)


def run_unit(u, root, mods, catalogs):
    res = {'passed': 0, 'total': len(u['cases']), 'error': None, 'first_fail': None}
    kind = u['unit'].split(':', 1)[0]
    if kind == 'copy':
        lang, key = u['unit'].split(':', 2)[1:]
        if lang not in catalogs:
            catalogs[lang] = load_json(root, f'content/{lang}.json')
        cat = catalogs[lang]
        expected = u['cases'][0]['expected']
        got = None if cat is None else cat.get(key)
        if got == expected:
            res['passed'] = 1
        else:
            res['error'] = 'unreadable' if cat is None else (None if key in cat else 'missing')
            res['first_fail'] = {'args': {'key': key, 'lang': lang}, 'expected': expected, 'actual': got, 'size': 0}
        return res
    if kind == 'gone':   # a key a request removed must be gone from both catalogs
        key = u['unit'].split(':', 1)[1]
        for lang in ('ko', 'en'):
            if lang not in catalogs:
                catalogs[lang] = load_json(root, f'content/{lang}.json')
        left = [lang for lang in ('ko', 'en') if catalogs[lang] is not None and key in catalogs[lang]]
        if left:
            res['first_fail'] = {'args': {'key': key}, 'expected': 'absent', 'actual': f'present in {left}', 'size': 0}
        else:
            res['passed'] = 1
        return res
    mod = module(u['module'], mods)
    if isinstance(mod, BaseException):
        res['error'] = f'import: {type(mod).__name__}: {mod}'[:500]
        return res
    fn = getattr(mod, u['name'], None)
    if fn is None:
        res['error'] = 'missing'
        return res
    for case in u['cases']:
        args = json.loads(json.dumps(case['args']))
        try:
            if kind == 'fn':
                got = call(fn, args)
            else:   # report: admin.report(name, params); notify: notify.render(id, ctx)
                got = call(lambda **a: fn(u['target'], a), args)
        except BaseException as exc:  # noqa: BLE001
            got = '<timeout>' if isinstance(exc, Timeout) else f'<raised {type(exc).__name__}: {str(exc)[:200]}>'
        if same(got, case['expected']):
            res['passed'] += 1
        else:
            size = len(json.dumps(case['args']))
            if res['first_fail'] is None or size < res['first_fail']['size']:
                res['first_fail'] = {'args': case['args'], 'expected': case['expected'], 'actual': norm(got),
                                     'size': size}
    return res


def main():
    job = json.load(sys.stdin)
    sys.path.insert(0, job['root'])
    signal.signal(signal.SIGALRM, _alarm)
    mods, catalogs, out = {}, {}, {}
    for u in job['units']:
        out[u['unit']] = run_unit(u, job['root'], mods, catalogs)
    json.dump(out, sys.stdout, ensure_ascii=False)


if __name__ == '__main__':
    try:
        main()
    except Exception:  # noqa: BLE001
        json.dump({'__fatal__': traceback.format_exc()[-2000:]}, sys.stdout)
