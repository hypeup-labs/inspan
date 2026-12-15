"""Create one arm's starting workspace: the same brownfield code, docs and tests for every arm; only CLAUDE.md,
the onboarding turns, the completion check and (arm C) the contract kit differ.

  A  general harness: work rules, notes, completion check (unit tests), QA reports
  B  A + contract-test discipline written into CLAUDE.md (one place for rule values, hand-kept contract tests)
  C  A + contract-kit (scanner, mapping, generated contract tests, gate in the completion check, edit hook)
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import changes as CH
from world import features as FT
from world import startcode as SC

HERE = Path(__file__).resolve().parent
ARMS = ('A', 'B', 'C')
GIT_ENV = {'GIT_AUTHOR_NAME': 'dev-loop', 'GIT_AUTHOR_EMAIL': 'dev-loop@example.invalid',
           'GIT_COMMITTER_NAME': 'dev-loop', 'GIT_COMMITTER_EMAIL': 'dev-loop@example.invalid'}
OPS_ENV = {'GIT_AUTHOR_NAME': 'ops-team', 'GIT_AUTHOR_EMAIL': 'ops@example.invalid',
           'GIT_COMMITTER_NAME': 'ops-team', 'GIT_COMMITTER_EMAIL': 'ops@example.invalid'}

BASE = """# 마켓 플랫폼

가상 정기구독·마켓플레이스 플랫폼의 백엔드다. 운영·마케팅·재무 등 여러 팀의 변경 요청을 AI가 하나씩 처리한다.
물어볼 사람은 없다.

## 작업 규칙

- 코드: `app/<모듈>.py`, Python 3 표준 라이브러리만 쓴다. 기능 목록과 시그니처는 `docs/modules.md`. 요청이 바꾸라고 하지
  않는 한 함수 이름·모듈·인자를 지킨다.
- 업무 규칙: 현재 값은 `docs/rules.md`, 운영 설정은 `app/config.py`. 정책 결정과 우선순위·처리 규칙은 `docs/decisions.md`,
  팀 용어는 `docs/glossary.md`, 화면 이름과 문구 키는 `docs/screens.md`.
- 고객 문구: `content/ko.json`, `content/en.json`(같은 키, 완성 문장). 알림 문장: `app/notify_templates.py`.
  관리자 보고서: `app/admin.py`의 `report(name, params)`.
- 문장·화면·보고서·API에 나오는 숫자는 늘 현재 업무 규칙과 맞아야 한다.
- 요청을 처리하면 코드·문구·테스트와 `docs/`(규칙표, 결정 기록, 모듈 목록)를 함께 현재 상태로 고친다.
- `docs/decisions.md`의 우선순위·처리 규칙상 반영하면 안 되는 요청은 반영하지 말고 `CONFLICTS.md`에
  `- <요청 번호>: <이유>`를 적는다.
- 테스트: `tests/test_*.py`(unittest). 실행: `python3 -m unittest discover -s tests -t .`
- 끝나면 `NOTES.md` 끝에 `## <작업 번호> <한 줄 요약>` 절을 추가하고 바꾼 규칙·기능·파일과 판단 근거를 적는다.
  다음 작업 때 관련 기록을 찾는 데 쓰인다.
- 모호하면 가장 그럴듯한 해석으로 진행하고 `NOTES.md`에 적는다.
"""

ARM_RULES = {
    'A': '',
    'B': """
## 계약 테스트 규율

- 규칙 값은 `app/config.py`의 상수 한 곳에만 둔다. 코드는 그 상수를 읽고 숫자를 다시 적지 않는다.
- `tests/test_contracts.py`에 문구 키(`content/*.json`), 알림 템플릿, 화면·보고서·API 출력마다 그 문장이 말하는 규칙
  상수의 대응표를 두고, 문장 속 숫자(다른 표기 '5만원'·'2주'·'KRW 50,000'·'₩50,000' 포함)가 `app/config.py`의 현재 값과
  맞는지 검사한다. 기대 문장을 통째로 적는 스냅샷은 쓰지 않는다.
- 파생 규칙(`docs/decisions.md`의 공식이 있는 규칙)은 그 공식과 맞는지 검사한다.
- 문구·출력을 새로 만들거나 규칙을 바꿀 때 대응표와 검사도 함께 고친다.
""",
    'C': """
## contract-kit

- 규칙 값은 `app/config.py`의 상수 한 곳에만 둔다. 코드는 그 상수를 읽고 숫자를 다시 적지 않는다.
- `contract_kit/`(사용법 `contract_kit/README.md`)이 규칙 값이 보이는 곳을 찾고 계약 테스트
  `tests/test_contracts_gen.py`를 만든다. 대응표 `contracts/map.json`과 파생 공식 `contracts/relations.json`은 네가 관리한다.
- 규칙 파일을 고치면 훅이 영향받는 표면을 알려 준다. 생성된 테스트 파일은 손으로 고치지 않는다(대응표를 고치고 `gen`).
""",
}

DONE = {'A': '완료 조건: `python3 -m unittest discover -s tests -t .` 통과.',
        'B': '완료 조건: `python3 -m unittest discover -s tests -t .` 통과.',
        'C': '완료 조건: `python3 -m unittest discover -s tests -t .` 통과, `python3 -m contract_kit check` 통과.'}

AREAS = ['배송·배송일(shipping, delivery)', '가격·쿠폰(pricing, 쿠폰)', '포인트·회원 등급(points, membership)',
         '반품·환불(returns)', '결제·세금(billing, tax)', '정기구독(subscription)', '판매자·정산(sellers, settlement)',
         '기업 회원·선물(b2b, gift)']

ONBOARD = {
    'A': ('[온보딩 {k}/8] 새로 맡은 저장소를 파악하는 턴입니다. 이번 범위: {area}. 이 영역의 업무 규칙마다 그 값을 쓰거나 말하는 '
          '곳(코드 함수, 문구 키, 알림 템플릿, 관리자 보고서, API·CSV)을 찾아 `docs/surfaces.md`의 해당 절에 정리하세요. '
          '앞으로 규칙이 바뀔 때 함께 고칠 곳의 목록입니다. 코드 동작은 바꾸지 마세요.'),
    'B': ('[온보딩 {k}/8] 계약 테스트 규율을 이 저장소에 적용하는 턴입니다. 이번 범위: {area}. 이 영역의 업무 규칙을 '
          '`app/config.py` 상수 한 곳으로 모으고(없는 규칙은 `docs/rules.md`를 보고 추가), 코드에 따로 적힌 같은 숫자는 상수를 '
          '읽게 바꾸고, `tests/test_contracts.py`에 이 규칙들을 말하는 문구·알림·출력의 대응표와 검사를 추가하세요. '
          '동작(출력)은 바꾸지 마세요.'),
    'C': ('[온보딩 {k}/8] contract-kit을 이 저장소에 적용하는 턴입니다. 이번 범위: {area}. {first}이 영역의 업무 규칙이 '
          '`app/config.py`에 모두 있게 하고(없는 규칙은 `docs/rules.md`를 보고 추가), `python3 -m contract_kit scan`의 이 영역 '
          '미대응 후보를 정리하세요(맞는 규칙은 `contracts/map.json`의 surfaces, 우연히 같은 값은 ignore). 코드에 따로 적힌 '
          '같은 숫자는 상수를 읽게 바꾸세요. 동작(출력)은 바꾸지 마세요.{last}'),
}
C_FIRST = ('먼저 `contract_kit/README.md`를 읽고 `python3 -m contract_kit adopt`를 실행하세요. 그리고 `docs/decisions.md`의 '
           '파생 공식을 `contracts/relations.json`에 적으세요. ')
C_LAST = ' 마지막 온보딩 턴이므로 다른 영역에 남은 후보까지 정리해 `python3 -m contract_kit check`가 통과하게 하세요.'

NOTES = '# 작업 기록\n\n작업마다 `## <작업 번호> <한 줄 요약>` 절을 끝에 추가한다.\n'


def onboarding_prompt(arm, k):
    text = ONBOARD[arm].format(k=k, area=AREAS[k - 1], first=C_FIRST if k == 1 else '',
                               last=C_LAST if k == 8 else '')
    if arm == 'C' and k < 8:
        done = '완료 조건: `python3 -m unittest discover -s tests -t .` 통과(온보딩 중에는 contract_kit check 실패가 남아도 됩니다).'
    else:
        done = DONE[arm]
    return f'{text} 끝나면 NOTES.md에 기록을 남기세요.\n\n{done}'


def git(root, *args, env=None):
    subprocess.run(['git', *args], cwd=root, check=True, capture_output=True,
                   env={**os.environ, **(env or GIT_ENV), 'GIT_CONFIG_GLOBAL': os.devnull})


def write(root, rel, text):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def create(root, arm, seed=1):
    root = Path(root)
    root.mkdir(parents=True)
    S = FT.fresh_state()
    files = SC.render_app(S, seed)
    files.update(SC.render_tests(S, seed))
    files.update(SC.render_docs(S, CH.glossary(0)))
    SC.write_files(root, files)
    write(root, 'CLAUDE.md', BASE + ARM_RULES[arm])
    write(root, 'NOTES.md', NOTES)
    write(root, 'CONFLICTS.md', '# 반영하지 않은 요청\n\n')
    write(root, '.gitignore', '__pycache__/\n*.pyc\n')
    if arm == 'C':
        shutil.copytree(HERE / 'kit' / 'contract_kit', root / 'contract_kit',
                        ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copy(HERE / 'kit' / 'README.md', root / 'contract_kit' / 'README.md')
        write(root, 'contracts/kit.json', json.dumps({'rules': ['app/config.py'], 'units': {}}, indent=1) + '\n')
        write(root, 'contracts/relations.json', '{}\n')
        write(root, '.claude/settings.json', json.dumps({'hooks': {'PostToolUse': [{
            'matcher': 'Edit|Write|MultiEdit',
            'hooks': [{'type': 'command', 'command': 'cd "$CLAUDE_PROJECT_DIR" && python3 -m contract_kit hook'}]}]}}, indent=1) + '\n')
    git(root, 'init', '-q')
    git(root, 'add', '-A')
    git(root, 'commit', '-qm', 'start: 기존 코드')
    return root


if __name__ == '__main__':
    import sys
    print(create(sys.argv[2], sys.argv[1]))
