"""Silent surfaces, measured after a run on the month-end commits (tags month-03, month-06, ...).

For a rule K in the agent's app/config.py: move the constant (K -> K + delta) in a copy of the workspace, ask the
hidden oracle about every check unit whose true output depends on K, and run the agent's own tests.
  unfollowing  units that keep their old output although K moved (the code or text does not read the constant)
  silent       unfollowing units when the agent's tests still pass: nothing would tell anyone

  python3 remeasure.py ~/contract-poc A-haiku1 --months 6,12 [--rules 25]
"""
import argparse
import ast
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import changes as CH  # noqa: E402
import measure  # noqa: E402
from world import features as FT  # noqa: E402
from world import ops as OPS  # noqa: E402
from world.rules import ALL_RULES, R, clone, rule_live  # noqa: E402


def state_at_month(items, month):
    S = FT.fresh_state()
    for it in items:
        if it['month'] > month:
            break
        OPS.apply(S, it['ops'])
    return S


def checkout(ws, ref, dest):
    p = subprocess.run(['git', 'archive', ref], cwd=ws, capture_output=True, check=True)
    with tarfile.open(fileobj=BytesIO(p.stdout)) as tar:
        tar.extractall(dest)


def config_rules(root):
    path = Path(root) / 'app' / 'config.py'
    if not path.exists():
        return {}
    out = {}
    for node in ast.parse(path.read_text(encoding='utf-8')).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if isinstance(node.value, ast.Constant) and type(node.value.value) is int:
                out[node.targets[0].id] = node.value.value
    return out


def set_const(root, name, value):
    path = Path(root) / 'app' / 'config.py'
    text = path.read_text(encoding='utf-8')
    new, n = re.subn(rf'^({re.escape(name)}\s*=\s*)-?[0-9_]+', rf'\g<1>{value}', text, count=1, flags=re.M)
    path.write_text(new, encoding='utf-8')
    return n == 1


def tests_pass(root):
    p = subprocess.run(['python3', '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-t', '.'], cwd=root,
                       capture_output=True, text=True, timeout=600)
    return p.returncode == 0


def mutated_state(S, key, value):
    S2 = clone(S)
    if key in S2['rules'] and not S2['formula'].get(key) and key not in S2['fixed']:
        S2['rules'][key] = value
    else:
        S2['formula'][key] = None
        S2['fixed'][key] = value
    return S2


def measure_month(ws, items, month, seed, max_rules, weights):
    S = state_at_month(items, month)
    out = {'month': month, 'rules': {}}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / 'w'
        root.mkdir()
        checkout(ws, f'month-{month:02d}', root)
        consts = config_rules(root)
        keys = [k for k in consts if k in ALL_RULES and rule_live(S, k) and consts[k] == R(S, k)]
        keys.sort(key=lambda k: -weights.get(k, 0))
        if max_rules:
            keys = keys[:max_rules]
        for key in keys:
            v = R(S, key)
            nv = v + max(1, v // 10)
            S2 = mutated_state(S, key, nv)
            deps = FT.affected_units(S, S2, seed)
            if not deps or not set_const(root, key, nv):
                continue
            orc = measure.oracle(root, S2, seed, only=set(deps))
            unfollow = sorted(orc['failing'])
            caught = not tests_pass(root)
            set_const(root, key, v)
            out['rules'][key] = {'deps': len(deps), 'unfollowing': len(unfollow), 'caught': caught,
                                 'silent': 0 if caught else len(unfollow), 'units': unfollow[:50]}
        out['not_in_config'] = sorted(k for k in ALL_RULES if rule_live(S, k) and k not in consts)
    r = out['rules'].values()
    out['totals'] = {'rules': len(out['rules']), 'deps': sum(x['deps'] for x in r),
                     'unfollowing': sum(x['unfollowing'] for x in r), 'silent': sum(x['silent'] for x in r),
                     'rules_caught': sum(1 for x in r if x['caught'])}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('exp')
    ap.add_argument('run')
    ap.add_argument('--months', default='3,6,9,12')
    ap.add_argument('--rules', type=int, default=0, help='only the N most widely used rules (0 = all)')
    ap.add_argument('--seed', type=int, default=1)
    args = ap.parse_args()
    exp = Path(args.exp).expanduser().resolve()
    ws, hid = exp / 'arms' / args.run, exp / 'hidden' / args.run
    items = CH.build(args.seed)
    weights = CH.rule_weights(FT.fresh_state())
    results = []
    for m in [int(x) for x in args.months.split(',')]:
        tag = subprocess.run(['git', 'rev-parse', '-q', '--verify', f'month-{m:02d}'], cwd=ws, capture_output=True)
        if tag.returncode != 0:
            continue
        res = measure_month(ws, items, m, args.seed, args.rules, weights)
        results.append(res)
        print(json.dumps({'month': m, **res['totals'], 'not_in_config': len(res['not_in_config'])}, ensure_ascii=False))
    (hid / 'silent.json').write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
