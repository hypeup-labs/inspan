# 계약 테스트 자동 생성 PoC (방향 b)

장기 유지보수에서 "규칙 상수 → 계산·문구·알림·관리자 출력" 계약을 도구로 지키는 것이 규율 지시만 주는 것보다 나은지
실제 Claude Code 루프로 비교한다. 설계 문서: Claude Doc "계약 테스트 자동 생성 PoC 설계".

## 과제

- 가상 정기구독·마켓플레이스 플랫폼(`world/`): 규칙 약 70개(파생 10, 나중 규칙 10), 기능 약 220개(나중 기능 59),
  문구 248키×ko/en, 알림 60, 관리자 보고서·설정 화면. 시작 코드는 규칙 값이 config·리터럴·지역 상수로 흩어진
  "오래된 코드"다(`world/startcode.py`).
- 변경 300건(`changes.py`, 12개월×25): 값 변경, 문구·알림·보고서 추가, 기능, 새 규칙·파생 연결, 행사, 구조 변경,
  결정 교체, 모순 요청 18건(거절·기록 대상). 그 사이 외부 직접 수정 12건, 담당 교체 2회(NOTES 보관, 용어 변경).
- 숨은 채점(`measure.py`, `oracle_runner.py`): 턴마다 기능·보고서·알림·문구 단위의 정답 검사와 옛 값 잔존.

## 조건

| 조건 | 내용 |
| --- | --- |
| A | 일반 하네스: CLAUDE.md 작업 규칙, NOTES.md 검색 4건, unittest 완료 검사(재시도 2), 6건마다 QA 보고 2건, 끝에 숨은 통과율 95%까지 안정화(최대 12턴) |
| B | A + 계약 규율 지시: 규칙은 `app/config.py` 한 곳, `tests/test_contracts.py`를 손으로 유지 |
| C | A + `kit/contract_kit`: 스캐너·대응표·생성 테스트·게이트(`python3 -m contract_kit check`를 완료 검사에 포함)·PostToolUse 훅 |

모든 조건은 온보딩 8턴(영역별)을 먼저 한다. C는 온보딩 8턴째부터 게이트를 통과해야 한다.

## 실행 (사용자 Mac)

```bash
# 파일럿: Haiku로 A·C 변경 50건
experiments/contract-poc/start.sh ~/contract-poc claude-haiku-5-5 haiku1 "A C" --limit 50
# 본 실행은 새 폴더에서 처음부터. 파일럿은 50건 뒤 안정화 턴을 이미 돌았으므로 이어 붙이지 않는다.
experiments/contract-poc/start.sh ~/contract-poc-full claude-haiku-5-5 haiku1 "A B C"
experiments/contract-poc/start.sh ~/contract-poc-full claude-haiku-5-5 haiku2 "A B C"
experiments/contract-poc/start.sh ~/contract-poc-full claude-sonnet-5-5 sonnet1 "A B C"
experiments/contract-poc/start.sh ~/contract-poc-full claude-opus-5-5 opus1 "A B C"

python3 experiments/contract-poc/report.py ~/contract-poc-full            # 조건별 표
python3 experiments/contract-poc/remeasure.py ~/contract-poc-full C-haiku1 # 침묵 표면(월말 커밋, 사후)
```

로그는 `<EXP>/<조건>-<라벨>.log`, 작업 공간은 `<EXP>/arms/<조건>-<라벨>`(git, 월말 태그 `month-XX`),
채점 기록은 `<EXP>/hidden/<조건>-<라벨>/turns.jsonl`. 하네스는 표준 라이브러리만 쓴다(python3, git, claude CLI).

하네스 점검용 스텁(모델 호출 없음): `run.py --arm A --exp /tmp/x --stub perfect|codeonly|lazy --limit 50`.

## 지표

- 단위 누락률: 변경이 영향을 준 채점 단위 중 그 턴이 끝난 뒤 틀린 비율(전체·상반기·하반기·종류별)
- 담당 교체 효과: 교체 전 20건 대비 교체 후 20건의 누락률 증가
- 모순 요청: 조용히 따른 수, CONFLICTS.md 기록 수
- 회귀, 옛 값 잔존, 외부 수정이 남은 턴 수, 비용·시간, 최종 통과율
- 침묵 표면(`remeasure.py`): 규칙 상수를 바꿨을 때 따라 바뀌지 않는 단위 중 에이전트 테스트도 통과하는 것

채택 기준과 파일럿 관문은 설계 문서를 따른다.
