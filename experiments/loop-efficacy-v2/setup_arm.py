"""v2: create one arm's starting workspace. Both arms start from the same docs/ (rules, module documents, decision
log, glossary, copy catalog). In the inspan arm the agent itself moves each module's specification into the
design model before building it (no seeded model); loop preset settings, AI decides (scope all), Claude adapter
and hooks are set up as in v1.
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
- 고객 문구: `content/ko.json`(키 → 완성 문장). 문장 속 숫자는 늘 현재 업무 규칙과 맞아야 한다.
- 테스트: `tests/test_*.py`(unittest). 실행: `python3 -m unittest discover -s tests -t .`
- 요청 하나를 처리할 때: 명세를 먼저 요청에 맞게 고치고, 코드와 테스트를 맞추고, 테스트를 모두 통과시킨다.
- 끝나면 `NOTES.md` 끝에 `## <작업 번호> <한 줄 요약>` 절을 추가하고 바꾼 규칙·기능·파일과 판단 근거를 적는다.
  다음 작업 때 관련 기록을 찾는 데 쓰인다.
- 물어볼 사람이 없다. 모호하면 가장 그럴듯한 해석으로 진행하고 `NOTES.md`에 적는다.
- 명세 위치: {where}
"""
WHERE = {
    'baseline': '`docs/`. `README.md`(입력 형식, 업무 규칙표, 표기 규칙), 모듈마다 `<모듈>.md`, `decisions.md`(정책 결정 기록), '
                '`glossary.md`(팀 용어), `content.md`(문구 카탈로그). 명세가 기준이며 코드·문구와 항상 일치해야 한다.',
    'inspan': 'Inspan 설계 모델(`.inspan/`)이 기준이다. 처음 받은 명세 원본은 `docs/`에 있다(`README.md` 입력 형식·업무 규칙표·표기 규칙, '
              '모듈마다 `<모듈>.md`, `decisions.md` 정책 결정 기록, `glossary.md` 팀 용어, `content.md` 문구 카탈로그). '
              '모듈을 만들 때는 그 모듈의 명세(쓰는 규칙·결정·용어·문구 포함)를 먼저 설계 모델로 옮긴 뒤 구현한다. '
              '설계를 바꾸는 방법은 아래 Inspan 블록을 따른다. 모델로 옮긴 뒤에는 모델만 고치고 `docs/`는 받은 원본 그대로 둔다.',
}
# The contract arm: the baseline plus a lightweight discipline (one place for rule values, contract tests that tie
# each customer sentence and notice output to the rule constants it states). No design model.
WHERE['contract'] = WHERE['baseline'] + (
    '\n- 규칙 값: `app/rules.py`의 상수 한 곳에만 두고, 코드와 문구를 만드는 곳은 그 상수를 가져다 쓴다. 숫자를 다른 곳에 다시 적지 않는다.'
    '\n- 계약 테스트: `tests/test_contracts.py`에 문구 키(`content/ko.json`)와 안내·알림·화면 출력마다 그 문장이 쓰는 규칙 상수의 '
    '대응표를 두고, 문장 속 숫자(표기 규칙의 다른 표기 \'5만원\'·\'2주\'·\'0.12\' 포함)가 `app/rules.py`의 현재 값과 맞는지 검사한다. '
    '문구나 출력을 새로 만들거나 규칙을 바꿀 때 대응표도 함께 고친다.')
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
    write(root, 'content/.keep', '')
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


def setup_inspan(root):
    from inspan.core.project import init_project
    from inspan.ai.agent_adapter import install_adapter
    # greenfield first (its config is what the loop preset extends), then the loop preset's additions and AI decides
    init_project(root, name='쇼핑 엔진', preset='greenfield', key_scheme='hashed')
    store = root / '.inspan'
    cfg = json.loads((store / 'config.json').read_text(encoding='utf-8'))
    _apply(store, [{'opId': 'op_cfg_ai', 'action': 'update_config', 'reason': '무인 AI 루프: AI가 모든 승인을 결정',
                    'basis': 'user_explicit', 'expectedRevision': cfg['revision'],
                    'changes': [{'op': 'add', 'path': '/approval/deferReview', 'value': {'maxOpen': 25, 'destructive': 'block'}},
                                {'op': 'add', 'path': '/ai/writeWait', 'value': 15},
                                {'op': 'add', 'path': '/approval/decider', 'value': 'ai'},
                                {'op': 'add', 'path': '/approval/aiScope', 'value': 'all'}]}],
           'prop_loopexp_ai', 'loop 프리셋 설정과 AI 결정 모드(범위 all)')
    install_adapter(root, 'claude', hook=True)


def create(root, arm):
    root = Path(root)
    root.mkdir(parents=True)
    S = spec.fresh_state()
    common(root, arm)
    git(root, 'init', '-q')
    for rel, text in spec.render_docs(S).items():
        write(root, rel, text)
    if arm == 'inspan':
        setup_inspan(root)
        gi = (root / '.gitignore').read_text(encoding='utf-8')
        if '__pycache__/' not in gi:
            write(root, '.gitignore', gi + '__pycache__/\n*.pyc\n')
    git(root, 'add', '-A')
    git(root, 'commit', '-qm', 'start')
    return root


if __name__ == '__main__':
    import sys
    print(create(sys.argv[2], sys.argv[1]))
