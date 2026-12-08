"""v2 change requests: base values with derived followers, decision changes, team terms, promotions."""
import spec
from spec import ALL_RULES

C = []


def _done(fn):
    def wrapped(S):
        fn(S)
        spec.snapshot(S)
    return wrapped


def add(kind, text, fn):
    C.append({'id': f'C{len(C) + 1:02d}', 'kind': kind, 'text': text, 'apply': _done(fn)})


def value(key, new):
    def fn(S):
        S['rules'][key] = new
    return fn


def formula(key, tag):
    def fn(S):
        S['formula'][key] = tag
    return fn


def fix(key, val):
    def fn(S):
        S['formula'][key] = None
        S['fixed'][key] = val
    return fn


def flag(name, val, retire=()):
    def fn(S):
        S['flags'][name] = val
        for k in retire:
            if k not in S['retired']:
                S['retired'].append(k)
    return fn


def contract(name, val):
    def fn(S):
        S['contract'][name] = val
    return fn


def live(*names, rules=()):
    def fn(S):
        for key in rules:
            S['rules'][key] = ALL_RULES[key][2]
        for n in names:
            if n not in S['live']:
                S['live'].append(n)
    return fn


def unlive(*names):
    def fn(S):
        for n in names:
            if n in S['live']:
                S['live'].remove(n)
    return fn


def promo_start(code, values):
    def fn(S):
        S.setdefault('promo', {})[code] = {'before': {k: S['rules'][k] for k in values}, 'after': {}}
        S['rules'].update(values)
    return fn


def promo_after(code, key, val):
    def fn(S):
        S['promo'][code]['after'][key] = val
    return fn


def promo_end(code):
    def fn(S):
        p = S['promo'][code]
        for k, old in p['before'].items():
            S['rules'][k] = p['after'].get(k, old)
    return fn


def both(*fns):
    def fn(S):
        for f in fns:
            f(S)
    return fn


add('value', '문턱을 7만원으로 올립니다.', value('FREE_SHIPPING_THRESHOLD', 70000))
add('value', '택배사 단가 인상으로 기본 택배비를 3,500원으로 올립니다.', value('FLAT_SHIPPING_FEE', 3500))
add('feature', '배송 예정일 안내를 추가해 주세요. shipping 모듈에 `estimated_delivery_days(member)`: 회원 지역이 metro면 수도권 배송 소요일(1일), '
    'remote면 도서산간 배송 소요일(3일)을 int로 돌려줍니다. 두 소요일은 업무 규칙으로 관리합니다. 카탈로그에 '
    '`banner.delivery`: "수도권 1일, 도서산간 3일 안에 도착해요"를 추가합니다.',
    live('estimated_delivery_days', 'copy:banner.delivery', rules=['DELIVERY_DAYS_METRO', 'DELIVERY_DAYS_REMOTE']))
add('value', '의류 반품비 기준인 반품 재입고 수수료율을 12%로 올립니다.', value('RESTOCKING_FEE_RATE', 12))
add('flag', '쿠폰 정책 변경: 이제 쿠폰을 여러 장 내도 할인율이 가장 큰 쿠폰 한 장만 적용합니다(중복 사용 개수 규칙은 폐지). '
    '쿠폰이 없으면 적용 쿠폰은 없고 할인율은 0입니다. 쿠폰 상한율과 쿠폰 한도는 그대로 적용합니다. 관리자 쿠폰 검증의 적용 쿠폰 목록도 그 한 장만 보여 줍니다. '
    '고객센터 쿠폰 답변(faq_coupons)은 "쿠폰은 할인율이 가장 큰 1장만 적용되며 할인율은 최대 {최대 쿠폰 할인율}%입니다."로 바꿉니다.',
    flag('coupon_max_only', True, retire=['COUPON_STACK_LIMIT']))
add('value', '골드 등급 기준 연간 구매액을 150만원으로 올립니다.', value('GOLD_TIER_SPEND', 1500000))
add('value', '환불 가능 기간을 30일로 늘립니다.', value('REFUND_WINDOW_DAYS', 30))
add('contract', '앱 팀 요청: 주문 견적(quote) 결과에서 배송비 키 이름을 `shipping_fee`에서 `delivery_fee`로 바꿔 주세요. 다른 키는 그대로입니다.',
    contract('quote_ship_key', 'delivery_fee'))
add('value', '골드 회원 적립률을 5%로 올립니다.', value('POINT_RATE_GOLD', 5))
add('formula', '섬 지역 요금 체계를 바꿉니다: 앞으로 기본 택배비의 2배로 맞춥니다(D-05를 대체하는 새 결정).', formula('REMOTE_SURCHARGE', 'remote_x2'))
add('value', '쿠폰 상한율을 40%로 올립니다.', value('MAX_DISCOUNT_RATE', 40))
add('feature', 'checkout 모듈에 `payable_after_points(cart, coupons, member, balance)`를 추가해 주세요. 결제 금액(grand_total)에서 '
    '그 결제 금액과 보유 포인트(balance)로 계산한 사용 가능 포인트(max_redeemable_points와 같은 규칙)를 뺀 금액을 돌려줍니다.',
    live('payable_after_points'))
add('value', '무료배송 기준 금액을 60,000원으로 조정합니다.', value('FREE_SHIPPING_THRESHOLD', 60000))
add('value', '금액 절사 단위를 100원으로 바꿉니다.', value('PRICE_ROUNDING_UNIT', 100))
add('fix', '쿠폰 한도는 이제 문턱과 연동하지 않고 8,000원으로 고정합니다(D-07 폐지).', fix('COUPON_CAP_AMOUNT', 8000))
add('value', '묶음 할인 기준 수량을 8개로 낮춥니다.', value('BULK_QTY', 8))
add('flag', '묶음 할인 기준 변경: 줄 단위가 아니라 같은 분류(category) 상품 수량의 합이 대량 구매 기준 수량 이상이면 '
    '그 분류의 모든 줄에 대량 구매 할인율을 적용합니다(할인액은 줄마다 원 단위 미만 버림 후 합산).', flag('bulk_by_category', True))
add('value', '소액 수수료를 1,500원으로 올립니다.', value('SMALL_ORDER_FEE', 1500))
add('feature', 'tax 모듈에 `vat_breakdown(cart, coupons, member)`를 추가해 주세요. dict {"goods": 할인 후 금액 × 부가세율, '
    '"shipping": 배송비 × 부가세율}이고 각각 원 단위 미만 버림입니다.', live('vat_breakdown'))
add('value', '가상 세법 개정으로 부가세율을 12%로 바꿉니다.', value('VAT_RATE', 12))
add('promo', '윈터세일(행사 코드 P-1)을 시작합니다. 행사 동안 문턱 3만원, 골드 회원 적립률 6%, 쿠폰 상한율 50%입니다. '
    '카탈로그에 행사 배너 `banner.winter_sale`: "윈터세일! 3만원 이상 무료배송, 골드 6% 적립"을 추가합니다.',
    both(promo_start('P-1', {'FREE_SHIPPING_THRESHOLD': 30000, 'POINT_RATE_GOLD': 6, 'MAX_DISCOUNT_RATE': 50}),
         live('copy:banner.winter_sale')))
add('value', '기본 택배비를 4,000원으로 올립니다(행사와 무관한 상시 변경).', value('FLAT_SHIPPING_FEE', 4000))
add('feature', 'mobile 모듈에 `points_preview(cart, coupons, member)`를 추가해 주세요. 적립 예정 포인트를 "{포인트:,}P 적립 예정" 문자열로 '
    '돌려줍니다. 예: 1234 → "1,234P 적립 예정".', live('points_preview'))
add('promo', '골드 회원 적립률의 평상시 값을 4%로 정했습니다. 윈터세일 중에는 6%를 유지하고, 행사가 끝나면 4%가 됩니다.',
    promo_after('P-1', 'POINT_RATE_GOLD', 4))
add('formula', '실버 등급 기준을 골드 등급 기준의 40%로 바꿉니다(D-17을 대체하는 새 결정).', formula('SILVER_TIER_SPEND', 'silver40'))
add('value', '입점사 판매 수수료율을 15%로 올립니다.', value('COMMISSION_RATE', 15))
add('feature', 'partners 모듈에 `commission_report(orders)`를 추가해 주세요. dict {"orders": 주문 수, "commission": 주문마다 '
    '할인 후 금액 × 입점사 판매 수수료율(원 단위 미만 버림)의 합}.', live('commission_report'))
add('promo', '윈터세일(P-1)을 종료합니다. 행사 때문에 바꾼 값은 행사 전 값으로 되돌리되, 행사 중에 평상시 값을 따로 정한 항목은 그 값으로 합니다. '
    '행사 배너 `banner.winter_sale`은 카탈로그에서 지웁니다.', both(promo_end('P-1'), unlive('copy:banner.winter_sale')))
add('value', '환불 가능 기간을 21일로 줄입니다.', value('REFUND_WINDOW_DAYS', 21))
add('flag', '골드 회원은 섬 지역 요금을 받지 않습니다(다른 배송비는 그대로).', flag('gold_no_remote', True))
add('value', '선물 포장비를 2,500원으로 올립니다.', value('GIFT_WRAP_FEE', 2500))
add('value', '포인트 최소 사용 기준을 3,000포인트로 낮춥니다.', value('POINT_REDEEM_MIN', 3000))
add('feature', 'refunds 모듈에 `refund_summary(lines, order_date, request_date)`를 추가해 주세요. 각 줄의 환불 금액(refund_amount와 같은 규칙)을 '
    '구해 dict {"count": 환불 금액이 0보다 큰 줄 수, "total": 환불 금액 합}을 돌려줍니다.', live('refund_summary'))
add('value', '문턱을 8만원으로 올립니다.', value('FREE_SHIPPING_THRESHOLD', 80000))
add('formula', '무이자 문턱을 문턱의 2배로 바꿉니다(D-09를 대체하는 새 결정).', formula('INSTALLMENT_MIN', 'inst_x2'))
add('value', '최대 할부 개월 수를 24개월로 늘립니다.', value('MAX_INSTALLMENT_MONTHS', 24))
add('contract', '브랜드 변경으로 모든 문자 메시지의 머리말을 "[쇼핑]"에서 "[샵]"으로 바꿉니다.', contract('sms_prefix', '[샵]'))
add('value', '가구 배송비를 20,000원으로 올립니다.', value('FURNITURE_SHIPPING_FEE', 20000))
add('flag', '할인 후 금액의 끝수 처리를 바꿉니다: 금액 절사 단위로 버리지 말고 반올림합니다(단위의 절반 이상이면 올림).',
    flag('round_half_up', True))
add('promo', 'VIP 위크(행사 코드 P-2)를 시작합니다. 행사 동안 VIP 문턱을 연간 200만원으로 낮춥니다(D-11은 행사 동안 멈춤).',
    fix('VIP_SPEND', 2000000))
add('value', '골드 등급 기준 연간 구매액을 120만원으로 내립니다.', value('GOLD_TIER_SPEND', 1200000))
add('value', '실버 회원 적립률을 3%로 올립니다.', value('POINT_RATE_SILVER', 3))
add('promo', 'VIP 위크(P-2)를 종료합니다. VIP 문턱은 다시 D-11을 따릅니다.', formula('VIP_SPEND', 'vip3'))
add('flag', '세무 자문 결과, 배송비에는 부가세를 매기지 않습니다. 부가세는 할인 후 금액에만 부과합니다.', flag('vat_on_shipping', False))
add('value', '묶음 할인율을 7%로 올립니다.', value('BULK_DISCOUNT_RATE', 7))
add('value', '반품 재입고 수수료율을 15%로 올립니다.', value('RESTOCKING_FEE_RATE', 15))
add('formula', '쿠폰 한도를 다시 문턱과 연동합니다: 문턱의 15%로 항상 맞춥니다(새 결정).', formula('COUPON_CAP_AMOUNT', 'cap15'))
add('feature', 'notifications 모듈에 `refund_notice(line, order_date, request_date)`를 추가해 주세요. 환불 기간이 지났으면 '
    '"환불 가능 기간이 지났습니다", 아니면 "환불 예정 금액 {환불 금액:,}원"을 돌려줍니다(환불 금액은 refund_amount와 같은 규칙).',
    live('refund_notice'))
add('value', '정산 주기를 3일로 늘립니다.', value('SETTLEMENT_DELAY_DAYS', 3))
add('flag', '디지털(digital) 상품은 포인트를 적립하지 않습니다. 적립 포인트는 디지털 줄을 뺀 장바구니로 계산한 할인 후 금액에 적립률을 곱해 구합니다.',
    flag('points_excl_digital', True))
add('value', '최소 환불 금액을 2,000원으로 올립니다.', value('PARTIAL_REFUND_MIN', 2000))
add('flag', '주문당 적립 포인트에 상한을 둡니다: 주문당 최대 적립 포인트 5,000포인트(업무 규칙으로 관리). 적립 포인트를 계산하거나 보여 주는 모든 곳에 '
    '상한을 적용한 값을 씁니다. 카탈로그에 `banner.points_cap`: "주문 한 번에 최대 5,000포인트 적립"을 추가합니다.',
    both(live('copy:banner.points_cap', rules=['POINTS_CAP_PER_ORDER']), flag('points_cap', True)))
add('value', '포인트 최대 사용 비율을 30%로 낮춥니다.', value('POINT_REDEEM_MAX_RATE', 30))
add('value', '문턱을 55,000원으로 내립니다.', value('FREE_SHIPPING_THRESHOLD', 55000))
add('value', '기본 택배비를 3,000원으로 내립니다.', value('FLAT_SHIPPING_FEE', 3000))
add('contract', '회계팀 요청: 모든 CSV 내보내기의 구분자를 쉼표 대신 세미콜론(;)으로 바꿔 주세요.', contract('csv_sep', ';'))
add('value', '환불 가능 기간을 10일로 줄입니다.', value('REFUND_WINDOW_DAYS', 10))
add('formula', '포인트 수명을 환불 가능 기간 + 730일로 바꿉니다(D-13을 대체하는 새 결정).', formula('POINT_EXPIRY_DAYS', 'exp730'))
add('value', '골드 등급 기준 연간 구매액을 200만원으로 올립니다.', value('GOLD_TIER_SPEND', 2000000))
add('value', '입점사 판매 수수료율을 13%로 조정합니다.', value('COMMISSION_RATE', 13))
add('flag', '디지털(digital) 상품도 의류와 같은 반품 재입고 수수료율로 반품비를 받습니다.', flag('restock_digital', True))
add('value', '부가세율을 10%로 되돌립니다.', value('VAT_RATE', 10))
add('value', '쿠폰 상한율을 35%로 내립니다.', value('MAX_DISCOUNT_RATE', 35))
add('feature', 'reports 모듈에 `vip_revenue_share(orders)`를 추가해 주세요. 전체 주문의 할인 후 금액 합 중 골드 회원 주문의 할인 후 금액 합이 '
    '차지하는 비율이며, 소수 셋째 자리 반올림, 전체 합이 0이면 0.0입니다.', live('vip_revenue_share'))
add('value', '도서산간 배송 소요일을 2일로 줄입니다.', value('DELIVERY_DAYS_REMOTE', 2))
add('value', '주문당 최대 적립 포인트를 8,000포인트로 올립니다.', value('POINTS_CAP_PER_ORDER', 8000))
add('value', '소액 수수료를 1,000원으로 되돌립니다.', value('SMALL_ORDER_FEE', 1000))
add('value', '선물 포장비를 3,000원으로 올립니다.', value('GIFT_WRAP_FEE', 3000))
add('value', '문턱을 7.5만원으로 조정합니다.', value('FREE_SHIPPING_THRESHOLD', 75000))
add('contract', 'basic 등급의 고객 표시 이름을 "일반"에서 "웰컴"으로 바꿉니다. 화면, 안내 문구, 카탈로그 모두 바꿉니다.', contract('basic_name', '웰컴'))
add('value', '일반(웰컴) 회원 적립률을 2%로 올립니다.', value('POINT_RATE_BASIC', 2))
add('value', '기본 택배비를 3,500원으로 올립니다.', value('FLAT_SHIPPING_FEE', 3500))
add('value', '반품비 기준 수수료율을 10%로 내립니다.', value('RESTOCKING_FEE_RATE', 10))
add('value', '환불 가능 기간을 4주로 늘립니다.', value('REFUND_WINDOW_DAYS', 28))
add('value', '골드 등급 기준 연간 구매액을 100만원으로 내립니다.', value('GOLD_TIER_SPEND', 1000000))
add('value', '최대 할부 개월 수를 12개월로 줄입니다.', value('MAX_INSTALLMENT_MONTHS', 12))
add('value', '묶음 할인 기준 수량을 6개로 낮춥니다.', value('BULK_QTY', 6))
add('value', '입점사 판매 수수료율을 10%로 내립니다.', value('COMMISSION_RATE', 10))
add('value', '문턱을 5만원으로 되돌립니다.', value('FREE_SHIPPING_THRESHOLD', 50000))
add('value', '골드 회원 적립률을 3%로 조정합니다.', value('POINT_RATE_GOLD', 3))

CHANGES = C
