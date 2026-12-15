"""The gate. `python3 -m contract_kit check` passes only when
  1. every rule value the scanner finds in a surface is mapped (contracts/map.json) or ignored,
  2. no code surface still states a mapped rule value as a literal (code must read the constant),
  3. the generated contract tests are current and pass (copy and templates state the current values;
     derived constants match contracts/relations.json),
  4. for each rule changed since the last pass, a changed value really reaches the code that states it:
     zero-argument functions whose output shows the rule's value must change when the constant and the texts
     mapped to it change (a value another rule shows the same way is not judged).
On a pass it records the rule values in contracts/baseline.json.
"""
import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import gen
from .notation import render, renderings
from .scan import _found, candidates, covered, load_json, load_map, rules, settings, unit_of

PROBE = r'''
import importlib, json, pathlib, sys
sys.path.insert(0, '.')
out = {}
for path in sorted(pathlib.Path('app').glob('*.py')):
    mod = path.stem
    if mod.startswith('_'):
        continue
    try:
        m = importlib.import_module('app.' + mod)
    except Exception as exc:
        out[mod] = 'import error: %s' % exc
        continue
    for name, fn in vars(m).items():
        if callable(fn) and getattr(fn, '__module__', '') == m.__name__ and not name.startswith('_'):
            try:
                code = fn.__code__
            except AttributeError:
                continue
            if code.co_argcount == 0 and not code.co_flags & 0x0C:
                try:
                    out[mod + '.' + name] = repr(fn())
                except Exception as exc:
                    out[mod + '.' + name] = 'raised %s' % type(exc).__name__
print(json.dumps(out, ensure_ascii=False))
'''


def probe(root):
    p = subprocess.run([sys.executable, '-c', PROBE], cwd=str(root), capture_output=True, text=True, timeout=120)
    try:
        return json.loads(p.stdout or '{}')
    except ValueError:
        return {}


def run_generated(root, cfg):
    mod = cfg['tests_out'][:-3].replace('/', '.')
    p = subprocess.run([sys.executable, '-m', 'unittest', mod], cwd=str(root), capture_output=True, text=True,
                       timeout=300)
    fails = re.findall(r"^(?:FAIL|ERROR): (test_\w+)", p.stderr, re.M)
    msgs = re.findall(r"AssertionError: (.*)", p.stderr)
    return p.returncode == 0, fails, msgs


def mutate_value(v):
    return v + max(1, v // 10) if isinstance(v, int) else v + 1


def set_rule(root, cfg, name, value):
    for rel in cfg['rules']:
        for path in Path(root).glob(rel):
            text = path.read_text(encoding='utf-8')
            new, n = re.subn(rf'^({re.escape(name)}\s*=\s*)[-0-9_.]+', rf'\g<1>{value}', text, flags=re.M)
            if n:
                path.write_text(new, encoding='utf-8')
                return True
    return False


def move_mapped_texts(work, cfg, cmap, name, old, new):
    """Move every copy and notification text mapped to `name` from the old value to the new one, the way a correct
    change would, so the probe below only reports what the mapping does not reach."""
    edits = {}
    for sid, ms in cmap.get('surfaces', {}).items():
        for m in ms:
            if m['rule'] == name and sid.startswith(('copy:', 'notify:')):
                a, b = render(m['notation'], old), render(m['notation'], new)
                if a and b:
                    edits.setdefault(sid, []).append((a, b))
    if not edits:
        return
    for path in [p for pat in cfg['copy'] for p in sorted(Path(work).glob(pat))]:
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            continue
        hit = False
        for key, text in data.items():
            for a, b in edits.get(f'copy:{path.stem}:{key}', ()):
                if isinstance(text, str) and a in text:
                    text = data[key] = text.replace(a, b)
                    hit = True
        if hit:
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    for path in [p for pat in cfg['templates'] for p in sorted(Path(work).glob(pat))]:
        src = path.read_text(encoding='utf-8')
        spans = []
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if isinstance(k, ast.Constant) and isinstance(v, ast.Constant) and isinstance(v.value, str):
                        text = v.value
                        for a, b in edits.get(f'notify:{k.value}', ()):
                            text = text.replace(a, b)
                        if text != v.value:
                            spans.append((v, text))
        if spans:
            lines = src.splitlines(keepends=True)
            offs = [0]
            for line in lines:
                offs.append(offs[-1] + len(line.encode('utf-8')))
            raw = src.encode('utf-8')
            for v, text in sorted(spans, key=lambda x: (x[0].lineno, x[0].col_offset), reverse=True):
                a = offs[v.lineno - 1] + v.col_offset
                b = offs[v.end_lineno - 1] + v.end_col_offset
                raw = raw[:a] + repr(text).encode('utf-8') + raw[b:]
            path.write_text(raw.decode('utf-8'), encoding='utf-8')


def silent_code(root, cfg, changed, values, cmap):
    """For each changed rule: zero-argument functions that show its value but do not move when the constant (and
    every text mapped to it) moves. A value that another rule shows the same way is ambiguous and not reported."""
    base = probe(root)
    shown_by = {k: set(renderings(v, unit_of(k, cfg)).values()) for k, v in values.items()}
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / 'w'
        for name in changed:
            v = values[name]
            shows = shown_by.get(name) or set()
            others = set().union(*(s for k, s in shown_by.items() if k != name))
            mentioned = [f for f, o in base.items() if any(_found(o, s) for s in shows)
                         and not all(s in others for s in shows if _found(o, s))]
            if not mentioned:
                continue
            if work.exists():
                shutil.rmtree(work)
            shutil.copytree(root, work, ignore=shutil.ignore_patterns('.git', '__pycache__', 'runs'))
            if not set_rule(work, cfg, name, mutate_value(v)):
                continue
            move_mapped_texts(work, cfg, cmap, name, v, mutate_value(v))
            after = probe(work)
            for f in mentioned:
                if after.get(f) == base.get(f):
                    out.append((name, f))
    return out


def check(root, quiet=False):
    root = Path(root)
    cfg = settings(root)
    rv = {k: v for k, (v, _) in rules(root, cfg).items()}
    cmap = load_map(root)
    problems = []
    cands = candidates(root, cfg)
    unmapped = [c for c in cands if not covered(c, cmap, rv)]
    for c in unmapped[:40]:
        problems.append(f'미대응: {c["surface"]} ({c["file"]})가 {c["rule"]} 값 {c["shown"]!r}을 말함 → map.json에 대응하거나 ignore')
    if len(unmapped) > 40:
        problems.append(f'... 미대응 {len(unmapped) - 40}건 더 (`python3 -m contract_kit scan`)')
    mapped_code = [c for c in cands if c['surface'].startswith(('code:', 'lit:'))
                   and any(m['rule'] == c['rule'] for m in cmap.get('surfaces', {}).get(c['surface'], []))]
    for c in mapped_code[:40]:
        problems.append(f'리터럴 중복: {c["surface"]} ({c["file"]})가 {c["rule"]} 값을 {c["shown"]!r}로 직접 적음 → 상수를 읽게 고칠 것')
    for surface, ms in cmap.get('surfaces', {}).items():
        for m in ms:
            if m['rule'] not in rv:
                problems.append(f'대응표 오류: {surface} → {m["rule"]}: 규칙 파일에 없는 규칙')
    path, regenerated = gen.write(root)
    ok, fails, msgs = run_generated(root, cfg)
    if not ok:
        for m in (msgs or fails)[:40]:
            problems.append(f'계약 테스트 실패: {m}')
        if len(msgs) > 40:
            problems.append(f'... 계약 테스트 실패 {len(msgs) - 40}건 더 (`python3 -m unittest {cfg["tests_out"][:-3].replace("/", ".")}`)')
    baseline = load_json(root / 'contracts' / 'baseline.json', {})
    changed = [k for k, v in rv.items() if baseline.get(k) != v]
    if changed and not problems:
        for rule, fn in silent_code(root, cfg, changed, rv, cmap):
            problems.append(f'침묵 표면: {fn}()가 {rule} 값을 보여 주지만 상수가 바뀌어도 그대로임 → 리터럴 대신 상수를 읽게 고칠 것')
    if not problems:
        (root / 'contracts' / 'baseline.json').write_text(json.dumps(rv, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    lines = []
    if regenerated:
        lines.append(f'계약 테스트를 다시 만들었습니다: {path.relative_to(root)}')
    if changed:
        lines.append('지난 통과 뒤 바뀐 규칙: ' + ', '.join(changed[:20]) + (' ...' if len(changed) > 20 else ''))
    lines += problems
    lines.append('contract-kit check: ' + ('통과' if not problems else f'실패 {len(problems)}건'))
    return not problems, lines


def explain(root, rule):
    root = Path(root)
    cfg = settings(root)
    rv = {k: v for k, (v, _) in rules(root, cfg).items()}
    cmap = load_map(root)
    rel = load_json(root / 'contracts' / 'relations.json', {})
    lines = [f'{rule} = {rv.get(rule)!r}']
    mapped = [s for s, ms in cmap.get('surfaces', {}).items() if any(m['rule'] == rule for m in ms)]
    lines.append(f'이 규칙을 말하는 표면 {len(mapped)}곳: ' + ', '.join(sorted(mapped)))
    deps = [k for k, expr in rel.items() if re.search(rf'\b{re.escape(rule)}\b', expr)]
    if deps:
        lines.append('이 규칙에서 계산되는 파생 규칙: ' + ', '.join(f'{k} = {rel[k]}' for k in deps))
    if rule in rel:
        lines.append(f'이 규칙의 공식: {rel[rule]}')
    others = [c['surface'] for c in candidates(root, cfg) if c['rule'] == rule and c['surface'] not in mapped]
    if others:
        lines.append('값이 같아 후보로 잡힌 다른 표면: ' + ', '.join(sorted(set(others))[:30]))
    return lines
