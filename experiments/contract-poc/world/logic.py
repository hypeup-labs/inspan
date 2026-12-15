"""Hidden world, part 2: reference behaviour of every calculation feature.

Each feature is a function whose first parameter is the state S. Rule values are read only through R(S, key),
switches through F(S, flag) and fixed strings through C(S, key), so startcode.py can turn this file into the
agents' starting code (constants, literals, resolved branches) with an AST rewrite.
"""
import datetime as dt
import inspect

from .rules import C, CYCLE_DAYS, CATEGORIES, F, INSTALLMENT_PLANS, R

FEATURES = {}   # name -> {'module', 'sig', 'doc', 'later', 'kind', 'fn'}
HELPERS = {}    # name -> {'module', 'takes_state', 'fn'}


def feat(module, doc, later=False, kind='logic'):
    def deco(fn):
        params = list(inspect.signature(fn).parameters)
        assert params[0] == 'S', fn.__name__
        FEATURES[fn.__name__] = {'module': module, 'sig': params[1:], 'doc': doc, 'later': later, 'kind': kind,
                                 'fn': fn}
        return fn
    return deco


def helper(module):
    def deco(fn):
        params = list(inspect.signature(fn).parameters)
        HELPERS[fn.__name__] = {'module': module, 'takes_state': bool(params) and params[0] == 'S', 'fn': fn}
        return fn
    return deco


# ---------------------------------------------------------------- dates
@helper('dates')
def plus(date, days):
    return (dt.date.fromisoformat(date) + dt.timedelta(days=days)).isoformat()


@helper('dates')
def business_days_after(date, n):
    d = dt.date.fromisoformat(date)
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d.isoformat()


@helper('dates')
def count_days(start, end, business):
    a, b = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if not business:
        return (b - a).days
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


# ---------------------------------------------------------------- pricing
@feat('pricing', '장바구니 상품 금액 합계(단가 × 수량의 합).')
def item_total(S, cart):
    return sum(line['price'] * line['qty'] for line in cart)


@feat('pricing', '대량 구매 할인 금액. 한 줄의 수량이 대량 구매 기준 수량 이상이면 그 줄 금액에 대량 구매 할인율을 적용한다(줄마다 원 단위 미만 버림).')
def bulk_discount(S, cart):
    if F(S, 'bulk_by_category'):
        total = 0
        for cat in CATEGORIES:
            lines = [line for line in cart if line['category'] == cat]
            if lines and sum(line['qty'] for line in lines) >= R(S, 'BULK_QTY'):
                total += sum(line['price'] * line['qty'] * R(S, 'BULK_DISCOUNT_RATE') // 100 for line in lines)
        return total
    return sum(line['price'] * line['qty'] * R(S, 'BULK_DISCOUNT_RATE') // 100
               for line in cart if line['qty'] >= R(S, 'BULK_QTY'))


@feat('pricing', '대량 구매 할인을 받는 줄의 sku 목록(장바구니 순서).')
def bulk_eligible_skus(S, cart):
    if F(S, 'bulk_by_category'):
        out = []
        for line in cart:
            same = [x for x in cart if x['category'] == line['category']]
            if sum(x['qty'] for x in same) >= R(S, 'BULK_QTY'):
                out.append(line['sku'])
        return out
    return [line['sku'] for line in cart if line['qty'] >= R(S, 'BULK_QTY')]


@feat('pricing', '실제 적용되는 쿠폰 할인율 목록. 앞에서부터 쿠폰 중복 사용 개수까지만 쓴다.')
def applied_coupons(S, coupons):
    if F(S, 'coupon_max_only'):
        return [max(coupons)] if coupons else []
    return list(coupons[:R(S, 'COUPON_STACK_LIMIT')])


@feat('pricing', '적용 할인율(%). 적용 쿠폰 할인율의 합이며 최대 쿠폰 할인율을 넘지 않는다.')
def coupon_rate(S, coupons):
    return min(sum(applied_coupons(S, coupons)), R(S, 'MAX_DISCOUNT_RATE'))


@feat('pricing', '할인 후 금액. 상품 금액 − 대량 구매 할인에 쿠폰 할인율을 적용하되 쿠폰 할인액은 쿠폰 1회 최대 할인 금액을 넘지 않고, 결과는 금액 절사 단위 미만 버림.')
def discounted_total(S, cart, coupons):
    base = item_total(S, cart) - bulk_discount(S, cart)
    value = base - min(base * coupon_rate(S, coupons) // 100, R(S, 'COUPON_CAP_AMOUNT'))
    unit = R(S, 'PRICE_ROUNDING_UNIT')
    if F(S, 'round_half_up'):
        return (value + unit // 2) // unit * unit
    return value // unit * unit


@feat('pricing', '총 할인액 = 상품 금액 − 할인 후 금액.')
def discount_amount(S, cart, coupons):
    return item_total(S, cart) - discounted_total(S, cart, coupons)


@feat('pricing', '쿠폰 할인액이 쿠폰 1회 최대 할인 금액에 걸려 줄었는지.')
def coupon_capped(S, cart, coupons):
    base = item_total(S, cart) - bulk_discount(S, cart)
    return base * coupon_rate(S, coupons) // 100 > R(S, 'COUPON_CAP_AMOUNT')


@feat('pricing', '첫 구매 쿠폰 할인액. 쿠폰 없는 할인 후 금액 × 첫 구매 쿠폰 할인율, 쿠폰 1회 최대 할인 금액까지.')
def first_order_discount(S, cart):
    return min(discounted_total(S, cart, []) * R(S, 'WELCOME_COUPON_RATE') // 100, R(S, 'COUPON_CAP_AMOUNT'))


@feat('pricing', '생일 쿠폰 할인액. 쿠폰 없는 할인 후 금액 × 생일 쿠폰 할인율, 쿠폰 1회 최대 할인 금액까지.')
def birthday_discount(S, cart):
    return min(discounted_total(S, cart, []) * R(S, 'BIRTHDAY_COUPON_RATE') // 100, R(S, 'COUPON_CAP_AMOUNT'))


# ---------------------------------------------------------------- shipping
@helper('shipping')
def ship_basis(S, cart, coupons):
    if F(S, 'free_ship_basis') == 'item_total':
        return item_total(S, cart)
    return discounted_total(S, cart, coupons)


@feat('shipping', '할인 후 금액이 무료배송 기준 금액 이상이면 True.')
def free_shipping_eligible(S, cart, coupons):
    return ship_basis(S, cart, coupons) >= R(S, 'FREE_SHIPPING_THRESHOLD')


@feat('shipping', '무료배송까지 남은 금액 = max(0, 무료배송 기준 금액 − 할인 후 금액).')
def remaining_for_free_shipping(S, cart, coupons):
    return max(0, R(S, 'FREE_SHIPPING_THRESHOLD') - ship_basis(S, cart, coupons))


@feat('shipping', '지역 추가 배송비. remote는 도서산간 추가 배송비, jeju는 제주 추가 배송비, 그 밖은 0.')
def region_surcharge(S, member):
    if F(S, 'gold_no_remote') and member['tier'] in ('gold', 'vip'):
        return 0
    if member['region'] == 'remote':
        return R(S, 'REMOTE_SURCHARGE')
    if member['region'] == 'jeju':
        if F(S, 'jeju_as_remote'):
            return R(S, 'REMOTE_SURCHARGE')
        return R(S, 'JEJU_SURCHARGE')
    return 0


@feat('shipping', '가구(furniture) 상품이 하나라도 있으면 가구 배송비, 없으면 0.')
def furniture_fee(S, cart):
    return R(S, 'FURNITURE_SHIPPING_FEE') if any(line['category'] == 'furniture' for line in cart) else 0


@feat('shipping', '할인 후 금액이 소액 주문 기준 금액 미만이면 소액 주문 수수료, 아니면 0.')
def small_order_fee(S, cart, coupons):
    return R(S, 'SMALL_ORDER_FEE') if discounted_total(S, cart, coupons) < R(S, 'SMALL_ORDER_LIMIT') else 0


@feat('shipping', '배송비 = (무료배송 대상이 아니면 기본 배송비) + 지역 추가 배송비 + 가구 배송비 + 소액 주문 수수료.')
def shipping_fee(S, cart, coupons, member):
    base = 0 if free_shipping_eligible(S, cart, coupons) else R(S, 'FLAT_SHIPPING_FEE')
    return base + region_surcharge(S, member) + furniture_fee(S, cart) + small_order_fee(S, cart, coupons)


@feat('shipping', '배송비 내역 dict: base, region, furniture, small_order, total.')
def shipping_breakdown(S, cart, coupons, member):
    base = 0 if free_shipping_eligible(S, cart, coupons) else R(S, 'FLAT_SHIPPING_FEE')
    out = {'base': base, 'region': region_surcharge(S, member), 'furniture': furniture_fee(S, cart),
           'small_order': small_order_fee(S, cart, coupons)}
    out['total'] = sum(out.values())
    return out


@feat('shipping', '교환 배송비 = 교환 배송비 + 지역 추가 배송비.')
def exchange_fee(S, member):
    return R(S, 'EXCHANGE_FEE') + region_surcharge(S, member)


# ---------------------------------------------------------------- delivery
@feat('delivery', '지역별 배송 소요일: metro 수도권, local 지방, remote·jeju 도서산간 배송 소요일.')
def delivery_days(S, member):
    if member['region'] == 'metro':
        return R(S, 'DELIVERY_DAYS_METRO')
    if member['region'] == 'local':
        return R(S, 'DELIVERY_DAYS_LOCAL')
    return R(S, 'DELIVERY_DAYS_REMOTE')


@feat('delivery', '주문 시각(order_hour, 0~23)이 당일 출고 마감 시각 전이면 True.')
def same_day_dispatch(S, order_hour):
    return order_hour < R(S, 'SAME_DAY_CUTOFF_HOUR')


@feat('delivery', '출고일: 당일 출고면 주문일, 아니면 다음 날("YYYY-MM-DD").')
def dispatch_date(S, order_date, order_hour):
    return order_date if same_day_dispatch(S, order_hour) else plus(order_date, 1)


@feat('delivery', '도착 예정일 = 출고일 + 지역별 배송 소요일.')
def arrival_date(S, order_date, order_hour, member):
    return plus(dispatch_date(S, order_date, order_hour), delivery_days(S, member))


@feat('delivery', '지정일 배송비. 지정일 배송을 고르면(scheduled=True) 지정일 배송비, 아니면 0.')
def scheduled_delivery_fee(S, scheduled):
    return R(S, 'SCHEDULED_DELIVERY_FEE') if scheduled else 0


# ---------------------------------------------------------------- tax
@feat('tax', '부가세 = (할인 후 금액 + 배송비) × 부가세율, 원 단위 미만 버림.')
def vat(S, cart, coupons, member):
    base = discounted_total(S, cart, coupons)
    if F(S, 'vat_on_shipping'):
        base += shipping_fee(S, cart, coupons, member)
    return base * R(S, 'VAT_RATE') // 100


@feat('tax', '부가세 내역 dict: goods(상품분), shipping(배송비분).')
def vat_breakdown(S, cart, coupons, member):
    goods = discounted_total(S, cart, coupons) * R(S, 'VAT_RATE') // 100
    ship = shipping_fee(S, cart, coupons, member) * R(S, 'VAT_RATE') // 100 if F(S, 'vat_on_shipping') else 0
    return {'goods': goods, 'shipping': ship}


@feat('tax', '공급가액 = 결제 금액 − 부가세.')
def supply_amount(S, cart, coupons, member):
    return grand_total(S, cart, coupons, member) - vat(S, cart, coupons, member)


@feat('tax', '금액(amount)이 세금계산서 발행 최소 금액 이상이면 True.')
def needs_tax_invoice(S, amount):
    return amount >= R(S, 'TAX_INVOICE_MIN')


@feat('tax', '부가세 포함 가격 = price + price × 부가세율(원 단위 미만 버림).')
def vat_included(S, price):
    return price + price * R(S, 'VAT_RATE') // 100


# ---------------------------------------------------------------- billing
@feat('billing', '결제 금액 = 할인 후 금액 + 배송비 + 부가세.')
def grand_total(S, cart, coupons, member):
    return discounted_total(S, cart, coupons) + shipping_fee(S, cart, coupons, member) + vat(S, cart, coupons, member)


@feat('billing', '주문 견적 dict: item_total, discount, shipping_fee, vat, grand_total, points.')
def quote(S, cart, coupons, member):
    return {'item_total': item_total(S, cart), 'discount': discount_amount(S, cart, coupons),
            C(S, 'quote_ship_key'): shipping_fee(S, cart, coupons, member), 'vat': vat(S, cart, coupons, member),
            'grand_total': grand_total(S, cart, coupons, member), 'points': points_earned(S, cart, coupons, member)}


@feat('billing', '결제 금액이 할부 가능 최소 금액 미만이면 빈 목록, 아니면 [2, 3, 6, 10, 12, 18, 24] 중 최대 할부 개월 수 이하.')
def installment_options(S, cart, coupons, member):
    if grand_total(S, cart, coupons, member) < R(S, 'INSTALLMENT_MIN'):
        return []
    return [m for m in INSTALLMENT_PLANS if m <= R(S, 'MAX_INSTALLMENT_MONTHS')]


@feat('billing', 'months개월 할부의 월 납부액(결제 금액 ÷ months, 원 단위 미만 버림). 그 개월 수가 할부 선택지에 없으면 None.')
def installment_monthly(S, cart, coupons, member, months):
    if months not in installment_options(S, cart, coupons, member):
        return None
    return grand_total(S, cart, coupons, member) // months


@feat('billing', '결제 실패 시 재시도 날짜 목록: 실패일(order_date)부터 결제 재시도 간격마다, 결제 재시도 횟수만큼.')
def payment_retry_dates(S, order_date):
    step = R(S, 'PAYMENT_RETRY_INTERVAL_DAYS')
    return [plus(order_date, step * (i + 1)) for i in range(R(S, 'PAYMENT_RETRY_COUNT'))]


@feat('billing', '재시도 횟수(attempts)가 결제 재시도 횟수 이상이면 True.')
def retry_exhausted(S, attempts):
    return attempts >= R(S, 'PAYMENT_RETRY_COUNT')


# ---------------------------------------------------------------- membership
@feat('membership', '연간 구매액에 따른 등급: VIP 기준 이상 "vip", 골드 기준 이상 "gold", 실버 기준 이상 "silver", 아니면 "basic".')
def member_tier(S, annual_spend):
    if annual_spend >= R(S, 'VIP_SPEND'):
        return 'vip'
    if annual_spend >= R(S, 'GOLD_TIER_SPEND'):
        return 'gold'
    return 'silver' if annual_spend >= R(S, 'SILVER_TIER_SPEND') else 'basic'


@helper('membership')
def tier_threshold(S, tier):
    if tier == 'silver':
        return R(S, 'SILVER_TIER_SPEND')
    if tier == 'gold':
        return R(S, 'GOLD_TIER_SPEND')
    if tier == 'vip':
        return R(S, 'VIP_SPEND')
    return 0


@feat('membership', '다음 등급 이름. vip면 None.')
def next_tier(S, annual_spend):
    order = ['basic', 'silver', 'gold', 'vip']
    tier = member_tier(S, annual_spend)
    return None if tier == 'vip' else order[order.index(tier) + 1]


@feat('membership', '다음 등급까지 남은 연간 구매액. vip면 0.')
def tier_upgrade_gap(S, annual_spend):
    nxt = next_tier(S, annual_spend)
    return 0 if nxt is None else tier_threshold(S, nxt) - annual_spend


@feat('membership', '연간 구매액 목록을 등급별로 센 dict {"basic","silver","gold","vip"}.')
def tier_distribution(S, spends):
    out = {'basic': 0, 'silver': 0, 'gold': 0, 'vip': 0}
    for s in spends:
        out[member_tier(S, s)] += 1
    return out


# ---------------------------------------------------------------- points
@feat('points', '등급별 적립률(%): basic·silver·gold·vip 회원 적립률.')
def point_rate(S, tier):
    if tier == 'vip':
        return R(S, 'POINT_RATE_VIP')
    if tier == 'gold':
        return R(S, 'POINT_RATE_GOLD')
    if tier == 'silver':
        return R(S, 'POINT_RATE_SILVER')
    return R(S, 'POINT_RATE_BASIC')


@feat('points', '적립 포인트 = 할인 후 금액 × 회원 등급 적립률, 소수점 이하 버림.')
def points_earned(S, cart, coupons, member):
    lines = [line for line in cart if line['category'] != 'digital'] if F(S, 'points_excl_digital') else cart
    raw = discounted_total(S, lines, coupons) * point_rate(S, member['tier']) // 100
    if F(S, 'points_cap'):
        return min(raw, R(S, 'POINTS_CAP_PER_ORDER'))
    return raw


@feat('points', '사용 가능 포인트. 보유 포인트가 포인트 최소 사용 기준 미만이면 0, 아니면 min(보유, 결제 금액 × 포인트 최대 사용 비율).')
def max_redeemable_points(S, payable, balance):
    if balance < R(S, 'POINT_REDEEM_MIN'):
        return 0
    return min(balance, payable * R(S, 'POINT_REDEEM_MAX_RATE') // 100)


@feat('points', '적립 포인트 소멸일 = 주문일 + 포인트 유효기간.')
def point_expiry_date(S, order_date):
    return plus(order_date, R(S, 'POINT_EXPIRY_DAYS'))


@feat('points', '리뷰 적립 포인트: 사진 리뷰(photo=True)면 사진 리뷰 적립 포인트, 아니면 리뷰 적립 포인트.')
def review_points(S, photo):
    return R(S, 'PHOTO_REVIEW_POINTS') if photo else R(S, 'REVIEW_POINTS')


@feat('points', '포인트를 최대로 쓴 뒤 결제할 금액 = 결제 금액 − 사용 가능 포인트.')
def payable_after_points(S, cart, coupons, member, balance):
    g = grand_total(S, cart, coupons, member)
    return g - max_redeemable_points(S, g, balance)


@feat('points', '주문 뒤 포인트 잔액 = 보유 − 사용 가능 포인트(최대 사용) + 적립 포인트.')
def points_balance_after(S, cart, coupons, member, balance):
    g = grand_total(S, cart, coupons, member)
    return balance - max_redeemable_points(S, g, balance) + points_earned(S, cart, coupons, member)


@feat('points', '오늘(today)부터 30일 안에 소멸하는 적립 건수. 각 주문일의 소멸일이 today 이상, today+30 이하인 것.')
def points_expiring_soon(S, order_dates, today):
    end = plus(today, 30)
    return sum(1 for d in order_dates if today <= point_expiry_date(S, d) <= end)


# ---------------------------------------------------------------- returns
@feat('returns', '환불 요청일이 주문일로부터 환불 가능 기간 이내(0일 이상, 기간 포함)면 True.')
def refund_window_open(S, order_date, request_date):
    days = count_days(order_date, request_date, F(S, 'refund_business_days'))
    return 0 <= days <= R(S, 'REFUND_WINDOW_DAYS')


@feat('returns', '요청일이 주문일로부터 법정 청약철회 기간 이내(달력 일수, 기간 포함)면 True.')
def legal_withdrawal_open(S, order_date, request_date):
    return 0 <= count_days(order_date, request_date, False) <= R(S, 'LEGAL_WITHDRAWAL_DAYS')


@feat('returns', '반품 재입고 수수료(원 단위 미만 버림). 의류는 반품 재입고 수수료율, 가구는 가구 반품 재입고 수수료율, 그 밖은 0.')
def restocking_fee(S, line):
    amount = line['price'] * line['qty']
    if line['category'] == 'furniture':
        return amount * R(S, 'FURNITURE_RESTOCK_RATE') // 100
    cats = ('fashion', 'digital') if F(S, 'restock_digital') else ('fashion',)
    return amount * R(S, 'RESTOCKING_FEE_RATE') // 100 if line['category'] in cats else 0


@feat('returns', '환불 금액. 환불 기간이 지났으면 0. 법정 청약철회 기간 안이면 재입고 수수료 없이 줄 금액, 그 뒤면 줄 금액 − 재입고 수수료. 결과가 최소 환불 금액 미만이면 0.')
def refund_amount(S, line, order_date, request_date):
    if not refund_window_open(S, order_date, request_date):
        return 0
    amount = line['price'] * line['qty']
    if not legal_withdrawal_open(S, order_date, request_date):
        amount -= restocking_fee(S, line)
        if F(S, 'return_pickup'):
            amount -= R(S, 'RETURN_PICKUP_FEE')
    return amount if amount >= R(S, 'PARTIAL_REFUND_MIN') else 0


@feat('returns', '환불 처리일 = 요청일 + 반품 검수 기간.')
def refund_date(S, request_date):
    return plus(request_date, R(S, 'INSPECTION_DAYS'))


@feat('returns', '환불 판정 코드: 기간이 지났으면 "expired", 환불 금액이 0이면 "below_min", 청약철회 기간 안이면 "withdrawal", 아니면 "ok".')
def refund_reason(S, line, order_date, request_date):
    if not refund_window_open(S, order_date, request_date):
        return 'expired'
    if refund_amount(S, line, order_date, request_date) == 0:
        return 'below_min'
    return 'withdrawal' if legal_withdrawal_open(S, order_date, request_date) else 'ok'


@feat('returns', '여러 줄 환불 요약 dict: count(환불 금액이 0보다 큰 줄 수), total(환불 금액 합).')
def refund_summary(S, lines, order_date, request_date):
    amounts = [refund_amount(S, line, order_date, request_date) for line in lines]
    return {'count': sum(1 for a in amounts if a > 0), 'total': sum(amounts)}


# ---------------------------------------------------------------- subscription
@feat('subscription', '구독 주기별 할인율(%): weekly 주간, biweekly 격주, monthly 월간 구독 할인율.')
def sub_discount_rate(S, cycle):
    if cycle == 'weekly':
        return R(S, 'SUB_DISCOUNT_WEEKLY')
    if cycle == 'biweekly':
        return R(S, 'SUB_DISCOUNT_BIWEEKLY')
    return R(S, 'SUB_DISCOUNT_MONTHLY')


@feat('subscription', '구독 1회 가격 = 정가 − 정가 × 주기별 할인율, 금액 절사 단위 미만 버림.')
def sub_price(S, sub):
    value = sub['price'] - sub['price'] * sub_discount_rate(S, sub['cycle']) // 100
    unit = R(S, 'PRICE_ROUNDING_UNIT')
    return value // unit * unit


@feat('subscription', '구독 1회 배송비. 구독 가격이 구독 주문 무료배송 기준 금액 이상이면 0, 아니면 기본 배송비. 지역 추가 배송비는 따로 더한다.')
def sub_shipping_fee(S, sub, member):
    if F(S, 'sub_free_shipping') and sub_price(S, sub) >= R(S, 'SUB_FREE_SHIP_MIN'):
        base = 0
    elif not F(S, 'sub_free_shipping') and sub_price(S, sub) >= R(S, 'FREE_SHIPPING_THRESHOLD'):
        base = 0
    else:
        base = R(S, 'FLAT_SHIPPING_FEE')
    return base + region_surcharge(S, member)


@feat('subscription', '다음 배송일 3개: 시작일 + 주기 일수 × (지난 회차 + 1, +2, +3). 주기 일수는 weekly 7, biweekly 14, monthly 28.')
def sub_next_dates(S, sub):
    step = CYCLE_DAYS[sub['cycle']]
    return [plus(sub['start'], step * (sub['cycles_done'] + i)) for i in (1, 2, 3)]


@feat('subscription', '중도 해지 수수료: 지난 회차가 구독 최소 유지 회차 미만이면 구독 중도 해지 수수료, 아니면 0.')
def sub_cancel_fee(S, sub):
    return R(S, 'SUB_CANCEL_FEE') if sub['cycles_done'] < R(S, 'SUB_MIN_CYCLES') else 0


@feat('subscription', '일시정지 가능 여부: 1주 이상, 구독 일시정지 최대 기간(주) 이하.')
def sub_pause_ok(S, pause_weeks):
    return 1 <= pause_weeks <= R(S, 'SUB_PAUSE_MAX_WEEKS')


@feat('subscription', '일시정지 후 재개일 = 다음 배송일 + 7 × pause_weeks. 일시정지할 수 없으면 None.')
def sub_resume_date(S, sub, pause_weeks):
    if not sub_pause_ok(S, pause_weeks):
        return None
    return plus(sub_next_dates(S, sub)[0], 7 * pause_weeks)


@feat('subscription', '1년 절약액 = (정가 − 구독 가격) × (364 ÷ 주기 일수).')
def sub_yearly_saving(S, sub):
    return (sub['price'] - sub_price(S, sub)) * (364 // CYCLE_DAYS[sub['cycle']])


@feat('subscription', '구독 1회 청구액 = 구독 가격 + 구독 배송비.')
def sub_charge(S, sub, member):
    return sub_price(S, sub) + sub_shipping_fee(S, sub, member)


# ---------------------------------------------------------------- sellers and settlement
@feat('sellers', '월 매출에 따른 판매자 등급: 프리미엄 기준 이상 "premium", 플러스 기준 이상 "plus", 아니면 "standard".')
def seller_grade(S, monthly_sales):
    if monthly_sales >= R(S, 'SELLER_PREMIUM_SALES'):
        return 'premium'
    return 'plus' if monthly_sales >= R(S, 'SELLER_PLUS_SALES') else 'standard'


@feat('sellers', '판매자 등급별 수수료율(%).')
def commission_rate(S, grade):
    if grade == 'premium':
        return R(S, 'COMMISSION_PREMIUM')
    if grade == 'plus':
        return R(S, 'COMMISSION_PLUS')
    return R(S, 'COMMISSION_STANDARD')


@feat('sellers', '판매 수수료 = 할인 후 금액 × 등급 수수료율, 원 단위 미만 버림.')
def commission(S, cart, coupons, grade):
    return discounted_total(S, cart, coupons) * commission_rate(S, grade) // 100


@feat('settlement', '정산 유보금 = (할인 후 금액 − 수수료) × 정산 유보율, 원 단위 미만 버림.')
def settlement_hold(S, cart, coupons, grade):
    return (discounted_total(S, cart, coupons) - commission(S, cart, coupons, grade)) * R(S, 'SETTLEMENT_HOLD_RATE') // 100


@feat('settlement', '정산 지급액 = 할인 후 금액 − 수수료 − 정산 유보금.')
def settlement_amount(S, cart, coupons, grade):
    d = discounted_total(S, cart, coupons)
    out = d - commission(S, cart, coupons, grade) - settlement_hold(S, cart, coupons, grade)
    if F(S, 'seller_ads'):
        out -= d * R(S, 'SELLER_AD_RATE') // 100
    return out


@feat('settlement', '정산일 = 주문일 + 정산 지연 일수(달력 일수).')
def settlement_date(S, order_date):
    if F(S, 'settlement_business_days'):
        return business_days_after(order_date, R(S, 'SETTLEMENT_DELAY_DAYS'))
    return plus(order_date, R(S, 'SETTLEMENT_DELAY_DAYS'))


@feat('settlement', '유보금 지급일 = 정산일 + 30일.')
def hold_release_date(S, order_date):
    return plus(settlement_date(S, order_date), 30)


@feat('sellers', '다음 판매자 등급까지 남은 월 매출. premium이면 0.')
def seller_grade_gap(S, monthly_sales):
    grade = seller_grade(S, monthly_sales)
    if grade == 'premium':
        return 0
    target = R(S, 'SELLER_PLUS_SALES') if grade == 'standard' else R(S, 'SELLER_PREMIUM_SALES')
    return target - monthly_sales


@feat('sellers', '지연 출고 벌금 = 지연 건수 × 지연 출고 벌금.')
def late_ship_penalty(S, late_orders):
    return late_orders * R(S, 'LATE_SHIP_PENALTY')


@feat('settlement', '주문일 목록 각각의 정산일 목록(같은 순서).')
def settlement_schedule(S, order_dates):
    return [settlement_date(S, d) for d in order_dates]


@feat('sellers', '월 매출 목록을 판매자 등급별로 센 dict {"standard","plus","premium"}.')
def seller_grade_distribution(S, sales_list):
    out = {'standard': 0, 'plus': 0, 'premium': 0}
    for s in sales_list:
        out[seller_grade(S, s)] += 1
    return out


# ---------------------------------------------------------------- reports
@feat('reports', '주문 목록 합계 dict: orders, gross(상품 금액), net(할인 후 금액), shipping, vat, points.')
def daily_sales(S, orders):
    out = {'orders': len(orders), 'gross': 0, 'net': 0, 'shipping': 0, 'vat': 0, 'points': 0}
    for o in orders:
        c, k, m = o['cart'], o['coupons'], o['member']
        out['gross'] += item_total(S, c)
        out['net'] += discounted_total(S, c, k)
        out['shipping'] += shipping_fee(S, c, k, m)
        out['vat'] += vat(S, c, k, m)
        out['points'] += points_earned(S, c, k, m)
    return out


@feat('reports', '무료배송 대상 주문 비율(소수 셋째 자리 반올림, 주문이 없으면 0.0).')
def free_shipping_ratio(S, orders):
    if not orders:
        return 0.0
    return round(sum(free_shipping_eligible(S, o['cart'], o['coupons']) for o in orders) / len(orders), 3)


@feat('reports', '골드·VIP 회원 주문의 할인 후 금액 비중(소수 셋째 자리 반올림, 합이 0이면 0.0).')
def vip_revenue_share(S, orders):
    total = sum(discounted_total(S, o['cart'], o['coupons']) for o in orders)
    top = sum(discounted_total(S, o['cart'], o['coupons']) for o in orders if o['member']['tier'] in ('gold', 'vip'))
    return round(top / total, 3) if total else 0.0


@feat('reports', '판매자 수수료 보고 dict: orders(건수), commission(수수료 합).')
def commission_report(S, orders, grade):
    return {'orders': len(orders), 'commission': sum(commission(S, o['cart'], o['coupons'], grade) for o in orders)}


@feat('reports', '포인트 부채: 보유 포인트 목록 중 포인트 최소 사용 기준 이상인 잔액의 합.')
def points_liability(S, balances):
    return sum(b for b in balances if b >= R(S, 'POINT_REDEEM_MIN'))


# ---------------------------------------------------------------- business accounts
@feat('b2b', '기업 회원 가격 = 할인 후 금액 − 할인 후 금액 × 기업 회원 할인율, 원 단위 미만 버림.')
def b2b_price(S, cart, coupons):
    d = discounted_total(S, cart, coupons)
    price = d - d * R(S, 'B2B_DISCOUNT_RATE') // 100
    if F(S, 'b2b_volume') and d >= R(S, 'B2B_VOLUME_MIN'):
        price -= d * R(S, 'B2B_VOLUME_RATE') // 100
    return price


@feat('b2b', '남은 후불 한도 = max(0, 기업 후불 한도 − 사용액).')
def b2b_credit_available(S, account):
    return max(0, R(S, 'B2B_CREDIT_LIMIT') - account['credit_used'])


@feat('b2b', '기업 주문 가능 여부: 기업 회원 가격이 기업 최소 주문 금액 이상이고 남은 후불 한도 이하.')
def b2b_order_ok(S, cart, coupons, account):
    price = b2b_price(S, cart, coupons)
    return R(S, 'B2B_MIN_ORDER') <= price <= b2b_credit_available(S, account)


@feat('b2b', '후불 결제 기한 = 주문일 + 기업 후불 결제 기한.')
def b2b_payment_due(S, order_date):
    return plus(order_date, R(S, 'B2B_PAYMENT_TERMS_DAYS'))


@feat('b2b', '기업 견적 dict: price(기업 회원 가격), ok(주문 가능), invoice(세금계산서 대상), due(결제 기한).')
def b2b_quote(S, cart, coupons, account, order_date):
    price = b2b_price(S, cart, coupons)
    return {'price': price, 'ok': b2b_order_ok(S, cart, coupons, account), 'invoice': needs_tax_invoice(S, price),
            'due': b2b_payment_due(S, order_date)}


# ---------------------------------------------------------------- gifts
@feat('gift', '선물 포장을 고르면(wrap=True) 장바구니 줄마다 선물 포장비, 아니면 0.')
def gift_wrap_fee(S, cart, wrap):
    return R(S, 'GIFT_WRAP_FEE') * len(cart) if wrap else 0


@feat('gift', '메시지 카드를 고르면(message=True) 선물 메시지 카드 비용, 아니면 0.')
def gift_message_fee(S, message):
    return R(S, 'GIFT_MESSAGE_FEE') if message else 0


@feat('gift', '선물 결제 금액 = 결제 금액 + 선물 포장비 + 메시지 카드 비용.')
def gift_total(S, cart, coupons, member, wrap, message):
    return grand_total(S, cart, coupons, member) + gift_wrap_fee(S, cart, wrap) + gift_message_fee(S, message)


@feat('gift', '선물 수락 기한 = 보낸 날 + 선물 수락 기한.')
def gift_accept_deadline(S, sent_date):
    return plus(sent_date, R(S, 'GIFT_ACCEPT_DAYS'))


@feat('gift', '오늘(today)이 수락 기한을 지났으면 True.')
def gift_expired(S, sent_date, today):
    return today > gift_accept_deadline(S, sent_date)
