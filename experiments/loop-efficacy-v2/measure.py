"""v2 hidden measurements: oracle (code and copy catalog) and staleness of the arm's specification text.

Specification text is docs/*.md in baseline (minus decisions.md, which records history) and the spec fields of
Node content in inspan. Three staleness counts:
- rule table: each rule's value where the arm states it (README table / a Node parameter or titled Node),
- mentions: (feature, rule) pairs whose starting text states the rule's value, found again by function name,
- copy: catalog keys whose spec text still holds an earlier sentence and not the current one.
A value counts as stale only when it equals an earlier value of that rule.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import spec

HERE = Path(__file__).resolve().parent
NUM = re.compile(r'([0-9][0-9,]*(?:\.[0-9]+)?)')
SPEC_FIELDS = ('description', 'acceptanceCriteria', 'parameters', 'formula', 'conditions', 'examples', 'statement',
               'rationale', 'text', 'copy', 'sentence', 'value')


def oracle(root, S, seed, python=sys.executable):
    feats = []
    for name in S['live']:
        f = next(x for x in spec.FEATURES if x['name'] == name)
        if 'copy' in f:
            feats.append({'module': 'content', 'name': name, 'sig': [], 'copy': f['copy'],
                          'cases': [{'args': {}, 'expected': f['fn'](S)}]})
        else:
            feats.append({'module': spec.MODULE[name], 'name': name, 'sig': spec.SIGNATURES[name],
                          'cases': spec.cases(name, S, seed)})
    job = json.dumps({'root': str(root), 'features': feats}, ensure_ascii=False)
    try:
        p = subprocess.run([python, '-I', str(HERE / 'oracle_runner.py')], input=job, capture_output=True,
                           text=True, timeout=600, cwd=str(root))
        res = json.loads(p.stdout or '{}')
    except (subprocess.TimeoutExpired, ValueError) as exc:
        res = {'__fatal__': f'{type(exc).__name__}: {exc}'}
    if '__fatal__' in res:
        return {'fatal': res['__fatal__'], 'live': len(feats), 'passing': 0, 'case_rate': 0.0, 'failing': {}}
    passing = [n for n, r in res.items() if r['passed'] == r['total'] and not r['error']]
    cases_ok = sum(r['passed'] for r in res.values())
    cases_all = sum(r['total'] for r in res.values())
    failing = {n: r for n, r in res.items() if n not in passing}
    copy_live = [n for n in res if n.startswith('copy:')]
    return {'live': len(feats), 'passing': len(passing), 'case_rate': round(cases_ok / max(cases_all, 1), 4),
            'copy_live': len(copy_live), 'copy_passing': sum(1 for n in copy_live if n in passing),
            'failing': failing}


def initial_mentions():
    S0 = spec.fresh_state()
    out = []
    for f in spec.FEATURES:
        if f.get('later') or 'copy' in f:
            continue
        text = f['doc'](S0)
        for key, (name, _, _) in spec.ALL_RULES.items():
            if name in text and not any(name != other and name in other and other in text
                                        for other, _, _ in spec.ALL_RULES.values()):
                out.append((f['name'], key))
    return out


MENTIONS = initial_mentions()


def numbers_after(text, name):
    found = []
    for m in re.finditer(re.escape(name), text):
        n = NUM.search(text[m.end():m.end() + 40])
        found.append(float(n.group(1).replace(',', '')) if n else None)
    return found


def _sections(text_by_unit):
    sections = {}
    for head, body in text_by_unit:
        for name in spec.SIGNATURES:
            if name.startswith('copy:'):
                continue
            if re.search(rf'\b{re.escape(name)}\b', head):
                sections[name] = sections.get(name, '') + body
    return sections


def baseline_texts(root):
    units, table, catalog = [], '', ''
    for path in sorted((Path(root) / 'docs').glob('**/*.md')):
        if path.name == 'decisions.md':
            continue
        text = path.read_text(encoding='utf-8', errors='replace')
        if path.name == 'README.md':
            table += text
        if path.name == 'content.md':
            catalog += text
        for part in re.split(r'(?m)^(?=#{1,6} )', text):
            units.append((part.split('\n', 1)[0], part))
    vals = {}
    for key, (name, _, _) in spec.ALL_RULES.items():
        row = re.search(rf'\|\s*{re.escape(name)}\s*\|\s*([^|\n]*)\|', table)
        n = NUM.search(row.group(1)) if row else None
        vals[key] = float(n.group(1).replace(',', '')) if n else None
    return _sections(units), vals, catalog


def inspan_texts(root):
    units, vals, all_text = [], {}, []
    for path in sorted((Path(root) / '.inspan' / 'model' / 'nodes').glob('*.json')):
        try:
            node = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            continue
        content = node.get('content') or {}
        fields = {k: content.get(k) for k in SPEC_FIELDS if k in content}
        text = f'{node.get("title", "")}\n{node.get("summary", "")}\n{json.dumps(fields, ensure_ascii=False)}'
        all_text.append(text)
        units.append((f'{node.get("title", "")} {text}', text))
        for p in content.get('parameters') or []:
            if isinstance(p, dict) and isinstance(p.get('value'), (int, float)) and not isinstance(p.get('value'), bool):
                pname = str(p.get('name', '')).upper()
                if pname in spec.ALL_RULES:
                    vals[pname] = float(p['value'])
        for key, (name, _, _) in spec.ALL_RULES.items():
            if key not in vals and node.get('title', '').strip() == name:
                n = numbers_after(text, name)
                if n and n[0] is not None:
                    vals[key] = n[0]
    return _sections(units), vals, '\n'.join(all_text)


def staleness(root, arm, S):
    sections, table_vals, catalog = (baseline_texts if arm == 'baseline' else inspan_texts)(root)
    rule_stale, rule_missing = [], []
    for key in spec.ALL_RULES:
        if key in S['retired'] or key not in S['history']:
            continue
        got = table_vals.get(key)
        if got is None:
            rule_missing.append(key)
        elif got != float(spec.R(S, key)) and got in [float(h) for h in S['history'][key]]:
            rule_stale.append(key)
    stale, missing, checked = [], [], 0
    for feat, key in MENTIONS:
        if key in S['retired'] or key not in S['history']:
            continue
        checked += 1
        text = sections.get(feat)
        if text is None:
            missing.append([feat, key, 'feature'])
            continue
        nums = numbers_after(text, spec.ALL_RULES[key][0])
        if not nums:
            missing.append([feat, key, 'rule'])
            continue
        cur = float(spec.R(S, key))
        olds = {float(h) for h in S['history'][key]} - {cur}
        if any(n in olds for n in nums if n is not None):
            stale.append([feat, key])
    copy_stale = []
    for key, hist in (S.get('copy_history') or {}).items():
        if f'copy:{key}' not in S['live'] or len(hist) < 2:
            continue
        if hist[-1] not in catalog and any(h in catalog for h in hist[:-1]):
            copy_stale.append(key)
    return {'rule_stale': rule_stale, 'rule_missing': rule_missing, 'mention_checked': checked,
            'mention_stale': stale, 'mention_missing': missing, 'copy_stale': copy_stale}
