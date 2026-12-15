"""python3 -m contract_kit <command>

  scan            rule values found in surfaces that the mapping does not explain yet
  adopt           add every unambiguous copy/notify candidate to contracts/map.json (one rule has that value)
  gen             regenerate the contract tests
  check           the gate (see check.py); exit 1 on failure
  explain RULE    every surface and derived rule tied to RULE
  hook            Claude Code PostToolUse hook: after an edit to a rules file, list what the changed rules reach
"""
import json
import sys
from pathlib import Path

from . import check as gate
from . import gen
from .scan import candidates, covered, load_json, load_map, rules, settings


def save_map(root, cmap):
    path = Path(root) / 'contracts' / 'map.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cmap, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')


def cmd_scan(root):
    cfg = settings(root)
    rv = {k: v for k, (v, _) in rules(root, cfg).items()}
    cmap = load_map(root)
    open_ = [c for c in candidates(root, cfg) if not covered(c, cmap, rv)]
    by_surface = {}
    for c in open_:
        by_surface.setdefault((c['surface'], c['file']), []).append(c)
    for (s, f), cs in sorted(by_surface.items()):
        opts = ', '.join(f'{c["rule"]}({c["notation"]}: {c["shown"]!r})' for c in cs)
        print(f'{s} [{f}] → {opts}')
    print(f'미대응 후보 {len(open_)}건, 표면 {len(by_surface)}곳. 대응은 contracts/map.json "surfaces", 우연히 같은 값은 "ignore".')
    return 0


def evidence(c, labels):
    """How strongly a candidate's context names its rule: literal bound to a name like the rule's, or the
    rule's label words (comment in the rules file) in the sentence."""
    rule_tokens = set(c['rule'].lower().split('_'))
    best = 0
    for h in c.get('hints') or ():
        if h.upper() == c['rule']:
            return 100
        best = max(best, len(rule_tokens & set(h.lower().split('_'))))
    text = c.get('text') or ''
    words = [w for w in (labels.get(c['rule']) or '').split() if len(w) >= 2]
    hit = sum(1 for w in words if w in text)
    return best + (hit if words and hit * 2 >= len(words) else 0)   # at least half of the label's words


def cmd_adopt(root):
    """Map what the evidence settles; leave the rest for you."""
    cfg = settings(root)
    labels = {}
    rv = {k: v for k, (v, _) in rules(root, cfg, labels).items()}
    cmap = load_map(root)
    cmap.setdefault('surfaces', {})
    cmap.setdefault('ignore', {})

    def groups():
        out = {}
        for c in candidates(root, cfg):
            if not covered(c, cmap, rv):
                out.setdefault((c['surface'], c['shown']), []).append(c)
        return out

    def add(c):
        cmap['surfaces'].setdefault(c['surface'], []).append({'rule': c['rule'], 'notation': c['notation']})

    added = 0
    for (surface, _), cs in groups().items():
        if surface.startswith('copy:en:'):
            continue
        if len(cs) == 1 and not surface.startswith('lit:'):
            add(cs[0])
            added += 1
            continue
        ranked = sorted(cs, key=lambda c: -evidence(c, labels))
        top = evidence(ranked[0], labels)
        if top > 0 and (len(ranked) == 1 or top > evidence(ranked[1], labels)):
            add(ranked[0])
            added += 1
    for (surface, _), cs in groups().items():     # English copy follows the Korean entry of the same key
        if not surface.startswith('copy:en:'):
            continue
        ko = cmap['surfaces'].get('copy:ko:' + surface.split(':', 2)[2], [])
        for c in cs:
            if any(m['rule'] == c['rule'] for m in ko):
                add(c)
                added += 1
                break
        else:
            if len(cs) == 1:
                add(cs[0])
                added += 1
    save_map(root, cmap)
    left = sum(len(v) for v in groups().values())
    print(f'{added}건을 대응표에 넣었습니다. 남은 후보 {left}건은 `python3 -m contract_kit scan`으로 보고 직접 정하세요 '
          '(맞는 규칙을 map.json "surfaces"에, 우연히 같은 값은 "ignore"에).')
    return 0


def cmd_gen(root):
    path, changed = gen.write(root)
    print(f'{path} ' + ('다시 만듦' if changed else '변경 없음'))
    return 0


def cmd_check(root):
    ok, lines = gate.check(root)
    print('\n'.join(lines))
    return 0 if ok else 1


def cmd_explain(root, rule):
    print('\n'.join(gate.explain(root, rule)))
    return 0


def committed_rules(root, cfg):
    """Rule values as last committed (git HEAD), or None outside git."""
    import ast
    import subprocess
    out = {}
    for rel in cfg['rules']:
        p = subprocess.run(['git', 'show', f'HEAD:{rel}'], cwd=str(root), capture_output=True, text=True)
        if p.returncode != 0:
            return None
        for node in ast.parse(p.stdout).body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                if isinstance(node.value, ast.Constant):
                    out[node.targets[0].id] = node.value.value
    return out


def cmd_hook(root):
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    path = (event.get('tool_input') or {}).get('file_path') or ''
    cfg = settings(root)
    rule_files = [str((Path(root) / r).resolve()) for r in cfg['rules']]
    if not path or str(Path(path).resolve()) not in rule_files:
        return 0
    rv = {k: v for k, (v, _) in rules(root, cfg).items()}
    base = committed_rules(root, cfg)
    if base is None:
        base = load_json(Path(root) / 'contracts' / 'baseline.json', {})
    changed = [k for k, v in rv.items() if base.get(k) != v]
    if not changed:
        return 0
    lines = ['contract-kit: 규칙 값이 바뀌었습니다. 아래 표면과 파생 규칙을 함께 고치고 `python3 -m contract_kit check`로 확인하세요.']
    for k in changed[:10]:
        lines += gate.explain(root, k)[:4]
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PostToolUse',
                                             'additionalContext': '\n'.join(lines)[:6000]}}, ensure_ascii=False))
    return 0


def main(argv):
    root = Path.cwd()
    if not argv:
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    table = {'scan': cmd_scan, 'adopt': cmd_adopt, 'gen': cmd_gen, 'check': cmd_check, 'hook': cmd_hook}
    if cmd == 'explain' and args:
        return cmd_explain(root, args[0])
    if cmd not in table:
        print(__doc__)
        return 2
    return table[cmd](root)


sys.exit(main(sys.argv[1:]))
