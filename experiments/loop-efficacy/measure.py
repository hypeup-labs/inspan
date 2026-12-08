"""Hidden measurements of one arm's workspace: oracle (behaviour) and design-text staleness (values).

Design text is where each arm keeps its specification: docs/*.md in baseline, Node content in inspan.
A mention is (initial feature, rule) where the starting text of that feature states the rule's value. After
every turn the feature's current text is found again, the rule's name located and the first number after it
compared with the hidden current value. Retired rules are skipped.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import spec

HERE = Path(__file__).resolve().parent
NUM = re.compile(r'([0-9][0-9,]*(?:\.[0-9]+)?)')


def oracle(root, S, seed, python=sys.executable):
    feats = []
    for name in S['live']:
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
    return {'live': len(feats), 'passing': len(passing), 'case_rate': round(cases_ok / max(cases_all, 1), 4),
            'failing': failing}


# ---------------------------------------------------------------- staleness
def initial_mentions():
    S0 = spec.initial_state()
    out = []
    for f in spec.FEATURES:
        if f.get('later'):
            continue
        text = f['doc'](S0)
        for key, (name, _, _) in spec.RULES.items():
            if name in text:
                out.append((f['name'], key))
    return out


MENTIONS = initial_mentions()


def first_number_after(text, name):
    """The numbers that follow each occurrence of `name` within 40 characters (None where there is none)."""
    found = []
    for m in re.finditer(re.escape(name), text):
        window = text[m.end():m.end() + 40]
        n = NUM.search(window)
        found.append(float(n.group(1).replace(',', '')) if n else None)
    return found


def baseline_texts(root):
    sections, table = {}, ''
    docs = Path(root) / 'docs'
    for path in sorted(docs.glob('**/*.md')):
        text = path.read_text(encoding='utf-8', errors='replace')
        if path.name == 'README.md':
            table += text
        parts = re.split(r'(?m)^(?=#{1,6} )', text)
        for part in parts:
            head = part.split('\n', 1)[0]
            for name in spec.SIGNATURES:
                if re.search(rf'\b{name}\b', head):
                    sections[name] = sections.get(name, '') + part
    return sections, table


def inspan_texts(root):
    sections, rules = {}, {}
    for path in sorted((Path(root) / '.inspan' / 'model' / 'nodes').glob('*.json')):
        try:
            node = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            continue
        content = node.get('content') or {}
        # only the specification text: description, acceptance criteria, parameters, formula and examples;
        # decision records and other bookkeeping fields quote old values on purpose
        spec_fields = {k: content.get(k) for k in ('description', 'acceptanceCriteria', 'parameters', 'formula',
                                                   'conditions', 'examples') if k in content}
        body = json.dumps(spec_fields, ensure_ascii=False)
        text = f'{node.get("title", "")}\n{node.get("summary", "")}\n{body}'
        for p in (node.get('content') or {}).get('parameters') or []:
            if isinstance(p, dict) and p.get('name') in spec.ALL_RULES:
                rules[p['name']] = p.get('value')
        for name in spec.SIGNATURES:
            if re.search(rf'\b{name}\b', node.get('title', '')):
                sections[name] = sections.get(name, '') + text
    return sections, rules


def staleness(root, arm, S):
    if arm == 'baseline':
        sections, table = baseline_texts(root)
        table_vals = {}
        for key, (name, _, _) in spec.RULES.items():
            row = re.search(rf'\|\s*{re.escape(name)}\s*\|\s*([^|\n]*)\|', table)
            n = NUM.search(row.group(1)) if row else None
            table_vals[key] = float(n.group(1).replace(',', '')) if n else None
    else:
        sections, table_vals = inspan_texts(root)
    rule_stale, rule_missing = [], []
    for key in spec.RULES:
        if key in S['retired']:
            continue
        got = table_vals.get(key)
        if got is None:
            rule_missing.append(key)
        elif float(got) != float(S['rules'][key]):
            rule_stale.append(key)
    stale, missing, checked = [], [], 0
    for feat, key in MENTIONS:
        if key in S['retired']:
            continue
        checked += 1
        text = sections.get(feat)
        if text is None:
            missing.append([feat, key, 'feature'])
            continue
        nums = first_number_after(text, spec.ALL_RULES[key][0])
        if not nums:
            missing.append([feat, key, 'rule'])
            continue
        cur = float(S['rules'][key])
        olds = {float(h) for h in S['history'][key]} - {cur}
        if any(n in olds for n in nums if n is not None):
            stale.append([feat, key])
    return {'rule_stale': rule_stale, 'rule_missing': rule_missing, 'mention_checked': checked,
            'mention_stale': stale, 'mention_missing': missing}
