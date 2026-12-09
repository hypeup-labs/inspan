"""Summarise both arms: python report.py <exp> [--out summary.json]

Per change turn the features whose expected output changed are recomputed from the change list, so a failure
after a turn is split into a missed propagation (the truth changed and the code did not follow) and a regression
(the truth did not change, the feature passed before and fails now).
"""
import argparse
import copy
import json
from pathlib import Path

import changes as CH
import spec


def affected_by_change():
    S = spec.fresh_state()
    out = {}
    for c in CH.CHANGES:
        old = copy.deepcopy(S)
        c['apply'](S)
        aff = set()
        for n in S['live']:
            if n not in old['live']:
                aff.add(n)
                continue
            for case in spec.cases(n, S, 1):
                try:
                    o = spec.REFERENCE[n](old, **copy.deepcopy(case['args']))
                except Exception:  # noqa: BLE001
                    o = None
                if o != case['expected']:
                    aff.add(n)
                    break
        out[c['id']] = aff
    return out


def load(exp, arm):
    path = Path(exp) / 'hidden' / arm / 'turns.jsonl'
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []


def summarise(turns, affected):
    out = {'turns': len(turns), 'sessions': 0, 'retries': 0, 'cost_usd': 0.0, 'wall_h': 0.0, 'agent_min': 0.0,
           'input_tokens': 0, 'output_tokens': 0, 'cache_read': 0, 'cache_create': 0, 'tool_calls': 0,
           'inspan_cmds': 0, 'check_failed_final': 0, 'missed_propagation': 0, 'regressions': 0,
           'fixed_by_bug_turn': 0, 'bug_turns': 0, 'stab_turns': 0}
    prev_fail, prev_live = None, set()
    series = []
    for t in turns:
        out['wall_h'] += t['wall_s'] / 3600
        for a in t['attempts']:
            out['sessions'] += 1
            out['cost_usd'] += a.get('cost_usd') or 0
            out['agent_min'] += (a.get('duration_ms') or 0) / 60000
            u = a.get('usage') or {}
            out['input_tokens'] += u.get('input_tokens') or 0
            out['output_tokens'] += u.get('output_tokens') or 0
            out['cache_read'] += u.get('cache_read_input_tokens') or 0
            out['cache_create'] += u.get('cache_creation_input_tokens') or 0
            out['tool_calls'] += a.get('tool_calls') or 0
            out['inspan_cmds'] += a.get('inspan_cmds') or 0
        out['retries'] += len(t['attempts']) - 1
        if not t['attempts'][-1].get('check', {}).get('ok'):
            out['check_failed_final'] += 1
        fail = set(t['oracle']['failing'])
        if t['kind'] == 'change':
            aff = affected.get(t['turn'], set())
            out['missed_propagation'] += len(fail & aff)
            if prev_fail is not None:
                out['regressions'] += len((fail - aff) - prev_fail)
        elif t['kind'] in ('bug', 'stab') and prev_fail is not None:
            out['regressions'] += len(fail - prev_fail)
            out['fixed_by_bug_turn'] += len(prev_fail - fail)
            out['bug_turns' if t['kind'] == 'bug' else 'stab_turns'] += 1
        if t['kind'] != 'build' or t['turn'] == f'B{len(spec.BUILD_BATCHES)}':
            prev_fail = fail
        series.append({'turn': t['turn'], 'kind': t['kind'], 'failing': len(fail), 'live': t['oracle']['live'],
                       'case_rate': t['oracle']['case_rate'], 'stale': len(t['stale']['mention_stale']) + len(t['stale']['rule_stale']) + len(t['stale'].get('copy_stale', [])),
                       'copy_failing': (t['oracle'].get('copy_live') or 0) - (t['oracle'].get('copy_passing') or 0),
                       'cost': round(sum(a.get('cost_usd') or 0 for a in t['attempts']), 3),
                       'attempts': len(t['attempts'])})
    change = [s for s in series if s['kind'] in ('change', 'bug')]
    out['mean_failing_during_changes'] = round(sum(s['failing'] for s in change) / max(len(change), 1), 2)
    out['mean_stale_during_changes'] = round(sum(s['stale'] for s in change) / max(len(change), 1), 2)
    last_change = next((s for s in reversed(series) if s['kind'] in ('change', 'bug')), None)
    out['failing_end_of_changes'] = last_change['failing'] if last_change else None
    out['stale_end_of_changes'] = last_change['stale'] if last_change else None
    out['final'] = series[-1] if series else None
    build_end = next((s for s in series if s['turn'] == f'B{len(spec.BUILD_BATCHES)}'), None)
    out['failing_after_build'] = build_end['failing'] if build_end else None
    for k in ('cost_usd', 'wall_h', 'agent_min'):
        out[k] = round(out[k], 2)
    return out, series


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('exp')
    ap.add_argument('--out')
    args = ap.parse_args()
    affected = affected_by_change()
    result = {}
    for arm in ('baseline', 'inspan', 'contract'):
        turns = load(args.exp, arm)
        if turns:
            summary, series = summarise(turns, affected)
            result[arm] = {'summary': summary, 'series': series}
    keys = ['turns', 'sessions', 'retries', 'failing_after_build', 'mean_failing_during_changes', 'failing_end_of_changes',
            'missed_propagation', 'regressions', 'bug_turns', 'stab_turns', 'mean_stale_during_changes', 'stale_end_of_changes',
            'cost_usd', 'agent_min', 'wall_h', 'output_tokens', 'cache_read', 'tool_calls', 'inspan_cmds', 'check_failed_final']
    print('| 지표 | ' + ' | '.join(result) + ' |')
    print('| --- |' + ' --- |' * len(result))
    for k in keys:
        print(f'| {k} | ' + ' | '.join(str(result[a]['summary'].get(k)) for a in result) + ' |')
    for a in result:
        f = result[a]['summary']['final']
        print(f'{a} final: {f}')
    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
