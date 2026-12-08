# inspan 사용/미사용 루프 실험 (실제 Claude Code)

같은 가상 쇼핑 엔진을 두 작업 공간에서 Claude Code 무인 루프로 만들고 고친다. 차이는 inspan 하나다.

- 명세: 73기능, 25업무 규칙, 17모듈(`spec.py`). 변경 요청 85건(`changes.py`)이 8기능과 3규칙을 더한다.
  규칙 값이 로직·화면 문구·알림·FAQ·API·CSV에 흩어져 있어 변경 1건이 평균 11기능에 번진다.
- 두 조건 공통: 같은 프롬프트, 같은 작업 규칙(`CLAUDE.md`), 매 턴 `NOTES.md`에서 BM25로 찾은 과거 기록 4개(RAG),
  완료 검사(unittest) 실패 시 최대 2번 재시도, 6턴마다 QA 결함 보고 2건, 변경이 끝나면 숨은 통과율 95%까지 QA 보고(최대 12턴).
- baseline: 명세는 `docs/*.md`.
- inspan: 같은 명세 문장을 설계 모델(L1 규칙 Node, L6 기능 Node, `depends_on` Edge)로 둔다. loop 프리셋 설정,
  AI 결정 모드(범위 all), Claude adapter와 hook. 완료 검사에 `inspan open-items --fail-on loop`가 더해진다.
- 숨은 측정(에이전트에게 보이지 않음): 턴마다 전 기능 정답 검사(기능당 약 45개 입력), 명세 문장의 옛 값 잔존, 비용·토큰·시간.

```bash
experiments/loop-efficacy/start.sh ~/inspan-loop-exp      # 두 조건 병렬 시작(재실행하면 이어서)
tail -f ~/inspan-loop-exp/{baseline,inspan}.log
~/inspan-loop-exp/.venv/bin/python experiments/loop-efficacy/report.py ~/inspan-loop-exp --out ~/inspan-loop-exp/summary.json
```

`run.py --stub perfect|lazy`는 AI 없이 채점기를 검증한다(정답 에이전트는 전 턴 81/81).
