"""Find every place that states a rule value.

Rules: module-level UPPER_CASE = <int> in the rules files (contracts/kit.json "rules", default app/config.py).
Surfaces:
  copy:<lang>:<key>     an entry of a copy catalog (content/<lang>.json)
  notify:<id>           a notification template (TEMPLATES dict)
  code:<module>.<func>  text inside a function's string literals
  lit:<module>.<name>   a number literal in code (a function's body or a module-level constant)
A candidate is (surface, rule, notation, text): the surface shows the rule's current value in that notation.
"""
import ast
import json
import re
from pathlib import Path

from .notation import guess_unit, renderings

DEFAULTS = {
    'rules': ['app/config.py'],
    'copy': ['content/*.json'],
    'templates': ['app/notify_templates.py'],
    'code': ['app/*.py'],
    'skip_code': ['app/config.py', 'app/fmt.py', 'app/notify_templates.py', 'app/__init__.py'],
    'skip_literals': [0, 1, 100],
    'units': {},
    'tests_out': 'tests/test_contracts_gen.py',
}


def settings(root):
    path = Path(root) / 'contracts' / 'kit.json'
    out = dict(DEFAULTS)
    if path.exists():
        out.update(json.loads(path.read_text(encoding='utf-8')))
    return out


def load_json(path, default):
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding='utf-8'))


def files(root, patterns):
    seen = []
    for pat in patterns:
        for p in sorted(Path(root).glob(pat)):
            if p.is_file() and p not in seen:
                seen.append(p)
    return seen


def rules(root, cfg=None, labels=None):
    """{NAME: (value, file)} from the rules files. With labels={}, also fills {NAME: comment text}."""
    cfg = cfg or settings(root)
    out = {}
    for path in files(root, cfg['rules']):
        src = path.read_text(encoding='utf-8')
        lines = src.splitlines()
        tree = ast.parse(src)
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                name = node.targets[0].id
                if name.isupper() and isinstance(node.value, ast.Constant) and type(node.value.value) in (int, float):
                    out[name] = (node.value.value, str(path.relative_to(root)))
                    if labels is not None and '#' in lines[node.lineno - 1]:
                        labels[name] = lines[node.lineno - 1].split('#', 1)[1].strip()
    return out


def unit_of(name, cfg):
    return cfg['units'].get(name) or guess_unit(name)


def _texts_in(node):
    """String pieces inside a node (constants and the literal parts of f-strings)."""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            yield sub.value


def _numbers_in(node, skip, names=()):
    """(number, hint names) for int literals: the names a literal is bound to (assignment target, dict key,
    keyword) say which rule it may duplicate."""
    hints = {}
    for sub in ast.walk(node):
        if isinstance(sub, ast.Dict):
            for k, v in zip(sub.keys, sub.values):
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    hints[id(v)] = k.value
        elif isinstance(sub, ast.keyword) and sub.arg:
            hints[id(sub.value)] = sub.arg
        elif isinstance(sub, ast.Assign):
            for t in sub.targets:
                if isinstance(t, ast.Name):
                    hints[id(sub.value)] = t.id
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and type(sub.value) is int and sub.value not in skip:
            hint = hints.get(id(sub))
            yield sub.value, tuple(n for n in (hint,) + tuple(names) if n)


def surfaces(root, cfg=None):
    """[(surface id, kind, text or number, file, hints)]"""
    cfg = cfg or settings(root)
    root = Path(root)
    out = []
    for path in files(root, cfg['copy']):
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            continue
        for key, text in data.items():
            if isinstance(text, str):
                out.append((f'copy:{path.stem}:{key}', 'text', text, str(path.relative_to(root)), ()))
    for path in files(root, cfg['templates']):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if isinstance(k, ast.Constant) and isinstance(v, ast.Constant) and isinstance(v.value, str):
                        out.append((f'notify:{k.value}', 'text', v.value, str(path.relative_to(root)), ()))
    skip_files = {str(root / s) for s in cfg['skip_code']} | {str(p) for p in files(root, cfg['rules'])} \
        | {str(p) for p in files(root, cfg['templates'])}
    skip = set(cfg['skip_literals'])
    for path in files(root, cfg['code']):
        if str(path) in skip_files:
            continue
        mod = path.stem
        try:
            tree = ast.parse(path.read_text(encoding='utf-8'))
        except SyntaxError:
            continue
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                body = node.body[1:] if ast.get_docstring(node) else node.body
                for stmt in body:
                    for text in _texts_in(stmt):
                        out.append((f'code:{mod}.{node.name}', 'text', text, str(path.relative_to(root)), ()))
                    for num, hints in _numbers_in(stmt, skip):
                        out.append((f'lit:{mod}.{node.name}', 'number', num, str(path.relative_to(root)), hints))
            elif isinstance(node, ast.Assign):
                names = tuple(t.id for t in node.targets if isinstance(t, ast.Name))
                for num, hints in _numbers_in(node.value, skip, names):
                    for n in names:
                        out.append((f'lit:{mod}.{n}', 'number', num, str(path.relative_to(root)), hints))
                for text in _texts_in(node.value):
                    for n in names:
                        out.append((f'code:{mod}.{n}', 'text', text, str(path.relative_to(root)), ()))
    return out


def _found(text, needle):
    """needle occurs in text and is not part of a longer number."""
    start = 0
    while True:
        i = text.find(needle, start)
        if i < 0:
            return False
        before = text[i - 1] if i > 0 else ''
        after = text[i + len(needle)] if i + len(needle) < len(text) else ''
        ok_before = not (needle[0].isdigit() and before and (before.isdigit() or before in ',.'))
        ok_after = not (needle[-1].isdigit() and after and (after.isdigit() or (after in ',.' and
                                                                        text[i + len(needle) + 1:i + len(needle) + 2].isdigit())))
        if ok_before and ok_after:
            return True
        start = i + 1


def candidates(root, cfg=None, rule_values=None):
    """[{surface, rule, notation, shown, file}] for the rules' current values (or the given values)."""
    cfg = cfg or settings(root)
    rv = rule_values if rule_values is not None else {k: v for k, (v, _) in rules(root, cfg).items()}
    rend = {k: renderings(v, unit_of(k, cfg)) for k, v in rv.items()}
    by_value = {}
    for k, v in rv.items():
        by_value.setdefault(v, []).append(k)
    out = []
    for sid, kind, content, path, hints in surfaces(root, cfg):
        if kind == 'number':
            for k in by_value.get(content, []):
                out.append({'surface': sid, 'rule': k, 'notation': 'literal', 'shown': str(content), 'file': path,
                            'hints': hints, 'text': None})
            continue
        for k, rs in rend.items():
            for nota, needle in rs.items():
                if _found(content, needle):
                    out.append({'surface': sid, 'rule': k, 'notation': nota, 'shown': needle, 'file': path,
                                'hints': (), 'text': content})
                    break
    # one entry per (surface, rule): code surfaces repeat per string piece
    seen, uniq = set(), []
    for c in out:
        key = (c['surface'], c['rule'], c['notation'])
        if key not in seen:
            seen.add(key)
            uniq.append(c)
    return uniq


def load_map(root):
    return load_json(Path(root) / 'contracts' / 'map.json', {'surfaces': {}, 'ignore': {}})


def covered(c, cmap, values=None):
    """Is a candidate explained by the mapping (mapped to this rule or to another rule with the same value right
    now, or ignored)?"""
    values = values or {}
    for m in cmap.get('surfaces', {}).get(c['surface'], []):
        if m['rule'] == c['rule'] or (m['rule'] in values and values.get(m['rule']) == values.get(c['rule'])):
            return True
    ign = cmap.get('ignore', {}).get(c['surface'], [])
    return '*' in ign or c['rule'] in ign or c['shown'] in ign


SLUG = re.compile(r'[^0-9a-zA-Z]+')


def slug(text):
    return SLUG.sub('_', text).strip('_').lower()
