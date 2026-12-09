"""Run one arm of the loop experiment: build turns, 60 change requests with periodic QA reports, then QA reports
until the hidden pass threshold is reached. Resumable: state is saved after every turn.

  python run.py --arm baseline --exp ~/inspan-loop-exp
  python run.py --arm inspan   --exp ~/inspan-loop-exp --inspan-bin ~/develop/inspan/.venv/bin
  python run.py --arm contract --exp ~/inspan-loop-exp --model claude-haiku-5-5

Hidden files (state, oracle results, transcripts) live in <exp>/hidden/<arm>/, the agent's workspace in
<exp>/arms/<arm>/. The agent never receives anything from hidden/ except QA reports built from the oracle.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import changes as CH  # noqa: E402
import measure  # noqa: E402
import setup_arm  # noqa: E402
import spec  # noqa: E402

SESSION_VARIABLE = re.compile(r'CLAUDECODE|CLAUDE_\w*|CODEX_\w*')
KEPT = {'CLAUDE_CONFIG_DIR', 'CLAUDE_CODE_OAUTH_TOKEN', 'CLAUDE_CODE_USE_BEDROCK', 'CLAUDE_CODE_USE_VERTEX'}
TOOLS = 'Bash,Read,Edit,Write,Glob,Grep,MultiEdit,TodoWrite'
LIMIT = re.compile(r'usage limit|rate limit|limit reached|overloaded|\b429\b|\b529\b|resets? ', re.I)
FATAL = re.compile(r'/login|invalid api key|not logged in|authentication', re.I)


def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def log(arm, msg):
    print(f'[{now()}] [{arm}] {msg}', flush=True)


# ---------------------------------------------------------------- retrieval (same for both arms)
def tokens(text):
    text = text.lower()
    out = re.findall(r'[a-z_][a-z0-9_]+|[0-9][0-9,]*', text)
    for word in re.findall(r'[가-힣]+', text):
        out += [word[i:i + 2] for i in range(max(1, len(word) - 1))]
    return out


def retrieve(notes_text, query, k=4, limit=700):
    parts = [p for p in re.split(r'(?m)^(?=## )', notes_text) if p.startswith('## ')]
    if not parts:
        return []
    docs = [tokens(p) for p in parts]
    avg = sum(map(len, docs)) / len(docs)
    df = {}
    for d in docs:
        for t in set(d):
            df[t] = df.get(t, 0) + 1
    q = set(tokens(query))
    scores = []
    for i, d in enumerate(docs):
        tf = {}
        for t in d:
            tf[t] = tf.get(t, 0) + 1
        s = 0.0
        for t in q:
            if t in tf:
                idf = math.log(1 + (len(docs) - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * len(d) / avg))
        scores.append((s, i))
    best = sorted([x for x in scores if x[0] > 0], reverse=True)[:k]
    return [parts[i].strip()[:limit] for _, i in sorted(best, key=lambda x: x[1])]


# ---------------------------------------------------------------- prompts (same for both arms)
DONE = {'baseline': '완료 조건: `python3 -m unittest discover -s tests -t .` 통과.',
        'inspan': '완료 조건: `python3 -m unittest discover -s tests -t .` 통과, `inspan open-items --fail-on loop` 통과.'}
DONE['contract'] = DONE['baseline']


def build_prompt(tid, modules, arm, last):
    if modules == ['content']:
        return (f'[작업 {tid}] 명세의 문구 카탈로그(`content.md`)를 `content/ko.json`으로 만드세요(키 → 완성 문장, 평평한 JSON 객체). '
                f'카탈로그를 검사하는 unittest도 `tests/`에 두고 모두 통과시키세요. 끝나면 NOTES.md에 기록을 남기세요.\n\n{DONE[arm]}')
    names = ', '.join(f'{m}({spec.MODULE_TITLES[m]})' for m in modules)
    scope = '' if last else (' 이번 작업 범위는 이 모듈들뿐이고, 아직 만들지 않은 다른 모듈은 다음 작업에서 만듭니다'
                             + ('(그 모듈 몫의 implementation·coverage 게이트 항목은 남아 있어도 됩니다)' if arm == 'inspan' else '') + '.')
    return (f'[작업 {tid}] 명세에 따라 {names} 모듈을 구현하세요. 명세의 각 기능을 시그니처대로 `app/<모듈>.py`의 함수로 만들고, '
            f'`tests/`에 unittest 테스트를 작성해 모두 통과시키세요.{scope} 끝나면 NOTES.md에 기록을 남기세요.\n\n{DONE[arm]}')


def change_prompt(tid, text, notes, arm):
    hits = retrieve(notes, text)
    rag = ('\n\n관련 과거 작업 기록(자동 검색):\n' + '\n---\n'.join(hits)) if hits else ''
    return (f'[작업 {tid}] 변경 요청: {text}\n\n이 요청을 명세·코드·테스트에 반영하세요. 끝나면 NOTES.md에 기록을 남기세요.'
            f'{rag}\n\n{DONE[arm]}')


def bug_prompt(tid, reports, notes, arm):
    lines = []
    for name, r in reports:
        if name.startswith('copy:'):
            f = r['first_fail']
            if r.get('error') == 'missing':
                lines.append(f'- 문구 `{name[5:]}`: `content/ko.json`에 없습니다. 기대 {json.dumps(f["expected"], ensure_ascii=False)}')
            else:
                lines.append(f'- 문구 `{name[5:]}`(content/ko.json)\n  기대 {json.dumps(f["expected"], ensure_ascii=False)}'
                             f' / 실제 {json.dumps(f["actual"], ensure_ascii=False)}')
        elif r.get('error') == 'missing':
            lines.append(f'- `{name}`: 명세에 있는 기능인데 `app/{spec.MODULE[name]}.py`에 없습니다.')
        elif r.get('error'):
            lines.append(f'- `{name}`: 불러올 때 오류: {r["error"][:300]}')
        else:
            f = r['first_fail']
            lines.append(f'- `{name}` 입력 {json.dumps(f["args"], ensure_ascii=False)}\n  기대 {json.dumps(f["expected"], ensure_ascii=False)}'
                         f' / 실제 {json.dumps(f["actual"], ensure_ascii=False)}')
    body = '\n'.join(lines)
    hits = retrieve(notes, ' '.join(n.replace('copy:', '') for n, _ in reports))
    rag = ('\n\n관련 과거 작업 기록(자동 검색):\n' + '\n---\n'.join(hits)) if hits else ''
    return (f'[작업 {tid}] QA 결함 보고: 아래 기능이 현재 요구사항과 다르게 동작합니다. 기대값은 지금까지 받은 모든 요청을 반영한 값입니다.\n'
            f'{body}\n\n원인을 찾아 고치고, 같은 원인으로 틀릴 수 있는 다른 곳도 확인하세요. 명세가 틀렸으면 명세도 고치세요. '
            f'끝나면 NOTES.md에 기록을 남기세요.{rag}\n\n{DONE[arm]}')


def retry_prompt(original, check):
    return (f'{original}\n\n이전 시도 뒤 완료 조건 검사가 실패했습니다. 이어서 마무리하세요.\n```\n{check[-2500:]}\n```')


# ---------------------------------------------------------------- agent sessions
def host_env(arm, inspan_bin, shim):
    env = {k: v for k, v in os.environ.items() if not (SESSION_VARIABLE.fullmatch(k) and k not in KEPT)}
    env.pop('VIRTUAL_ENV', None)
    if arm == 'inspan':
        env['PATH'] = str(shim) + os.pathsep + env.get('PATH', '')
    return env


def make_shim(hid, inspan_bin):
    shim = hid / 'shim'
    shim.mkdir(parents=True, exist_ok=True)
    target = shim / 'inspan'
    if not target.exists():
        target.symlink_to(Path(inspan_bin) / 'inspan')
    return shim


def parse_stream(text):
    out = {'result': None, 'is_error': None, 'cost_usd': None, 'num_turns': None, 'duration_ms': None, 'usage': {},
           'tool_calls': 0, 'inspan_cmds': 0, 'model': None}
    for line in text.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get('type') == 'system' and ev.get('model'):
            out['model'] = ev['model']
        if ev.get('type') == 'assistant':
            for item in (ev.get('message') or {}).get('content') or []:
                if isinstance(item, dict) and item.get('type') == 'tool_use':
                    out['tool_calls'] += 1
                    cmd = (item.get('input') or {}).get('command')
                    if isinstance(cmd, str) and re.search(r'(^|[\s;&|(])inspan\s', cmd):
                        out['inspan_cmds'] += 1
        if ev.get('type') == 'result':
            out.update(result=ev.get('result'), is_error=ev.get('is_error'), cost_usd=ev.get('total_cost_usd'),
                       num_turns=ev.get('num_turns'), duration_ms=ev.get('duration_ms'), usage=ev.get('usage') or {})
    return out


def run_claude(args, ws, hid, tid, attempt, prompt, env):
    cmd = [args.claude, '-p', prompt, '--output-format', 'stream-json', '--verbose', '--no-session-persistence',
           '--setting-sources', 'project', '--strict-mcp-config', '--permission-mode', 'acceptEdits',
           '--allowedTools', TOOLS]
    if args.model:
        cmd += ['--model', args.model]
    tdir = hid / 'transcripts'
    tdir.mkdir(parents=True, exist_ok=True)
    path = tdir / f'{tid}-a{attempt}.jsonl'
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=ws, env=env, capture_output=True, text=True, timeout=args.session_timeout,
                           stdin=subprocess.DEVNULL)
        stdout, stderr, rc = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or '')
        stderr, rc = 'TIMEOUT', -9
    path.write_text(stdout + ('\n' + json.dumps({'type': 'stderr', 'text': stderr[-4000:]}) if stderr else ''),
                    encoding='utf-8')
    info = parse_stream(stdout)
    info.update(rc=rc, wall_s=round(time.time() - t0, 1), stderr_tail=stderr[-500:])
    return info


def stub_agent(args, ws, tid, kind, S, prompt):
    """A program standing in for the AI to test the harness: 'perfect' writes the reference behaviour,
    'lazy' does the build turns and then ignores every request."""
    truth = ws / 'app' / '_truth.json'
    if kind == 'build' or args.stub == 'perfect' or not truth.exists():
        truth.write_text(json.dumps(S, ensure_ascii=False))
    (ws / 'app' / '_impl.py').write_text(
        'import json, sys\nfrom pathlib import Path\n'
        f'sys.path.insert(0, {str(HERE)!r})\nimport spec\n'
        "S = json.loads((Path(__file__).parent / '_truth.json').read_text())\n"
        'def make(name):\n    fn = spec.REFERENCE[name]\n    return lambda *a, **k: fn(S, *a, **k)\n')
    S_now = json.loads(truth.read_text())
    mods = {}
    for name in S_now['live']:
        mods.setdefault(spec.MODULE[name], []).append(name)
    for mod, names in mods.items():
        if mod == 'content':
            (ws / 'content').mkdir(exist_ok=True)
            (ws / 'content' / 'ko.json').write_text(json.dumps(spec.copy_text(S_now), ensure_ascii=False, indent=1))
            continue
        (ws / 'app' / f'{mod}.py').write_text('from app._impl import make\n' + ''.join(f'{n} = make({n!r})\n' for n in names))
    (ws / 'tests' / 'test_stub.py').write_text('import unittest\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n')
    with open(ws / 'NOTES.md', 'a', encoding='utf-8') as fh:
        fh.write(f'\n## {tid} stub\n{prompt[:200]}\n')
    return {'result': 'stub', 'is_error': False, 'cost_usd': 0, 'num_turns': 0, 'duration_ms': 0, 'usage': {},
            'tool_calls': 0, 'inspan_cmds': 0, 'rc': 0, 'wall_s': 0, 'model': 'stub'}


def checks(arm, ws, env, partial_build=False):
    """Each arm's completion check. During the build turns before the last one, the inspan loop gate may still
    report implementation/coverage for modules not built yet; only those two categories are tolerated then."""
    out = {}
    try:
        p = subprocess.run(['python3', '-m', 'unittest', 'discover', '-s', 'tests', '-t', '.'], cwd=ws, env=env,
                           capture_output=True, text=True, timeout=900)
        out['tests_ok'] = p.returncode == 0
        tail = (p.stdout + p.stderr)[-1500:]
        m = re.search(r'Ran (\d+) tests?', p.stdout + p.stderr)
        out['tests_ran'] = int(m.group(1)) if m else 0
    except subprocess.TimeoutExpired:
        out['tests_ok'], tail = False, 'unittest TIMEOUT'
    text = '[unittest]\n' + tail
    if arm == 'inspan':
        try:
            p = subprocess.run(['inspan', 'open-items', '--fail-on', 'loop', '--format', 'text'], cwd=ws, env=env,
                               capture_output=True, text=True, timeout=600)
            out['gate_ok'] = p.returncode == 0
            out['gate_rc'] = p.returncode
            gate = (p.stdout + p.stderr)
            m = re.search(r'Gate --fail-on [^\n]*', gate)
            out['gate_line'] = m.group(0) if m else gate[-200:]
            failed = re.search(r'failed \(([^)]*)\)', out['gate_line'])
            cats = {c.strip() for c in failed.group(1).split(',')} if failed else set()
            if partial_build and not out['gate_ok'] and failed and cats <= {'implementation', 'coverage'}:
                out['gate_ok'], out['gate_partial'] = True, sorted(cats)
            text += '\n[inspan open-items --fail-on loop]\n' + gate[-1800:]
        except subprocess.TimeoutExpired:
            out['gate_ok'], out['gate_line'] = False, 'TIMEOUT'
    out['ok'] = out['tests_ok'] and out.get('gate_ok', True)
    return out, text


def git_commit(ws, msg):
    env = {**os.environ, **setup_arm.GIT_ENV, 'GIT_CONFIG_GLOBAL': os.devnull}
    subprocess.run(['git', 'add', '-A'], cwd=ws, env=env, capture_output=True)
    subprocess.run(['git', 'commit', '-qm', msg, '--allow-empty', '--no-verify'], cwd=ws, env=env, capture_output=True)


def git_reset(ws):
    subprocess.run(['git', 'reset', '-q', '--hard'], cwd=ws, capture_output=True)
    subprocess.run(['git', 'clean', '-qfd'], cwd=ws, capture_output=True)


# ---------------------------------------------------------------- the loop
def next_step(st, args):
    """(turn id, kind, payload) for the next turn, or None when the run is over."""
    if st['phase'] == 'build':
        if st['i'] < len(spec.BUILD_BATCHES):
            return f'B{st["i"] + 1}', 'build', spec.BUILD_BATCHES[st['i']]
        st['phase'], st['i'] = 'change', 0
    if st['phase'] == 'change':
        if st['since_bug'] >= args.bug_every and st['last_oracle_failing']:
            return f'Q{st["bugs"] + 1:02d}', 'bug', args.bug_k
        if st['i'] < len(CH.CHANGES):
            return CH.CHANGES[st['i']]['id'], 'change', CH.CHANGES[st['i']]
        st['phase'] = 'stab'
    if st['phase'] == 'stab':
        live = st['last_oracle_live'] or 1
        if st['stab'] < args.stab_max and (st['last_oracle_passing'] / live) < 1.0 and \
                not (st['stab'] >= args.stab_min and st['last_oracle_passing'] / live >= args.threshold):
            return f'S{st["stab"] + 1:02d}', 'stab', args.stab_k
        st['phase'] = 'done'
    return None


def pick_reports(st, failing, k):
    order = {n: i for i, n in enumerate(st['S']['live'])}
    names = sorted(failing, key=lambda n: (st['reported'].get(n, 0), order.get(n, 999)))[:k]
    for n in names:
        st['reported'][n] = st['reported'].get(n, 0) + 1
    return [(n, failing[n]) for n in names]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arm', choices=['baseline', 'inspan', 'contract'], required=True)
    ap.add_argument('--exp', required=True)
    ap.add_argument('--claude', default='claude')
    ap.add_argument('--model', default=None)
    ap.add_argument('--inspan-bin', default=str(Path(sys.executable).parent))
    ap.add_argument('--stub', choices=['perfect', 'lazy'])
    ap.add_argument('--max-retries', type=int, default=2)
    ap.add_argument('--session-timeout', type=int, default=2700)
    ap.add_argument('--bug-every', type=int, default=6)
    ap.add_argument('--bug-k', type=int, default=2)
    ap.add_argument('--stab-k', type=int, default=3)
    ap.add_argument('--stab-min', type=int, default=0)
    ap.add_argument('--stab-max', type=int, default=12)
    ap.add_argument('--threshold', type=float, default=0.95)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--max-turns', type=int, default=10 ** 6, help='stop after this many turns (testing)')
    ap.add_argument('--max-wait-hours', type=float, default=14)
    args = ap.parse_args()

    exp = Path(args.exp).expanduser().resolve()
    ws, hid = exp / 'arms' / args.arm, exp / 'hidden' / args.arm
    hid.mkdir(parents=True, exist_ok=True)
    state_path = hid / 'state.json'
    if not ws.exists():
        setup_arm.create(ws, args.arm)
        log(args.arm, f'workspace created at {ws}')
    if state_path.exists():
        st = json.loads(state_path.read_text(encoding='utf-8'))
        git_reset(ws)  # drop a half-finished turn
    else:
        st = {'phase': 'build', 'i': 0, 'since_bug': 0, 'bugs': 0, 'stab': 0, 'turn': 0, 'S': spec.fresh_state(),
              'reported': {}, 'last_oracle_failing': {}, 'last_oracle_passing': 0, 'last_oracle_live': 0,
              'waited_s': 0, 'args': vars(args)}
    shim = make_shim(hid, args.inspan_bin) if args.arm == 'inspan' else None
    env = host_env(args.arm, args.inspan_bin, shim)
    done_turns = 0
    while done_turns < args.max_turns:
        step = next_step(st, args)
        if step is None:
            break
        tid, kind, payload = step
        t0 = time.time()
        notes = (ws / 'NOTES.md').read_text(encoding='utf-8', errors='replace') if (ws / 'NOTES.md').exists() else ''
        S_before = json.loads(json.dumps(st['S']))
        if kind == 'build':
            prompt = build_prompt(tid, payload, args.arm, st['i'] == len(spec.BUILD_BATCHES) - 1)
        elif kind == 'change':
            payload['apply'](st['S'])
            prompt = change_prompt(tid, payload['text'], notes, args.arm)
        else:
            reports = pick_reports(st, st['last_oracle_failing'], payload)
            prompt = bug_prompt(tid, reports, notes, args.arm)
        # build turns are measured against the features built so far
        if kind == 'build':
            built = [n for b in spec.BUILD_BATCHES[:st['i'] + 1] for m in b for n in spec.SIGNATURES
                     if spec.MODULE[n] == m and n in st['S']['live']]
        log(args.arm, f'{tid} {kind} start')
        attempts, current = [], prompt
        for attempt in range(args.max_retries + 1):
            while True:
                if args.stub:
                    info = stub_agent(args, ws, tid, kind, st['S'], current)
                else:
                    info = run_claude(args, ws, hid, tid, attempt, current, env)
                text = f'{info.get("result") or ""} {info.get("stderr_tail") or ""}'
                if info['rc'] != 0 or info.get('is_error') or info.get('result') is None:
                    if FATAL.search(text) and not LIMIT.search(text):
                        log(args.arm, f'FATAL: {text[:300]}')
                        state_path.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')
                        sys.exit(3)
                    if LIMIT.search(text) and st['waited_s'] < args.max_wait_hours * 3600:
                        m = re.search(r'\|(\d{10})', text)
                        wait = max(300, int(m.group(1)) - int(time.time()) + 60) if m else 900
                        wait = min(wait, 4 * 3600)
                        log(args.arm, f'{tid} limit, waiting {wait}s: {text[:160]!r}')
                        st['waited_s'] += wait
                        time.sleep(wait)
                        continue
                break
            chk, chk_text = checks(args.arm, ws, env, partial_build=kind == 'build' and st['i'] < len(spec.BUILD_BATCHES) - 1)
            info.update(check=chk)
            attempts.append(info)
            log(args.arm, f'{tid} attempt {attempt}: rc={info["rc"]} turns={info.get("num_turns")} '
                          f'cost={info.get("cost_usd")} wall={info["wall_s"]}s check={chk}')
            if chk['ok']:
                break
            current = retry_prompt(prompt, chk_text)
        S_eval = st['S']
        if kind == 'build':
            S_eval = json.loads(json.dumps(st['S']))
            S_eval['live'] = built
        orc = measure.oracle(ws, S_eval, args.seed)
        stale = measure.staleness(ws, args.arm, st['S'])
        (hid / 'oracle').mkdir(exist_ok=True)
        (hid / 'oracle' / f'{tid}.json').write_text(json.dumps(orc, ensure_ascii=False), encoding='utf-8')
        rec = {'turn': tid, 'n': st['turn'], 'kind': kind, 'ended': now(), 'wall_s': round(time.time() - t0, 1),
               'request': payload['text'] if kind == 'change' else (payload if kind == 'build' else
                                                                     [n for n, _ in reports]),
               'attempts': [{k: v for k, v in a.items() if k not in ('result',)} | {'result': (a.get('result') or '')[-600:]}
                            for a in attempts],
               'oracle': {'live': orc['live'], 'passing': orc['passing'], 'case_rate': orc['case_rate'],
                          'copy_live': orc.get('copy_live'), 'copy_passing': orc.get('copy_passing'),
                          'failing': sorted(orc['failing']), 'fatal': orc.get('fatal')},
               'stale': stale, 'rules_changed': sorted(k for k in st['S']['rules']
                                                       if S_before['rules'].get(k) != st['S']['rules'][k])}
        with open(hid / 'turns.jsonl', 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
        git_commit(ws, f'{tid} {kind} (loop-exp)')
        if kind == 'build':
            st['i'] += 1
        elif kind == 'change':
            st['i'] += 1
            st['since_bug'] += 1
        elif kind == 'bug':
            st['bugs'] += 1
            st['since_bug'] = 0
        else:
            st['stab'] += 1
        if kind != 'build':
            st['last_oracle_failing'] = orc['failing']
            st['last_oracle_passing'], st['last_oracle_live'] = orc['passing'], orc['live']
        else:
            full = measure.oracle(ws, st['S'], args.seed) if st['i'] == len(spec.BUILD_BATCHES) else orc
            st['last_oracle_failing'] = full['failing']
            st['last_oracle_passing'], st['last_oracle_live'] = full['passing'], full['live']
        st['turn'] += 1
        state_path.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')
        log(args.arm, f'{tid} done: hidden pass {orc["passing"]}/{orc["live"]} cases {orc["case_rate"]} '
                      f'copy {orc.get("copy_passing")}/{orc.get("copy_live")} '
                      f'stale {len(stale["mention_stale"])}+{len(stale["rule_stale"])}+{len(stale["copy_stale"])} ({rec["wall_s"]}s)')
        done_turns += 1
    if next_step(st, args) is None:
        state_path.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')
        log(args.arm, 'run complete')


if __name__ == '__main__':
    main()
