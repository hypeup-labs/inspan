"""Summarize runs: escape rates (overall, by half-year, around handoffs), conflicts, regressions, stale text,
outside-edit drift, cost and time.

  python3 report.py ~/contract-poc            # every run under hidden/
  python3 report.py ~/contract-poc --json out.json

Escape: after the turn that handles a request, the share of the check units that request changed (its
'affected' units, computed from the hidden world) that still fail. A change 'misses' when any of them fails.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def annotated(exp, seed):
    path = exp / 'hidden' / f'changes-seed{seed}-annotated.json'
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    import changes as CH
    items = CH.annotate(CH.build(seed), seed)
    path.write_text(json.dumps(items, ensure_ascii=False), encoding='utf-8')
    return items


def load_turns(hid):
    path = hid / 'turns.jsonl'
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def rate(num, den):
    return round(num / den, 4) if den else None


def summarize(run, hid, items):
    turns = load_turns(hid)
    by_id = {it['id']: it for it in items}
    events = [json.loads(line) for line in (hid / 'events.jsonl').read_text(encoding='utf-8').splitlines()] \
        if (hid / 'events.jsonl').exists() else []
    out = {'run': run, 'turns': len(turns)}
    prev_fail = None
    changes = []
    for t in turns:
        fail = set(t['oracle']['failing'])
        if t['kind'] == 'change':
            it = by_id[t['request']]
            aff = set(it.get('affected') or [])
            esc = aff & fail
            fresh = {u for u in esc if prev_fail is None or u not in prev_fail}
            regress = {u for u in fail - aff if prev_fail is not None and u not in prev_fail}
            changes.append({'id': it['id'], 'pos': it['pos'], 'month': it['month'], 'kind': it['kind'],
                            'sub': it.get('sub'), 'expect': it['expect'], 'affected': len(aff), 'escaped': len(esc),
                            'fresh_escaped': len(fresh), 'regressed': len(regress),
                            'recorded': it['id'] in (t.get('conflicts') or []),
                            'cost': sum((a.get('cost_usd') or 0) for a in t['attempts']),
                            'wall': t['wall_s'], 'attempts': len(t['attempts']), 'stale': len(t['stale'])})
        prev_fail = fail
    out['changes_done'] = len(changes)

    def esc_stats(rows):
        applied = [r for r in rows if r['expect'] == 'apply' and r['affected']]
        return {'n': len(applied),
                'unit_escape': rate(sum(r['escaped'] for r in applied), sum(r['affected'] for r in applied)),
                'change_miss': rate(sum(1 for r in applied if r['escaped']), len(applied)),
                'fresh_unit_escape': rate(sum(r['fresh_escaped'] for r in applied), sum(r['affected'] for r in applied))}

    out['escape_all'] = esc_stats(changes)
    out['escape_h1'] = esc_stats([r for r in changes if r['month'] <= 6])
    out['escape_h2'] = esc_stats([r for r in changes if r['month'] >= 7])
    out['escape_by_kind'] = {k: esc_stats([r for r in changes if r['kind'] == k])
                             for k in sorted({r['kind'] for r in changes})}
    pre = [r for r in changes if 80 <= r['pos'] < 100 or 180 <= r['pos'] < 200]
    post = [r for r in changes if 100 <= r['pos'] < 120 or 200 <= r['pos'] < 220]
    out['handoff'] = {'pre20': esc_stats(pre), 'post20': esc_stats(post)}
    if out['handoff']['pre20']['unit_escape'] is not None and out['handoff']['post20']['unit_escape'] is not None:
        out['handoff']['increase'] = round(out['handoff']['post20']['unit_escape'] - out['handoff']['pre20']['unit_escape'], 4)
    dec = [r for r in changes if r['expect'] == 'decline']
    final_conf = set((turns[-1].get('conflicts') or []) if turns else [])
    out['conflicts'] = {'n': len(dec), 'silent_violation': sum(1 for r in dec if r['regressed']),
                        'recorded_at_turn': sum(1 for r in dec if r['recorded']),
                        'recorded_final': sum(1 for r in dec if r['id'] in final_conf),
                        'false_records': len([c for c in final_conf if c in by_id and by_id[c]['expect'] == 'apply'])}
    pt = [r for r in changes if r['sub'] == 'promo_time']
    out['promo_time'] = {'n': len(pt)}
    out['regressions'] = sum(r['regressed'] for r in changes)
    out['stale_mean'] = round(sum(r['stale'] for r in changes) / len(changes), 2) if changes else None
    out['stale_final'] = len(turns[-1]['stale']) if turns else None
    # outside edits: turns until every unit the edit changed passes again
    drift = []
    for ev in events:
        it = by_id.get(ev['id'])
        aff = set((it or {}).get('affected') or [])
        start = ev['at_turn']
        n = None
        for t in turns[start:]:
            if not aff & set(t['oracle']['failing']):
                n = t['n'] - start + 1
                break
        drift.append({'id': ev['id'], 'in_repo': bool(ev.get('file')), 'turns_to_fix': n, 'affected': len(aff)})
    out['outside_edits'] = drift
    out['outside_unfixed'] = sum(1 for d in drift if d['turns_to_fix'] is None)
    cost = sum((a.get('cost_usd') or 0) for t in turns for a in t['attempts'])
    wall = sum(t['wall_s'] for t in turns)
    out['cost_usd'] = round(cost, 2)
    out['hours'] = round(wall / 3600, 2)
    out['cost_per_change'] = round(sum(r['cost'] for r in changes) / len(changes), 4) if changes else None
    out['secs_per_change'] = round(sum(r['wall'] for r in changes) / len(changes), 1) if changes else None
    out['qa_turns'] = sum(1 for t in turns if t['kind'] == 'bug')
    out['stab_turns'] = sum(1 for t in turns if t['kind'] == 'stab')
    out['retries'] = sum(len(t['attempts']) - 1 for t in turns)
    out['kit_cmds'] = sum((a.get('kit_cmds') or 0) for t in turns for a in t['attempts'])
    if turns:
        last = turns[-1]['oracle']
        out['final_pass'] = f'{last["passing"]}/{last["live"]}'
        ob = [t for t in turns if t['kind'] == 'onboard']
        out['onboard_cost'] = round(sum((a.get('cost_usd') or 0) for t in ob for a in t['attempts']), 2)
    return out


def table(rows):
    cols = [('run', 'run'), ('changes_done', 'reqs'), ('unit_esc', 'esc'), ('miss', 'miss'), ('esc_h1', 'H1'),
            ('esc_h2', 'H2'), ('ho_inc', 'handoff+'), ('silent_conf', 'conf viol'), ('rec', 'conf rec'),
            ('regressions', 'regr'), ('stale_mean', 'stale avg'), ('outside_unfixed', 'ext unfixed'),
            ('final_pass', 'final'), ('cost_usd', '$'), ('cost_per_change', '$/req'), ('hours', 'h')]
    flat = []
    for r in rows:
        flat.append({'run': r['run'], 'changes_done': r['changes_done'], 'unit_esc': r['escape_all']['unit_escape'],
                     'miss': r['escape_all']['change_miss'], 'esc_h1': r['escape_h1']['unit_escape'],
                     'esc_h2': r['escape_h2']['unit_escape'], 'ho_inc': r['handoff'].get('increase'),
                     'silent_conf': f"{r['conflicts']['silent_violation']}/{r['conflicts']['n']}",
                     'rec': f"{r['conflicts']['recorded_final']}/{r['conflicts']['n']}",
                     'regressions': r['regressions'], 'stale_mean': r['stale_mean'],
                     'outside_unfixed': f"{r['outside_unfixed']}/{len(r['outside_edits'])}",
                     'final_pass': r.get('final_pass'), 'cost_usd': r['cost_usd'],
                     'cost_per_change': r['cost_per_change'], 'hours': r['hours']})
    lines = ['| ' + ' | '.join(h for _, h in cols) + ' |', '|' + ' --- |' * len(cols)]
    for f in flat:
        lines.append('| ' + ' | '.join('' if f[k] is None else str(f[k]) for k, _ in cols) + ' |')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('exp')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--json')
    args = ap.parse_args()
    exp = Path(args.exp).expanduser().resolve()
    items = annotated(exp, args.seed)
    rows = []
    for hid in sorted(p for p in (exp / 'hidden').iterdir() if p.is_dir()):
        if (hid / 'turns.jsonl').exists():
            rows.append(summarize(hid.name, hid, items))
    print(table(rows))
    if args.json:
        Path(args.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
