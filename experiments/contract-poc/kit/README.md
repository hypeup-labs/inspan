# contract-kit

규칙 값(예: 무료배송 기준 금액)을 말하는 모든 곳을 규칙 상수에 묶어 두는 도구다. 표준 라이브러리만 쓴다.

```bash
python3 -m contract_kit scan          # 아직 대응표로 설명되지 않는 '규칙 값이 보이는 곳'
python3 -m contract_kit adopt         # 증거가 분명한 후보를 대응표에 자동으로 넣음(나머지는 직접 결정)
python3 -m contract_kit explain RULE  # RULE을 말하는 표면과 파생 규칙
python3 -m contract_kit gen           # 대응표로 계약 테스트 생성(tests/test_contracts_gen.py)
python3 -m contract_kit check         # 게이트: 통과해야 작업 완료
```

## 파일

- `contracts/kit.json`: 규칙 파일·문구 파일 위치, 규칙 단위 덮어쓰기(`"units": {"RULE": "%"}`).
- `contracts/map.json`: 대응표. `"surfaces": {"표면 id": [{"rule": "RULE", "notation": "short"}]}`,
  `"ignore": {"표면 id": ["RULE" 또는 보이는 글자 또는 "*"]}`.
- `contracts/relations.json`: 파생 규칙 공식. `{"COUPON_CAP_AMOUNT": "FREE_SHIPPING_THRESHOLD * 10 // 100"}`.
- `contracts/baseline.json`: 게이트가 마지막으로 통과한 규칙 값(도구가 씀).

표면 id: `copy:<언어>:<키>`(content/*.json), `notify:<id>`(알림 템플릿), `code:<모듈>.<함수>`(코드 안 문자열),
`lit:<모듈>.<이름>`(코드 안 숫자). 표기 이름: won, short, en_won, en_sym, pct, dec, days, weeks, en_days, en_weeks,
hour, en_hour, months, en_months, wk, en_wk, times, tries, items, sheets, points, p, en_points.

## 게이트가 보는 것

1. 규칙 값이 보이는 곳이 모두 대응표에 있거나 ignore다.
2. 코드(`code:`, `lit:`)가 규칙 값을 리터럴로 적지 않는다. 코드는 상수를 읽는다.
3. 생성된 계약 테스트가 최신이고 통과한다. 문구·알림 템플릿이 현재 값을 말하고, 파생 규칙이 공식과 맞는다.
4. 지난 통과 뒤 바뀐 규칙은 값을 바꿔 보는 변이 검사를 한다. 상수와 대응표에 묶인 문구를 함께 바꿨을 때, 그 값을 보여 주는
   인자 없는 함수의 출력도 바뀌어야 한다(다른 규칙과 같은 표기로 보이는 값은 판단하지 않음).

규칙 파일을 고치면 훅이 바뀐 규칙이 닿는 표면을 알려 준다. 도구는 사전에 없는 표기(예: "오만 원", "보름",
"two weeks")를 찾지 못하고 그 표기로는 테스트도 만들지 못한다. 그런 문구는 직접 찾아 고치고, 필요하면 손으로 테스트를 쓴다.
