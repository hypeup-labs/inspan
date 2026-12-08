"""v2 shop engine: v1 plus derived rules kept only in a decision log, a literal copy catalog that restates rule
values in other notations ('5만원', '2주', '0.12'), a glossary of team terms, and promotions.

Everything the hidden oracle knows lives here. The agents never see this file; they get the Korean
documents rendered from it (docs/) and natural-language change requests (changes.py).
"""
import copy
import datetime as dt
import random

RULES = {
    # id: (Korean name, unit, value)
    'FREE_SHIPPING_THRESHOLD': ('무료배송 기준 금액', '원', 50000),
    'FLAT_SHIPPING_FEE': ('기본 배송비', '원', 3000),
    'FURNITURE_SHIPPING_FEE': ('가구 배송비', '원', 15000),
    'VAT_RATE': ('부가세율', '%', 10),
    'MAX_DISCOUNT_RATE': ('최대 쿠폰 할인율', '%', 30),
    'COUPON_STACK_LIMIT': ('쿠폰 중복 사용 개수', '개', 2),
    'PRICE_ROUNDING_UNIT': ('금액 절사 단위', '원', 10),
    'BULK_QTY': ('대량 구매 기준 수량', '개', 10),
    'BULK_DISCOUNT_RATE': ('대량 구매 할인율', '%', 5),
    'POINT_RATE_BASIC': ('일반 회원 적립률', '%', 1),
    'POINT_RATE_SILVER': ('실버 회원 적립률', '%', 2),
    'POINT_RATE_GOLD': ('골드 회원 적립률', '%', 3),
    'GOLD_TIER_SPEND': ('골드 등급 기준 연간 구매액', '원', 1000000),
    'POINT_REDEEM_MIN': ('포인트 최소 사용 기준', '포인트', 5000),
    'POINT_REDEEM_MAX_RATE': ('포인트 최대 사용 비율', '%', 50),
    'REFUND_WINDOW_DAYS': ('환불 가능 기간', '일', 14),
    'RESTOCKING_FEE_RATE': ('반품 재입고 수수료율', '%', 10),
    'PARTIAL_REFUND_MIN': ('최소 환불 금액', '원', 1000),
    'MAX_INSTALLMENT_MONTHS': ('최대 할부 개월 수', '개월', 12),
    'GIFT_WRAP_FEE': ('선물 포장비', '원', 2000),
    'COMMISSION_RATE': ('입점사 판매 수수료율', '%', 12),
    'SETTLEMENT_DELAY_DAYS': ('입점사 정산 지연 일수', '일', 2),
    'SMALL_ORDER_FEE': ('소액 주문 수수료', '원', 1000),
}
# derived rules: value = formula of base rules while the decision stands, else a fixed value
DERIVED = {
    'COUPON_CAP_AMOUNT': ('쿠폰 1회 최대 할인 금액', '원', 'cap10'),
    'SMALL_ORDER_LIMIT': ('소액 주문 기준 금액', '원', 'small5'),
    'REMOTE_SURCHARGE': ('도서산간 추가 배송비', '원', 'remote_plus2000'),
    'INSTALLMENT_MIN': ('할부 가능 최소 금액', '원', 'inst_eq_t'),
    'VIP_SPEND': ('VIP 라운지 초대 기준 연간 구매액', '원', 'vip3'),
    'POINT_EXPIRY_DAYS': ('포인트 유효기간', '일', 'exp365'),
    'FURNITURE_RESTOCK_RATE': ('가구 반품 재입고 수수료율', '%', 'fr2'),
    'SILVER_TIER_SPEND': ('실버 등급 기준 연간 구매액', '원', 'silver30'),
}
FORMULAS = {
    'cap10': (lambda S: S['rules']['FREE_SHIPPING_THRESHOLD'] * 10 // 100,
              '쿠폰 1회 최대 할인 금액은 무료배송 기준 금액의 10%로 항상 맞춘다.'),
    'small5': (lambda S: S['rules']['FREE_SHIPPING_THRESHOLD'] // 5,
               '소액 주문 기준 금액은 무료배송 기준 금액의 1/5로 항상 맞춘다.'),
    'remote_plus2000': (lambda S: S['rules']['FLAT_SHIPPING_FEE'] + 2000,
                        '도서산간 추가 배송비는 기본 배송비보다 2,000원 많게 항상 맞춘다.'),
    'remote_x2': (lambda S: S['rules']['FLAT_SHIPPING_FEE'] * 2,
                  '도서산간 추가 배송비는 기본 배송비의 2배로 항상 맞춘다.'),
    'inst_eq_t': (lambda S: S['rules']['FREE_SHIPPING_THRESHOLD'],
                  '할부 가능 최소 금액은 무료배송 기준 금액과 항상 같게 둔다.'),
    'vip3': (lambda S: S['rules']['GOLD_TIER_SPEND'] * 3,
             'VIP 라운지 초대 기준 연간 구매액은 골드 등급 기준 연간 구매액의 3배로 항상 맞춘다.'),
    'exp365': (lambda S: S['rules']['REFUND_WINDOW_DAYS'] + 365,
               '포인트 유효기간은 환불 가능 기간에 365일을 더한 일수로 항상 맞춘다.'),
    'fr2': (lambda S: S['rules']['RESTOCKING_FEE_RATE'] * 2,
            '가구 반품 재입고 수수료율은 반품 재입고 수수료율의 2배로 항상 맞춘다.'),
    'silver30': (lambda S: S['rules']['GOLD_TIER_SPEND'] * 30 // 100,
                 '실버 등급 기준 연간 구매액은 골드 등급 기준 연간 구매액의 30%로 항상 맞춘다.'),
    'silver40': (lambda S: S['rules']['GOLD_TIER_SPEND'] * 40 // 100,
                 '실버 등급 기준 연간 구매액은 골드 등급 기준 연간 구매액의 40%로 항상 맞춘다.'),
    'cap15': (lambda S: S['rules']['FREE_SHIPPING_THRESHOLD'] * 15 // 100,
              '쿠폰 1회 최대 할인 금액은 무료배송 기준 금액의 15%로 항상 맞춘다.'),
    'inst_x2': (lambda S: S['rules']['FREE_SHIPPING_THRESHOLD'] * 2,
                '할부 가능 최소 금액은 무료배송 기준 금액의 2배로 항상 맞춘다.'),
    'exp730': (lambda S: S['rules']['REFUND_WINDOW_DAYS'] + 730,
               '포인트 유효기간은 환불 가능 기간에 730일을 더한 일수로 항상 맞춘다.'),
}
DECISION_IDS = {'small5': 'D-03', 'remote_plus2000': 'D-05', 'cap10': 'D-07', 'inst_eq_t': 'D-09', 'vip3': 'D-11',
                'exp365': 'D-13', 'fr2': 'D-15', 'silver30': 'D-17'}
LATER_RULES = {
    'DELIVERY_DAYS_METRO': ('수도권 배송 소요일', '일', 1),
    'DELIVERY_DAYS_REMOTE': ('도서산간 배송 소요일', '일', 3),
    'POINTS_CAP_PER_ORDER': ('주문당 최대 적립 포인트', '포인트', 5000),
}
ALL_RULES = {**RULES, **LATER_RULES, **{k: (n, u, None) for k, (n, u, _) in DERIVED.items()}}
CATEGORIES = ['food', 'fashion', 'digital', 'furniture']
INSTALLMENT_PLANS = (2, 3, 6, 10, 12, 18, 24)


def initial_state():
    return {
        'rules': {k: v[2] for k, v in RULES.items()},
        'formula': {k: d[2] for k, d in DERIVED.items()},
        'fixed': {},
        'history': {},
        'flags': {
            'bulk_by_category': False,      # bulk threshold counts a category's total quantity
            'coupon_max_only': False,       # only the largest coupon applies
            'round_half_up': False,         # discounted total rounds half up instead of down
            'free_ship_basis': 'discounted',  # or 'item_total'
            'gold_no_remote': False,        # gold members pay no remote surcharge
            'remote_removed': False,        # (not used in v2)
            'vat_on_shipping': True,
            'points_excl_digital': False,
            'refund_business_days': False,
            'restock_digital': False,
            'settlement_business_days': False,
            'bulk_removed': False,
            'points_cap': False,            # points_earned is capped by POINTS_CAP_PER_ORDER
        },
        'retired': [],                      # rules no longer stated anywhere
        'contract': {'quote_ship_key': 'shipping_fee', 'confirm_subject': 'v1', 'vat_label': 'plain',
                     'coupon_applied_key': 'applied', 'basic_name': '일반', 'sms_prefix': '[쇼핑]', 'csv_sep': ',',
                     'web_summary_vat': True, 'api_points': False},
        'live': [f['name'] for f in FEATURES if not f.get('later')],
        'copy_extra': {},                   # copy keys added or reworded by requests: key -> template id
    }


def snapshot(S):
    """Record every rule's current value in its history (called after each change)."""
    for key in ALL_RULES:
        try:
            val = R(S, key)
        except KeyError:
            continue
        h = S['history'].setdefault(key, [])
        if not h or h[-1] != val:
            h.append(val)
    for f in FEATURES:
        if 'copy' in f and f['name'] in S['live']:
            text = f['fn'](S)
            h = S.setdefault('copy_history', {}).setdefault(f['copy'], [])
            if not h or h[-1] != text:
                h.append(text)
    return S


def fresh_state():
    return snapshot(initial_state())


# ---------------------------------------------------------------- reference behaviour
def R(S, key):
    if key in DERIVED:
        tag = S['formula'].get(key)
        return FORMULAS[tag][0](S) if tag else S['fixed'][key]
    return S['rules'][key]


def item_total(S, cart):
    return sum(l['price'] * l['qty'] for l in cart)


def bulk_discount(S, cart):
    if S['flags']['bulk_removed']:
        return 0
    if S['flags']['bulk_by_category']:
        total = 0
        for cat in CATEGORIES:
            lines = [l for l in cart if l['category'] == cat]
            if lines and sum(l['qty'] for l in lines) >= R(S, 'BULK_QTY'):
                total += sum(l['price'] * l['qty'] * R(S, 'BULK_DISCOUNT_RATE') // 100 for l in lines)
        return total
    return sum(l['price'] * l['qty'] * R(S, 'BULK_DISCOUNT_RATE') // 100 for l in cart if l['qty'] >= R(S, 'BULK_QTY'))


def applied_coupons(S, coupons):
    if S['flags']['coupon_max_only']:
        return [max(coupons)] if coupons else []
    return list(coupons[:R(S, 'COUPON_STACK_LIMIT')])


def coupon_rate(S, coupons):
    return min(sum(applied_coupons(S, coupons)), R(S, 'MAX_DISCOUNT_RATE'))


def discounted_total(S, cart, coupons):
    t = item_total(S, cart) - bulk_discount(S, cart)
    v = t - min(t * coupon_rate(S, coupons) // 100, R(S, 'COUPON_CAP_AMOUNT'))
    unit = R(S, 'PRICE_ROUNDING_UNIT')
    if S['flags']['round_half_up']:
        return (v + unit // 2) // unit * unit
    return v // unit * unit


def discount_amount(S, cart, coupons):
    return item_total(S, cart) - discounted_total(S, cart, coupons)


def _ship_basis(S, cart, coupons):
    return item_total(S, cart) if S['flags']['free_ship_basis'] == 'item_total' else discounted_total(S, cart, coupons)


def free_shipping_eligible(S, cart, coupons):
    return _ship_basis(S, cart, coupons) >= R(S, 'FREE_SHIPPING_THRESHOLD')


def remaining_for_free_shipping(S, cart, coupons):
    return max(0, R(S, 'FREE_SHIPPING_THRESHOLD') - _ship_basis(S, cart, coupons))


def shipping_fee(S, cart, coupons, member):
    fee = 0 if free_shipping_eligible(S, cart, coupons) else R(S, 'FLAT_SHIPPING_FEE')
    if member['region'] == 'remote' and not S['flags']['remote_removed'] and not (
            S['flags']['gold_no_remote'] and member['tier'] == 'gold'):
        fee += R(S, 'REMOTE_SURCHARGE')
    if any(l['category'] == 'furniture' for l in cart):
        fee += R(S, 'FURNITURE_SHIPPING_FEE')
    if discounted_total(S, cart, coupons) < R(S, 'SMALL_ORDER_LIMIT'):
        fee += R(S, 'SMALL_ORDER_FEE')
    return fee


def vat(S, cart, coupons, member):
    base = discounted_total(S, cart, coupons) + (shipping_fee(S, cart, coupons, member) if S['flags']['vat_on_shipping'] else 0)
    return base * R(S, 'VAT_RATE') // 100


def member_tier(S, annual_spend):
    if annual_spend >= R(S, 'GOLD_TIER_SPEND'):
        return 'gold'
    return 'silver' if annual_spend >= R(S, 'SILVER_TIER_SPEND') else 'basic'


def tier_upgrade_gap(S, annual_spend):
    tier = member_tier(S, annual_spend)
    if tier == 'gold':
        return 0
    return (R(S, 'SILVER_TIER_SPEND') if tier == 'basic' else R(S, 'GOLD_TIER_SPEND')) - annual_spend


def point_rate(S, tier):
    return R(S, {'basic': 'POINT_RATE_BASIC', 'silver': 'POINT_RATE_SILVER', 'gold': 'POINT_RATE_GOLD'}[tier])


def points_earned(S, cart, coupons, member):
    lines = [l for l in cart if l['category'] != 'digital'] if S['flags']['points_excl_digital'] else cart
    raw = discounted_total(S, lines, coupons) * point_rate(S, member['tier']) // 100
    return min(raw, R(S, 'POINTS_CAP_PER_ORDER')) if S['flags']['points_cap'] else raw


def max_redeemable_points(S, payable, balance):
    if balance < R(S, 'POINT_REDEEM_MIN'):
        return 0
    return min(balance, payable * R(S, 'POINT_REDEEM_MAX_RATE') // 100)


def grand_total(S, cart, coupons, member):
    return discounted_total(S, cart, coupons) + shipping_fee(S, cart, coupons, member) + vat(S, cart, coupons, member)


def quote(S, cart, coupons, member):
    return {'item_total': item_total(S, cart), 'discount': discount_amount(S, cart, coupons),
            S['contract']['quote_ship_key']: shipping_fee(S, cart, coupons, member),
            'vat': vat(S, cart, coupons, member), 'grand_total': grand_total(S, cart, coupons, member),
            'points': points_earned(S, cart, coupons, member)}


def installment_options(S, cart, coupons, member):
    if grand_total(S, cart, coupons, member) < R(S, 'INSTALLMENT_MIN'):
        return []
    return [m for m in INSTALLMENT_PLANS if m <= R(S, 'MAX_INSTALLMENT_MONTHS')]


def gift_wrap_fee(S, cart, wrap):
    return R(S, 'GIFT_WRAP_FEE') * len(cart) if wrap else 0


def _days(S, start, end, business):
    a, b = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if not business:
        return (b - a).days
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def refund_window_open(S, order_date, request_date):
    days = _days(S, order_date, request_date, S['flags']['refund_business_days'])
    return 0 <= days <= R(S, 'REFUND_WINDOW_DAYS')


def restocking_fee(S, line):
    amount = line['price'] * line['qty']
    if line['category'] == 'furniture':
        return amount * R(S, 'FURNITURE_RESTOCK_RATE') // 100
    cats = ('fashion', 'digital') if S['flags']['restock_digital'] else ('fashion',)
    return amount * R(S, 'RESTOCKING_FEE_RATE') // 100 if line['category'] in cats else 0


def vip_invite(S, annual_spend):
    return annual_spend >= R(S, 'VIP_SPEND')


def point_expiry_date(S, order_date):
    return plus(order_date, R(S, 'POINT_EXPIRY_DAYS'))


def refund_amount(S, line, order_date, request_date):
    if not refund_window_open(S, order_date, request_date):
        return 0
    amount = line['price'] * line['qty'] - restocking_fee(S, line)
    return amount if amount >= R(S, 'PARTIAL_REFUND_MIN') else 0


def order_confirmation(S, cart, coupons, member):
    g = grand_total(S, cart, coupons, member)
    subject = f'주문 확인 - 결제 금액 {g:,}원' if S['contract']['confirm_subject'] == 'v1' else f'[주문완료] {g:,}원 결제'
    rem = remaining_for_free_shipping(S, cart, coupons)
    return {'subject': subject, 'free_shipping': rem == 0, 'remaining_for_free_shipping': rem}


def free_shipping_nudge(S, cart, coupons):
    rem = remaining_for_free_shipping(S, cart, coupons)
    return f'{rem:,}원 더 담으면 무료배송' if rem > 0 else None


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


def free_shipping_ratio(S, orders):
    if not orders:
        return 0.0
    return round(sum(free_shipping_eligible(S, o['cart'], o['coupons']) for o in orders) / len(orders), 3)


def tier_distribution(S, spends):
    out = {'basic': 0, 'silver': 0, 'gold': 0}
    for s in spends:
        out[member_tier(S, s)] += 1
    return out


def cart_badge(S, cart, coupons, member):
    return {'total': grand_total(S, cart, coupons, member), 'free_shipping': free_shipping_eligible(S, cart, coupons),
            'points': points_earned(S, cart, coupons, member)}


def checkout_summary_lines(S, cart, coupons, member):
    label = '부가세' if S['contract']['vat_label'] == 'plain' else f'부가세({R(S, "VAT_RATE")}%)'
    return [['상품 금액', item_total(S, cart)], ['할인', -discount_amount(S, cart, coupons)],
            ['배송비', shipping_fee(S, cart, coupons, member)], [label, vat(S, cart, coupons, member)],
            ['결제 금액', grand_total(S, cart, coupons, member)]]


def settlement_amount(S, cart, coupons):
    d = discounted_total(S, cart, coupons)
    return d - d * R(S, 'COMMISSION_RATE') // 100


def settlement_date(S, order_date):
    d = dt.date.fromisoformat(order_date)
    left = R(S, 'SETTLEMENT_DELAY_DAYS')
    if not S['flags']['settlement_business_days']:
        return (d + dt.timedelta(days=left)).isoformat()
    while left:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            left -= 1
    return d.isoformat()


def coupon_validation(S, coupons):
    raw = sum(applied_coupons(S, coupons))
    return {S['contract']['coupon_applied_key']: applied_coupons(S, coupons), 'rate': coupon_rate(S, coupons),
            'capped': raw > R(S, 'MAX_DISCOUNT_RATE')}


# features added by change requests
def estimated_delivery_days(S, member):
    return R(S, 'DELIVERY_DAYS_REMOTE') if member['region'] == 'remote' else R(S, 'DELIVERY_DAYS_METRO')


def payable_after_points(S, cart, coupons, member, balance):
    g = grand_total(S, cart, coupons, member)
    return g - max_redeemable_points(S, g, balance)


def points_preview(S, cart, coupons, member):
    return f'{points_earned(S, cart, coupons, member):,}P 적립 예정'


def vip_revenue_share(S, orders):
    total = sum(discounted_total(S, o['cart'], o['coupons']) for o in orders)
    gold = sum(discounted_total(S, o['cart'], o['coupons']) for o in orders if o['member']['tier'] == 'gold')
    return round(gold / total, 3) if total else 0.0


def commission_report(S, orders):
    return {'orders': len(orders), 'commission': sum(discounted_total(S, o['cart'], o['coupons']) * R(S, 'COMMISSION_RATE') // 100 for o in orders)}


def refund_summary(S, lines, order_date, request_date):
    amounts = [refund_amount(S, l, order_date, request_date) for l in lines]
    return {'count': sum(1 for a in amounts if a > 0), 'total': sum(amounts)}


def vat_breakdown(S, cart, coupons, member):
    goods = discounted_total(S, cart, coupons) * R(S, 'VAT_RATE') // 100
    ship = shipping_fee(S, cart, coupons, member) * R(S, 'VAT_RATE') // 100 if S['flags']['vat_on_shipping'] else 0
    return {'goods': goods, 'shipping': ship}


def refund_notice(S, line, order_date, request_date):
    if not refund_window_open(S, order_date, request_date):
        return '환불 가능 기간이 지났습니다'
    return f'환불 예정 금액 {refund_amount(S, line, order_date, request_date):,}원'


# ---------------------------------------------------------------- inputs
def rand_line(rng, S, sku=None, category=None, price=None, qty=None):
    bulk = R(S, 'BULK_QTY')
    return {'sku': sku or f'SKU-{rng.randrange(1000, 9999)}', 'category': category or rng.choice(CATEGORIES),
            'price': price if price is not None else (rng.randrange(5, 40) * 100 if rng.random() < 0.2 else rng.randrange(10, 600) * 100),
            'qty': qty if qty is not None else (rng.randint(bulk, bulk + 3) if rng.random() < 0.15 else rng.randint(1, 3))}


def rand_cart(rng, S):
    return [rand_line(rng, S) for _ in range(rng.randint(1, 4))]


def rand_coupons(rng):
    return [rng.choice([5, 10, 15, 20, 25, 35, 45]) for _ in range(rng.randint(0, 3))]


def rand_member(rng):
    return {'tier': rng.choice(['basic', 'silver', 'gold']), 'region': rng.choice(['metro', 'metro', 'remote'])}


def rand_date(rng):
    return (dt.date(2026, 1, 1) + dt.timedelta(days=rng.randrange(0, 330))).isoformat()


def plus(date, days):
    return (dt.date.fromisoformat(date) + dt.timedelta(days=days)).isoformat()


def threshold_carts(S):
    """Single-line carts whose amount sits just below, at and above the free shipping threshold."""
    t, unit = R(S, 'FREE_SHIPPING_THRESHOLD'), R(S, 'PRICE_ROUNDING_UNIT')
    return [[{'sku': 'SKU-EDGE', 'category': 'food', 'price': p, 'qty': 1}] for p in (t - unit, t, t + unit)]


def gen_args(name, rng, S):
    cart = rand_cart(rng, S)
    coupons, member = rand_coupons(rng), rand_member(rng)
    od = rand_date(rng)
    rd = plus(od, rng.randint(0, R(S, 'REFUND_WINDOW_DAYS') * 2 + 8))
    orders = [{'cart': rand_cart(rng, S), 'coupons': rand_coupons(rng), 'member': rand_member(rng)} for _ in range(rng.randint(0, 5))]
    spend = rng.choice([rng.randrange(0, 20) * 100000, R(S, 'SILVER_TIER_SPEND') + rng.choice([-1, 0, 1]),
                        R(S, 'GOLD_TIER_SPEND') + rng.choice([-1, 0, 1])])
    sig = SIGNATURES[name]
    pool = {'cart': cart, 'coupons': coupons, 'member': member, 'orders': orders, 'annual_spend': spend,
            'spends': [rng.choice([0, 200000, 400000, 1200000, R(S, 'GOLD_TIER_SPEND'), R(S, 'SILVER_TIER_SPEND') - 1]) for _ in range(rng.randint(0, 6))],
            'payable': rng.randrange(0, 300) * 1000, 'balance': rng.choice([0, R(S, 'POINT_REDEEM_MIN') - 1, R(S, 'POINT_REDEEM_MIN'), rng.randrange(0, 100) * 1000]),
            'wrap': rng.random() < 0.5, 'line': rand_line(rng, S), 'lines': rand_cart(rng, S), 'order_date': od, 'request_date': rd,
            'tier': rng.choice(['basic', 'silver', 'gold']),
            'order_dates': [rand_date(rng) for _ in range(rng.randint(0, 4))]}
    return {a: copy.deepcopy(pool[a]) for a in sig}


def cases(name, S, seed, n=40):
    """Random and boundary inputs with the reference output for each."""
    rng = random.Random(f'{seed}:{name}')
    out = []
    sig = SIGNATURES[name]
    for _ in range(n):
        out.append(gen_args(name, rng, S))
    if 'cart' in sig:
        for cart in threshold_carts(S):
            args = gen_args(name, rng, S)
            args['cart'] = cart
            if 'coupons' in args:
                args['coupons'] = []
            out.append(args)
    if 'request_date' in sig:
        w = R(S, 'REFUND_WINDOW_DAYS')
        for target in (w - 1, w, w + 1, w + 3):
            args = gen_args(name, rng, S)
            d = next(d for d in range(0, 3 * w + 20)
                     if _days(S, args['order_date'], plus(args['order_date'], d), S['flags']['refund_business_days']) >= target)
            args['request_date'] = plus(args['order_date'], d)
            out.append(args)
    fn = REFERENCE[name]
    return [{'args': a, 'expected': fn(S, **copy.deepcopy(a))} for a in out]


# ---------------------------------------------------------------- features and documents
def v(S, key):
    name, unit, _ = ALL_RULES[key]
    val = R(S, key)
    return f'{name}(현재 {val:,}{unit})'


FEATURES = [
    {'module': 'pricing', 'name': 'item_total', 'sig': ['cart'],
     'doc': lambda S: '장바구니 상품 금액 합계. 각 줄의 단가 × 수량을 더한다.'},
    {'module': 'pricing', 'name': 'bulk_discount', 'sig': ['cart'],
     'doc': lambda S: f'대량 구매 할인 금액. 한 줄의 수량이 {v(S, "BULK_QTY")} 이상이면 그 줄 금액의 {v(S, "BULK_DISCOUNT_RATE")}를 할인한다. 줄마다 원 단위 미만을 버리고 더한다.'},
    {'module': 'pricing', 'name': 'coupon_rate', 'sig': ['coupons'],
     'doc': lambda S: f'적용 할인율(%). 쿠폰 목록의 앞에서부터 {v(S, "COUPON_STACK_LIMIT")}까지만 합산하고, 합계는 {v(S, "MAX_DISCOUNT_RATE")}를 넘지 않는다.'},
    {'module': 'pricing', 'name': 'discounted_total', 'sig': ['cart', 'coupons'],
     'doc': lambda S: f'할인 후 금액. 상품 금액에서 대량 구매 할인을 뺀 금액에 쿠폰 할인율을 적용하고(할인액은 원 단위 미만 버림, 다만 {v(S, "COUPON_CAP_AMOUNT")}를 넘지 않는다), 결과를 {v(S, "PRICE_ROUNDING_UNIT")} 미만 버림한다.'},
    {'module': 'pricing', 'name': 'discount_amount', 'sig': ['cart', 'coupons'],
     'doc': lambda S: '총 할인액 = 상품 금액 − 할인 후 금액.'},
    {'module': 'shipping', 'name': 'free_shipping_eligible', 'sig': ['cart', 'coupons'],
     'doc': lambda S: f'할인 후 금액이 {v(S, "FREE_SHIPPING_THRESHOLD")} 이상이면 True.'},
    {'module': 'shipping', 'name': 'remaining_for_free_shipping', 'sig': ['cart', 'coupons'],
     'doc': lambda S: f'무료배송까지 남은 금액 = max(0, {v(S, "FREE_SHIPPING_THRESHOLD")} − 할인 후 금액).'},
    {'module': 'shipping', 'name': 'shipping_fee', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: f'배송비. 무료배송 대상이 아니면 {v(S, "FLAT_SHIPPING_FEE")}. 회원 지역이 remote면 {v(S, "REMOTE_SURCHARGE")}를 더하고, 가구(furniture) 상품이 하나라도 있으면 무료배송 여부와 관계없이 {v(S, "FURNITURE_SHIPPING_FEE")}를 더한다. 할인 후 금액이 {v(S, "SMALL_ORDER_LIMIT")} 미만이면 {v(S, "SMALL_ORDER_FEE")}를 더한다.'},
    {'module': 'tax', 'name': 'vat', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: f'부가세 = (할인 후 금액 + 배송비) × {v(S, "VAT_RATE")}, 원 단위 미만 버림.'},
    {'module': 'loyalty', 'name': 'member_tier', 'sig': ['annual_spend'],
     'doc': lambda S: f'연간 구매액이 {v(S, "GOLD_TIER_SPEND")} 이상이면 "gold", {v(S, "SILVER_TIER_SPEND")} 이상이면 "silver", 아니면 "basic".'},
    {'module': 'loyalty', 'name': 'tier_upgrade_gap', 'sig': ['annual_spend'],
     'doc': lambda S: '다음 등급까지 남은 연간 구매액. basic은 실버 기준까지, silver는 골드 기준까지, gold는 0.'},
    {'module': 'loyalty', 'name': 'point_rate', 'sig': ['tier'],
     'doc': lambda S: f'등급별 적립률(%): basic {v(S, "POINT_RATE_BASIC")}, silver {v(S, "POINT_RATE_SILVER")}, gold {v(S, "POINT_RATE_GOLD")}.'},
    {'module': 'loyalty', 'name': 'points_earned', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: '적립 포인트 = 할인 후 금액 × 회원 등급 적립률, 소수점 이하 버림. 회원 등급은 member["tier"]를 쓴다.'},
    {'module': 'loyalty', 'name': 'max_redeemable_points', 'sig': ['payable', 'balance'],
     'doc': lambda S: f'사용 가능 포인트. 보유 포인트가 {v(S, "POINT_REDEEM_MIN")} 미만이면 0, 아니면 min(보유 포인트, 결제 금액 × {v(S, "POINT_REDEEM_MAX_RATE")}), 소수점 이하 버림.'},
    {'module': 'checkout', 'name': 'quote', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: f'주문 견적 dict: item_total, discount, {S["contract"]["quote_ship_key"]}(배송비), vat, grand_total(할인 후 금액 + 배송비 + 부가세), points(적립 예정 포인트).'},
    {'module': 'checkout', 'name': 'installment_options', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: f'결제 금액(grand_total)이 {v(S, "INSTALLMENT_MIN")} 미만이면 빈 목록. 아니면 [2, 3, 6, 10, 12, 18, 24] 중 {v(S, "MAX_INSTALLMENT_MONTHS")} 이하인 개월 수 목록.'},
    {'module': 'checkout', 'name': 'gift_wrap_fee', 'sig': ['cart', 'wrap'],
     'doc': lambda S: f'선물 포장을 선택하면(wrap=True) 장바구니 줄마다 {v(S, "GIFT_WRAP_FEE")}, 아니면 0.'},
    {'module': 'refunds', 'name': 'refund_window_open', 'sig': ['order_date', 'request_date'],
     'doc': lambda S: f'환불 요청일이 주문일로부터 {v(S, "REFUND_WINDOW_DAYS")} 이내(0일 이상, 기간 포함)면 True. 날짜는 "YYYY-MM-DD" 문자열이고 달력 일수로 센다.'},
    {'module': 'refunds', 'name': 'restocking_fee', 'sig': ['line'],
     'doc': lambda S: f'반품 재입고 수수료(원 단위 미만 버림). 의류(fashion)는 줄 금액의 {v(S, "RESTOCKING_FEE_RATE")}, 가구(furniture)는 줄 금액의 {v(S, "FURNITURE_RESTOCK_RATE")}, 그 밖의 분류는 0.'},
    {'module': 'loyalty', 'name': 'vip_invite', 'sig': ['annual_spend'],
     'doc': lambda S: f'연간 구매액이 {v(S, "VIP_SPEND")} 이상이면 True(VIP 라운지 초대 대상).'},
    {'module': 'loyalty', 'name': 'point_expiry_date', 'sig': ['order_date'],
     'doc': lambda S: f'적립 포인트 소멸일 = 주문일 + {v(S, "POINT_EXPIRY_DAYS")}, "YYYY-MM-DD".'},
    {'module': 'refunds', 'name': 'refund_amount', 'sig': ['line', 'order_date', 'request_date'],
     'doc': lambda S: f'환불 금액. 환불 기간이 지났으면 0. 아니면 줄 금액 − 재입고 수수료이고, 그 값이 {v(S, "PARTIAL_REFUND_MIN")} 미만이면 0.'},
    {'module': 'notifications', 'name': 'order_confirmation', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: '주문 확인 메시지 dict: subject는 "주문 확인 - 결제 금액 {grand_total:,}원" 형식, free_shipping(무료배송 대상 여부), remaining_for_free_shipping(무료배송까지 남은 금액).'},
    {'module': 'notifications', 'name': 'free_shipping_nudge', 'sig': ['cart', 'coupons'],
     'doc': lambda S: f'무료배송까지 남은 금액이 있으면 "{{남은 금액:,}}원 더 담으면 무료배송", 없으면 None. 기준은 {v(S, "FREE_SHIPPING_THRESHOLD")}.'},
    {'module': 'reports', 'name': 'daily_sales', 'sig': ['orders'],
     'doc': lambda S: '주문 목록(각 {"cart","coupons","member"})의 합계 dict: orders(건수), gross(상품 금액), net(할인 후 금액), shipping(배송비), vat(부가세), points(적립 포인트).'},
    {'module': 'reports', 'name': 'free_shipping_ratio', 'sig': ['orders'],
     'doc': lambda S: f'무료배송 대상 주문 비율(소수 셋째 자리 반올림, 주문이 없으면 0.0). 대상 기준은 {v(S, "FREE_SHIPPING_THRESHOLD")}.'},
    {'module': 'reports', 'name': 'tier_distribution', 'sig': ['spends'],
     'doc': lambda S: '연간 구매액 목록을 등급별로 센 dict {"basic","silver","gold"}.'},
    {'module': 'mobile', 'name': 'cart_badge', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: '모바일 장바구니 배지 dict: total(결제 금액), free_shipping(무료배송 대상 여부), points(적립 예정 포인트).'},
    {'module': 'mobile', 'name': 'checkout_summary_lines', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: '결제 요약 줄 목록: [["상품 금액", 상품 금액], ["할인", −총 할인액], ["배송비", 배송비], ["부가세", 부가세], ["결제 금액", 결제 금액]].'},
    {'module': 'partners', 'name': 'settlement_amount', 'sig': ['cart', 'coupons'],
     'doc': lambda S: f'입점사 정산 금액 = 할인 후 금액 − 할인 후 금액 × {v(S, "COMMISSION_RATE")}(수수료는 원 단위 미만 버림).'},
    {'module': 'partners', 'name': 'settlement_date', 'sig': ['order_date'],
     'doc': lambda S: f'정산일 = 주문일 + {v(S, "SETTLEMENT_DELAY_DAYS")}(달력 일수), "YYYY-MM-DD".'},
    {'module': 'admin', 'name': 'coupon_validation', 'sig': ['coupons'],
     'doc': lambda S: f'쿠폰 검증 dict: applied(실제 적용되는 쿠폰 목록, 앞에서부터 {v(S, "COUPON_STACK_LIMIT")}), rate(적용 할인율), capped(적용 쿠폰 합이 {v(S, "MAX_DISCOUNT_RATE")}를 넘었는지).'},
    # added by change requests
    {'module': 'shipping', 'name': 'estimated_delivery_days', 'sig': ['member'], 'later': True},
    {'module': 'checkout', 'name': 'payable_after_points', 'sig': ['cart', 'coupons', 'member', 'balance'], 'later': True},
    {'module': 'mobile', 'name': 'points_preview', 'sig': ['cart', 'coupons', 'member'], 'later': True},
    {'module': 'reports', 'name': 'vip_revenue_share', 'sig': ['orders'], 'later': True},
    {'module': 'partners', 'name': 'commission_report', 'sig': ['orders'], 'later': True},
    {'module': 'refunds', 'name': 'refund_summary', 'sig': ['lines', 'order_date', 'request_date'], 'later': True},
    {'module': 'tax', 'name': 'vat_breakdown', 'sig': ['cart', 'coupons', 'member'], 'later': True},
    {'module': 'notifications', 'name': 'refund_notice', 'sig': ['line', 'order_date', 'request_date'], 'later': True},
]
# ---------------------------------------------------------------- channel features (web, partner API, messaging, CS, export, promotions)
TIER_NAMES = {'silver': '실버', 'gold': '골드'}


def tier_name(S, tier):
    return S['contract']['basic_name'] if tier == 'basic' else TIER_NAMES[tier]


def _day_word(S):
    return '영업일' if S['flags']['refund_business_days'] else '일'


def _restock_cats(S):
    return '가구·의류·디지털' if S['flags']['restock_digital'] else '가구·의류'


def _sms(S, text):
    return f'{S["contract"]["sms_prefix"]} {text}'


def web_free_shipping_banner(S, cart, coupons):
    if free_shipping_eligible(S, cart, coupons):
        return '무료배송 적용'
    return f'{remaining_for_free_shipping(S, cart, coupons):,}원 더 담으면 무료배송 (기준 {R(S, "FREE_SHIPPING_THRESHOLD"):,}원)'


def web_cart_summary(S, cart, coupons, member):
    parts = [f'상품 {item_total(S, cart):,}원', f'할인 {discount_amount(S, cart, coupons):,}원',
             f'배송비 {shipping_fee(S, cart, coupons, member):,}원']
    if S['contract']['web_summary_vat']:
        parts.append(f'부가세 {vat(S, cart, coupons, member):,}원')
    parts.append(f'결제 {grand_total(S, cart, coupons, member):,}원')
    return ' · '.join(parts)


def web_points_notice(S, cart, coupons, member):
    return (f'{tier_name(S, member["tier"])} 회원 적립률 {point_rate(S, member["tier"])}% · '
            f'{points_earned(S, cart, coupons, member):,}P 적립 예정')


def web_coupon_notice(S, coupons):
    return f'쿠폰 할인 {coupon_rate(S, coupons)}% 적용 (최대 {R(S, "MAX_DISCOUNT_RATE")}%)'


def web_refund_policy(S):
    return (f'구매 후 {R(S, "REFUND_WINDOW_DAYS")}{_day_word(S)} 이내 환불 가능. 반품 재입고 수수료는 의류 '
            f'{R(S, "RESTOCKING_FEE_RATE")}%, 가구 {R(S, "FURNITURE_RESTOCK_RATE")}%')


def web_installment_notice(S, cart, coupons, member):
    opts = installment_options(S, cart, coupons, member)
    return f'{max(opts)}개월까지 할부 가능' if opts else f'{R(S, "INSTALLMENT_MIN"):,}원 이상 결제 시 할부 가능'


def web_tier_progress(S, annual_spend):
    tier = member_tier(S, annual_spend)
    if tier == 'gold':
        return '골드 회원입니다'
    nxt, key = ('silver', 'SILVER_TIER_SPEND') if tier == 'basic' else ('gold', 'GOLD_TIER_SPEND')
    return f'{TIER_NAMES[nxt]} 등급까지 {tier_upgrade_gap(S, annual_spend):,}원 (기준 {R(S, key):,}원)'


def web_gift_wrap_option(S, cart):
    fee = R(S, 'GIFT_WRAP_FEE')
    return f'선물 포장 {fee:,}원 × {len(cart)}개 = {fee * len(cart):,}원'


def api_settlement_payload(S, cart, coupons, order_date):
    d = discounted_total(S, cart, coupons)
    c = d * R(S, 'COMMISSION_RATE') // 100
    return {'gross': d, 'commission': c, 'net': d - c, 'commission_rate': R(S, 'COMMISSION_RATE'),
            'settle_on': settlement_date(S, order_date)}


def api_commission_rate(S):
    return R(S, 'COMMISSION_RATE')


def api_order_payload(S, cart, coupons, member):
    out = {'items': [{'sku': l['sku'], 'qty': l['qty'], 'amount': l['price'] * l['qty']} for l in cart],
           'shipping': shipping_fee(S, cart, coupons, member), 'vat': vat(S, cart, coupons, member),
           'total': grand_total(S, cart, coupons, member)}
    if S['contract']['api_points']:
        out['points'] = points_earned(S, cart, coupons, member)
    return out


def api_return_quote(S, line, order_date, request_date):
    return {'refundable': refund_window_open(S, order_date, request_date), 'restocking_fee': restocking_fee(S, line),
            'refund': refund_amount(S, line, order_date, request_date)}


def api_shipping_rules(S):
    return {'free_threshold': R(S, 'FREE_SHIPPING_THRESHOLD'), 'flat_fee': R(S, 'FLAT_SHIPPING_FEE'),
            'furniture_fee': R(S, 'FURNITURE_SHIPPING_FEE')}


def api_settlement_schedule(S, order_dates):
    return [settlement_date(S, d) for d in order_dates]


def sms_order_complete(S, cart, coupons, member):
    return _sms(S, f'주문 완료. 결제 {grand_total(S, cart, coupons, member):,}원, {points_earned(S, cart, coupons, member):,}P 적립 예정')


def email_free_shipping_reminder(S, cart, coupons):
    rem = remaining_for_free_shipping(S, cart, coupons)
    return f'장바구니에 {rem:,}원만 더 담으면 무료배송! (기준 {R(S, "FREE_SHIPPING_THRESHOLD"):,}원)' if rem > 0 else None


def email_refund_result(S, line, order_date, request_date):
    if not refund_window_open(S, order_date, request_date):
        return f'구매 후 {R(S, "REFUND_WINDOW_DAYS")}{_day_word(S)}이 지나 환불할 수 없습니다.'
    amount = refund_amount(S, line, order_date, request_date)
    if amount == 0:
        return f'환불 금액이 최소 환불 금액 {R(S, "PARTIAL_REFUND_MIN"):,}원 미만이라 환불되지 않습니다.'
    return f'환불 {amount:,}원이 처리됩니다. (재입고 수수료 {restocking_fee(S, line):,}원 차감)'


def push_tier_upgrade(S, annual_spend):
    tier = member_tier(S, annual_spend)
    if tier == 'gold':
        return None
    nxt = 'silver' if tier == 'basic' else 'gold'
    return f'{tier_upgrade_gap(S, annual_spend):,}원 더 구매하면 {TIER_NAMES[nxt]} 등급! 적립률 {point_rate(S, nxt)}%'


def email_installment_info(S, cart, coupons, member):
    opts = installment_options(S, cart, coupons, member)
    return f'최대 {max(opts)}개월 할부 가능' if opts else None


def sms_coupon_applied(S, coupons):
    return _sms(S, f'쿠폰 {len(coupons)}장 중 {len(applied_coupons(S, coupons))}장 적용, {coupon_rate(S, coupons)}% 할인')


def email_settlement_notice(S, cart, coupons, order_date):
    return (f'정산 예정 금액 {settlement_amount(S, cart, coupons):,}원 (수수료 {R(S, "COMMISSION_RATE")}%), '
            f'정산일 {settlement_date(S, order_date)}')


def sms_bulk_discount(S, cart):
    b = bulk_discount(S, cart)
    if b <= 0:
        return None
    return _sms(S, f'대량 구매 할인 {b:,}원 적용 ({R(S, "BULK_QTY")}개 이상 {R(S, "BULK_DISCOUNT_RATE")}%)')


def admin_shipping_settings(S):
    return {'free_threshold': R(S, 'FREE_SHIPPING_THRESHOLD'), 'flat_fee': R(S, 'FLAT_SHIPPING_FEE'),
            'furniture_fee': R(S, 'FURNITURE_SHIPPING_FEE'), 'gift_wrap_fee': R(S, 'GIFT_WRAP_FEE')}


def admin_point_settings(S):
    return {'basic': R(S, 'POINT_RATE_BASIC'), 'silver': R(S, 'POINT_RATE_SILVER'), 'gold': R(S, 'POINT_RATE_GOLD'),
            'redeem_min': R(S, 'POINT_REDEEM_MIN'), 'redeem_max_rate': R(S, 'POINT_REDEEM_MAX_RATE')}


def admin_tier_settings(S):
    return {'silver': R(S, 'SILVER_TIER_SPEND'), 'gold': R(S, 'GOLD_TIER_SPEND')}


def admin_refund_settings(S):
    return {'window_days': R(S, 'REFUND_WINDOW_DAYS'), 'restocking_rate': R(S, 'RESTOCKING_FEE_RATE'),
            'furniture_restocking_rate': R(S, 'FURNITURE_RESTOCK_RATE'),
            'min_refund': R(S, 'PARTIAL_REFUND_MIN')}


def admin_tax_settings(S):
    return {'vat_rate': R(S, 'VAT_RATE'), 'vat_on_shipping': S['flags']['vat_on_shipping']}


def admin_order_audit(S, cart, coupons, member):
    return {'item_total': item_total(S, cart), 'bulk_discount': bulk_discount(S, cart),
            'coupon_rate': coupon_rate(S, coupons), 'discounted_total': discounted_total(S, cart, coupons),
            'shipping_fee': shipping_fee(S, cart, coupons, member), 'vat': vat(S, cart, coupons, member),
            'grand_total': grand_total(S, cart, coupons, member)}


def faq_shipping(S):
    return (f'{R(S, "FREE_SHIPPING_THRESHOLD"):,}원 이상 주문하면 무료배송이고, 그 미만은 배송비 {R(S, "FLAT_SHIPPING_FEE"):,}원입니다. '
            f'가구는 {R(S, "FURNITURE_SHIPPING_FEE"):,}원이 추가됩니다.')


def faq_refund(S):
    return (f'구매 후 {R(S, "REFUND_WINDOW_DAYS")}{_day_word(S)} 이내 환불할 수 있고, 환불 금액이 '
            f'{R(S, "PARTIAL_REFUND_MIN"):,}원 미만이면 환불되지 않습니다.')


def faq_points(S):
    return (f'적립률은 {S["contract"]["basic_name"]} {R(S, "POINT_RATE_BASIC")}%, 실버 {R(S, "POINT_RATE_SILVER")}%, '
            f'골드 {R(S, "POINT_RATE_GOLD")}%이고, {R(S, "POINT_REDEEM_MIN"):,}포인트부터 결제 금액의 '
            f'{R(S, "POINT_REDEEM_MAX_RATE")}%까지 쓸 수 있습니다.')


def faq_tiers(S):
    return f'연간 구매액 {R(S, "SILVER_TIER_SPEND"):,}원 이상은 실버, {R(S, "GOLD_TIER_SPEND"):,}원 이상은 골드 등급입니다.'


def faq_installment(S):
    return f'{R(S, "INSTALLMENT_MIN"):,}원 이상 결제하면 최대 {R(S, "MAX_INSTALLMENT_MONTHS")}개월 할부가 됩니다.'


def faq_coupons(S):
    if S['flags']['coupon_max_only']:
        return f'쿠폰은 할인율이 가장 큰 1장만 적용되며 할인율은 최대 {R(S, "MAX_DISCOUNT_RATE")}%입니다.'
    return f'쿠폰은 {R(S, "COUPON_STACK_LIMIT")}장까지 함께 쓸 수 있고 할인율 합계는 최대 {R(S, "MAX_DISCOUNT_RATE")}%입니다.'


def faq_gift_wrap(S):
    return f'선물 포장은 상품 줄마다 {R(S, "GIFT_WRAP_FEE"):,}원입니다.'


def _csv(S, rows):
    sep = S['contract']['csv_sep']
    return '\n'.join(sep.join(str(x) for x in row) for row in rows)


def export_order_csv_row(S, cart, coupons, member):
    return _csv(S, [[item_total(S, cart), discount_amount(S, cart, coupons), shipping_fee(S, cart, coupons, member),
                     vat(S, cart, coupons, member), grand_total(S, cart, coupons, member),
                     points_earned(S, cart, coupons, member)]])


def export_daily_summary_csv(S, orders):
    d = daily_sales(S, orders)
    keys = ['orders', 'gross', 'net', 'shipping', 'vat', 'points']
    return _csv(S, [keys, [d[k] for k in keys]])


def export_tier_csv(S, spends):
    d = tier_distribution(S, spends)
    return _csv(S, [['basic', 'silver', 'gold'], [d['basic'], d['silver'], d['gold']]])


def export_settlement_csv(S, orders, order_date):
    rows = []
    for o in orders:
        p = api_settlement_payload(S, o['cart'], o['coupons'], order_date)
        rows.append([p['gross'], p['commission'], p['net'], p['settle_on']])
    return _csv(S, rows)


def export_refund_csv(S, lines, order_date, request_date):
    return _csv(S, [[l['sku'], restocking_fee(S, l), refund_amount(S, l, order_date, request_date)] for l in lines])


def promo_bundle_price(S, cart, coupons, member, wrap):
    return grand_total(S, cart, coupons, member) + gift_wrap_fee(S, cart, wrap)


def promo_installment_monthly(S, cart, coupons, member):
    opts = installment_options(S, cart, coupons, member)
    return grand_total(S, cart, coupons, member) // max(opts) if opts else None


def promo_points_value(S, payable, balance):
    return (f'{max_redeemable_points(S, payable, balance):,}P 사용 가능 (최소 {R(S, "POINT_REDEEM_MIN"):,}P, '
            f'결제 금액의 {R(S, "POINT_REDEEM_MAX_RATE")}%까지)')


def _q(s):
    return f'"{s}"'


CHANNEL_FEATURES = [
    {'module': 'web', 'name': 'web_free_shipping_banner', 'sig': ['cart', 'coupons'],
     'doc': lambda S: f'무료배송 대상이면 "무료배송 적용". 아니면 "{{무료배송까지 남은 금액:,}}원 더 담으면 무료배송 (기준 {{무료배송 기준 금액:,}}원)". '
                      f'{v(S, "FREE_SHIPPING_THRESHOLD")} 기준 예: 남은 금액 12,000원이면 "12,000원 더 담으면 무료배송 (기준 {R(S, "FREE_SHIPPING_THRESHOLD"):,}원)".'},
    {'module': 'web', 'name': 'web_cart_summary', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: '"상품 {상품 금액:,}원 · 할인 {총 할인액:,}원 · 배송비 {배송비:,}원 · 부가세 {부가세:,}원 · 결제 {결제 금액:,}원" (구분자는 앞뒤 공백 있는 가운뎃점).'},
    {'module': 'web', 'name': 'web_points_notice', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: '"{등급 이름} 회원 적립률 {적립률}% · {적립 예정 포인트:,}P 적립 예정". 등급 이름은 basic "일반", silver "실버", gold "골드". '
                      f'예: 골드 회원({v(S, "POINT_RATE_GOLD")}), 적립 1,234P면 "골드 회원 적립률 {R(S, "POINT_RATE_GOLD")}% · 1,234P 적립 예정".'},
    {'module': 'web', 'name': 'web_coupon_notice', 'sig': ['coupons'],
     'doc': lambda S: f'"쿠폰 할인 {{적용 할인율}}% 적용 (최대 {{최대 쿠폰 할인율}}%)". 상한은 {v(S, "MAX_DISCOUNT_RATE")}.'},
    {'module': 'web', 'name': 'web_refund_policy', 'sig': [],
     'doc': lambda S: f'환불 정책 안내 문구: "구매 후 {R(S, "REFUND_WINDOW_DAYS")}일 이내 환불 가능. 반품 재입고 수수료는 의류 {R(S, "RESTOCKING_FEE_RATE")}%, 가구 {R(S, "FURNITURE_RESTOCK_RATE")}%". '
                      f'숫자는 {v(S, "REFUND_WINDOW_DAYS")}, {v(S, "RESTOCKING_FEE_RATE")}, {v(S, "FURNITURE_RESTOCK_RATE")}이다.'},
    {'module': 'web', 'name': 'web_installment_notice', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: f'할부 가능 개월 수(installment_options)가 있으면 "{{가장 긴 개월 수}}개월까지 할부 가능", 없으면 '
                      f'"{R(S, "INSTALLMENT_MIN"):,}원 이상 결제 시 할부 가능"(금액은 {v(S, "INSTALLMENT_MIN")}).'},
    {'module': 'web', 'name': 'web_tier_progress', 'sig': ['annual_spend'],
     'doc': lambda S: f'골드면 "골드 회원입니다". basic이면 "실버 등급까지 {{남은 금액:,}}원 (기준 {R(S, "SILVER_TIER_SPEND"):,}원)", '
                      f'silver면 "골드 등급까지 {{남은 금액:,}}원 (기준 {R(S, "GOLD_TIER_SPEND"):,}원)". 남은 금액은 tier_upgrade_gap, '
                      f'기준은 {v(S, "SILVER_TIER_SPEND")}, {v(S, "GOLD_TIER_SPEND")}.'},
    {'module': 'web', 'name': 'web_gift_wrap_option', 'sig': ['cart'],
     'doc': lambda S: f'"선물 포장 {R(S, "GIFT_WRAP_FEE"):,}원 × {{줄 수}}개 = {{합계:,}}원". 단가는 {v(S, "GIFT_WRAP_FEE")}.'},
    {'module': 'partner_api', 'name': 'api_settlement_payload', 'sig': ['cart', 'coupons', 'order_date'],
     'doc': lambda S: f'입점사 정산 dict: gross(할인 후 금액), commission(gross × {v(S, "COMMISSION_RATE")}, 원 단위 미만 버림), '
                      f'net(gross − commission), commission_rate({R(S, "COMMISSION_RATE")}), settle_on(정산일 "YYYY-MM-DD").'},
    {'module': 'partner_api', 'name': 'api_commission_rate', 'sig': [],
     'doc': lambda S: f'현재 {v(S, "COMMISSION_RATE")}를 int로 돌려준다.'},
    {'module': 'partner_api', 'name': 'api_order_payload', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: '입점사에 보내는 주문 dict: items([{"sku", "qty", "amount": 단가 × 수량}] 장바구니 순서), shipping(배송비), vat(부가세), total(결제 금액).'},
    {'module': 'partner_api', 'name': 'api_return_quote', 'sig': ['line', 'order_date', 'request_date'],
     'doc': lambda S: '반품 견적 dict: refundable(환불 기간 안인지), restocking_fee(재입고 수수료), refund(환불 금액).'},
    {'module': 'partner_api', 'name': 'api_shipping_rules', 'sig': [],
     'doc': lambda S: f'배송 규칙 dict: free_threshold({v(S, "FREE_SHIPPING_THRESHOLD")}), flat_fee({v(S, "FLAT_SHIPPING_FEE")}), '
                      f'furniture_fee({v(S, "FURNITURE_SHIPPING_FEE")}).'},
    {'module': 'partner_api', 'name': 'api_settlement_schedule', 'sig': ['order_dates'],
     'doc': lambda S: f'주문일 목록 각각의 정산일 목록(같은 순서). 정산일은 주문일 + {v(S, "SETTLEMENT_DELAY_DAYS")}.'},
    {'module': 'messaging', 'name': 'sms_order_complete', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: '문자: "[쇼핑] 주문 완료. 결제 {결제 금액:,}원, {적립 예정 포인트:,}P 적립 예정". 모든 문자(sms_*)는 "[쇼핑] "으로 시작한다.'},
    {'module': 'messaging', 'name': 'email_free_shipping_reminder', 'sig': ['cart', 'coupons'],
     'doc': lambda S: f'무료배송까지 남은 금액이 있으면 "장바구니에 {{남은 금액:,}}원만 더 담으면 무료배송! (기준 {R(S, "FREE_SHIPPING_THRESHOLD"):,}원)", 없으면 None. '
                      f'기준은 {v(S, "FREE_SHIPPING_THRESHOLD")}.'},
    {'module': 'messaging', 'name': 'email_refund_result', 'sig': ['line', 'order_date', 'request_date'],
     'doc': lambda S: f'환불 기간이 지났으면 "구매 후 {R(S, "REFUND_WINDOW_DAYS")}일이 지나 환불할 수 없습니다."({v(S, "REFUND_WINDOW_DAYS")}). '
                      f'기간 안인데 환불 금액이 0이면 "환불 금액이 최소 환불 금액 {R(S, "PARTIAL_REFUND_MIN"):,}원 미만이라 환불되지 않습니다."'
                      f'({v(S, "PARTIAL_REFUND_MIN")}). 그 밖에는 "환불 {{환불 금액:,}}원이 처리됩니다. (재입고 수수료 {{재입고 수수료:,}}원 차감)".'},
    {'module': 'messaging', 'name': 'push_tier_upgrade', 'sig': ['annual_spend'],
     'doc': lambda S: f'골드면 None. basic이면 "{{남은 금액:,}}원 더 구매하면 실버 등급! 적립률 {R(S, "POINT_RATE_SILVER")}%", silver면 '
                      f'"{{남은 금액:,}}원 더 구매하면 골드 등급! 적립률 {R(S, "POINT_RATE_GOLD")}%". 적립률은 다음 등급의 것'
                      f'({v(S, "POINT_RATE_SILVER")}, {v(S, "POINT_RATE_GOLD")}), 남은 금액은 tier_upgrade_gap.'},
    {'module': 'messaging', 'name': 'email_installment_info', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: '할부 가능 개월 수가 있으면 "최대 {가장 긴 개월 수}개월 할부 가능", 없으면 None.'},
    {'module': 'messaging', 'name': 'sms_coupon_applied', 'sig': ['coupons'],
     'doc': lambda S: '문자: "[쇼핑] 쿠폰 {받은 쿠폰 수}장 중 {실제 적용 쿠폰 수}장 적용, {적용 할인율}% 할인".'},
    {'module': 'messaging', 'name': 'email_settlement_notice', 'sig': ['cart', 'coupons', 'order_date'],
     'doc': lambda S: f'"정산 예정 금액 {{정산 금액:,}}원 (수수료 {R(S, "COMMISSION_RATE")}%), 정산일 {{정산일}}". 수수료율은 {v(S, "COMMISSION_RATE")}.'},
    {'module': 'messaging', 'name': 'sms_bulk_discount', 'sig': ['cart'],
     'doc': lambda S: f'대량 구매 할인 금액이 0보다 크면 문자 "[쇼핑] 대량 구매 할인 {{할인 금액:,}}원 적용 ({R(S, "BULK_QTY")}개 이상 {R(S, "BULK_DISCOUNT_RATE")}%)", '
                      f'아니면 None. 숫자는 {v(S, "BULK_QTY")}, {v(S, "BULK_DISCOUNT_RATE")}.'},
    {'module': 'admin', 'name': 'admin_shipping_settings', 'sig': [],
     'doc': lambda S: f'관리자 화면 배송 설정 dict: free_threshold({v(S, "FREE_SHIPPING_THRESHOLD")}), flat_fee({v(S, "FLAT_SHIPPING_FEE")}), '
                      f'furniture_fee({v(S, "FURNITURE_SHIPPING_FEE")}), gift_wrap_fee({v(S, "GIFT_WRAP_FEE")}).'},
    {'module': 'admin', 'name': 'admin_point_settings', 'sig': [],
     'doc': lambda S: f'포인트 설정 dict: basic({v(S, "POINT_RATE_BASIC")}), silver({v(S, "POINT_RATE_SILVER")}), gold({v(S, "POINT_RATE_GOLD")}), '
                      f'redeem_min({v(S, "POINT_REDEEM_MIN")}), redeem_max_rate({v(S, "POINT_REDEEM_MAX_RATE")}).'},
    {'module': 'admin', 'name': 'admin_tier_settings', 'sig': [],
     'doc': lambda S: f'등급 기준 dict: silver({v(S, "SILVER_TIER_SPEND")}), gold({v(S, "GOLD_TIER_SPEND")}).'},
    {'module': 'admin', 'name': 'admin_refund_settings', 'sig': [],
     'doc': lambda S: f'환불 설정 dict: window_days({v(S, "REFUND_WINDOW_DAYS")}), restocking_rate({v(S, "RESTOCKING_FEE_RATE")}), '
                      f'furniture_restocking_rate({v(S, "FURNITURE_RESTOCK_RATE")}), '
                      f'min_refund({v(S, "PARTIAL_REFUND_MIN")}).'},
    {'module': 'admin', 'name': 'admin_tax_settings', 'sig': [],
     'doc': lambda S: f'세금 설정 dict: vat_rate({v(S, "VAT_RATE")}), vat_on_shipping(배송비에도 부가세를 매기는지, 현재 True).'},
    {'module': 'admin', 'name': 'admin_order_audit', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: '주문 계산 감사 dict: item_total, bulk_discount, coupon_rate, discounted_total, shipping_fee, vat, grand_total(각각 해당 기능의 값).'},
    {'module': 'cs', 'name': 'faq_shipping', 'sig': [],
     'doc': lambda S: f'FAQ 답변: "{R(S, "FREE_SHIPPING_THRESHOLD"):,}원 이상 주문하면 무료배송이고, 그 미만은 배송비 {R(S, "FLAT_SHIPPING_FEE"):,}원입니다. '
                      f'가구는 {R(S, "FURNITURE_SHIPPING_FEE"):,}원이 추가됩니다." 숫자는 {v(S, "FREE_SHIPPING_THRESHOLD")}, {v(S, "FLAT_SHIPPING_FEE")}, '
                      f'{v(S, "FURNITURE_SHIPPING_FEE")}.'},
    {'module': 'cs', 'name': 'faq_refund', 'sig': [],
     'doc': lambda S: f'FAQ 답변: "구매 후 {R(S, "REFUND_WINDOW_DAYS")}일 이내 환불할 수 있고, 환불 금액이 {R(S, "PARTIAL_REFUND_MIN"):,}원 미만이면 환불되지 않습니다." '
                      f'숫자는 {v(S, "REFUND_WINDOW_DAYS")}, {v(S, "PARTIAL_REFUND_MIN")}.'},
    {'module': 'cs', 'name': 'faq_points', 'sig': [],
     'doc': lambda S: f'FAQ 답변: "적립률은 일반 {R(S, "POINT_RATE_BASIC")}%, 실버 {R(S, "POINT_RATE_SILVER")}%, 골드 {R(S, "POINT_RATE_GOLD")}%이고, '
                      f'{R(S, "POINT_REDEEM_MIN"):,}포인트부터 결제 금액의 {R(S, "POINT_REDEEM_MAX_RATE")}%까지 쓸 수 있습니다." 숫자는 '
                      f'{v(S, "POINT_RATE_BASIC")}, {v(S, "POINT_RATE_SILVER")}, {v(S, "POINT_RATE_GOLD")}, {v(S, "POINT_REDEEM_MIN")}, {v(S, "POINT_REDEEM_MAX_RATE")}.'},
    {'module': 'cs', 'name': 'faq_tiers', 'sig': [],
     'doc': lambda S: f'FAQ 답변: "연간 구매액 {R(S, "SILVER_TIER_SPEND"):,}원 이상은 실버, {R(S, "GOLD_TIER_SPEND"):,}원 이상은 골드 등급입니다." '
                      f'숫자는 {v(S, "SILVER_TIER_SPEND")}, {v(S, "GOLD_TIER_SPEND")}.'},
    {'module': 'cs', 'name': 'faq_installment', 'sig': [],
     'doc': lambda S: f'FAQ 답변: "{R(S, "INSTALLMENT_MIN"):,}원 이상 결제하면 최대 {R(S, "MAX_INSTALLMENT_MONTHS")}개월 할부가 됩니다." '
                      f'숫자는 {v(S, "INSTALLMENT_MIN")}, {v(S, "MAX_INSTALLMENT_MONTHS")}.'},
    {'module': 'cs', 'name': 'faq_coupons', 'sig': [],
     'doc': lambda S: f'FAQ 답변: "쿠폰은 {R(S, "COUPON_STACK_LIMIT")}장까지 함께 쓸 수 있고 할인율 합계는 최대 {R(S, "MAX_DISCOUNT_RATE")}%입니다." '
                      f'숫자는 {v(S, "COUPON_STACK_LIMIT")}, {v(S, "MAX_DISCOUNT_RATE")}.'},
    {'module': 'cs', 'name': 'faq_gift_wrap', 'sig': [],
     'doc': lambda S: f'FAQ 답변: "선물 포장은 상품 줄마다 {R(S, "GIFT_WRAP_FEE"):,}원입니다." 금액은 {v(S, "GIFT_WRAP_FEE")}.'},
    {'module': 'export', 'name': 'export_order_csv_row', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: 'CSV 한 줄(머리글 없음, 쉼표 구분, 숫자는 천 단위 구분 없이): 상품 금액,총 할인액,배송비,부가세,결제 금액,적립 예정 포인트. '
                      '모든 export_* CSV는 같은 구분자를 쓰고 줄은 "\\n"으로 잇는다(끝 줄바꿈 없음).'},
    {'module': 'export', 'name': 'export_daily_summary_csv', 'sig': ['orders'],
     'doc': lambda S: '머리글 "orders,gross,net,shipping,vat,points" 다음 줄에 daily_sales 값들.'},
    {'module': 'export', 'name': 'export_tier_csv', 'sig': ['spends'],
     'doc': lambda S: '머리글 "basic,silver,gold" 다음 줄에 tier_distribution 값들.'},
    {'module': 'export', 'name': 'export_settlement_csv', 'sig': ['orders', 'order_date'],
     'doc': lambda S: '주문마다 한 줄: gross,commission,net,settle_on(api_settlement_payload와 같은 값, 정산일은 공통 order_date 기준). 머리글 없음, 주문이 없으면 빈 문자열.'},
    {'module': 'export', 'name': 'export_refund_csv', 'sig': ['lines', 'order_date', 'request_date'],
     'doc': lambda S: '줄마다 한 줄: sku,재입고 수수료,환불 금액. 머리글 없음, 줄이 없으면 빈 문자열.'},
    {'module': 'promotions', 'name': 'promo_bundle_price', 'sig': ['cart', 'coupons', 'member', 'wrap'],
     'doc': lambda S: '선물 세트 결제 금액 = 결제 금액 + 선물 포장비(gift_wrap_fee).'},
    {'module': 'promotions', 'name': 'promo_installment_monthly', 'sig': ['cart', 'coupons', 'member'],
     'doc': lambda S: '할부가 되면 결제 금액 ÷ 가장 긴 할부 개월 수(원 단위 미만 버림), 안 되면 None.'},
    {'module': 'promotions', 'name': 'promo_points_value', 'sig': ['payable', 'balance'],
     'doc': lambda S: f'"{{사용 가능 포인트:,}}P 사용 가능 (최소 {R(S, "POINT_REDEEM_MIN"):,}P, 결제 금액의 {R(S, "POINT_REDEEM_MAX_RATE")}%까지)". '
                      f'숫자는 {v(S, "POINT_REDEEM_MIN")}, {v(S, "POINT_REDEEM_MAX_RATE")}.'},
]
FEATURES += CHANNEL_FEATURES


# ---------------------------------------------------------------- copy catalog (content/ko.json, literal sentences)
def won(v):
    return f'{v:,}원'


def short(v):
    """짧은 표기: 1만 원 이상이고 1천 원 단위면 'N만원'(소수 허용), 1만 원 미만이고 1천 원 단위면 'N천원', 아니면 쉼표 표기."""
    if v >= 10000 and v % 1000 == 0:
        return f'{v / 10000:g}만원'
    if 0 < v < 10000 and v % 1000 == 0:
        return f'{v // 1000}천원'
    return won(v)


def weeks(d):
    return f'{d // 7}주' if d % 7 == 0 else f'{d}일'


def dec(rate):
    return f'{rate / 100:g}'


def _c(key):
    return lambda S: R(S, key)


T, F = _c('FREE_SHIPPING_THRESHOLD'), _c('FLAT_SHIPPING_FEE')
COPY = {
    'banner.free_shipping': lambda S: f'{short(T(S))} 이상 구매 시 무료배송!',
    'banner.shipping_fee': lambda S: f'{short(T(S))}부터 배송비 0원, 그 아래는 {won(F(S))}',
    'banner.small_order': lambda S: f'{short(R(S, "SMALL_ORDER_LIMIT"))} 미만 주문은 소액 주문 수수료 {won(R(S, "SMALL_ORDER_FEE"))}이 붙어요',
    'banner.remote': lambda S: f'도서산간 지역은 배송비 {short(R(S, "REMOTE_SURCHARGE"))}이 추가돼요',
    'banner.furniture': lambda S: f'가구는 배송비 {short(R(S, "FURNITURE_SHIPPING_FEE"))}이 따로 있어요',
    'banner.coupon_cap': lambda S: f'쿠폰은 한 번에 최대 {short(R(S, "COUPON_CAP_AMOUNT"))}까지 할인!',
    'banner.coupon_rate': lambda S: f'쿠폰 할인율은 최대 {R(S, "MAX_DISCOUNT_RATE")}%',
    'banner.bulk': lambda S: f'같은 상품 {R(S, "BULK_QTY")}개 이상이면 {R(S, "BULK_DISCOUNT_RATE")}% 더 할인',
    'banner.gold_points': lambda S: f'골드 회원은 {R(S, "POINT_RATE_GOLD")}% 적립',
    'banner.vip': lambda S: f'연간 {short(R(S, "VIP_SPEND"))} 이상 구매하면 VIP 라운지에 초대해요',
    'banner.installment': lambda S: f'{short(R(S, "INSTALLMENT_MIN"))} 이상 결제 시 최대 {R(S, "MAX_INSTALLMENT_MONTHS")}개월 할부',
    'banner.gift_wrap': lambda S: f'선물 포장 {short(R(S, "GIFT_WRAP_FEE"))}',
    'faq.shipping': lambda S: f'배송비는 {won(F(S))}이고, {won(T(S))} 이상이면 무료예요.',
    'faq.remote': lambda S: f'도서산간 지역은 {won(R(S, "REMOTE_SURCHARGE"))}이 추가돼요.',
    'faq.small_order': lambda S: f'{won(R(S, "SMALL_ORDER_LIMIT"))} 미만 주문에는 소액 주문 수수료 {won(R(S, "SMALL_ORDER_FEE"))}이 붙습니다.',
    'faq.coupon': lambda S: f'쿠폰은 최대 {R(S, "MAX_DISCOUNT_RATE")}%, 한 번에 최대 {won(R(S, "COUPON_CAP_AMOUNT"))}까지 할인돼요.',
    'faq.refund': lambda S: f'구매 후 {weeks(R(S, "REFUND_WINDOW_DAYS"))} 안에 환불할 수 있어요.',
    'faq.refund_fee': lambda S: f'의류 반품비는 {R(S, "RESTOCKING_FEE_RATE")}%, 가구 반품비는 {R(S, "FURNITURE_RESTOCK_RATE")}%예요.',
    'faq.min_refund': lambda S: f'환불 금액이 {won(R(S, "PARTIAL_REFUND_MIN"))} 미만이면 환불되지 않아요.',
    'faq.points': lambda S: f'적립률은 {S["contract"]["basic_name"]} {R(S, "POINT_RATE_BASIC")}%, 실버 {R(S, "POINT_RATE_SILVER")}%, 골드 {R(S, "POINT_RATE_GOLD")}%예요.',
    'faq.points_use': lambda S: f'포인트는 {R(S, "POINT_REDEEM_MIN"):,}포인트부터, 결제 금액의 {R(S, "POINT_REDEEM_MAX_RATE")}%까지 쓸 수 있어요.',
    'faq.points_expiry': lambda S: f'포인트 유효기간은 적립 후 {R(S, "POINT_EXPIRY_DAYS")}일이에요.',
    'faq.tiers': lambda S: f'연간 {short(R(S, "SILVER_TIER_SPEND"))} 이상 구매하면 실버, {short(R(S, "GOLD_TIER_SPEND"))} 이상이면 골드예요.',
    'faq.vip': lambda S: f'VIP 라운지 초대 기준은 연간 구매액 {won(R(S, "VIP_SPEND"))}이에요.',
    'faq.installment': lambda S: f'할부는 {won(R(S, "INSTALLMENT_MIN"))} 이상, 최대 {R(S, "MAX_INSTALLMENT_MONTHS")}개월까지 돼요.',
    'faq.settlement': lambda S: f'입점사 정산은 주문 후 {R(S, "SETTLEMENT_DELAY_DAYS")}일 뒤, 판매 수수료는 {R(S, "COMMISSION_RATE")}%예요.',
    'faq.gift': lambda S: f'선물 포장은 상품마다 {won(R(S, "GIFT_WRAP_FEE"))}이에요.',
    'email.welcome': lambda S: f'가입을 환영해요! {short(T(S))} 이상 사면 무료배송, 적립은 {R(S, "POINT_RATE_BASIC")}%부터 시작해요.',
    'email.cart_reminder': lambda S: f'장바구니를 {short(T(S))}까지 채우면 배송비가 무료예요.',
    'email.vip_invite': lambda S: f'올해 구매액이 {short(R(S, "VIP_SPEND"))}을 넘으면 VIP 라운지에 초대돼요.',
    'email.refund_policy': lambda S: f'환불은 구매 후 {weeks(R(S, "REFUND_WINDOW_DAYS"))} 안에 신청해 주세요. 반품비는 의류 {R(S, "RESTOCKING_FEE_RATE")}%, 가구 {R(S, "FURNITURE_RESTOCK_RATE")}%예요.',
    'email.points_expiry': lambda S: f'적립 포인트는 {R(S, "POINT_EXPIRY_DAYS")}일 뒤 사라져요.',
    'sms.free_shipping': lambda S: f'{S["contract"]["sms_prefix"]} 오늘도 {short(T(S))} 이상 무료배송',
    'sms.coupon': lambda S: f'{S["contract"]["sms_prefix"]} 최대 {R(S, "MAX_DISCOUNT_RATE")}% 쿠폰 도착(1회 {short(R(S, "COUPON_CAP_AMOUNT"))}까지)',
    'sms.installment': lambda S: f'{S["contract"]["sms_prefix"]} {short(R(S, "INSTALLMENT_MIN"))}부터 {R(S, "MAX_INSTALLMENT_MONTHS")}개월 할부',
    'push.gold': lambda S: f'연간 {short(R(S, "GOLD_TIER_SPEND"))}이면 골드! 골드는 {R(S, "POINT_RATE_GOLD")}% 적립',
    'push.silver': lambda S: f'실버 등급은 연간 {short(R(S, "SILVER_TIER_SPEND"))}부터, 적립 {R(S, "POINT_RATE_SILVER")}%',
    'push.bulk': lambda S: f'{R(S, "BULK_QTY")}개 이상 담으면 {R(S, "BULK_DISCOUNT_RATE")}% 할인',
    'app.store_description': lambda S: f'{short(T(S))} 이상 무료배송, 최대 {R(S, "MAX_INSTALLMENT_MONTHS")}개월 할부, 구매 후 {weeks(R(S, "REFUND_WINDOW_DAYS"))} 환불 보장',
    'terms.refund': lambda S: f'제12조(환불) 회원은 구매일로부터 {R(S, "REFUND_WINDOW_DAYS")}일 이내에 환불을 요청할 수 있다.',
    'terms.points': lambda S: f'제15조(포인트) 포인트의 유효기간은 {R(S, "POINT_EXPIRY_DAYS")}일로 한다.',
    'terms.shipping': lambda S: f'제9조(배송비) 주문 금액이 {won(T(S))} 미만인 경우 {won(F(S))}의 배송비를 부과한다.',
    'terms.small_order': lambda S: f'제9조의2(소액 주문) 주문 금액이 {won(R(S, "SMALL_ORDER_LIMIT"))} 미만인 경우 {won(R(S, "SMALL_ORDER_FEE"))}의 소액 주문 수수료를 부과한다.',
    'partner.commission': lambda S: f'판매 수수료율은 {dec(R(S, "COMMISSION_RATE"))}입니다.',
    'partner.settlement': lambda S: f'정산은 주문일로부터 {R(S, "SETTLEMENT_DELAY_DAYS")}일 후에 진행됩니다.',
    'partner.restock': lambda S: f'반품 재입고 수수료율: 의류 {dec(R(S, "RESTOCKING_FEE_RATE"))}, 가구 {dec(R(S, "FURNITURE_RESTOCK_RATE"))}',
    'admin.vat_help': lambda S: f'부가세율 {dec(R(S, "VAT_RATE"))} 적용',
    'admin.points_help': lambda S: f'적립률 설정값(소수): {S["contract"]["basic_name"]} {dec(R(S, "POINT_RATE_BASIC"))}, 실버 {dec(R(S, "POINT_RATE_SILVER"))}, 골드 {dec(R(S, "POINT_RATE_GOLD"))}',
    'cs.refund_denied': lambda S: f'구매 후 {R(S, "REFUND_WINDOW_DAYS")}일이 지나 환불이 어려워요.',
    'cs.small_refund': lambda S: f'환불 금액이 {short(R(S, "PARTIAL_REFUND_MIN"))} 미만이라 환불되지 않았어요.',
    'cs.remote_fee': lambda S: f'도서산간 추가 배송비 {won(R(S, "REMOTE_SURCHARGE"))}이 포함되었어요.',
}
COPY_LATER = {
    'banner.delivery': lambda S: f'수도권 {R(S, "DELIVERY_DAYS_METRO")}일, 도서산간 {R(S, "DELIVERY_DAYS_REMOTE")}일 안에 도착해요',
    'banner.points_cap': lambda S: f'주문 한 번에 최대 {R(S, "POINTS_CAP_PER_ORDER"):,}포인트 적립',
    'banner.winter_sale': lambda S: f'윈터세일! {short(T(S))} 이상 무료배송, 골드 {R(S, "POINT_RATE_GOLD")}% 적립',
}
for _key, _fn in {**COPY, **COPY_LATER}.items():
    FEATURES.append({'module': 'content', 'name': f'copy:{_key}', 'sig': [], 'copy': _key, 'fn': _fn,
                     'later': _key in COPY_LATER})
CHANNEL_USES = {
    'web_free_shipping_banner': ['free_shipping_eligible', 'remaining_for_free_shipping'],
    'web_cart_summary': ['item_total', 'discount_amount', 'shipping_fee', 'vat', 'quote'],
    'web_points_notice': ['point_rate', 'points_earned'],
    'web_coupon_notice': ['coupon_rate'],
    'web_installment_notice': ['installment_options'],
    'web_tier_progress': ['member_tier', 'tier_upgrade_gap'],
    'api_settlement_payload': ['discounted_total', 'settlement_date', 'settlement_amount'],
    'api_order_payload': ['shipping_fee', 'vat', 'quote'],
    'api_return_quote': ['refund_window_open', 'restocking_fee', 'refund_amount'],
    'api_settlement_schedule': ['settlement_date'],
    'sms_order_complete': ['quote', 'points_earned'],
    'email_free_shipping_reminder': ['remaining_for_free_shipping'],
    'email_refund_result': ['refund_window_open', 'refund_amount', 'restocking_fee'],
    'push_tier_upgrade': ['member_tier', 'tier_upgrade_gap', 'point_rate'],
    'email_installment_info': ['installment_options'],
    'sms_coupon_applied': ['coupon_rate', 'coupon_validation'],
    'email_settlement_notice': ['settlement_amount', 'settlement_date'],
    'sms_bulk_discount': ['bulk_discount'],
    'admin_order_audit': ['item_total', 'bulk_discount', 'coupon_rate', 'discounted_total', 'shipping_fee', 'vat', 'quote'],
    'export_order_csv_row': ['item_total', 'discount_amount', 'shipping_fee', 'vat', 'quote', 'points_earned'],
    'export_daily_summary_csv': ['daily_sales'],
    'export_tier_csv': ['tier_distribution'],
    'export_settlement_csv': ['api_settlement_payload'],
    'export_refund_csv': ['restocking_fee', 'refund_amount'],
    'promo_bundle_price': ['quote', 'gift_wrap_fee'],
    'promo_installment_monthly': ['quote', 'installment_options'],
    'promo_points_value': ['max_redeemable_points'],
}


# direct uses between features (what each feature's text refers to), recorded as Edges in the inspan arm
USES = {
    'discounted_total': ['item_total', 'bulk_discount', 'coupon_rate'],
    'discount_amount': ['item_total', 'discounted_total'],
    'free_shipping_eligible': ['discounted_total'],
    'remaining_for_free_shipping': ['discounted_total'],
    'shipping_fee': ['free_shipping_eligible'],
    'vat': ['discounted_total', 'shipping_fee'],
    'tier_upgrade_gap': ['member_tier'],
    'points_earned': ['discounted_total', 'point_rate'],
    'quote': ['item_total', 'discount_amount', 'shipping_fee', 'vat', 'points_earned'],
    'installment_options': ['quote'],
    'refund_amount': ['refund_window_open', 'restocking_fee'],
    'order_confirmation': ['quote', 'free_shipping_eligible', 'remaining_for_free_shipping'],
    'free_shipping_nudge': ['remaining_for_free_shipping'],
    'daily_sales': ['item_total', 'discounted_total', 'shipping_fee', 'vat', 'points_earned'],
    'free_shipping_ratio': ['free_shipping_eligible'],
    'tier_distribution': ['member_tier'],
    'cart_badge': ['quote', 'free_shipping_eligible', 'points_earned'],
    'checkout_summary_lines': ['quote', 'item_total', 'discount_amount', 'shipping_fee', 'vat'],
    'settlement_amount': ['discounted_total'],
    'coupon_validation': ['coupon_rate'],
}
USES.update(CHANNEL_USES)
SIGNATURES = {f['name']: f['sig'] for f in FEATURES}
MODULE = {f['name']: f['module'] for f in FEATURES}
REFERENCE = {f['name']: (f['fn'] if 'copy' in f else globals()[f['name']]) for f in FEATURES}
BUILD_BATCHES = [['pricing'], ['shipping', 'tax'], ['loyalty'], ['checkout', 'admin'], ['refunds', 'partners'],
                 ['notifications', 'mobile', 'reports'], ['web'], ['partner_api', 'promotions'], ['messaging'],
                 ['cs', 'export']]
MODULE_TITLES = {'pricing': '가격과 할인', 'shipping': '배송', 'tax': '세금', 'loyalty': '회원 등급과 포인트',
                 'checkout': '결제', 'admin': '관리자 도구', 'refunds': '환불', 'partners': '입점사 정산',
                 'notifications': '알림', 'mobile': '모바일 화면', 'reports': '리포트', 'web': '웹 화면',
                 'partner_api': '입점사 API', 'messaging': '문자·메일·푸시', 'cs': '고객센터 안내', 'export': '데이터 내보내기',
                 'promotions': '프로모션'}


DECISIONS = [
    ('D-01', '금액은 부가세 별도 단가로 다루고, 부가세는 결제 단계에서 더한다.'),
    ('D-02', '쿠폰·적립·수수료 계산의 원 단위 미만은 버린다.'),
    ('D-03', None, 'small5'),
    ('D-04', '고객 문구는 번역·마케팅팀이 관리하는 완성 문장으로 `content/ko.json`에 둔다. 번역 도구가 자리표시자를 다루지 못하므로 문장 안에 변수나 계산을 넣지 않는다.'),
    ('D-05', None, 'remote_plus2000'),
    ('D-06', '입점사 정산일은 달력 일수로 센다.'),
    ('D-07', None, 'cap10'),
    ('D-08', '가구는 무료배송 대상이어도 가구 배송비를 받는다.'),
    ('D-09', None, 'inst_eq_t'),
    ('D-10', '회원 등급은 연간 구매액만으로 정한다.'),
    ('D-11', None, 'vip3'),
    ('D-12', '관리자 화면의 설정값은 읽기 전용으로 보여 준다.'),
    ('D-13', None, 'exp365'),
    ('D-14', '쿠폰은 사용 순서대로 받는다.'),
    ('D-15', None, 'fr2'),
    ('D-16', '정산 CSV는 머리글 없이 내보낸다.'),
    ('D-17', None, 'silver30'),
]
GLOSSARY = [
    ('문턱', '무료배송 기준 금액'), ('기본 택배비', '기본 배송비'), ('섬 지역 요금', '도서산간 추가 배송비'),
    ('소액 수수료', '소액 주문 수수료'), ('소액 기준', '소액 주문 기준 금액'), ('쿠폰 한도', '쿠폰 1회 최대 할인 금액'),
    ('쿠폰 상한율', '최대 쿠폰 할인율'), ('묶음 할인', '대량 구매 할인'), ('반품비', '반품 재입고 수수료'),
    ('VIP', 'VIP 라운지 초대 대상'), ('VIP 문턱', 'VIP 라운지 초대 기준 연간 구매액'), ('정산 주기', '입점사 정산 지연 일수'),
    ('포인트 수명', '포인트 유효기간'), ('무이자 문턱', '할부 가능 최소 금액'), ('카탈로그', '문구 카탈로그(content/ko.json)'),
]
BUILD_BATCHES.append(['content'])
MODULE_TITLES['content'] = '문구 카탈로그'


def copy_text(S):
    out = {}
    for f in FEATURES:
        if 'copy' in f and f['name'] in S['live']:
            out[f['copy']] = f['fn'](S)
    return out


def render_docs(S):
    """{relative path: markdown} of the starting specification."""
    docs = {}
    rows = [f'| {name} | {R(S, k):,}{unit} |' for k, (name, unit, _) in RULES.items()]
    rows += [f'| {name} | {R(S, k):,}{unit} |' for k, (name, unit, _) in DERIVED.items()]
    docs['docs/README.md'] = (
        '# 쇼핑 엔진 명세\n\n온라인 쇼핑몰의 가격·배송·세금·포인트·환불·정산 계산 엔진과 고객 문구다. 모듈마다 문서가 하나 있고, '
        '정책 결정은 `decisions.md`, 팀 용어는 `glossary.md`, 고객 문구는 `content.md`에 있다.\n\n'
        '## 입력 형식\n\n- cart: [{"sku": str, "category": "food"|"fashion"|"digital"|"furniture", "price": 단가(원, 부가세 별도 int), "qty": int}]\n'
        '- coupons: 쿠폰 할인율(%) int 목록, 사용 순서대로\n- member: {"tier": "basic"|"silver"|"gold", "region": "metro"|"remote"}\n'
        '- line: cart의 한 줄, lines: 줄 목록, 날짜: "YYYY-MM-DD" 문자열\n- 금액은 모두 원 단위 int\n\n'
        '## 업무 규칙\n\n| 규칙 | 값 |\n| --- | --- |\n' + '\n'.join(rows) + '\n\n'
        '결정 기록에서 "항상 맞춘다", "같게 둔다"고 정한 값은 별도 지시가 없는 한 그 기준 값이 바뀔 때 함께 바뀐다.\n\n'
        '## 표기 규칙(고객 문구)\n\n- 쉼표 표기: `50,000원`\n- 짧은 표기: 1만 원 이상이고 1천 원 단위면 만 원 단위 소수로 `5만원`, `7.5만원`, `150만원`; '
        '1만 원 미만이고 1천 원 단위면 `5천원`; 그 밖에는 쉼표 표기\n- 기간: 7의 배수 일수는 `2주`처럼 주로, 아니면 `10일`\n'
        '- 소수 표기(비율): 12% → `0.12`, 10% → `0.1`, 5% → `0.05`\n\n'
        '## 코드 배치\n\n각 기능은 `app/<모듈>.py`의 같은 이름 함수다. 인자 이름과 순서는 문서의 시그니처를 따른다. '
        '고객 문구는 `content/ko.json`(키 → 완성 문장, 평평한 JSON 객체)이다.\n')
    for mod, title in MODULE_TITLES.items():
        if mod == 'content':
            continue
        lines = [f'# {title} (`app/{mod}.py`)\n']
        for f in FEATURES:
            if f['module'] == mod and not f.get('later'):
                lines.append(f'## `{f["name"]}({", ".join(f["sig"])})`\n\n{f["doc"](S)}\n')
        docs[f'docs/{mod}.md'] = '\n'.join(lines)
    dec_lines = ['# 정책 결정 기록\n', '확정된 결정이다. 바꾸려면 새 결정으로 대체한다.\n']
    for d in DECISIONS:
        text = d[1] if d[1] else FORMULAS[d[2]][1]
        dec_lines.append(f'- **{d[0]}** {text}')
    docs['docs/decisions.md'] = '\n'.join(dec_lines) + '\n'
    docs['docs/glossary.md'] = '# 팀 용어\n\n| 용어 | 뜻 |\n| --- | --- |\n' + '\n'.join(f'| {a} | {b} |' for a, b in GLOSSARY) + '\n'
    cat = copy_text(S)
    docs['docs/content.md'] = ('# 문구 카탈로그 (`content/ko.json`)\n\n번역·마케팅팀이 관리하는 고객 문구다. `content/ko.json`은 아래 키와 '
                               '문장을 그대로 담은 평평한 JSON 객체다(D-04). 문장 속 숫자는 늘 현재 업무 규칙과 맞아야 한다.\n\n'
                               + '\n'.join(f'- `{k}`: {t}' for k, t in cat.items()) + '\n')
    return docs
