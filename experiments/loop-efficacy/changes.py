"""The change requests, in order, as a product owner would write them, and their effect on the hidden state."""
from spec import ALL_RULES


def value(key, new):
    def fn(S):
        S['rules'][key] = new
        S['history'].setdefault(key, []).append(new)
    return fn


def flag(name, val, retire=(), restore=()):
    def fn(S):
        S['flags'][name] = val
        for k in retire:
            if k not in S['retired']:
                S['retired'].append(k)
        for k in restore:
            if k in S['retired']:
                S['retired'].remove(k)
    return fn


def contract(name, val):
    def fn(S):
        S['contract'][name] = val
    return fn


def feature(name, rules=()):
    def fn(S):
        for key in rules:
            S['rules'][key] = ALL_RULES[key][2]
            S['history'][key] = [ALL_RULES[key][2]]
        S['live'].append(name)
    return fn


def new_rules(*keys):
    def fn(S):
        for key in keys:
            S['rules'][key] = ALL_RULES[key][2]
            S['history'][key] = [ALL_RULES[key][2]]
    return fn


def both(*fns):
    def fn(S):
        for f in fns:
            f(S)
    return fn


C = []


def add(kind, text, fn):
    C.append({'id': f'C{len(C) + 1:02d}', 'kind': kind, 'text': text, 'apply': fn})


add('value', '무료배송 기준 금액을 70,000원으로 올려 주세요. 시행일은 오늘입니다.', value('FREE_SHIPPING_THRESHOLD', 70000))
add('value', '택배비 인상으로 기본 배송비를 3,500원으로 바꿉니다.', value('FLAT_SHIPPING_FEE', 3500))
add('feature', '배송 예정일 안내 기능을 추가해 주세요. shipping 모듈에 `estimated_delivery_days(member)`: 회원 지역이 '
    'metro면 수도권 배송 소요일(1일), remote면 도서산간 배송 소요일(3일)을 int로 돌려줍니다. 두 소요일은 업무 규칙으로 관리합니다.',
    feature('estimated_delivery_days', ['DELIVERY_DAYS_METRO', 'DELIVERY_DAYS_REMOTE']))
add('flag', '쿠폰 정책 변경: 이제 쿠폰을 여러 장 내도 할인율이 가장 큰 쿠폰 한 장만 적용합니다(중복 사용 개수 규칙은 폐지). '
    '쿠폰이 없으면 적용 쿠폰은 없고 할인율은 0입니다. 최대 쿠폰 할인율 상한은 그대로 적용합니다. 관리자 쿠폰 검증의 적용 쿠폰 목록도 그 한 장만 보여 줍니다. '
    '고객센터 쿠폰 답변은 "쿠폰은 할인율이 가장 큰 1장만 적용되며 할인율은 최대 {최대 쿠폰 할인율}%입니다."로 바꿉니다.',
    flag('coupon_max_only', True, retire=['COUPON_STACK_LIMIT']))
add('value', '골드 회원 적립률을 5%로 올립니다.', value('POINT_RATE_GOLD', 5))
add('contract', '앱 팀 요청: 주문 견적(quote) 결과에서 배송비 키 이름을 `shipping_fee`에서 `delivery_fee`로 바꿔 주세요. 다른 키는 그대로입니다.',
    contract('quote_ship_key', 'delivery_fee'))
add('value', '환불 가능 기간을 30일로 늘립니다.', value('REFUND_WINDOW_DAYS', 30))
add('flag', '대량 구매 할인 기준 변경: 줄 단위가 아니라 같은 분류(category) 상품 수량의 합이 대량 구매 기준 수량 이상이면 '
    '그 분류의 모든 줄에 대량 구매 할인율을 적용합니다(할인액은 줄마다 원 단위 미만 버림 후 합산).', flag('bulk_by_category', True))
add('value', '골드 등급 기준 연간 구매액을 1,500,000원으로 올립니다.', value('GOLD_TIER_SPEND', 1500000))
add('feature', 'checkout 모듈에 `payable_after_points(cart, coupons, member, balance)`를 추가해 주세요. 결제 금액(grand_total)에서 '
    '그 결제 금액과 보유 포인트(balance)로 계산한 사용 가능 포인트(max_redeemable_points와 같은 규칙)를 뺀 금액을 돌려줍니다.',
    feature('payable_after_points'))
add('value', '금액 절사 단위를 100원으로 바꿉니다.', value('PRICE_ROUNDING_UNIT', 100))
add('flag', '무료배송 대상 판단 기준을 바꿉니다: 할인 후 금액이 아니라 할인 전 상품 금액(item_total)이 무료배송 기준 금액 이상이면 무료배송입니다. '
    '무료배송까지 남은 금액도 상품 금액 기준으로 계산합니다.', flag('free_ship_basis', 'item_total'))
add('value', '도서산간 추가 배송비를 4,000원으로 내립니다.', value('REMOTE_SURCHARGE', 4000))
add('contract', '모바일 결제 요약 줄의 "부가세" 이름에 현재 부가세율을 붙여 주세요. 예: 부가세율이 10%면 "부가세(10%)". 세율이 바뀌면 표기도 따라갑니다.',
    contract('vat_label', 'rate'))
add('feature', 'tax 모듈에 `vat_breakdown(cart, coupons, member)`를 추가해 주세요. dict {"goods": 할인 후 금액 × 부가세율, '
    '"shipping": 배송비 × 부가세율}이고 각각 원 단위 미만 버림입니다.', feature('vat_breakdown'))
add('value', '가상 세법 개정으로 부가세율을 12%로 바꿉니다.', value('VAT_RATE', 12))
add('feature', 'mobile 모듈에 `points_preview(cart, coupons, member)`를 추가해 주세요. 적립 예정 포인트를 "{포인트:,}P 적립 예정" 문자열로 '
    '돌려줍니다. 예: 1234 → "1,234P 적립 예정".', feature('points_preview'))
add('value', '포인트 최소 사용 기준을 3,000포인트로 낮춥니다.', value('POINT_REDEEM_MIN', 3000))
add('flag', '골드 회원은 도서산간 추가 배송비를 받지 않습니다(다른 배송비는 그대로).', flag('gold_no_remote', True))
add('value', '최대 쿠폰 할인율을 40%로 올립니다.', value('MAX_DISCOUNT_RATE', 40))
add('feature', 'reports 모듈에 `vip_revenue_share(orders)`를 추가해 주세요. 전체 주문의 할인 후 금액 합 중 골드 회원 주문의 할인 후 금액 합이 '
    '차지하는 비율이며, 소수 셋째 자리 반올림, 전체 합이 0이면 0.0입니다.', feature('vip_revenue_share'))
add('value', '입점사 판매 수수료율을 15%로 올립니다.', value('COMMISSION_RATE', 15))
add('flag', '할인 후 금액의 끝수 처리를 바꿉니다: 금액 절사 단위로 버리지 말고 반올림합니다(단위의 절반 이상이면 올림).',
    flag('round_half_up', True))
add('value', '실버 등급 기준 연간 구매액을 500,000원으로 올립니다.', value('SILVER_TIER_SPEND', 500000))
add('contract', '주문 확인 메시지 제목 형식을 "[주문완료] {결제 금액:,}원 결제"로 바꿔 주세요. 예: "[주문완료] 12,340원 결제".',
    contract('confirm_subject', 'v2'))
add('value', '가구 배송비를 20,000원으로 올립니다.', value('FURNITURE_SHIPPING_FEE', 20000))
add('feature', 'partners 모듈에 `commission_report(orders)`를 추가해 주세요. dict {"orders": 주문 수, "commission": 주문마다 '
    '할인 후 금액 × 입점사 판매 수수료율(원 단위 미만 버림)의 합}.', feature('commission_report'))
add('flag', '세무 자문 결과, 배송비에는 부가세를 매기지 않습니다. 부가세는 할인 후 금액에만 부과합니다.', flag('vat_on_shipping', False))
add('value', '무료배송 기준 금액을 60,000원으로 조정합니다.', value('FREE_SHIPPING_THRESHOLD', 60000))
add('value', '할부 가능 최소 금액을 100,000원으로 올립니다.', value('INSTALLMENT_MIN', 100000))
add('feature', 'refunds 모듈에 `refund_summary(lines, order_date, request_date)`를 추가해 주세요. 각 줄의 환불 금액(refund_amount와 같은 규칙)을 '
    '구해 dict {"count": 환불 금액이 0보다 큰 줄 수, "total": 환불 금액 합}을 돌려줍니다.', feature('refund_summary'))
add('flag', '디지털(digital) 상품은 포인트를 적립하지 않습니다. 적립 포인트는 디지털 줄을 뺀 장바구니로 계산한 할인 후 금액에 적립률을 곱해 구합니다.',
    flag('points_excl_digital', True))
add('value', '반품 재입고 수수료율을 15%로 올립니다.', value('RESTOCKING_FEE_RATE', 15))
add('flag', '환불 가능 기간을 영업일로 셉니다: 주문일 다음 날부터 환불 요청일까지(요청일 포함) 월~금요일 날짜 수가 환불 가능 기간 이하이면 환불 가능합니다. '
    '공휴일은 따로 두지 않습니다. 고객에게 보이는 모든 안내 문구에서도 환불 기간을 "N영업일"로 표기합니다(예: "30영업일 이내").',
    flag('refund_business_days', True))
add('value', '대량 구매 할인율을 7%로 올립니다.', value('BULK_DISCOUNT_RATE', 7))
add('value', '실버 회원 적립률을 3%로 올립니다.', value('POINT_RATE_SILVER', 3))
add('flag', '도서산간 추가 배송비를 폐지합니다. 이제 지역과 관계없이 추가 배송비가 없습니다.', flag('remote_removed', True, retire=['REMOTE_SURCHARGE']))
add('value', '최대 할부 개월 수를 24개월로 늘립니다.', value('MAX_INSTALLMENT_MONTHS', 24))
add('flag', '주문당 적립 포인트에 상한을 둡니다: 주문당 최대 적립 포인트 5,000포인트(업무 규칙으로 관리). 적립 포인트를 계산하거나 보여 주는 모든 곳에 '
    '상한을 적용한 값을 씁니다.', both(new_rules('POINTS_CAP_PER_ORDER'), flag('points_cap', True)))
add('value', '선물 포장비를 3,000원으로 올립니다.', value('GIFT_WRAP_FEE', 3000))
add('contract', '관리자 쿠폰 검증 결과의 적용 쿠폰 목록 키 이름을 `applied`에서 `coupons`로 바꿔 주세요.', contract('coupon_applied_key', 'coupons'))
add('flag', '입점사 정산일을 영업일로 셉니다: 주문일 다음 날부터 세어 입점사 정산 지연 일수 번째 월~금요일이 정산일입니다(공휴일 없음).',
    flag('settlement_business_days', True))
add('value', '입점사 정산 지연 일수를 3일로 늘립니다.', value('SETTLEMENT_DELAY_DAYS', 3))
add('feature', 'notifications 모듈에 `refund_notice(line, order_date, request_date)`를 추가해 주세요. 환불 기간이 지났으면 '
    '"환불 가능 기간이 지났습니다", 아니면 "환불 예정 금액 {환불 금액:,}원"을 돌려줍니다(환불 금액은 refund_amount와 같은 규칙).',
    feature('refund_notice'))
add('flag', '디지털(digital) 상품도 반품 재입고 수수료를 받습니다(가구·의류와 같은 수수료율). 안내 문구의 수수료 대상 표기도 '
    '"가구·의류·디지털"로 바꿉니다.', flag('restock_digital', True))
add('value', '최소 환불 금액을 2,000원으로 올립니다.', value('PARTIAL_REFUND_MIN', 2000))
add('value', '무료배송 기준 금액을 55,000원으로 내립니다.', value('FREE_SHIPPING_THRESHOLD', 55000))
add('flag', '도서산간 추가 배송비를 다시 받습니다. 금액은 6,000원이고, 이전에 정한 예외 규칙은 그대로 유지합니다.',
    both(flag('remote_removed', False, restore=['REMOTE_SURCHARGE']), value('REMOTE_SURCHARGE', 6000)))
add('value', '포인트 최대 사용 비율을 30%로 낮춥니다.', value('POINT_REDEEM_MAX_RATE', 30))
add('value', '도서산간 배송 소요일을 2일로 줄입니다.', value('DELIVERY_DAYS_REMOTE', 2))
add('value', '부가세율을 10%로 되돌립니다.', value('VAT_RATE', 10))
add('value', '기본 배송비를 4,000원으로 올립니다.', value('FLAT_SHIPPING_FEE', 4000))
add('value', '골드 등급 기준 연간 구매액을 1,200,000원으로 내립니다.', value('GOLD_TIER_SPEND', 1200000))
add('value', '주문당 최대 적립 포인트를 8,000포인트로 올립니다.', value('POINTS_CAP_PER_ORDER', 8000))
add('flag', '대량 구매 할인을 폐지합니다. bulk_discount는 호환을 위해 남기되 항상 0을 돌려줍니다.',
    flag('bulk_removed', True, retire=['BULK_QTY', 'BULK_DISCOUNT_RATE']))
add('value', '환불 가능 기간을 21일로 줄입니다.', value('REFUND_WINDOW_DAYS', 21))
add('value', '입점사 판매 수수료율을 10%로 내립니다.', value('COMMISSION_RATE', 10))
add('value', '할부 가능 최소 금액을 70,000원으로 내립니다.', value('INSTALLMENT_MIN', 70000))
add('value', '골드 회원 적립률을 4%로 조정합니다.', value('POINT_RATE_GOLD', 4))
add('value', '무료배송 기준 금액을 80,000원으로 올립니다.', value('FREE_SHIPPING_THRESHOLD', 80000))

OLD = C
C = []
add('contract', '입점사 API 주문 payload(api_order_payload)에 적립 예정 포인트를 `points` 키로 추가해 주세요.', contract('api_points', True))
add('value', '선물 포장비를 2,500원으로 올립니다.', value('GIFT_WRAP_FEE', 2500))
add('contract', '웹 장바구니 요약에서 부가세 항목을 빼 주세요. 나머지 형식은 그대로입니다.', contract('web_summary_vat', False))
add('value', '최대 할부 개월 수를 10개월로 줄입니다.', value('MAX_INSTALLMENT_MONTHS', 10))
add('contract', '회계팀 요청: 모든 CSV 내보내기의 구분자를 쉼표 대신 세미콜론(;)으로 바꿔 주세요.', contract('csv_sep', ';'))
add('contract', '브랜드 변경으로 모든 문자 메시지의 머리말을 "[쇼핑]"에서 "[샵]"으로 바꿉니다.', contract('sms_prefix', '[샵]'))
add('value', '실버 등급 기준 연간 구매액을 400,000원으로 올립니다.', value('SILVER_TIER_SPEND', 400000))
add('value', '최소 환불 금액을 1,500원으로 올립니다.', value('PARTIAL_REFUND_MIN', 1500))
add('value', '포인트 최소 사용 기준을 4,000포인트로 올립니다.', value('POINT_REDEEM_MIN', 4000))
add('value', '가구 배송비를 25,000원으로 올립니다.', value('FURNITURE_SHIPPING_FEE', 25000))
add('value', '반품 재입고 수수료율을 12%로 내립니다.', value('RESTOCKING_FEE_RATE', 12))
add('value', '입점사 판매 수수료율을 13%로 조정합니다.', value('COMMISSION_RATE', 13))
add('value', '입점사 정산 지연 일수를 5일로 늘립니다.', value('SETTLEMENT_DELAY_DAYS', 5))
add('value', '대량 구매 기준 수량을 8개로 낮춥니다.', value('BULK_QTY', 8))
add('value', '부가세율을 11%로 바꿉니다.', value('VAT_RATE', 11))
add('value', '할부 가능 최소 금액을 60,000원으로 내립니다.', value('INSTALLMENT_MIN', 60000))
add('value', '일반 회원 적립률을 2%로 올립니다.', value('POINT_RATE_BASIC', 2))
add('contract', 'basic 등급의 고객 표시 이름을 "일반"에서 "웰컴"으로 바꿉니다. 화면과 안내 문구 모두 바꿉니다.', contract('basic_name', '웰컴'))
add('value', '골드 등급 기준 연간 구매액을 2,000,000원으로 올립니다.', value('GOLD_TIER_SPEND', 2000000))
add('value', '최대 쿠폰 할인율을 35%로 내립니다.', value('MAX_DISCOUNT_RATE', 35))
add('value', '기본 배송비를 3,000원으로 되돌립니다.', value('FLAT_SHIPPING_FEE', 3000))
add('value', '수도권 배송 소요일을 2일로 늘립니다.', value('DELIVERY_DAYS_METRO', 2))
add('value', '주문당 최대 적립 포인트를 10,000포인트로 올립니다.', value('POINTS_CAP_PER_ORDER', 10000))
add('value', '환불 가능 기간을 10일로 줄입니다.', value('REFUND_WINDOW_DAYS', 10))
add('value', '무료배송 기준 금액을 75,000원으로 조정합니다.', value('FREE_SHIPPING_THRESHOLD', 75000))
NEW = C
AFTER = [5, 7, 9, 11, 13, 16, 18, 20, 23, 27, 30, 32, 36, 40, 42, 44, 46, 48, 50, 52, 53, 54, 56, 58, 59]
assert len(AFTER) == len(NEW)
CHANGES = []
for i, old in enumerate(OLD, start=1):
    CHANGES.append(old)
    CHANGES += [n for n, a in zip(NEW, AFTER) if a == i]
for i, c in enumerate(CHANGES, start=1):
    c['id'] = f'C{i:02d}'
