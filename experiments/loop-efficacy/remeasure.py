"""Recompute design-text staleness for every finished turn from the arm's Git history (one commit per turn).

  python remeasure.py <exp> <arm> [--out file.json]

Uses the current measure.staleness on each turn's committed workspace, with the hidden state replayed from the
change list, so a fix to the measurement applies to turns that already ran.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import changes as CH  # noqa: E402
import measure  # noqa: E402
import spec  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('exp')
    ap.add_argument('arm')
    ap.add_argument('--out')
    args = ap.parse_args()
    exp = Path(args.exp).expanduser()
    ws = exp / 'arms' / args.arm
    turns = [json.loads(line) for line in (exp / 'hidden' / args.arm / 'turns.jsonl').read_text().splitlines() if line.strip()]
    log = subprocess.run(['git', 'log', '--format=%H %s'], cwd=ws, capture_output=True, text=True, check=True).stdout
    commit = {}
    for line in log.splitlines():
        sha, subject = line.split(' ', 1)
        if subject.endswith('(loop-exp)'):
            commit.setdefault(subject.split(' ', 1)[0], sha)
    by_id = {c['id']: i for i, c in enumerate(CH.CHANGES)}
    S, applied, out = spec.initial_state(), 0, []
    for t in turns:
        if t['kind'] == 'change':
            for c in CH.CHANGES[applied:by_id[t['turn']] + 1]:
                c['apply'](S)
            applied = by_id[t['turn']] + 1
        sha = commit.get(t['turn'])
        if not sha:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            arch = subprocess.run(['git', 'archive', sha], cwd=ws, capture_output=True, check=True).stdout
            subprocess.run(['tar', 'x', '-C', tmp], input=arch, check=True)
            st = measure.staleness(tmp, args.arm, S)
        out.append({'turn': t['turn'], 'kind': t['kind'], 'mention_stale': st['mention_stale'], 'rule_stale': st['rule_stale'],
                    'mention_missing': len(st['mention_missing']), 'rule_missing': len(st['rule_missing'])})
        if st['mention_stale'] or st['rule_stale']:
            print(t['turn'], st['mention_stale'], st['rule_stale'])
    print(f'{args.arm}: {len(out)} turns, stale turns {sum(1 for r in out if r["mention_stale"] or r["rule_stale"])}')
    if args.out:
        Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
