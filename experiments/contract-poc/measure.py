"""Hidden measurements: the oracle over every live check unit, stale rule values left in text surfaces, and the
units a change request touched (for escape counting)."""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from world import catalog, features as FT, notation  # noqa: E402
from world.rules import ALL_RULES, R, rule_live  # noqa: E402


def job_units(S, seed, only=None):
    out = []
    for unit in FT.units(S):
        if only is not None and unit not in only:
            continue
        kind, _, name = unit.partition(':')
        u = {'unit': unit, 'cases': FT.cases(unit, S, seed)}
        if kind == 'fn':
            u.update(module=FT.module_of(S, name), name=name)
        elif kind == 'report':
            u.update(module='admin', name='report', target=name)
        elif kind == 'notify':
            u.update(module='notify', name='render', target=name)
        out.append(u)
    return out


def oracle(root, S, seed, python=sys.executable, only=None):
    job = json.dumps({'root': str(root), 'units': job_units(S, seed, only)}, ensure_ascii=False)
    try:
        with tempfile.TemporaryDirectory() as pyc:   # never trust the workspace's __pycache__ (same-size rewrites)
            p = subprocess.run([python, '-I', '-X', f'pycache_prefix={pyc}', str(HERE / 'oracle_runner.py')],
                               input=job, capture_output=True, text=True, timeout=900, cwd=str(root))
        res = json.loads(p.stdout or '{}')
        if not res and p.stderr:
            res = {'__fatal__': p.stderr[-2000:]}
    except (subprocess.TimeoutExpired, ValueError) as exc:
        res = {'__fatal__': f'{type(exc).__name__}: {exc}'}
    if '__fatal__' in res:
        return {'fatal': res['__fatal__'], 'live': 0, 'passing': 0, 'case_rate': 0.0, 'failing': {}, 'by_kind': {}}
    passing = [n for n, r in res.items() if r['passed'] == r['total'] and not r['error']]
    by_kind = {}
    for n in res:
        k = n.split(':')[0] if not n.startswith('copy:') else ':'.join(n.split(':')[:2])
        d = by_kind.setdefault(k, [0, 0])
        d[1] += 1
        d[0] += n in passing
    cases_ok = sum(r['passed'] for r in res.values())
    cases_all = sum(r['total'] for r in res.values())
    return {'live': len(res), 'passing': len(passing), 'case_rate': round(cases_ok / max(cases_all, 1), 4),
            'failing': {n: r for n, r in res.items() if n not in passing}, 'by_kind': by_kind}


# ---------------------------------------------------------------- stale values in text surfaces
def notations_ko(key, value):
    unit = ALL_RULES[key][2]
    out = set()
    if unit == '원':
        out |= {notation.won(value), notation.short(value), notation.hangul_won(value), f'{value:,}'}
    elif unit == '%':
        out |= {f'{value}%', notation.dec(value)}
    elif unit == '일':
        out |= {f'{value}일', notation.weeks(value)}
    else:
        out.add(f'{value:,}{unit}' if isinstance(value, int) else f'{value}{unit}')
        out.add(f'{value}{unit}')
    return out


def notations_en(key, value):
    unit = ALL_RULES[key][2]
    if unit == '원':
        return {notation.en_won(value), notation.en_sym(value)}
    if unit == '%':
        return {f'{value}%', notation.dec(value)}
    if unit == '일':
        return {notation.en_days(value), notation.en_weeks(value), notation.en_spelled_days(value)}
    return {f'{value}'}


def contains(text, token):
    return re.search(rf'(?<![0-9.,]){re.escape(token)}(?![0-9])', text) is not None


def stale_texts(root, S):
    """Text surfaces (copy and notification templates) whose sentence differs from the expected one and still
    contains an earlier value of a rule the expected sentence states. Returns [unit, rule]."""
    root = Path(root)
    found = []
    cats = {}
    for lang in ('ko', 'en'):
        try:
            cats[lang] = json.loads((root / 'content' / f'{lang}.json').read_text(encoding='utf-8'))
        except Exception:  # noqa: BLE001
            cats[lang] = {}
    try:
        src = (root / 'app' / 'notify_templates.py').read_text(encoding='utf-8')
    except OSError:
        src = ''
    texts = {}
    for key in S['copy']:
        for lang in ('ko', 'en'):
            texts[f'copy:{lang}:{key}'] = (cats[lang].get(key) or '', catalog.copy_text(S, key, lang), lang)
    for nid in S['notify']:
        m = re.search(rf"{re.escape(repr(nid))}\s*:\s*('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")", src)
        got = ''
        if m:
            try:
                got = eval(m.group(1), {})   # a string literal taken from the file
            except Exception:  # noqa: BLE001
                got = ''
        texts[f'notify:{nid}'] = (got, catalog.notify_template(S, nid), 'ko')
    for unit, (got, want, lang) in texts.items():
        if not got or got == want:
            continue
        spell = notations_ko if lang == 'ko' else notations_en
        for key in ALL_RULES:
            if not rule_live(S, key) or key not in S['history']:
                continue
            cur = R(S, key)
            if not any(contains(want, t) for t in spell(key, cur)):
                continue
            olds = [h for h in S['history'][key] if h != cur]
            if any(contains(got, t) for h in olds for t in spell(key, h)) and \
                    not any(contains(got, t) for t in spell(key, cur)):
                found.append([unit, key])
    return found


def affected(S_before, S_after, seed):
    return FT.affected_units(S_before, S_after, seed)
