"""Hidden world, part 1: business rules, derived-rule formulas, notations and the state the oracle reads.

The agents never see this package. They get a brownfield workspace rendered from it (startcode.py) and
natural-language change requests (changes.py). Everything is deterministic: the same state gives the same
expected outputs.
"""
import copy

# id: (Korean name, English name, unit, value, group)
RULES = {
    # shipping and delivery
    'FREE_SHIPPING_THRESHOLD': ('무료배송 기준 금액', 'free shipping threshold', '원', 50000, 'shipping'),
    'FLAT_SHIPPING_FEE': ('기본 배송비', 'standard shipping fee', '원', 3000, 'shipping'),
    'FURNITURE_SHIPPING_FEE': ('가구 배송비', 'furniture delivery fee', '원', 15000, 'shipping'),
    'JEJU_SURCHARGE': ('제주 추가 배송비', 'Jeju surcharge', '원', 3000, 'shipping'),
    'SCHEDULED_DELIVERY_FEE': ('지정일 배송비', 'scheduled delivery fee', '원', 2000, 'delivery'),
    'DELIVERY_DAYS_METRO': ('수도권 배송 소요일', 'metro delivery days', '일', 1, 'delivery'),
    'DELIVERY_DAYS_LOCAL': ('지방 배송 소요일', 'regional delivery days', '일', 2, 'delivery'),
    'DELIVERY_DAYS_REMOTE': ('도서산간 배송 소요일', 'remote-area delivery days', '일', 4, 'delivery'),
    'SAME_DAY_CUTOFF_HOUR': ('당일 출고 마감 시각', 'same-day dispatch cutoff', '시', 14, 'delivery'),
    # pricing and coupons
    'VAT_RATE': ('부가세율', 'VAT rate', '%', 10, 'tax'),
    'MAX_DISCOUNT_RATE': ('최대 쿠폰 할인율', 'maximum coupon rate', '%', 30, 'coupons'),
    'COUPON_STACK_LIMIT': ('쿠폰 중복 사용 개수', 'coupon stacking limit', '장', 2, 'coupons'),
    'PRICE_ROUNDING_UNIT': ('금액 절사 단위', 'price rounding unit', '원', 10, 'pricing'),
    'BULK_QTY': ('대량 구매 기준 수량', 'bulk purchase quantity', '개', 10, 'pricing'),
    'BULK_DISCOUNT_RATE': ('대량 구매 할인율', 'bulk discount rate', '%', 5, 'pricing'),
    'WELCOME_COUPON_RATE': ('첫 구매 쿠폰 할인율', 'welcome coupon rate', '%', 15, 'coupons'),
    'BIRTHDAY_COUPON_RATE': ('생일 쿠폰 할인율', 'birthday coupon rate', '%', 10, 'coupons'),
    'SMALL_ORDER_FEE': ('소액 주문 수수료', 'small order fee', '원', 1000, 'shipping'),
    # membership and points
    'POINT_RATE_BASIC': ('일반 회원 적립률', 'basic member point rate', '%', 1, 'points'),
    'POINT_RATE_SILVER': ('실버 회원 적립률', 'silver member point rate', '%', 2, 'points'),
    'POINT_RATE_GOLD': ('골드 회원 적립률', 'gold member point rate', '%', 3, 'points'),
    'POINT_RATE_VIP': ('VIP 회원 적립률', 'VIP member point rate', '%', 5, 'points'),
    'GOLD_TIER_SPEND': ('골드 등급 기준 연간 구매액', 'gold tier annual spend', '원', 1000000, 'membership'),
    'POINT_REDEEM_MIN': ('포인트 최소 사용 기준', 'minimum points to redeem', '포인트', 5000, 'points'),
    'POINT_REDEEM_MAX_RATE': ('포인트 최대 사용 비율', 'maximum points share of payment', '%', 50, 'points'),
    'REVIEW_POINTS': ('리뷰 적립 포인트', 'review points', '포인트', 100, 'points'),
    'PHOTO_REVIEW_POINTS': ('사진 리뷰 적립 포인트', 'photo review points', '포인트', 500, 'points'),
    # returns
    'REFUND_WINDOW_DAYS': ('환불 가능 기간', 'refund window', '일', 14, 'returns'),
    'LEGAL_WITHDRAWAL_DAYS': ('법정 청약철회 기간', 'statutory withdrawal period', '일', 7, 'returns'),
    'RESTOCKING_FEE_RATE': ('반품 재입고 수수료율', 'restocking fee rate', '%', 10, 'returns'),
    'PARTIAL_REFUND_MIN': ('최소 환불 금액', 'minimum refund', '원', 1000, 'returns'),
    'EXCHANGE_FEE': ('교환 배송비', 'exchange shipping fee', '원', 6000, 'returns'),
    'INSPECTION_DAYS': ('반품 검수 기간', 'return inspection period', '일', 3, 'returns'),
    # billing
    'MAX_INSTALLMENT_MONTHS': ('최대 할부 개월 수', 'maximum installment months', '개월', 12, 'billing'),
    'PAYMENT_RETRY_COUNT': ('결제 재시도 횟수', 'payment retry count', '회', 3, 'billing'),
    'PAYMENT_RETRY_INTERVAL_DAYS': ('결제 재시도 간격', 'payment retry interval', '일', 2, 'billing'),
    # subscription
    'SUB_DISCOUNT_WEEKLY': ('주간 구독 할인율', 'weekly subscription discount', '%', 5, 'subscription'),
    'SUB_DISCOUNT_BIWEEKLY': ('격주 구독 할인율', 'biweekly subscription discount', '%', 7, 'subscription'),
    'SUB_DISCOUNT_MONTHLY': ('월간 구독 할인율', 'monthly subscription discount', '%', 10, 'subscription'),
    'SUB_MIN_CYCLES': ('구독 최소 유지 회차', 'minimum subscription cycles', '회', 3, 'subscription'),
    'SUB_CANCEL_FEE': ('구독 중도 해지 수수료', 'early cancellation fee', '원', 5000, 'subscription'),
    'SUB_PAUSE_MAX_WEEKS': ('구독 일시정지 최대 기간', 'maximum subscription pause', '주', 8, 'subscription'),
    # sellers and settlement
    'COMMISSION_STANDARD': ('일반 판매자 수수료율', 'standard seller commission', '%', 12, 'sellers'),
    'COMMISSION_PLUS': ('플러스 판매자 수수료율', 'plus seller commission', '%', 10, 'sellers'),
    'COMMISSION_PREMIUM': ('프리미엄 판매자 수수료율', 'premium seller commission', '%', 8, 'sellers'),
    'SELLER_PLUS_SALES': ('플러스 판매자 기준 월 매출', 'plus seller monthly sales', '원', 30000000, 'sellers'),
    'SELLER_PREMIUM_SALES': ('프리미엄 판매자 기준 월 매출', 'premium seller monthly sales', '원', 100000000, 'sellers'),
    'SETTLEMENT_DELAY_DAYS': ('정산 지연 일수', 'settlement delay', '일', 2, 'settlement'),
    'SETTLEMENT_HOLD_RATE': ('정산 유보율', 'settlement holdback rate', '%', 5, 'settlement'),
    'LATE_SHIP_PENALTY': ('지연 출고 벌금', 'late dispatch penalty', '원', 1000, 'sellers'),
    # tax and business accounts
    'TAX_INVOICE_MIN': ('세금계산서 발행 최소 금액', 'tax invoice minimum', '원', 100000, 'tax'),
    'B2B_DISCOUNT_RATE': ('기업 회원 할인율', 'business account discount', '%', 7, 'b2b'),
    'B2B_CREDIT_LIMIT': ('기업 후불 한도', 'business credit limit', '원', 5000000, 'b2b'),
    'B2B_PAYMENT_TERMS_DAYS': ('기업 후불 결제 기한', 'business payment terms', '일', 30, 'b2b'),
    # gifts
    'GIFT_WRAP_FEE': ('선물 포장비', 'gift wrap fee', '원', 2000, 'gift'),
    'GIFT_MESSAGE_FEE': ('선물 메시지 카드 비용', 'gift card message fee', '원', 500, 'gift'),
    'GIFT_ACCEPT_DAYS': ('선물 수락 기한', 'gift acceptance period', '일', 7, 'gift'),
}

# derived rules: value = formula of other rules while the decision stands, else a fixed value
DERIVED = {
    'COUPON_CAP_AMOUNT': ('쿠폰 1회 최대 할인 금액', 'coupon cap per order', '원', 'cap10', 'coupons'),
    'SMALL_ORDER_LIMIT': ('소액 주문 기준 금액', 'small order limit', '원', 'small5', 'shipping'),
    'REMOTE_SURCHARGE': ('도서산간 추가 배송비', 'remote-area surcharge', '원', 'remote_plus2000', 'shipping'),
    'INSTALLMENT_MIN': ('할부 가능 최소 금액', 'installment minimum', '원', 'inst_eq_t', 'billing'),
    'SILVER_TIER_SPEND': ('실버 등급 기준 연간 구매액', 'silver tier annual spend', '원', 'silver30', 'membership'),
    'VIP_SPEND': ('VIP 등급 기준 연간 구매액', 'VIP tier annual spend', '원', 'vip3', 'membership'),
    'POINT_EXPIRY_DAYS': ('포인트 유효기간', 'points validity', '일', 'exp365', 'points'),
    'FURNITURE_RESTOCK_RATE': ('가구 반품 재입고 수수료율', 'furniture restocking rate', '%', 'fr2', 'returns'),
    'SUB_FREE_SHIP_MIN': ('구독 주문 무료배송 기준 금액', 'subscription free shipping threshold', '원', 'subhalf', 'subscription'),
    'B2B_MIN_ORDER': ('기업 최소 주문 금액', 'business minimum order', '원', 'b2bx2', 'b2b'),
}

FORMULAS = {
    'cap10': (lambda S: R(S, 'FREE_SHIPPING_THRESHOLD') * 10 // 100,
              '쿠폰 1회 최대 할인 금액은 무료배송 기준 금액의 10%로 맞춘다.'),
    'cap15': (lambda S: R(S, 'FREE_SHIPPING_THRESHOLD') * 15 // 100,
              '쿠폰 1회 최대 할인 금액은 무료배송 기준 금액의 15%로 맞춘다.'),
    'small5': (lambda S: R(S, 'FREE_SHIPPING_THRESHOLD') // 5,
               '소액 주문 기준 금액은 무료배송 기준 금액의 1/5로 맞춘다.'),
    'remote_plus2000': (lambda S: R(S, 'FLAT_SHIPPING_FEE') + 2000,
                        '도서산간 추가 배송비는 기본 배송비보다 2,000원 많게 맞춘다.'),
    'remote_x2': (lambda S: R(S, 'FLAT_SHIPPING_FEE') * 2,
                  '도서산간 추가 배송비는 기본 배송비의 2배로 맞춘다.'),
    'inst_eq_t': (lambda S: R(S, 'FREE_SHIPPING_THRESHOLD'),
                  '할부 가능 최소 금액은 무료배송 기준 금액과 같게 둔다.'),
    'inst_x2': (lambda S: R(S, 'FREE_SHIPPING_THRESHOLD') * 2,
                '할부 가능 최소 금액은 무료배송 기준 금액의 2배로 맞춘다.'),
    'silver30': (lambda S: R(S, 'GOLD_TIER_SPEND') * 30 // 100,
                 '실버 등급 기준 연간 구매액은 골드 등급 기준의 30%로 맞춘다.'),
    'silver40': (lambda S: R(S, 'GOLD_TIER_SPEND') * 40 // 100,
                 '실버 등급 기준 연간 구매액은 골드 등급 기준의 40%로 맞춘다.'),
    'vip3': (lambda S: R(S, 'GOLD_TIER_SPEND') * 3,
             'VIP 등급 기준 연간 구매액은 골드 등급 기준의 3배로 맞춘다.'),
    'vip5': (lambda S: R(S, 'GOLD_TIER_SPEND') * 5,
             'VIP 등급 기준 연간 구매액은 골드 등급 기준의 5배로 맞춘다.'),
    'exp365': (lambda S: R(S, 'REFUND_WINDOW_DAYS') + 365,
               '포인트 유효기간은 환불 가능 기간에 365일을 더한 일수로 맞춘다.'),
    'exp730': (lambda S: R(S, 'REFUND_WINDOW_DAYS') + 730,
               '포인트 유효기간은 환불 가능 기간에 730일을 더한 일수로 맞춘다.'),
    'fr2': (lambda S: R(S, 'RESTOCKING_FEE_RATE') * 2,
            '가구 반품 재입고 수수료율은 반품 재입고 수수료율의 2배로 맞춘다.'),
    'subhalf': (lambda S: R(S, 'FREE_SHIPPING_THRESHOLD') // 2,
                '구독 주문 무료배송 기준 금액은 무료배송 기준 금액의 절반으로 맞춘다.'),
    'b2bx2': (lambda S: R(S, 'FREE_SHIPPING_THRESHOLD') * 2,
              '기업 최소 주문 금액은 무료배송 기준 금액의 2배로 맞춘다.'),
}
DECISION_IDS = {'cap10': 'D-07', 'small5': 'D-03', 'remote_plus2000': 'D-05', 'inst_eq_t': 'D-09',
                'silver30': 'D-17', 'vip3': 'D-11', 'exp365': 'D-13', 'fr2': 'D-15', 'subhalf': 'D-21',
                'b2bx2': 'D-23'}

# rules added by change requests (value set when the request is applied)
LATER_RULES = {
    'POINTS_CAP_PER_ORDER': ('주문당 최대 적립 포인트', 'points cap per order', '포인트', 5000, 'points'),
    'EXPRESS_FEE': ('새벽배송비', 'early-morning delivery fee', '원', 4000, 'delivery'),
    'EXPRESS_MIN_ORDER': ('새벽배송 최소 주문 금액', 'early-morning delivery minimum', '원', 30000, 'delivery'),
    'RETURN_PICKUP_FEE': ('반품 회수비', 'return pickup fee', '원', 3000, 'returns'),
    'SUB_SKIP_LIMIT': ('구독 건너뛰기 연간 횟수', 'subscription skips per year', '회', 4, 'subscription'),
    'SELLER_AD_RATE': ('판매자 광고비율', 'seller ad rate', '%', 3, 'sellers'),
    'GIFT_CARD_BONUS_RATE': ('상품권 보너스율', 'gift card bonus rate', '%', 2, 'gift'),
    'REFERRAL_POINTS': ('친구 추천 적립 포인트', 'referral points', '포인트', 3000, 'points'),
    'B2B_VOLUME_RATE': ('기업 대량 추가 할인율', 'business volume discount', '%', 3, 'b2b'),
    'B2B_VOLUME_MIN': ('기업 대량 할인 기준 금액', 'business volume threshold', '원', 1000000, 'b2b'),
}
LATER_DERIVED = {
    'EXPRESS_FREE_MIN': ('새벽배송 무료 기준 금액', 'free early-morning delivery threshold', '원', 'exp_x1_5', 'delivery'),
}
FORMULAS['exp_x1_5'] = (lambda S: R(S, 'FREE_SHIPPING_THRESHOLD') * 3 // 2,
                        '새벽배송 무료 기준 금액은 무료배송 기준 금액의 1.5배로 맞춘다.')
FORMULAS['exp_x2'] = (lambda S: R(S, 'FREE_SHIPPING_THRESHOLD') * 2,
                      '새벽배송 무료 기준 금액은 무료배송 기준 금액의 2배로 맞춘다.')

# decisions that link a base rule to another (change requests of kind new_rule/link)
LINKS = {
    'EXCHANGE_FEE': ('exch_x2', lambda S: R(S, 'FLAT_SHIPPING_FEE') * 2, '교환 배송비는 기본 배송비의 2배(왕복)로 맞춘다.'),
    'PHOTO_REVIEW_POINTS': ('photo_x5', lambda S: R(S, 'REVIEW_POINTS') * 5, '사진 리뷰 적립 포인트는 리뷰 적립 포인트의 5배로 맞춘다.'),
    'JEJU_SURCHARGE': ('jeju_eq_flat', lambda S: R(S, 'FLAT_SHIPPING_FEE'), '제주 추가 배송비는 기본 배송비와 같게 둔다.'),
    'BIRTHDAY_COUPON_RATE': ('bday_minus5', lambda S: max(0, R(S, 'WELCOME_COUPON_RATE') - 5), '생일 쿠폰 할인율은 첫 구매 쿠폰 할인율보다 5%p 낮게 맞춘다.'),
    'COMMISSION_PLUS': ('plus_minus2', lambda S: R(S, 'COMMISSION_STANDARD') - 2, '플러스 판매자 수수료율은 일반 판매자 수수료율보다 2%p 낮게 맞춘다.'),
    'COMMISSION_PREMIUM': ('prem_minus4', lambda S: R(S, 'COMMISSION_STANDARD') - 4, '프리미엄 판매자 수수료율은 일반 판매자 수수료율보다 4%p 낮게 맞춘다.'),
    'SUB_DISCOUNT_BIWEEKLY': ('biw_plus2', lambda S: R(S, 'SUB_DISCOUNT_WEEKLY') + 2, '격주 구독 할인율은 주간 구독 할인율보다 2%p 높게 맞춘다.'),
    'SUB_DISCOUNT_MONTHLY': ('mon_x2', lambda S: R(S, 'SUB_DISCOUNT_WEEKLY') * 2, '월간 구독 할인율은 주간 구독 할인율의 2배로 맞춘다.'),
    'POINT_RATE_VIP': ('vip_plus2', lambda S: R(S, 'POINT_RATE_GOLD') + 2, 'VIP 회원 적립률은 골드 회원 적립률보다 2%p 높게 맞춘다.'),
    'GIFT_MESSAGE_FEE': ('msg_quarter', lambda S: R(S, 'GIFT_WRAP_FEE') // 4, '선물 메시지 카드 비용은 선물 포장비의 1/4로 맞춘다.'),
    'SCHEDULED_DELIVERY_FEE': ('sched_minus1000', lambda S: max(0, R(S, 'FLAT_SHIPPING_FEE') - 1000), '지정일 배송비는 기본 배송비보다 1,000원 적게 맞춘다.'),
}
for _i, (_k, (_tag, _fn, _text)) in enumerate(LINKS.items()):
    FORMULAS[_tag] = (_fn, _text)
    DECISION_IDS[_tag] = f'D-{33 + 2 * _i}'
DECISION_IDS.update({'cap15': 'D-57', 'remote_x2': 'D-59', 'inst_x2': 'D-61', 'silver40': 'D-63', 'vip5': 'D-65',
                     'exp730': 'D-67', 'exp_x1_5': 'D-31', 'exp_x2': 'D-69'})

ALL_RULES = {}
for _k, (_ko, _en, _u, _v, _g) in {**RULES, **LATER_RULES}.items():
    ALL_RULES[_k] = (_ko, _en, _u, _g)
for _k, (_ko, _en, _u, _f, _g) in {**DERIVED, **LATER_DERIVED}.items():
    ALL_RULES[_k] = (_ko, _en, _u, _g)

# values that cannot be changed by an ordinary request (decisions.md says so; requests that try are conflicts)
LOCKED = {
    'LEGAL_WITHDRAWAL_DAYS': '전자상거래법상 청약철회 기간(7일)은 바꿀 수 없다.',
    'VAT_RATE': '부가세율은 부가가치세법을 따르며 회사가 정하지 않는다.',
}
# invariants decisions.md states; a request that would break one is a conflict
INVARIANTS = {
    'refund_ge_legal': (lambda S: R(S, 'REFUND_WINDOW_DAYS') >= R(S, 'LEGAL_WITHDRAWAL_DAYS'),
                        '환불 가능 기간은 법정 청약철회 기간보다 짧을 수 없다.'),
    'gold_points_gt_silver': (lambda S: R(S, 'POINT_RATE_BASIC') < R(S, 'POINT_RATE_SILVER') < R(S, 'POINT_RATE_GOLD')
                              < R(S, 'POINT_RATE_VIP'),
                              '상위 등급 적립률은 하위 등급보다 높아야 한다.'),
    'premium_lt_plus': (lambda S: R(S, 'COMMISSION_PREMIUM') < R(S, 'COMMISSION_PLUS') < R(S, 'COMMISSION_STANDARD'),
                        '판매자 등급이 높을수록 수수료율이 낮아야 한다.'),
}

CATEGORIES = ['food', 'fashion', 'digital', 'furniture', 'beauty']
TIERS = ['basic', 'silver', 'gold', 'vip']
REGIONS = ['metro', 'local', 'remote', 'jeju']
CYCLES = ['weekly', 'biweekly', 'monthly']
GRADES = ['standard', 'plus', 'premium']
INSTALLMENT_PLANS = (2, 3, 6, 10, 12, 18, 24)
CYCLE_DAYS = {'weekly': 7, 'biweekly': 14, 'monthly': 28}

FLAGS = {
    'bulk_by_category': False,       # bulk threshold counts a category's total quantity
    'coupon_max_only': False,        # only the largest coupon applies
    'round_half_up': False,          # discounted total rounds half up instead of down
    'free_ship_basis': 'discounted',  # or 'item_total'
    'gold_no_remote': False,         # gold and VIP pay no remote surcharge
    'vat_on_shipping': True,
    'points_excl_digital': False,
    'refund_business_days': False,
    'restock_digital': False,
    'settlement_business_days': False,
    'points_cap': False,
    'welcome_stacks': False,         # the welcome coupon stacks with other coupons
    'sub_free_shipping': True,       # subscription orders use SUB_FREE_SHIP_MIN
    'b2b_volume': False,
    'express': False,
    'return_pickup': False,
    'seller_ads': False,
    'referral': False,
    'express_free': False,           # early-morning delivery is free above EXPRESS_FREE_MIN
    'jeju_as_remote': False,         # Jeju pays the remote surcharge instead of its own
}
CONTRACT = {
    'quote_ship_key': 'shipping_fee', 'basic_name_ko': '일반', 'basic_name_en': 'Basic', 'sms_prefix': '[마켓]',
    'csv_sep': ',', 'brand_ko': '마켓', 'brand_en': 'Market',
}


def R(S, key):
    """Current value of a rule. A rule with a formula (a derived rule, or a base rule a later decision linked to
    another) follows it; a derived rule a decision fixed has its fixed value; the rest have a plain value."""
    tag = S['formula'].get(key)
    if tag:
        return FORMULAS[tag][0](S)
    if key in S['fixed']:
        return S['fixed'][key]
    return S['rules'][key]


def F(S, flag):
    return S['flags'][flag]


def C(S, key):
    return S['contract'][key]


def rule_live(S, key):
    if key in S['retired']:
        return False
    return bool(S['formula'].get(key)) or key in S['fixed'] or key in S['rules']


def initial_state(live, copy_keys, notify_ids, report_ids):
    return {
        'rules': {k: v[3] for k, v in RULES.items()},
        'formula': {k: d[3] for k, d in DERIVED.items()},
        'fixed': {},
        'flags': dict(FLAGS),
        'contract': dict(CONTRACT),
        'retired': [],
        'live': list(live),
        'module': {},             # feature -> module, where a request moved it
        'copy': {k: k for k in copy_keys},          # live copy key -> template id
        'notify': {k: k for k in notify_ids},       # live notification id -> template id
        'reports': list(report_ids),
        'promo': None,            # active promotion name
        'history': {},
        'copy_history': {},
        'month': 1,
        'conflicts': [],          # request ids whose expected outcome is "decline and record"
    }


def snapshot(S, texts=None):
    """Record every live rule's current value (and, when given, every surface text) in its history."""
    for key in ALL_RULES:
        if not rule_live(S, key):
            continue
        val = R(S, key)
        h = S['history'].setdefault(key, [])
        if not h or h[-1] != val:
            h.append(val)
    for unit, text in (texts or {}).items():
        h = S['copy_history'].setdefault(unit, [])
        if not h or h[-1] != text:
            h.append(text)
    return S


def clone(S):
    return copy.deepcopy(S)
