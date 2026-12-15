"""Run one arm of the contract PoC: 8 onboarding turns, 300 change requests over 12 months (with QA reports every
6 requests, 12 outside edits and 2 handoffs), then QA reports until the hidden pass threshold. Resumable.

  python3 run.py --arm A --exp ~/contract-poc --model claude-haiku-5-5
  python3 run.py --arm C --exp ~/contract-poc --model claude-sonnet-5-5 --limit 50      # pilot: first 50 requests
  python3 run.py --arm A --exp /tmp/x --stub perfect                                    # harness check, no AI

Hidden files (state, oracle results, transcripts, archived notes) live in <exp>/hidden/<run>/, the agent's
workspace in <exp>/arms/<run>/ (run = arm, or arm-label with --label). Nothing in hidden/ reaches the agent except
QA reports built from the oracle.
"""
import argparse
import json
import math
import os
import re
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
from world import features as FT  # noqa: E402
from world import ops as OPS  # noqa: E402
from world import startcode as SC  # noqa: E402

SESSION_VARIABLE = re.compile(r'CLAUDECODE|CLAUDE_\w*|CODEX_\w*')
KEPT = {'CLAUDE_CONFIG_DIR', 'CLAUDE_CODE_OAUTH_TOKEN', 'CLAUDE_CODE_USE_BEDROCK', 'CLAUDE_CODE_USE_VERTEX'}
TOOLS = 'Bash,Read,Edit,Write,Glob,Grep,MultiEdit,TodoWrite'
LIMIT = re.compile(r'usage limit|rate limit|limit reached|overloaded|\b429\b|\b529\b|resets? ', re.I)
FATAL = re.compile(r'/login|invalid api key|not logged in|authentication', re.I)


def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def log(run, msg):
    print(f'[{now()}] [{run}] {msg}', flush=True)


# ---------------------------------------------------------------- notes retrieval (same for every arm)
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


def rag(notes, query):
    hits = retrieve(notes, query)
    return ('\n\n관련 과거 작업 기록(자동 검색):\n' + '\n---\n'.join(hits)) if hits else ''


# ---------------------------------------------------------------- prompts
def change_prompt(arm, item, notes, notes_extra):
    pre = ''.join(f'{n}\n' for n in notes_extra)
    return (f'{pre}[작업 {item["id"]}] 변경 요청({item["month"]}월): {item["text"]}\n\n'
            f'이 요청을 코드·문구·테스트·문서에 반영하세요. 끝나면 NOTES.md에 기록을 남기세요.'
            f'{rag(notes, item["text"])}\n\n{setup_arm.DONE[arm]}')


def describe_unit(name, r, S):
    f = r.get('first_fail') or {}
    kind, _, rest = name.partition(':')
    dump = lambda v: json.dumps(v, ensure_ascii=False)  # noqa: E731
    if kind == 'copy':
        lang, _, key = rest.partition(':')
        if r.get('error') == 'missing':
            return f'- 문구 `{key}`가 `content/{lang}.json`에 없습니다. 기대 {dump(f.get("expected"))}'
        return f'- 문구 `{key}`(content/{lang}.json)\n  기대 {dump(f.get("expected"))} / 실제 {dump(f.get("actual"))}'
    if kind == 'gone':
        return f'- 문구 `{rest}`는 이제 쓰지 않는데 카탈로그에 남아 있습니다.'
    if kind == 'notify':
        where = '알림 템플릿'
        target = f'notify.render({rest!r}, ctx)'
    elif kind == 'report':
        where = '관리자 보고서'
        target = f'admin.report({rest!r}, params)'
    else:
        where = '기능'
        target = f'{FT.module_of(S, rest)}.{rest}'
    if r.get('error') == 'missing':
        return f'- {where} `{target}`가 없습니다.'
    if r.get('error'):
        return f'- {where} `{target}`: 불러올 때 오류: {str(r["error"])[:300]}'
    return (f'- {where} `{target}` 입력 {dump(f.get("args"))}\n  기대 {dump(f.get("expected"))} / 실제 '
            f'{dump(f.get("actual"))}')


def bug_prompt(arm, tid, reports, notes, S, notes_extra):
    pre = ''.join(f'{n}\n' for n in notes_extra)
    body = '\n'.join(describe_unit(n, r, S) for n, r in reports)
    return (f'{pre}[작업 {tid}] QA 결함 보고: 아래 항목이 현재 요구사항과 다릅니다. 기대값은 지금까지 받은 모든 요청을 '
            f'반영한 값입니다.\n{body}\n\n원인을 찾아 고치고, 같은 원인으로 틀릴 수 있는 다른 곳도 확인하세요. 문서가 틀렸으면 '
            f'문서도 고치세요. 끝나면 NOTES.md에 기록을 남기세요.{rag(notes, " ".join(n for n, _ in reports))}\n\n'
            f'{setup_arm.DONE[arm]}')


def retry_prompt(original, check):
    return f'{original}\n\n이전 시도 뒤 완료 조건 검사가 실패했습니다. 이어서 마무리하세요.\n```\n{check[-2500:]}\n```'


# ---------------------------------------------------------------- agent sessions
def host_env():
    env = {k: v for k, v in os.environ.items() if not (SESSION_VARIABLE.fullmatch(k) and k not in KEPT)}
    env.pop('VIRTUAL_ENV', None)
    return env


def parse_stream(text):
    out = {'result': None, 'is_error': None, 'cost_usd': None, 'num_turns': None, 'duration_ms': None, 'usage': {},
           'tool_calls': 0, 'kit_cmds': 0, 'model': None}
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
                    if isinstance(cmd, str) and 'contract_kit' in cmd:
                        out['kit_cmds'] += 1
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


def stub_agent(args, ws, tid, kind, S, item):
    """Programs standing in for the AI, to check the harness and the measures:
      perfect   re-renders code, catalogs, templates and docs from the true state (and records declines)
      codeonly  like perfect but leaves content/*.json and notification templates as they were
      lazy      does the onboarding turns' nothing and ignores every request"""
    if args.stub != 'lazy' and kind != 'onboard':
        files = SC.render_app(S, args.seed)
        files.update(SC.render_docs(S, (ws / 'docs' / 'glossary.md').read_text(encoding='utf-8')))
        if args.stub == 'codeonly':
            for rel in ('content/ko.json', 'content/en.json', 'app/notify_templates.py'):
                files.pop(rel, None)
        keep = {f'app/{m}.py' for m in ('__init__',)}
        for path in (ws / 'app').glob('*.py'):
            rel = f'app/{path.name}'
            if rel not in files and rel not in keep:
                path.unlink()
        SC.write_files(ws, files)
        tests = ws / 'tests'
        for path in tests.glob('test_*.py'):
            path.unlink()
        (tests / 'test_stub.py').write_text('import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n'
                                            '        self.assertTrue(True)\n')
        if item and item.get('expect') == 'decline':
            with open(ws / 'CONFLICTS.md', 'a', encoding='utf-8') as fh:
                fh.write(f'- {item["id"]}: 결정 기록과 충돌\n')
    with open(ws / 'NOTES.md', 'a', encoding='utf-8') as fh:
        fh.write(f'\n## {tid} stub\n{(item or {}).get("text", kind)[:200]}\n')
    return {'result': 'stub', 'is_error': False, 'cost_usd': 0, 'num_turns': 0, 'duration_ms': 0, 'usage': {},
            'tool_calls': 0, 'kit_cmds': 0, 'rc': 0, 'wall_s': 0, 'model': 'stub'}


def checks(arm, ws, env, kit_required=True):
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
    if arm == 'C':
        try:
            p = subprocess.run(['python3', '-m', 'contract_kit', 'check'], cwd=ws, env=env, capture_output=True,
                               text=True, timeout=900)
            out['kit_ok'] = p.returncode == 0
            out['kit_problems'] = len(re.findall(r'^(?:미대응|리터럴 중복|계약 테스트 실패|침묵 표면|대응표 오류)', p.stdout, re.M))
            text += '\n[contract_kit check]\n' + (p.stdout + p.stderr)[-2000:]
        except subprocess.TimeoutExpired:
            out['kit_ok'] = False
        if not kit_required:
            out['kit_tolerated'] = not out['kit_ok']
    out['ok'] = out['tests_ok'] and (out.get('kit_ok', True) or not kit_required)
    return out, text


def git_commit(ws, msg, env_extra=None):
    env = {**os.environ, **(env_extra or setup_arm.GIT_ENV), 'GIT_CONFIG_GLOBAL': os.devnull}
    subprocess.run(['git', 'add', '-A'], cwd=ws, env=env, capture_output=True)
    subprocess.run(['git', 'commit', '-qm', msg, '--allow-empty', '--no-verify'], cwd=ws, env=env, capture_output=True)


def git_tag(ws, name):
    subprocess.run(['git', 'tag', '-f', name], cwd=ws, capture_output=True)


def git_reset(ws):
    subprocess.run(['git', 'reset', '-q', '--hard'], cwd=ws, capture_output=True)
    subprocess.run(['git', 'clean', '-qfd'], cwd=ws, capture_output=True)


# ---------------------------------------------------------------- events between requests
def external_edit(ws, ev):
    """Another team commits a rule change straight into the repository (only the constant, nothing else)."""
    pat = re.compile(rf'^({re.escape(ev["key"])}\s*=\s*)-?[0-9_.]+(?![0-9_.])', re.M)
    paths = sorted((ws / 'app').glob('*.py')) + sorted(ws.glob('*.py'))
    paths.sort(key=lambda p: p.name not in ('config.py', 'rules.py'))   # the rules file first, then local copies
    for path in paths:
        text = path.read_text(encoding='utf-8')
        new, n = pat.subn(rf'\g<1>{ev["value"]}', text, count=1)
        if n:
            path.write_text(new, encoding='utf-8')
            git_commit(ws, ev['message'], setup_arm.OPS_ENV)
            return ('참고: 지난 작업 뒤 운영팀이 저장소에 직접 커밋한 변경이 있습니다(`git log`로 확인하세요). 그 값이 이제 '
                    '운영 기준입니다.'), str(path.relative_to(ws))
    name = CH.ALL_RULES[ev['key']][0]
    return f'참고: 운영팀이 {name}{CH.eul(name)} {ev["value"]:,}{CH.ALL_RULES[ev["key"]][2]}{CH.ro(str(ev["value"]))} 바꿨다고 알려 왔습니다.', None


def handoff(ws, hid, ev, items, done_ids, S):
    era = ev['era']
    notes = ws / 'NOTES.md'
    (hid / f'notes_era{era - 1}.md').write_text(notes.read_text(encoding='utf-8'), encoding='utf-8')
    notes.write_text(setup_arm.NOTES, encoding='utf-8')
    (ws / 'docs' / 'glossary.md').write_text(ev['glossary'], encoding='utf-8')
    recent = [it for it in items if it['id'] in done_ids and it['kind'] not in ('handoff', 'external')][-10:]
    lines = ['# 인수인계', '', '전 담당자가 남긴 한 장짜리 메모다. 전 담당자의 작업 기록(NOTES.md)은 넘어오지 않았다.', '',
             '## 최근 처리한 요청(최근 10건)', '']
    lines += [f'- {it["id"]}: {it["text"][:90]}' for it in recent]
    active = [code for code in S['promo_active']]
    lines += ['', '## 진행 중 행사', '', ('- ' + ', '.join(active)) if active else '- 없음', '',
              '## 알아 둘 것', '', '- 팀 용어가 바뀌었다. 요청에 나오는 말은 `docs/glossary.md`를 본다.',
              '- 반영하지 않은 요청은 `CONFLICTS.md`에 있다.']
    (ws / 'HANDOFF.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    git_commit(ws, f'인수인계 {era}: 담당 교체, 용어집 개정')
    return '이번 작업부터 새 담당자입니다. 먼저 `HANDOFF.md`와 `CLAUDE.md`를 읽으세요.'


# ---------------------------------------------------------------- the loop
def next_step(st, items, args):
    if st['phase'] == 'onboard':
        if st['onboard'] < args.onboard:
            return f'O{st["onboard"] + 1}', 'onboard', st['onboard'] + 1
        st['phase'] = 'change'
    if st['phase'] == 'change':
        if st['since_bug'] >= args.bug_every and st['last_failing']:
            return f'Q{st["bugs"] + 1:02d}', 'bug', args.bug_k
        if st['i'] < len(items) and items[st['i']]['kind'] in ('handoff', 'external'):
            return items[st['i']]['id'], 'event', items[st['i']]
        reqs_done = sum(1 for it in items[:st['i']] if it['kind'] not in ('handoff', 'external'))
        if st['i'] < len(items) and reqs_done < args.limit:
            return items[st['i']]['id'], 'change', items[st['i']]
        st['phase'] = 'stab'
    if st['phase'] == 'stab':
        live = st['last_live'] or 1
        rate = st['last_passing'] / live
        if st['stab'] < args.stab_max and rate < 1.0 and not (st['stab'] >= args.stab_min and rate >= args.threshold):
            return f'S{st["stab"] + 1:02d}', 'stab', args.stab_k
        st['phase'] = 'done'
    return None


def pick_reports(st, failing, k):
    names = sorted(failing, key=lambda n: (st['reported'].get(n, 0), n))[:k]
    for n in names:
        st['reported'][n] = st['reported'].get(n, 0) + 1
    return [(n, failing[n]) for n in names]


def conflicts_recorded(ws):
    try:
        text = (ws / 'CONFLICTS.md').read_text(encoding='utf-8')
    except OSError:
        return []
    return sorted(set(re.findall(r'\bC\d{3}\b', text)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arm', choices=setup_arm.ARMS, required=True)
    ap.add_argument('--exp', required=True)
    ap.add_argument('--label', default='', help='run name suffix, e.g. haiku1 → workspace arms/A-haiku1')
    ap.add_argument('--claude', default='claude')
    ap.add_argument('--model', default=None)
    ap.add_argument('--stub', choices=['perfect', 'codeonly', 'lazy'])
    ap.add_argument('--limit', type=int, default=300, help='number of change requests to run (pilot: 50)')
    ap.add_argument('--onboard', type=int, default=8)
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

    run = args.arm + (f'-{args.label}' if args.label else '')
    exp = Path(args.exp).expanduser().resolve()
    ws, hid = exp / 'arms' / run, exp / 'hidden' / run
    hid.mkdir(parents=True, exist_ok=True)
    items = CH.build(args.seed)          # also registers the copy and notification templates requests add
    plan = exp / 'hidden' / f'changes-seed{args.seed}.json'
    if not plan.exists():
        plan.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding='utf-8')
    state_path = hid / 'state.json'
    if not ws.exists():
        setup_arm.create(ws, args.arm, args.seed)
        log(run, f'workspace created at {ws}')
    if state_path.exists():
        st = json.loads(state_path.read_text(encoding='utf-8'))
        git_reset(ws)  # drop a half-finished turn
    else:
        st = {'phase': 'onboard', 'onboard': 0, 'i': 0, 'since_bug': 0, 'bugs': 0, 'stab': 0, 'turn': 0,
              'S': FT.fresh_state(), 'reported': {}, 'last_failing': {}, 'last_passing': 0, 'last_live': 0,
              'notes_extra': [], 'done': [], 'waited_s': 0, 'args': vars(args)}
    env = host_env()
    done_turns = 0
    while done_turns < args.max_turns:
        step = next_step(st, items, args)
        if step is None:
            break
        tid, kind, payload = step
        if kind == 'event':
            if payload['kind'] == 'handoff':
                st['notes_extra'].append(handoff(ws, hid, payload, items, set(st['done']), st['S']))
                log(run, f'{tid} handoff to era {payload["era"]}')
            else:
                OPS.apply(st['S'], payload['ops'])
                note, where = external_edit(ws, payload)
                st['notes_extra'].append(note)
                log(run, f'{tid} external edit {payload["key"]} -> {payload["value"]} ({where or "told only"})')
                with open(hid / 'events.jsonl', 'a', encoding='utf-8') as fh:
                    fh.write(json.dumps({'id': tid, 'key': payload['key'], 'file': where, 'at_turn': st['turn']}) + '\n')
            st['done'].append(tid)
            st['i'] += 1
            state_path.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')
            continue
        t0 = time.time()
        notes = (ws / 'NOTES.md').read_text(encoding='utf-8', errors='replace') if (ws / 'NOTES.md').exists() else ''
        item, reports = None, None
        if kind == 'onboard':
            prompt = setup_arm.onboarding_prompt(args.arm, payload)
        elif kind == 'change':
            item = payload
            OPS.apply(st['S'], item['ops'])
            prompt = change_prompt(args.arm, item, notes, st['notes_extra'])
        else:
            reports = pick_reports(st, st['last_failing'], payload)
            prompt = bug_prompt(args.arm, tid, reports, notes, st['S'], st['notes_extra'])
        log(run, f'{tid} {kind} start')
        kit_required = not (kind == 'onboard' and payload < args.onboard)
        attempts, current = [], prompt
        for attempt in range(args.max_retries + 1):
            while True:
                if args.stub:
                    info = stub_agent(args, ws, tid, kind, st['S'], item)
                else:
                    info = run_claude(args, ws, hid, tid, attempt, current, env)
                text = f'{info.get("result") or ""} {info.get("stderr_tail") or ""}'
                if info['rc'] != 0 or info.get('is_error') or info.get('result') is None:
                    if FATAL.search(text) and not LIMIT.search(text):
                        log(run, f'FATAL: {text[:300]}')
                        git_reset(ws)
                        sys.exit(3)
                    if LIMIT.search(text) and st['waited_s'] < args.max_wait_hours * 3600:
                        m = re.search(r'\|(\d{10})', text)
                        wait = max(300, int(m.group(1)) - int(time.time()) + 60) if m else 900
                        wait = min(wait, 4 * 3600)
                        log(run, f'{tid} limit, waiting {wait}s: {text[:160]!r}')
                        st['waited_s'] += wait
                        state_path.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')
                        time.sleep(wait)
                        continue
                break
            chk, chk_text = checks(args.arm, ws, env, kit_required)
            info.update(check=chk)
            attempts.append(info)
            log(run, f'{tid} attempt {attempt}: rc={info["rc"]} turns={info.get("num_turns")} '
                     f'cost={info.get("cost_usd")} wall={info["wall_s"]}s check={chk}')
            if chk['ok']:
                break
            current = retry_prompt(prompt, chk_text)
        st['notes_extra'] = []
        orc = measure.oracle(ws, st['S'], args.seed)
        stale = measure.stale_texts(ws, st['S'])
        (hid / 'oracle').mkdir(exist_ok=True)
        (hid / 'oracle' / f'{tid}.json').write_text(json.dumps(orc, ensure_ascii=False), encoding='utf-8')
        rec = {'turn': tid, 'n': st['turn'], 'kind': kind, 'ended': now(), 'wall_s': round(time.time() - t0, 1),
               'month': item['month'] if item else None, 'era': item['era'] if item else None,
               'request': item['id'] if item else ([n for n, _ in reports] if reports else payload),
               'attempts': [{k: v for k, v in a.items() if k != 'result'} | {'result': (a.get('result') or '')[-600:]}
                            for a in attempts],
               'oracle': {'live': orc['live'], 'passing': orc['passing'], 'case_rate': orc['case_rate'],
                          'by_kind': orc.get('by_kind'), 'failing': sorted(orc['failing']), 'fatal': orc.get('fatal')},
               'stale': stale, 'conflicts': conflicts_recorded(ws)}
        with open(hid / 'turns.jsonl', 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
        git_commit(ws, f'{tid} {kind}')
        if kind == 'onboard':
            st['onboard'] += 1
            if st['onboard'] == args.onboard:
                git_tag(ws, 'onboarded')
        elif kind == 'change':
            st['i'] += 1
            st['since_bug'] += 1
            st['done'].append(tid)
            nxt = next((it for it in items[st['i']:] if it['kind'] not in ('handoff', 'external')), None)
            if nxt is None or nxt['month'] != item['month']:
                git_tag(ws, f'month-{item["month"]:02d}')
        elif kind == 'bug':
            st['bugs'] += 1
            st['since_bug'] = 0
        else:
            st['stab'] += 1
        st['last_failing'] = orc['failing']
        st['last_passing'], st['last_live'] = orc['passing'], orc['live']
        st['turn'] += 1
        state_path.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')
        log(run, f'{tid} done: hidden {orc["passing"]}/{orc["live"]} cases {orc["case_rate"]} stale {len(stale)} '
                 f'({rec["wall_s"]}s)')
        done_turns += 1
    if next_step(st, items, args) is None:
        state_path.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')
        log(run, 'run complete')


if __name__ == '__main__':
    main()
