# inspan 사용/미사용 루프 실험 2차 (더 어려운 명세)

1차(`../loop-efficacy`)는 규칙 값이 이름과 함께 그대로 적혀 grep으로 다 찾을 수 있었고, 기준 조건이 사실상 만점이었다.
2차는 실제 프로젝트에서 놓치기 쉬운 의존을 넣는다.

- 문구 카탈로그 50개(`content/ko.json`, 완성 문장, 자리표시자 금지): 규칙 값을 `5만원`, `7.5만원`, `5천원`, `2주`, `0.12`처럼 다른 표기로 담는다.
- 파생 규칙 8개: 쿠폰 1회 한도 = 무료배송 기준의 10% 같은 관계가 결정 기록(`decisions.md`)에만 있고, 규칙표와 기능 문서에는 값만 있다.
- 팀 용어(`glossary.md`): 요청이 "문턱", "섬 지역 요금", "반품비"처럼 용어로 온다.
- 결정 교체(파생 공식 변경·고정·복원), 행사 2건(시작·행사 중 평상시 값 결정·종료 시 부분 되돌리기).
- 76기능 + 문구 50개(+변경으로 8기능, 문구 3개), 변경 80건. 변경 1건이 평균 18항목, 문턱 변경은 57항목에 번진다.
- inspan 조건은 설계 모델을 시드하지 않는다. 에이전트가 모듈을 만들 때 명세를 직접 모델로 옮긴다.
- contract 조건(선택): 기준 조건에 가벼운 규율만 더한다. 규칙 값은 `app/rules.py` 한 곳, 문구·출력과 규칙 상수의 대응표를 `tests/test_contracts.py` 계약 테스트로 검사한다. 설계 모델은 없다.

```bash
experiments/loop-efficacy-v2/start.sh ~/inspan-loop-exp-v2
# 한 조건만, 모델 지정: run.py --arm baseline|inspan|contract --exp <폴더> --model claude-haiku-5-5 --inspan-bin <venv>/bin
~/inspan-loop-exp-v2/.venv/bin/python experiments/loop-efficacy-v2/report.py ~/inspan-loop-exp-v2
```
