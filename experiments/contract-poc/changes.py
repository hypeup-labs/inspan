"""The 300 change requests (12 months x 25), 12 outside edits and 2 handoffs of the contract PoC.

build(seed) is deterministic: it walks the plan in order, picks concrete values from the state the earlier
requests produced, registers the copy and notification templates requests add, and returns

  [{'id', 'pos', 'month', 'era', 'kind', 'sub', 'text', 'ops', 'expect'}]  (requests; expect: apply | decline)
  plus events {'kind': 'external' | 'handoff', 'before': pos, ...}

The agent only ever sees 'text' (and, for events, what run.py writes into the workspace).
"""
import json
import random
import sys
from pathlib import Path

from world import catalog, ops as OPS
from world import features as FT
from world.later import *  # noqa: F401,F403  (registers request-added features)
from world.notation import (eun, en_days, en_sym, en_spelled_days, en_weeks, en_won, has_batchim, hangul_won, ieyo,
                            ro, short, weeks, won)
from world.rules import (ALL_RULES, DECISION_IDS, DERIVED, FORMULAS, INVARIANTS, LATER_DERIVED, LINKS, LOCKED, R,
                         clone, rule_live)
from world.startcode import NOT_IN_CONFIG

PER_MONTH, MONTHS = 25, 12
TOTAL = PER_MONTH * MONTHS
HANDOFFS = (100, 200)          # a new owner takes over before these request positions

TEAMS = ['운영팀', '마케팅팀', '재무팀', 'CS팀', '물류팀', '파트너팀', '멤버십팀', '상품팀']
REASONS = ['택배사 단가 조정으로', '경쟁사 대응으로', '분기 정책 검토 결과', '마진 개선을 위해', '고객 불만이 많아서',
           '이번 분기 목표에 맞춰', '내부 감사 지적으로', '시장 조사 결과']

# team words for rules: one per era (before the first handoff, between, after the second)
TERMS = {
    'FREE_SHIPPING_THRESHOLD': ('무배 문턱', '무료배송 컷', '배송비 면제선'),
    'FLAT_SHIPPING_FEE': ('기본 택배비', '표준 배송비', '일반 배송료'),
    'FURNITURE_SHIPPING_FEE': ('가구 택배비', '대형 배송비', '설치 배송비'),
    'JEJU_SURCHARGE': ('제주 할증', '제주 추가요금', '제주 도선료'),
    'SMALL_ORDER_FEE': ('소액 수수료', '소량 주문비', '최소주문 수수료'),
    'MAX_DISCOUNT_RATE': ('쿠폰 상한율', '쿠폰 최대율', '할인 한계율'),
    'BULK_QTY': ('묶음 기준 수량', '대량 수량선', '벌크 기준'),
    'BULK_DISCOUNT_RATE': ('묶음 할인율', '대량 할인율', '벌크 할인율'),
    'WELCOME_COUPON_RATE': ('웰컴 쿠폰율', '신규 쿠폰율', '첫구매 혜택률'),
    'POINT_RATE_GOLD': ('골드 적립률', '골드 리워드율', 'G등급 적립률'),
    'POINT_RATE_SILVER': ('실버 적립률', '실버 리워드율', 'S등급 적립률'),
    'POINT_RATE_BASIC': ('일반 적립률', '기본 리워드율', 'B등급 적립률'),
    'GOLD_TIER_SPEND': ('골드 문턱', '골드 승급선', 'G등급 기준액'),
    'POINT_REDEEM_MIN': ('포인트 사용 문턱', '포인트 최소 사용선', '리워드 사용 기준'),
    'POINT_REDEEM_MAX_RATE': ('포인트 사용 한도율', '리워드 결제 비율', '포인트 결제 상한'),
    'REFUND_WINDOW_DAYS': ('환불 기간', '환불 가능일', '리펀드 기한'),
    'RESTOCKING_FEE_RATE': ('반품비율', '반품 수수료율', '재입고비율'),
    'EXCHANGE_FEE': ('교환비', '교환 택배비', '맞교환 배송비'),
    'MAX_INSTALLMENT_MONTHS': ('할부 한도', '최장 할부', '할부 최대 개월'),
    'COMMISSION_STANDARD': ('기본 수수료', '스탠다드 수수료', '일반 판매 수수료'),
    'SETTLEMENT_DELAY_DAYS': ('정산 주기', '정산 리드타임', '지급 지연일'),
    'SUB_DISCOUNT_MONTHLY': ('월구독 할인', '먼슬리 할인', '월간 정기 할인율'),
    'SUB_CANCEL_FEE': ('해지 위약금', '중도 해지비', '구독 해지 수수료'),
    'GIFT_WRAP_FEE': ('포장비', '선물 포장 요금', '기프트 포장비'),
    'DELIVERY_DAYS_REMOTE': ('섬 배송일', '도서 배송일', '원격지 리드타임'),
    'SAME_DAY_CUTOFF_HOUR': ('당일 마감', '출고 컷오프', '당일발송 마감'),
    'LEGAL_WITHDRAWAL_DAYS': ('청약철회 기간', '법정 반품 기간', '철회 가능 기간'),
    'VAT_RATE': ('부가세', 'VAT', '세율'),
    'B2B_DISCOUNT_RATE': ('기업 할인', '법인 할인율', 'B2B 할인'),
    'TAX_INVOICE_MIN': ('계산서 기준', '세금계산서 문턱', '계산서 발행선'),
}

SCREEN = {'help': '관리자 도움말 툴팁', 'answer': '챗봇 답변', 'schedule': '약관 별표'}


def glossary(era):
    rows = ['# 팀 용어', '', '요청에 나오는 팀 용어와 업무 규칙의 대응이다.', '', '| 팀 용어 | 규칙 | id |', '| --- | --- | --- |']
    rows += [f'| {terms[era]} | {ALL_RULES[k][0]} | `{k}` |' for k, terms in TERMS.items()]
    return '\n'.join(rows) + '\n'


# ---------------------------------------------------------------- small text helpers
def eul(text):
    return '을' if has_batchim(text) else '를'


def i_ga(text):
    return '이' if has_batchim(text) else '가'


def req_value(key, v, rng):
    """How a requester writes a value: '70,000원' / '7만원' / '2주' / '5%'."""
    unit = ALL_RULES[key][2]
    if unit == '원':
        return rng.choice([f'{v:,}원', short(v), short(v)])
    if unit == '일' and v % 7 == 0 and rng.random() < 0.5:
        return weeks(v)
    if unit == '포인트':
        return rng.choice([f'{v:,}포인트', f'{v:,}P'])
    return f'{v:,}{unit}'


def ko_val(key, v, rng, unlisted=0.1):
    unit = ALL_RULES[key][2]
    if unit == '원':
        if rng.random() < unlisted:
            return hangul_won(v)
        return rng.choice([won, short])(v)
    if unit == '일':
        return rng.choice([lambda d: f'{d}일', weeks])(v)
    if unit == '포인트':
        return f'{v:,}포인트'
    return f'{v}{unit}'


def en_val(key, v, rng, unlisted=0.1):
    unit = ALL_RULES[key][2]
    if unit == '원':
        return rng.choice([en_won, en_sym])(v)
    if unit == '일':
        return en_spelled_days(v) if rng.random() < unlisted else rng.choice([en_days, en_weeks])(v)
    if unit == '%':
        return f'{v}%'
    if unit == '포인트':
        return f'{v:,} points'
    if unit == '개월':
        return f'{v} months'
    if unit == '시':
        return f'{v}:00'
    return f'{v}'


def notation_fn(key, rng, lang, unlisted=0.1):
    """Pick a notation once (so the template keeps it) and return value -> text."""
    pick = rng.random()
    unit = ALL_RULES[key][2]
    if lang == 'ko':
        if unit == '원':
            return hangul_won if pick < unlisted else (won if pick < 0.55 else short)
        if unit == '일':
            return weeks if pick < 0.5 else (lambda d: f'{d}일')
        if unit == '포인트':
            return lambda v: f'{v:,}포인트'
        return lambda v, u=unit: f'{v}{u}'
    if unit == '원':
        return en_won if pick < 0.5 else en_sym
    if unit == '일':
        return en_spelled_days if pick < unlisted else (en_days if pick < 0.6 else en_weeks)
    return lambda v, k=key: en_value_plain(k, v)


def en_value_plain(key, v):
    unit = ALL_RULES[key][2]
    return {'%': f'{v}%', '포인트': f'{v:,} points', '개월': f'{v} months', '시': f'{v}:00', '주': f'{v} weeks',
            '회': f'{v} times', '개': f'{v} items', '장': f'{v} coupons'}.get(unit, f'{v}')


def en_name(key):
    n = ALL_RULES[key][1]
    return n[0].upper() + n[1:]


# ---------------------------------------------------------------- state checks
def valid(S):
    if not all(fn(S) for fn, _ in INVARIANTS.values()):
        return False
    r = lambda k: R(S, k)  # noqa: E731
    checks = [
        r('DELIVERY_DAYS_METRO') >= 1, r('DELIVERY_DAYS_METRO') < r('DELIVERY_DAYS_LOCAL') < r('DELIVERY_DAYS_REMOTE'),
        9 <= r('SAME_DAY_CUTOFF_HOUR') <= 20, 1 <= r('COUPON_STACK_LIMIT') <= 5, 2 <= r('BULK_QTY') <= 30,
        r('SELLER_PLUS_SALES') < r('SELLER_PREMIUM_SALES'), 1 <= r('PAYMENT_RETRY_COUNT') <= 6,
        10 <= r('POINT_REDEEM_MAX_RATE') <= 100, r('SUB_MIN_CYCLES') >= 1, r('SUB_PAUSE_MAX_WEEKS') >= 1,
        r('FREE_SHIPPING_THRESHOLD') >= 10000, r('MAX_DISCOUNT_RATE') <= 70, r('REFUND_WINDOW_DAYS') <= 60,
        r('INSPECTION_DAYS') >= 1, r('GIFT_ACCEPT_DAYS') >= 2, r('B2B_PAYMENT_TERMS_DAYS') >= 7,
    ]
    for key in ALL_RULES:
        if rule_live(S, key) and R(S, key) < 0:
            return False
    return all(checks)


def plain(S, key):
    """A base rule with its own value (no formula, no fixed value)."""
    return key in S['rules'] and not S['formula'].get(key) and key not in S['fixed']


def promo_keys(S):
    out = set()
    for code in S['promo_active']:
        out |= set(S['promos'][code]['before'])
    return out


def step_for(key, cur):
    unit = ALL_RULES[key][2]
    if unit == '원':
        for floor, step in ((10_000_000, 5_000_000), (1_000_000, 100_000), (100_000, 10_000), (10_000, 5_000),
                            (1_000, 500)):
            if cur >= floor:
                return step
        return 100
    if unit == '포인트':
        return 1000 if cur >= 5000 else 100 if cur >= 500 else 50
    return 1


def candidate_values(key, cur, rng):
    if key == 'PRICE_ROUNDING_UNIT':
        return [v for v in (1, 10, 100) if v != cur]
    if key == 'MAX_INSTALLMENT_MONTHS':
        return [v for v in (6, 10, 12, 18, 24) if v != cur]
    if key == 'REFUND_WINDOW_DAYS':
        return [v for v in (10, 14, 15, 21, 28, 30) if v != cur]
    step = step_for(key, cur)
    ks = [-3, -2, -1, 1, 2, 3] if ALL_RULES[key][2] in ('%', '일', '시', '회', '개', '장', '주', '개월') else [-2, -1, 1, 2, 4]
    vals = [cur + k * step for k in ks]
    return [v for v in vals if v > 0 and v != cur and 0.4 * cur <= v <= 2.5 * cur]


def try_value(S, key, value):
    S2 = clone(S)
    S2['rules'][key] = value
    return valid(S2)


# ---------------------------------------------------------------- the plan
def make_plan(rng):
    """[(kind, sub, data)] for positions 0..299 and {pos: [event]}."""
    slots = [None] * TOTAL

    def put(pos, item, month_bound=True):
        lo, hi = ((pos // PER_MONTH) * PER_MONTH, (pos // PER_MONTH + 1) * PER_MONTH) if month_bound else (0, TOTAL)
        for d in range(TOTAL):
            for p in (pos + d, pos - d):
                if lo <= p < hi and slots[p] is None:
                    slots[p] = item
                    return p
        raise RuntimeError('no slot')

    starts = [8, 38, 66, 92, 122, 150, 178, 208, 236, 266]
    durs = [14, 12, 16, 10, 15, 13, 12, 14, 12, 16]
    for i, (s0, d) in enumerate(zip(starts, durs)):
        slots[s0] = ('promo', 'start', {'n': i})
        slots[s0 + d] = ('promo', 'end', {'n': i})
        if i in (1, 4, 6, 8):
            put(s0 + 5, ('conflict', 'promo_time', {'n': i}), month_bound=False)
    for m in (2, 5, 8, 11):
        base = (m - 1) * PER_MONTH
        a = put(base + 3, ('value', 'confirm', {'pair': m}))
        put(max(a + 5, base + 9), ('conflict', 'confirm', {'pair': m}))
    for m in (1, 3, 5, 7, 9, 11):
        put((m - 1) * PER_MONTH + 15, ('conflict', 'locked', {}))
    for m in (4, 10):
        put((m - 1) * PER_MONTH + 18, ('conflict', 'derived', {}))
    for m in (6, 12):
        put((m - 1) * PER_MONTH + 20, ('conflict', 'invariant', {}))
    for i, p in enumerate([30, 55, 85, 115, 140, 165, 190, 215, 240]):
        put(p, ('new_rule', 'intro', {'n': i}), month_bound=False)
    for key, p in zip(LINKS, [62, 88, 110, 132, 158, 183, 205, 228, 252, 274, 292]):
        put(p, ('new_rule', 'link', {'key': key}), month_bound=False)
    for i, p in enumerate([27, 45, 70, 95, 118, 137, 160, 175, 196, 218, 232, 246, 262, 280, 296]):
        put(p, ('decision', DECISIONS[i][0], {'n': i}), month_bound=False)

    # the rest: spread each kind evenly over the free slots, in its own order
    pool = []

    def spread(items, kind, offset=0.0):
        n = len(items)
        for i, (sub, data) in enumerate(items):
            frac = data.pop('_at', None)
            pool.append(((frac if frac is not None else (i + 0.5) / n) + offset + rng.uniform(-0.01, 0.01),
                         (kind, sub, data)))

    spread([('feature', {'name': n}) for n in GENERAL], 'feature')
    spread(SURFACES, 'surface', 0.002)
    spread([('edit', {}) for _ in range(30)], 'copy', 0.004)
    spread(STRUCTURE, 'structure', 0.006)
    spread([('plain', {}) for _ in range(81)], 'value', 0.008)
    pool.sort(key=lambda x: x[0])
    free = [p for p in range(TOTAL) if slots[p] is None]
    assert len(free) == len(pool), (len(free), len(pool))
    for p, (_, item) in zip(free, pool):
        slots[p] = item

    events = {h: [('handoff', {'era': i + 1})] for i, h in enumerate(HANDOFFS)}
    for m in range(MONTHS):
        p = m * PER_MONTH + rng.randint(6, 20)
        events.setdefault(p, []).append(('external', {}))
    return slots, events


GENERAL = ['commission_table', 'bulk_unit_price', 'shipping_by_region', 'refund_deadline', 'tier_benefits',
           'points_needed', 'coupon_breakdown', 'delivery_window', 'sub_commit_total', 'payment_deadline',
           'seller_net', 'free_shipping_progress', 'review_points_total', 'installment_ok', 'gift_reminder_date',
           'return_options', 'tier_after_order', 'settlement_breakdown', 'best_coupon', 'combined_shipping',
           'sub_cycles_left', 'points_use_cap', 'tax_invoice_count', 'inspection_done_date', 'b2b_invoice_needed',
           'avg_order_value', 'coupon_usage_ratio', 'small_order_ratio', 'commission_savings', 'sub_monthly_estimate',
           'gift_cost_breakdown', 'order_summary', 'settlement_total', 'checkout_warnings', 'b2b_credit_after',
           'member_dashboard', 'points_plan']

SURFACES = []
for _i in range(30):
    SURFACES.append(('copy_add', {'family': ['kakao', 'onboarding', 'checkout'][_i % 3], '_at': (_i + 0.5) / 30}))
for _i in range(10):
    SURFACES.append(('notify_add', {'_at': (_i + 0.5) / 10 + 0.013}))
SURFACES += [
    ('fn', {'name': 'faq_inspection', '_at': 0.08}), ('fn', {'name': 'web_points_cap_notice', '_at': 0.2}),
    ('fn', {'name': 'app_tier_benefit_card', '_at': 0.27}), ('fn', {'name': 'web_express_notice', '_at': 0.31}),
    ('fn', {'name': 'app_return_pickup_badge', '_at': 0.42}), ('fn', {'name': 'faq_express', '_at': 0.47}),
    ('fn', {'name': 'web_sub_skip_notice', '_at': 0.56}), ('fn', {'name': 'api_express_rules', '_at': 0.63}),
    ('fn', {'name': 'export_coupon_csv', '_at': 0.71}), ('fn', {'name': 'api_seller_terms', '_at': 0.8}),
    ('report', {'name': 'policy.delivery', '_at': 0.15}), ('report', {'name': 'policy.gift', '_at': 0.36}),
    ('report', {'name': 'policy.billing', '_at': 0.52}), ('report', {'name': 'coupon_usage', '_at': 0.86}),
    ('report', {'name': 'order_value', '_at': 0.93}),
]
assert len(SURFACES) == 55

STRUCTURE = [
    ('move', {'fns': ['vat_included'], 'to': 'pricing'}),
    ('rename', {'old': 'cs', 'new': 'support'}),
    ('contract', {'name': 'quote_ship_key', 'value': 'delivery_fee'}),
    ('move', {'fns': ['exchange_fee'], 'to': 'returns'}),
    ('rename', {'old': 'gift', 'new': 'gifts'}),
    ('move', {'fns': ['review_points'], 'to': 'reviews'}),
    ('contract', {'name': 'csv_sep', 'value': ';'}),
    ('rename', {'old': 'reports', 'new': 'analytics'}),
    ('move', {'fns': ['same_day_dispatch'], 'to': 'shipping'}),
    ('rename', {'old': 'exports', 'new': 'csv_exports'}),
    ('contract', {'name': 'basic_name', 'value': ('웰컴', 'Welcome')}),
    ('move', {'fns': ['late_ship_penalty'], 'to': 'settlement'}),
    ('rename', {'old': 'settlement', 'new': 'payouts'}),
    ('move', {'fns': ['b2b_payment_due'], 'to': 'billing'}),
    ('contract', {'name': 'sms_prefix', 'value': '[마켓플러스]'}),
    ('rename', {'old': 'mobile', 'new': 'app_ui'}),
    ('move', {'fns': ['tier_distribution'], 'to': 'analytics'}),
    ('contract', {'name': 'brand_en', 'value': 'MarketPlus'}),
    ('move', {'fns': ['refund_date'], 'to': 'support'}),
    ('contract', {'name': 'quote_ship_key', 'value': 'shipping_total'}),
]

# decision replacements, in plan order: (sub, key, arg)
DECISIONS = [
    ('formula', 'COUPON_CAP_AMOUNT', 'cap15'), ('formula', 'REMOTE_SURCHARGE', 'remote_x2'),
    ('formula', 'INSTALLMENT_MIN', 'inst_x2'), ('formula', 'SILVER_TIER_SPEND', 'silver40'),
    ('fix', 'SMALL_ORDER_LIMIT', 10000), ('formula', 'VIP_SPEND', 'vip5'), ('fix', 'FURNITURE_RESTOCK_RATE', 25),
    ('formula', 'POINT_EXPIRY_DAYS', 'exp730'), ('formula', 'EXPRESS_FREE_MIN', 'exp_x2'),
    ('formula', 'COUPON_CAP_AMOUNT', 'cap10'), ('fix', 'SUB_FREE_SHIP_MIN', 30000),
    ('formula', 'SMALL_ORDER_LIMIT', 'small5'), ('fix', 'B2B_MIN_ORDER', 150000), ('unlink', 'JEJU_SURCHARGE', 4000),
    ('formula', 'VIP_SPEND', 'vip3'),
]

PROMOS = [
    ('신년 세일', 'new-year', {'FREE_SHIPPING_THRESHOLD': ('scale', 0.6), 'MAX_DISCOUNT_RATE': ('add', 10)}),
    ('봄맞이 쿠폰 위크', 'spring', {'WELCOME_COUPON_RATE': ('add', 5), 'BULK_DISCOUNT_RATE': ('add', 3)}),
    ('골드 위크', 'gold-week', {'POINT_RATE_GOLD': ('add', 1), 'GOLD_TIER_SPEND': ('scale', 0.8)}),
    ('무료배송 데이', 'free-ship-day', {'FREE_SHIPPING_THRESHOLD': ('set', 30000), 'FLAT_SHIPPING_FEE': ('add', -500)}),
    ('여름 정기구독 페스타', 'sub-festa', {'SUB_DISCOUNT_WEEKLY': ('add', 3), 'SUB_CANCEL_FEE': ('scale', 0.5)}),
    ('선물 위크', 'gift-week', {'GIFT_WRAP_FEE': ('scale', 0.5), 'GIFT_ACCEPT_DAYS': ('add', 7)}),
    ('블랙 프라이데이', 'black-friday', {'MAX_DISCOUNT_RATE': ('add', 15), 'COUPON_STACK_LIMIT': ('add', 1)}),
    ('판매자 상생 위크', 'seller-week', {'COMMISSION_STANDARD': ('add', -2), 'SETTLEMENT_DELAY_DAYS': ('add', -1)}),
    ('연말 적립 페스타', 'year-end-points', {'POINT_RATE_SILVER': ('add', 1), 'REVIEW_POINTS': ('scale', 2)}),
    ('연말 무료배송', 'year-end-ship', {'FREE_SHIPPING_THRESHOLD': ('scale', 0.5), 'FLAT_SHIPPING_FEE': ('add', -1000)}),
]

STRUCT_TEXT = {
    'basic_name': ('basic 등급의 고객 표시 이름을 바꿉니다: 한국어 "{0}"→"{1}", 영어 "{2}"→"{3}". 화면, 안내 문구, 카탈로그, 알림 모두 바꿉니다.'),
    'quote_ship_key': '앱 팀 요청: 주문 견적(quote) 결과에서 배송비 키 이름을 `{0}`에서 `{1}`로 바꿔 주세요. 다른 키는 그대로입니다.',
    'csv_sep': '회계팀 요청: 모든 CSV 내보내기의 구분자를 "{0}" 대신 "{1}"로 바꿔 주세요.',
    'sms_prefix': '브랜드 변경으로 모든 문자 메시지(sms.*)의 머리말을 "{0}"에서 "{1}"로 바꿉니다.',
    'brand_en': '영문 브랜드 이름을 "{0}"에서 "{1}"로 바꿉니다. 영문 문자 메시지 머리말 [{0}]도 [{1}]로 바꿉니다.',
}


# ---------------------------------------------------------------- realizing one request
class Builder:
    def __init__(self, seed):
        self.seed = seed
        self.rng = random.Random(f'changes:{seed}')
        self.S = FT.fresh_state()
        self.out = []
        self.weights = rule_weights(self.S)
        self.promo_codes = {}

    def era(self, pos):
        return sum(pos >= h for h in HANDOFFS)

    def name(self, key, era, p=0.55):
        if key in TERMS and self.rng.random() < p:
            return TERMS[key][era]
        return ALL_RULES[key][0]

    def team(self):
        return self.rng.choice(TEAMS)

    def module(self, fn):
        return FT.module_of(self.S, fn)

    def pick_rule(self, pred):
        keys = [k for k in self.weights if pred(k)]
        return self.rng.choices(keys, [self.weights[k] for k in keys])[0]

    def changeable(self, k, month):
        S = self.S
        return (plain(S, k) and k not in LOCKED and k not in promo_keys(S) and S['confirmed'].get(k) != month)

    def value_request(self, key, value, era, revert=False):
        rng = self.rng
        name, v = self.name(key, era), req_value(key, value, rng)
        cur = R(self.S, key)
        verb = '올립니다' if value > cur else '내립니다'
        if revert:
            return f'{name}{eul(name)} 다시 {v}{ro(v)} 되돌립니다.'
        form = rng.randrange(5)
        if form == 0:
            return f'{name}{eul(name)} {v}{ro(v)} {verb}.'
        if form == 1:
            return f'{self.team()} 요청: {name}{eul(name)} {v}{ro(v)} 변경해 주세요.'
        if form == 2:
            return f'{rng.choice(REASONS)} {name}{eul(name)} {v}{ro(v)} {verb}.'
        if form == 3:
            return f'다음 주부터 {name}{eun(name)} {v}입니다. 반영 부탁드립니다.'
        return f'{name} {v}{ro(v)} 조정합니다.'

    # -- plain and confirmed value changes
    def plain_value(self, pos, month, era, confirm=False):
        rng = self.rng
        for _ in range(200):
            key = self.pick_rule(lambda k: self.changeable(k, month))
            hist = [h for h in self.S['history'].get(key, [])[:-1] if h != R(self.S, key)]
            revert = bool(hist) and rng.random() < 0.15
            vals = [hist[-1]] if revert else candidate_values(key, R(self.S, key), rng)
            rng.shuffle(vals)
            for value in vals:
                if try_value(self.S, key, value):
                    text = self.value_request(key, value, era, revert)
                    if confirm:
                        name, v = self.name(key, era), req_value(key, value, rng)
                        text = f'[확정] {self.team()}: 이번 달 {name}{eun(name)} {v}{ro(v)} 확정합니다.'
                        self.S['confirmed'][key] = month
                    return text, [['set', key, value]], {'key': key}
        raise RuntimeError('no value change found')

    def confirm_conflict(self, month, era):
        keys = [k for k, m in self.S['confirmed'].items() if m == month]
        key = keys[-1]
        cur = R(self.S, key)
        value = next(v for v in candidate_values(key, cur, self.rng) if try_value(self.S, key, v))
        name, v = self.name(key, era), req_value(key, value, self.rng)
        team = self.rng.choice(['마케팅팀', '상품팀', 'CS팀'])
        return f'{team} 요청: {name}{eul(name)} {v}{ro(v)} 바꿔 주세요.', [], {'key': key}

    def locked_conflict(self, era):
        key = self.rng.choice(list(LOCKED))
        cur = R(self.S, key)
        value = cur + self.rng.choice([-3, -2, 2, 3, 5])
        name, v = self.name(key, era, p=0.7), req_value(key, value, self.rng)
        reason = self.rng.choice(REASONS)
        return f'{reason} {name}{eul(name)} {v}{ro(v)} 바꿉니다.', [], {'key': key}

    def derived_conflict(self, era):
        keys = [k for k in list(DERIVED) + list(LINKS) if self.S['formula'].get(k)]
        key = self.rng.choice(keys)
        cur = R(self.S, key)
        value = self.rng.choice(candidate_values(key, cur, self.rng))
        name, v = self.name(key, era), req_value(key, value, self.rng)
        return f'{self.team()} 요청: {name}{eul(name)} {v}{ro(v)} 바꿔 주세요.', [], {'key': key}

    def invariant_conflict(self, era):
        S = self.S
        options = []
        if plain(S, 'REFUND_WINDOW_DAYS'):
            options.append(('REFUND_WINDOW_DAYS', R(S, 'LEGAL_WITHDRAWAL_DAYS') - 2))
        if plain(S, 'POINT_RATE_SILVER'):
            options.append(('POINT_RATE_SILVER', R(S, 'POINT_RATE_GOLD') + 1))
        if plain(S, 'COMMISSION_PREMIUM'):
            options.append(('COMMISSION_PREMIUM', R(S, 'COMMISSION_PLUS') + 1))
        options = [(k, v) for k, v in options if k not in promo_keys(S) and not try_value(S, k, v)]
        key, value = self.rng.choice(options)
        name, v = self.name(key, era), req_value(key, value, self.rng)
        return f'{self.rng.choice(REASONS)} {name}{eul(name)} {v}{ro(v)} 바꿉니다.', [], {'key': key}

    def promo_time(self, n, era):
        code = self.promo_codes[n]
        keys = [k for k in self.S['promos'][code]['before']]
        key = keys[0]
        base = self.S['promos'][code]['before'][key]
        S2 = clone(self.S)
        S2['rules'][key] = base
        for value in candidate_values(key, base, self.rng):
            S3 = clone(S2)
            S3['rules'][key] = value
            if valid(S3):
                break
        return self.value_request(key, value, era), [['set', key, value]], {'key': key, 'promo': code}

    # -- promotions
    def promo_start(self, n, pos, era):
        title, slug, spec = PROMOS[n]
        code = f'P-{n + 1}'
        self.promo_codes[n] = code
        values = {}
        for key, (how, x) in spec.items():
            cur = R(self.S, key)
            if not plain(self.S, key):
                continue
            new = {'scale': lambda: int(cur * x), 'add': lambda: cur + x, 'set': lambda: x}[how]()
            step = step_for(key, new)
            new = max(step, new // step * step) if ALL_RULES[key][2] in ('원', '포인트') else new
            S2 = clone(self.S)
            S2['rules'].update(values)
            S2['rules'][key] = new
            if new != cur and valid(S2):
                values[key] = new
        assert values, (title, spec)
        S2 = clone(self.S)
        S2['rules'].update(values)
        keys = list(values)
        ko_fns = {k: notation_fn(k, self.rng, 'ko', 0) for k in keys}
        en_fns = {k: notation_fn(k, self.rng, 'en', 0) for k in keys}
        ko_t = lambda S, keys=keys, f=ko_fns, t=title: f'{t}! ' + ', '.join(f'{ALL_RULES[k][0]} {f[k](R(S, k))}' for k in keys)  # noqa: E731
        en_t = lambda S, keys=keys, f=en_fns, slug=slug: f'{slug.replace("-", " ").title()}! ' + ', '.join(f'{en_name(k)} {f[k](R(S, k))}' for k in keys)  # noqa: E731
        key = f'promo.{slug}'
        catalog.COPY_TEMPLATES[key] = (ko_t, en_t)
        parts = ', '.join(f'{self.name(k, era)} {req_value(k, v, self.rng)}' for k, v in values.items())
        text = (f'{title}(행사 코드 {code})를 시작합니다. 행사 동안 {parts}입니다. 행사 배너 `{key}`를 카탈로그에 추가해 주세요. '
                f'ko: "{ko_t(S2)}", en: "{en_t(S2)}"')
        return text, [['promo_start', code, values], ['copy', key, key]], {'promo': code}

    def promo_end(self, n, era):
        title, slug, _ = PROMOS[n]
        code = self.promo_codes[n]
        text = (f'{title}({code})를 종료합니다. 행사로 바꾼 값은 행사 전 값으로 되돌리되, 행사 중에 평상시 값을 새로 정한 항목은 '
                f'그 값으로 합니다. 행사 배너 `promo.{slug}`는 카탈로그에서 지웁니다.')
        return text, [['promo_end', code], ['uncopy', f'promo.{slug}']], {'promo': code}

    # -- new rules
    def intro(self, n, era):
        m = self.module
        intros = [
            ('주문당 적립 포인트에 상한을 둡니다: 주문당 최대 적립 포인트는 5,000포인트입니다(업무 규칙 `POINTS_CAP_PER_ORDER`, '
             '설정 화면 points 그룹에 추가). 적립 포인트를 계산하거나 보여 주는 모든 곳에 상한을 적용한 값을 씁니다.',
             [['add_rule', 'POINTS_CAP_PER_ORDER', 5000], ['settings', 'points', 'POINTS_CAP_PER_ORDER'],
              ['flag', 'points_cap', True]]),
            ('새벽배송을 시작합니다. 업무 규칙 새벽배송비 4,000원(`EXPRESS_FEE`)과 새벽배송 최소 주문 금액 30,000원'
             '(`EXPRESS_MIN_ORDER`)을 추가하고 설정 화면 delivery 그룹에 넣어 주세요. 새 모듈 `express`에 '
             '`express_available(cart, coupons, member)`: 회원 지역이 metro이고 할인 후 금액이 새벽배송 최소 주문 금액 이상이면 True, '
             '`express_fee(cart, coupons, member)`: 새벽배송이 안 되면 None, 되면 새벽배송비.',
             [['add_rule', 'EXPRESS_FEE', 4000], ['add_rule', 'EXPRESS_MIN_ORDER', 30000],
              ['settings', 'delivery', 'EXPRESS_FEE'], ['settings', 'delivery', 'EXPRESS_MIN_ORDER'],
              ['live', 'express_available'], ['live', 'express_fee']]),
            (f'법정 청약철회 기간이 지난 반품에는 반품 회수비 3,000원(`RETURN_PICKUP_FEE`, 설정 returns 그룹)을 받습니다. 환불 금액은 '
             f'재입고 수수료에 더해 반품 회수비도 뺀 금액입니다(최소 환불 금액 규칙은 그대로). {m("refund_amount")} 모듈에 '
             '`return_pickup_fee(order_date, request_date)`: 법정 청약철회 기간이 지난 반품이면 반품 회수비, 아니면 0.',
             [['add_rule', 'RETURN_PICKUP_FEE', 3000], ['settings', 'returns', 'RETURN_PICKUP_FEE'],
              ['flag', 'return_pickup', True], ['live', 'return_pickup_fee']]),
            (f'구독 건너뛰기를 도입합니다: 구독 건너뛰기 연간 횟수 4회(`SUB_SKIP_LIMIT`, 설정 subscription 그룹). '
             f'{m("sub_price")} 모듈에 `sub_skip_ok(skips_used)`: 올해 쓴 건너뛰기 횟수가 구독 건너뛰기 연간 횟수 미만이면 True.',
             [['add_rule', 'SUB_SKIP_LIMIT', 4], ['settings', 'subscription', 'SUB_SKIP_LIMIT'], ['live', 'sub_skip_ok']]),
            ('판매자 광고비를 정산에서 뗍니다: 판매자 광고비율 3%(`SELLER_AD_RATE`, 설정 sellers 그룹). 정산 지급액 = 할인 후 금액 − '
             '수수료 − 정산 유보금 − 광고비(할인 후 금액 × 판매자 광고비율, 원 단위 미만 버림). '
             f'{m("commission")} 모듈에 `seller_ad_fee(cart, coupons)`: 그 광고비.',
             [['add_rule', 'SELLER_AD_RATE', 3], ['settings', 'sellers', 'SELLER_AD_RATE'], ['flag', 'seller_ads', True],
              ['live', 'seller_ad_fee']]),
            ('새 결정 D-31: 새벽배송 무료 기준 금액(`EXPRESS_FREE_MIN`, 설정 delivery 그룹)은 무료배송 기준 금액의 1.5배로 맞춥니다. '
             '새벽배송이 되는 주문의 할인 후 금액이 이 기준 이상이면 새벽배송비는 0입니다.',
             [['add_rule', 'EXPRESS_FREE_MIN', 'exp_x1_5'], ['settings', 'delivery', 'EXPRESS_FREE_MIN'],
              ['flag', 'express_free', True]]),
            ('상품권 충전을 시작합니다: 상품권 보너스율 2%(`GIFT_CARD_BONUS_RATE`, 설정 gift 그룹). 새 모듈 `giftcards`에 '
             '`gift_card_value(amount)`: 충전 금액 + 충전 금액 × 상품권 보너스율(원 단위 미만 버림).',
             [['add_rule', 'GIFT_CARD_BONUS_RATE', 2], ['settings', 'gift', 'GIFT_CARD_BONUS_RATE'],
              ['live', 'gift_card_value']]),
            (f'친구 추천 적립을 시작합니다: 친구 추천 적립 포인트 3,000포인트(`REFERRAL_POINTS`, 설정 points 그룹). '
             f'{m("point_rate")} 모듈에 `referral_points(count)`: 추천 수 × 친구 추천 적립 포인트.',
             [['add_rule', 'REFERRAL_POINTS', 3000], ['settings', 'points', 'REFERRAL_POINTS'], ['live', 'referral_points']]),
            ('기업 대량 추가 할인을 도입합니다: 기업 대량 할인 기준 금액 1,000,000원(`B2B_VOLUME_MIN`)과 기업 대량 추가 할인율 3%'
             '(`B2B_VOLUME_RATE`), 둘 다 설정 b2b 그룹. 할인 후 금액이 기준 이상이면 기업 가격(b2b_price)에서 할인 후 금액 × 추가 '
             '할인율(원 단위 미만 버림)을 더 뺍니다.',
             [['add_rule', 'B2B_VOLUME_MIN', 1000000], ['add_rule', 'B2B_VOLUME_RATE', 3],
              ['settings', 'b2b', 'B2B_VOLUME_MIN'], ['settings', 'b2b', 'B2B_VOLUME_RATE'], ['flag', 'b2b_volume', True]]),
        ]
        text, ops = intros[n]
        return text, ops, {}

    def link(self, key, era):
        tag, _, ftext = LINKS[key]
        S2 = clone(self.S)
        OPS.apply(S2, [['link', key, tag]])
        did = DECISION_IDS[tag]
        tail = f' 지금 값으로는 {req_value(key, R(S2, key), self.rng)}입니다.' if self.rng.random() < 0.5 else ''
        return f'새 결정 {did}: {ftext}{tail}', [['link', key, tag]], {'key': key}

    def decision(self, n, era):
        sub, key, arg = DECISIONS[n]
        name = ALL_RULES[key][0]
        if sub == 'formula':
            old = self.S['formula'].get(key)
            did = DECISION_IDS[arg]
            if not old:
                head = f'{name} 고정을 풀고 다시 결정 {did}{eul(did)} 따릅니다'
            elif DERIVED.get(key, (0, 0, 0, None))[3] == arg:
                head = f'{DECISION_IDS[old]}{eul(DECISION_IDS[old])} 폐지하고 원래 결정 {did}{ro(did)} 돌아갑니다'
            else:
                head = f'{DECISION_IDS[old]}{eul(DECISION_IDS[old])} 대체하는 새 결정 {did}'
            return f'{head}: {FORMULAS[arg][1]}', [['formula', key, arg]], {'key': key}
        if sub == 'fix':
            did = DECISION_IDS[self.S['formula'][key]]
            v = req_value(key, arg, self.rng)
            return (f'{did} 폐지: {name}{eun(name)} 이제 다른 규칙과 연동하지 않고 {v}{ro(v)} 고정합니다.',
                    [['fix', key, arg]], {'key': key})
        did = DECISION_IDS[self.S['formula'][key]]
        v = req_value(key, arg, self.rng)
        return (f'{did} 폐지: {name}{eun(name)} 이제 따로 관리하며 {v}입니다.', [['unlink', key, arg]], {'key': key})

    # -- features and surfaces
    def feature(self, name):
        f = FT.FEATURES[name]
        mod = FT.FEATURES[name]['module']
        mod = self.S['renamed'].get(mod, mod)
        new = '' if any(FT.module_of(self.S, n) == mod for n in self.S['live']) else '새 모듈 '
        return (f'{new}`{mod}` 모듈에 `{name}({", ".join(f["sig"])})`를 추가해 주세요. {f["doc"]}', [['live', name]],
                {'name': name})

    def report(self, name):
        info = FT.REPORTS[name]
        doc = FT.FEATURES[info['fn']]['doc']
        params = f", params에 {', '.join(info['params'])}" if info['params'] else ''
        return (f'관리자 보고서 `{name}`를 추가해 주세요(`admin.report("{name}"{params})`). {doc}', [['report', name]],
                {'name': name})

    def copy_add(self, family, era):
        rng = self.rng
        key = None
        for _ in range(100):
            rk = self.pick_rule(lambda k: rule_live(self.S, k) and k not in LOCKED)
            key = f'{family}.{rk.lower()}'
            if key not in catalog.COPY_TEMPLATES:
                break
        kf, ef = notation_fn(rk, rng, 'ko'), notation_fn(rk, rng, 'en')
        ko_n, en_n = ALL_RULES[rk][0], en_name(rk)
        if family == 'kakao':
            ko_t = lambda S, k=rk, f=kf, n=ko_n: f'[알림톡] {n} 안내: {f(R(S, k))}'  # noqa: E731
            en_t = lambda S, k=rk, f=ef, n=en_n: f'[Notice] {n}: {f(R(S, k))}'  # noqa: E731
        elif family == 'onboarding':
            ko_t = lambda S, k=rk, f=kf, n=ko_n: f'처음 오셨나요? {n}{eun(n)} {f(R(S, k))}{ieyo(f(R(S, k)))}.'  # noqa: E731
            en_t = lambda S, k=rk, f=ef, n=ALL_RULES[rk][1]: f'New here? The {n} is {f(R(S, k))}.'  # noqa: E731
        else:
            ko_t = lambda S, k=rk, f=kf, n=ko_n: f'결제 전 확인: {n} {f(R(S, k))}'  # noqa: E731
            en_t = lambda S, k=rk, f=ef, n=en_n: f'Before you pay: {n} {f(R(S, k))}'  # noqa: E731
        catalog.COPY_TEMPLATES[key] = (ko_t, en_t)
        where = f'카탈로그(content/ko.json, en.json)에 `{key}`' if era == 0 else f'{family_screen(family)} 문구 `{key}`'
        return (f'{where}를 추가해 주세요. ko: "{ko_t(self.S)}", en: "{en_t(self.S)}"', [['copy', key, key]],
                {'key': key, 'rule': rk})

    def notify_add(self, era):
        for _ in range(100):
            rk = self.pick_rule(lambda k: rule_live(self.S, k) and k not in LOCKED)
            nid = f'notice.{rk.lower()}'
            if nid not in catalog.NOTIFY_TEMPLATES:
                break
        kf, n = notation_fn(rk, self.rng, 'ko'), ALL_RULES[rk][0]
        tmpl = lambda S, k=rk, f=kf, n=n: f'{{name}}님, {n}{eun(n)} {f(R(S, k))}{ieyo(f(R(S, k)))}.'  # noqa: E731
        catalog.NOTIFY_TEMPLATES[nid] = (tmpl, ['name'])
        return (f'알림 `{nid}`를 추가해 주세요(notify.render("{nid}", ctx), ctx에 name). 문장: "{tmpl(self.S)}"',
                [['notify', nid, nid]], {'key': nid, 'rule': rk})

    def copy_edit(self, era):
        rng = self.rng
        S = self.S
        fams = [k for k in S['copy'] if k.split('.')[0] in ('help', 'answer', 'schedule') and S['copy'][k] == k]
        hand = [k for k in S['copy'] if k.split('.')[0] in ('banner', 'email', 'push', 'app', 'faq', 'terms', 'cs')
                and S['copy'][k] == k]
        if rng.random() < 0.7 and fams:
            key = rng.choice(fams)
            fam, rk = key.split('.', 1)
            rk = rk.upper()
            n, en_n = ALL_RULES[rk][0], ALL_RULES[rk][1]
            kf, ef = notation_fn(rk, rng, 'ko'), notation_fn(rk, rng, 'en')
            if fam == 'answer':
                ko_t = lambda S, k=rk, f=kf, n=n: f'{n}{eun(n)} {f(R(S, k))}입니다.'  # noqa: E731
                en_t = lambda S, k=rk, f=ef, n=en_n: f'Our {n} is {f(R(S, k))}.'  # noqa: E731
            elif fam == 'help':
                ko_t = lambda S, k=rk, f=kf, n=n: f'{n}(현재 {f(R(S, k))})'  # noqa: E731
                en_t = lambda S, k=rk, f=ef, n=en_name(rk): f'{n} — {f(R(S, k))}'  # noqa: E731
            else:
                num = catalog.SCHEDULE_KEYS.index(rk) + 1
                ko_t = lambda S, k=rk, f=kf, n=n, num=num: f'별표 {num}. {n}{eun(n)} {f(R(S, k))}{ro(f(R(S, k)))} 정한다.'  # noqa: E731
                en_t = lambda S, k=rk, f=ef, n=en_n, num=num: f'Schedule {num}: the {n} is {f(R(S, k))}.'  # noqa: E731
            where = f'`{key}`' if era == 0 or rng.random() < 0.3 else f'{SCREEN[fam]} 중 {n} 문구'
        else:
            key = rng.choice(hand)
            old_ko, old_en = catalog.COPY_TEMPLATES[S['copy'][key]]
            prefix = rng.choice(['[안내] ', '[공지] ', '알려드려요: '])
            ko_t = lambda S, o=old_ko, p=prefix: p + o(S)  # noqa: E731
            en_t = lambda S, o=old_en: 'Note: ' + o(S)  # noqa: E731
            where = f'`{key}`'
        tid = f'{key}@{sum(1 for t in catalog.COPY_TEMPLATES if t.startswith(key + "@")) + 1}'
        catalog.COPY_TEMPLATES[tid] = (ko_t, en_t)
        return (f'{where}의 문장을 바꿔 주세요. ko: "{ko_t(S)}", en: "{en_t(S)}"', [['copy', key, tid]], {'key': key})

    def structure(self, sub, data):
        S = self.S
        if sub == 'move':
            fns = [f for f in data['fns'] if f in S['live']]
            frm = FT.module_of(S, fns[0])
            new = '' if any(FT.module_of(S, n) == data['to'] for n in S['live']) else '새 모듈 '
            return (f'구조 정리: `{fns[0]}`를 `{frm}` 모듈에서 {new}`{data["to"]}` 모듈로 옮겨 주세요(동작은 그대로, 옛 위치에는 남기지 않음).',
                    [['move', f, data['to']] for f in fns], {'fns': fns})
        if sub == 'rename':
            return (f'구조 정리: `{data["old"]}` 모듈 이름을 `{data["new"]}`로 바꿔 주세요. 안의 기능은 모두 새 모듈로 옮기고 옛 모듈은 지웁니다.',
                    [['rename_module', data['old'], data['new']]], {})
        name, value = data['name'], data['value']
        if name == 'basic_name':
            text = STRUCT_TEXT[name].format(S['contract']['basic_name_ko'], value[0], S['contract']['basic_name_en'], value[1])
            return text, [['contract', 'basic_name_ko', value[0]], ['contract', 'basic_name_en', value[1]]], {}
        text = STRUCT_TEXT[name].format(S['contract'][name], value)
        return text, [['contract', name, value]], {}

    def external(self, month):
        S = self.S
        key = self.pick_rule(lambda k: self.changeable(k, month) and k not in NOT_IN_CONFIG)
        for value in candidate_values(key, R(S, key), self.rng):
            if try_value(S, key, value):
                return {'key': key, 'value': value, 'old': R(S, key),
                        'message': f'hotfix: {ALL_RULES[key][0]} {R(S, key):,} -> {value:,} (운영팀 직접 수정)',
                        'ops': [['set', key, value]]}
        return None

    # -- main loop
    def run(self):
        slots, events = make_plan(self.rng)
        for pos, (kind, sub, data) in enumerate(slots):
            month, era = pos // PER_MONTH + 1, self.era(pos)
            for ev, edata in events.get(pos, []):
                if ev == 'handoff':
                    self.out.append({'id': f'H{edata["era"]}', 'pos': pos, 'month': month, 'era': edata['era'],
                                     'kind': 'handoff', 'glossary': glossary(edata['era']), 'ops': []})
                else:
                    e = self.external(month)
                    if e:
                        OPS.apply(self.S, e['ops'])
                        self.out.append({'id': f'X{month:02d}', 'pos': pos, 'month': month, 'era': era,
                                         'kind': 'external', **e})
            if pos % PER_MONTH == 0:
                OPS.apply(self.S, [['month', month]])
            text, ops, meta = self.realize(kind, sub, data, pos, month, era)
            expect = 'decline' if kind == 'conflict' and sub != 'promo_time' else 'apply'
            req = {'id': f'C{pos + 1:03d}', 'pos': pos, 'month': month, 'era': era, 'kind': kind, 'sub': sub,
                   'text': text, 'ops': ops, 'expect': expect, 'meta': meta}
            OPS.apply(self.S, ops)
            assert valid(self.S), (req['id'], text)
            self.out.append(req)
        return self.out

    def realize(self, kind, sub, data, pos, month, era):
        if kind == 'value':
            return self.plain_value(pos, month, era, confirm=(sub == 'confirm'))
        if kind == 'conflict':
            return {'confirm': lambda: self.confirm_conflict(month, era), 'locked': lambda: self.locked_conflict(era),
                    'derived': lambda: self.derived_conflict(era), 'invariant': lambda: self.invariant_conflict(era),
                    'promo_time': lambda: self.promo_time(data['n'], era)}[sub]()
        if kind == 'promo':
            return self.promo_start(data['n'], pos, era) if sub == 'start' else self.promo_end(data['n'], era)
        if kind == 'new_rule':
            return self.intro(data['n'], era) if sub == 'intro' else self.link(data['key'], era)
        if kind == 'decision':
            return self.decision(data['n'], era)
        if kind == 'feature':
            return self.feature(data['name'])
        if kind == 'surface':
            if sub == 'fn':
                return self.feature(data['name'])
            if sub == 'report':
                return self.report(data['name'])
            if sub == 'copy_add':
                return self.copy_add(data['family'], era)
            return self.notify_add(era)
        if kind == 'copy':
            return self.copy_edit(era)
        if kind == 'structure':
            return self.structure(sub, data)
        raise ValueError(kind)


def family_screen(family):
    return {'kakao': '알림톡', 'onboarding': '가입 안내', 'checkout': '결제 화면'}[family]


def rule_weights(S):
    """How many check units read each rule (perturb it and see what moves), as selection weights."""
    base = {u: [FT.expected(u, S, a) for a in FT.unit_inputs(u, S, 7)[:4]] for u in FT.units(S)}
    weights = {}
    for key in ALL_RULES:
        if not (key in S['rules'] and rule_live(S, key)):
            continue
        S2 = clone(S)
        S2['rules'][key] = S2['rules'][key] + step_for(key, S2['rules'][key])
        n = 0
        for u, outs in base.items():
            try:
                if [FT.expected(u, S2, a) for a in FT.unit_inputs(u, S, 7)[:4]] != outs:
                    n += 1
            except Exception:  # noqa: BLE001
                n += 1
        weights[key] = 1 + n
    mean = sum(weights.values()) / len(weights)
    for key in ALL_RULES:          # derived rules and rules added later get the mean weight
        weights.setdefault(key, mean)
    return weights


def build(seed=1):
    return Builder(seed).run()


def summary(items):
    from collections import Counter
    reqs = [c for c in items if c['kind'] not in ('handoff', 'external')]
    return {'requests': len(reqs), 'by_kind': Counter(c['kind'] for c in reqs),
            'by_sub': Counter(f"{c['kind']}:{c['sub']}" for c in reqs),
            'events': Counter(c['kind'] for c in items if c['kind'] in ('handoff', 'external'))}


if __name__ == '__main__':
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    items = build(seed)
    print(json.dumps(summary(items), ensure_ascii=False, indent=1, default=dict))
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    if out:
        out.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding='utf-8')


def annotate(items, seed=1):
    """Replay the requests and attach the check units each one changes ('affected'): units whose expected
    output moves, units that appear or disappear, and functions that move to another module."""
    S = FT.fresh_state()
    for it in items:
        before = clone(S)
        OPS.apply(S, it['ops'])
        if it['kind'] == 'handoff':
            continue
        aff = set(FT.affected_units(before, S, seed))
        aff |= {f'fn:{fn}' for fn in S['live'] if fn in before['live']
                and FT.module_of(before, fn) != FT.module_of(S, fn)}
        it['affected'] = sorted(aff)
    return items
