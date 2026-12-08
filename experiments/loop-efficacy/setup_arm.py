"""Create one arm's starting workspace: the same specification, instructions and empty app in both arms.

baseline: the specification is docs/*.md (rule table + one document per module).
inspan:   the same text lives in an Inspan design model (loop preset, AI decides with scope all, Claude adapter and
          hooks); docs/README.md keeps only the input format and code layout.
"""
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import spec

GIT_ENV = {'GIT_AUTHOR_NAME': 'loop-exp', 'GIT_AUTHOR_EMAIL': 'loop-exp@example.invalid',
           'GIT_COMMITTER_NAME': 'loop-exp', 'GIT_COMMITTER_EMAIL': 'loop-exp@example.invalid'}

BASE_RULES = """# 쇼핑 엔진

온라인 쇼핑몰의 계산 엔진이다. 사람 없이 AI가 작업 요청을 하나씩 처리하는 루프로 개발한다.

## 작업 규칙

- 코드: `app/<모듈>.py`, Python 3 표준 라이브러리만 쓴다. 각 기능은 명세의 시그니처대로 같은 이름의 함수로 둔다.
- 테스트: `tests/test_*.py`(unittest). 실행: `python3 -m unittest discover -s tests -t .`
- 요청 하나를 처리할 때: 명세를 먼저 요청에 맞게 고치고, 코드와 테스트를 맞추고, 테스트를 모두 통과시킨다.
- 끝나면 `NOTES.md` 끝에 `## <작업 번호> <한 줄 요약>` 절을 추가하고 바꾼 규칙·기능·파일과 판단 근거를 적는다.
  다음 작업 때 관련 기록을 찾는 데 쓰인다.
- 물어볼 사람이 없다. 모호하면 가장 그럴듯한 해석으로 진행하고 `NOTES.md`에 적는다.
- 명세 위치: {where}
"""
WHERE = {
    'baseline': '`docs/`. `docs/README.md`에 입력 형식과 업무 규칙표, 모듈마다 `docs/<모듈>.md`가 있다. '
                '명세가 기준이며 코드와 항상 일치해야 한다.',
    'inspan': 'Inspan 설계 모델(`.inspan/`). 업무 규칙은 L1 `business_rule` Node(값은 `content.parameters`), 기능은 '
              'L6 `feature_specification` Node이고 기능이 기대는 규칙·기능은 `depends_on` Edge로 이어져 있다. '
              '설계를 바꾸는 방법은 아래 Inspan 블록을 따른다. `docs/README.md`에는 입력 형식과 코드 배치만 있다.',
}
NOTES = '# 작업 기록\n\n작업마다 `## <작업 번호> <한 줄 요약>` 절을 끝에 추가한다.\n'


def git(root, *args):
    subprocess.run(['git', *args], cwd=root, check=True, capture_output=True,
                   env={**os.environ, **GIT_ENV, 'GIT_CONFIG_GLOBAL': os.devnull})


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def common(root, arm):
    write(root, 'app/__init__.py', '')
    write(root, 'tests/__init__.py', '')
    write(root, 'NOTES.md', NOTES)
    write(root, 'CLAUDE.md', BASE_RULES.format(where=WHERE[arm]))
    write(root, '.gitignore', '__pycache__/\n*.pyc\n')


def mentioned_rules(text):
    return [k for k, (name, _, _) in spec.ALL_RULES.items() if name in text]


# ---------------------------------------------------------------- inspan model
def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def _approval(prepared):
    if not prepared['approvalRequirement']['required']:
        return None
    return {'status': 'approved', 'requestHash': prepared['requestHash'],
            'approvedBy': 'loop-exp setup (synthetic fixture approval, not a human decision)',
            'approvedAt': _now(), 'approvedVia': 'interactive_tty'}


def _apply(store, ops, pid, summary):
    from inspan.core.apply_engine import apply_changeset, prepare_apply
    from inspan.core.proposal_compiler import compile_proposal
    proposal = {'schemaVersion': '0.0.1', 'kind': 'modeling_proposal', 'proposalId': pid, 'status': 'ready',
                'summary': summary, 'questions': [], 'operations': ops}
    changeset, _ = compile_proposal(proposal, store)
    prepared = prepare_apply(store, changeset)
    result = apply_changeset(store, prepared, _approval(prepared))
    assert result['status'] == 'applied', (pid, result['status'])


def _nodes(store):
    out = []
    for path in sorted((store / 'model' / 'nodes').glob('*.json')):
        out.append(json.loads(path.read_text(encoding='utf-8')))
    return out


def _unit_type(unit):
    return {'원': 'money', '%': 'percent'}.get(unit, 'integer')


def seed_inspan(root, S):
    from inspan.core.project import init_project
    from inspan.ai.agent_adapter import install_adapter
    # greenfield first so the seeded specification is not queued for review, then the loop preset's additions
    init_project(root, name='쇼핑 엔진', preset='greenfield', key_scheme='hashed')
    store = root / '.inspan'
    ops = []
    for key, (name, unit, _) in spec.RULES.items():
        val = S['rules'][key]
        ops.append({'opId': f'op_rule_{key}', 'action': 'create_node', 'reason': '명세의 업무 규칙표',
                    'basis': 'source_explicit', 'sourceRefs': ['docs/README.md'], 'tempId': f'tmp:rule_{key}',
                    'node': {'layer': 'L1', 'type': 'business_rule', 'title': name,
                             'summary': f'{name}: {val:,}{unit}',
                             'content': {'description': f'{name}은 {val:,}{unit}이다.',
                                         'parameters': [{'name': key, 'value': val, 'unit': unit,
                                                         'type': _unit_type(unit)}]}}})
    for f in spec.FEATURES:
        if f.get('later'):
            continue
        text = f['doc'](S)
        sig = f'{f["name"]}({", ".join(f["sig"])})'
        ops.append({'opId': f'op_feat_{f["name"]}', 'action': 'create_node', 'reason': '모듈 명세의 기능',
                    'basis': 'source_explicit', 'sourceRefs': [f'docs/{f["module"]}.md'],
                    'tempId': f'tmp:feat_{f["name"]}',
                    'node': {'layer': 'L6', 'type': 'feature_specification', 'title': sig,
                             'summary': f'{spec.MODULE_TITLES[f["module"]]} 모듈 기능 `{f["name"]}`',
                             'content': {'description': text,
                                         'acceptanceCriteria': [f'`app/{f["module"]}.py`의 `{sig}` 함수가 위 설명대로 동작한다.']}}})
        for key in mentioned_rules(text):
            ops.append({'opId': f'op_e_{f["name"]}_{key}', 'action': 'link_nodes', 'reason': '기능 설명이 이 규칙을 쓴다',
                        'basis': 'source_explicit', 'from': f'tmp:feat_{f["name"]}', 'to': f'tmp:rule_{key}',
                        'type': 'depends_on'})
        for dep in spec.USES.get(f['name'], []):
            ops.append({'opId': f'op_e_{f["name"]}_{dep}', 'action': 'link_nodes', 'reason': '기능 설명이 이 기능의 결과를 쓴다',
                        'basis': 'source_explicit', 'from': f'tmp:feat_{f["name"]}', 'to': f'tmp:feat_{dep}',
                        'type': 'depends_on'})
    _apply(store, ops, 'prop_loopexp_spec', '쇼핑 엔진 명세(업무 규칙과 기능)')
    for step in (('draft', 'review'), ('review', 'approved')):
        tops = [{'opId': f'op_{step[1]}_{n["key"].replace("-", "_")}', 'action': 'transition_node',
                 'reason': '합의된 명세', 'basis': 'user_explicit', 'nodeId': n['id'], 'expectedRevision': n['revision'],
                 'fromLifecycle': step[0], 'toLifecycle': step[1]} for n in _nodes(store)]
        _apply(store, tops, f'prop_loopexp_{step[1]}', f'명세 {step[1]}')
    cfg = json.loads((store / 'config.json').read_text(encoding='utf-8'))
    _apply(store, [{'opId': 'op_cfg_ai', 'action': 'update_config', 'reason': '무인 AI 루프: AI가 모든 승인을 결정',
                    'basis': 'user_explicit', 'expectedRevision': cfg['revision'],
                    'changes': [{'op': 'add', 'path': '/approval/deferReview', 'value': {'maxOpen': 25, 'destructive': 'block'}},
                                {'op': 'add', 'path': '/ai/writeWait', 'value': 15},
                                {'op': 'add', 'path': '/approval/decider', 'value': 'ai'},
                                {'op': 'add', 'path': '/approval/aiScope', 'value': 'all'}]}],
           'prop_loopexp_ai', 'loop 프리셋 설정과 AI 결정 모드(범위 all)')
    install_adapter(root, 'claude', hook=True)


def readme_inspan():
    full = spec.render_docs(spec.initial_state())['docs/README.md']
    head = full.split('## 업무 규칙')[0]
    return head + ('## 명세\n\n업무 규칙과 기능 명세는 Inspan 설계 모델에 있다(`inspan list`, `inspan get <key>`, '
                   '`inspan context`). 이 문서에는 입력 형식과 코드 배치만 둔다.\n\n'
                   '## 코드 배치\n\n각 기능은 `app/<모듈>.py`의 같은 이름 함수다. 인자 이름과 순서는 명세의 시그니처를 따른다.\n')


def create(root, arm):
    root = Path(root)
    root.mkdir(parents=True)
    S = spec.initial_state()
    common(root, arm)
    git(root, 'init', '-q')
    if arm == 'baseline':
        for rel, text in spec.render_docs(S).items():
            write(root, rel, text)
    else:
        write(root, 'docs/README.md', readme_inspan())
        seed_inspan(root, S)
        gi = (root / '.gitignore').read_text(encoding='utf-8')
        if '__pycache__/' not in gi:
            write(root, '.gitignore', gi + '__pycache__/\n*.pyc\n')
    git(root, 'add', '-A')
    git(root, 'commit', '-qm', 'start')
    return root


if __name__ == '__main__':
    import sys
    print(create(sys.argv[2], sys.argv[1]))
