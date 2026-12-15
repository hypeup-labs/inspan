"""Hidden world, part 3: customer and operator surfaces that compute text or payloads (web, app, CS answers,
partner API, CSV exports, admin reports). Same conventions as logic.py, so startcode.py rewrites them too."""
from .logic import (applied_coupons, arrival_date, b2b_price, commission, commission_rate, coupon_rate, daily_sales,
                    delivery_days, discount_amount, discounted_total, exchange_fee, feat, first_order_discount,
                    free_shipping_eligible, gift_accept_deadline, gift_expired, gift_message_fee, gift_wrap_fee,
                    grand_total, helper, installment_options, item_total, member_tier, next_tier, point_rate,
                    points_earned, refund_amount, refund_window_open, remaining_for_free_shipping, restocking_fee,
                    same_day_dispatch, seller_grade, seller_grade_distribution, settlement_amount, settlement_date,
                    settlement_hold, shipping_fee, small_order_fee, sub_discount_rate, sub_price, tier_distribution,
                    tier_upgrade_gap, vat, free_shipping_ratio, points_liability, vip_revenue_share, commission_report,
                    b2b_credit_available, refund_summary, sub_charge, sub_cancel_fee, settlement_schedule)
from .notation import en_won, short, weeks, won
from .rules import C, CYCLE_DAYS, F, R, rule_live

CYCLE_KO = {'weekly': '주간', 'biweekly': '격주', 'monthly': '월간'}
GRADE_KO = {'standard': '일반', 'plus': '플러스', 'premium': '프리미엄'}


@helper('web')
def tier_ko(S, tier):
    return {'silver': '실버', 'gold': '골드', 'vip': 'VIP'}.get(tier, C(S, 'basic_name_ko'))


@helper('web')
def day_word(S):
    return '영업일' if F(S, 'refund_business_days') else '일'


# ---------------------------------------------------------------- web
@feat('web', '무료배송 대상이면 "무료배송 적용", 아니면 "{남은 금액:,}원 더 담으면 무료배송 (기준 {무료배송 기준 금액, 짧은 표기})".', kind='surface')
def web_free_shipping_banner(S, cart, coupons):
    if free_shipping_eligible(S, cart, coupons):
        return '무료배송 적용'
    return f'{remaining_for_free_shipping(S, cart, coupons):,}원 더 담으면 무료배송 (기준 {short(R(S, "FREE_SHIPPING_THRESHOLD"))})'


@feat('web', '"상품 {상품 금액:,}원 · 할인 {총 할인액:,}원 · 배송비 {배송비:,}원 · 부가세 {부가세:,}원 · 결제 {결제 금액:,}원".', kind='surface')
def web_cart_summary(S, cart, coupons, member):
    return ' · '.join([f'상품 {item_total(S, cart):,}원', f'할인 {discount_amount(S, cart, coupons):,}원',
                       f'배송비 {shipping_fee(S, cart, coupons, member):,}원', f'부가세 {vat(S, cart, coupons, member):,}원',
                       f'결제 {grand_total(S, cart, coupons, member):,}원'])


@feat('web', '"{등급 이름} 회원 적립률 {적립률}% · {적립 포인트:,}P 적립 예정".', kind='surface')
def web_points_notice(S, cart, coupons, member):
    tier = member['tier']
    return f'{tier_ko(S, tier)} 회원 적립률 {point_rate(S, tier)}% · {points_earned(S, cart, coupons, member):,}P 적립 예정'


@feat('web', '"쿠폰 할인 {적용 할인율}% 적용 (최대 {최대 쿠폰 할인율}%, 1회 {쿠폰 1회 최대 할인 금액, 짧은 표기}까지)".', kind='surface')
def web_coupon_notice(S, coupons):
    return (f'쿠폰 할인 {coupon_rate(S, coupons)}% 적용 '
            f'(최대 {R(S, "MAX_DISCOUNT_RATE")}%, 1회 {short(R(S, "COUPON_CAP_AMOUNT"))}까지)')


@feat('web', '환불 정책 문구: "구매 후 {환불 가능 기간, 주 표기} 이내 환불 가능. 반품 재입고 수수료는 의류 {율}%, 가구 {율}%".', kind='surface')
def web_refund_policy(S):
    return (f'구매 후 {weeks(R(S, "REFUND_WINDOW_DAYS"))} 이내 환불 가능. 반품 재입고 수수료는 의류 '
            f'{R(S, "RESTOCKING_FEE_RATE")}%, 가구 {R(S, "FURNITURE_RESTOCK_RATE")}%')


@feat('web', '할부 선택지가 있으면 "{가장 긴 개월 수}개월까지 할부 가능", 없으면 "{할부 가능 최소 금액:,}원 이상 결제 시 할부 가능".', kind='surface')
def web_installment_notice(S, cart, coupons, member):
    opts = installment_options(S, cart, coupons, member)
    if opts:
        return f'{max(opts)}개월까지 할부 가능'
    return f'{R(S, "INSTALLMENT_MIN"):,}원 이상 결제 시 할부 가능'


@feat('web', 'vip면 "VIP 회원입니다", 아니면 "{다음 등급} 등급까지 {남은 금액:,}원 (기준 {다음 등급 기준:,}원)".', kind='surface')
def web_tier_progress(S, annual_spend):
    nxt = next_tier(S, annual_spend)
    if nxt is None:
        return 'VIP 회원입니다'
    gap = tier_upgrade_gap(S, annual_spend)
    return f'{tier_ko(S, nxt)} 등급까지 {gap:,}원 (기준 {gap + annual_spend:,}원)'


@feat('web', '"선물 포장 {포장비:,}원 · 메시지 카드 {카드 비용:,}원 · 합계 {합:,}원" (고르지 않은 항목은 0원).', kind='surface')
def web_gift_options(S, cart, wrap, message):
    w, m = gift_wrap_fee(S, cart, wrap), gift_message_fee(S, message)
    return f'선물 포장 {w:,}원 · 메시지 카드 {m:,}원 · 합계 {w + m:,}원'


@feat('web', '"{도착 예정일} 도착 예정 ({당일 출고 마감 시각}시 이전 주문 시 당일 출고)".', kind='surface')
def web_delivery_estimate(S, order_date, order_hour, member):
    return (f'{arrival_date(S, order_date, order_hour, member)} 도착 예정 '
            f'({R(S, "SAME_DAY_CUTOFF_HOUR")}시 이전 주문 시 당일 출고)')


@feat('web', '"{주기 이름} 구독하면 {할인율}% 할인, 회당 {구독 가격:,}원" (주기 이름: 주간·격주·월간).', kind='surface')
def web_sub_offer(S, sub):
    return f'{CYCLE_KO[sub["cycle"]]} 구독하면 {sub_discount_rate(S, sub["cycle"])}% 할인, 회당 {sub_price(S, sub):,}원'


@feat('web', '"기업 회원 {기업 회원 할인율}% 할인가 {기업 회원 가격:,}원 (최소 주문 {기업 최소 주문 금액, 짧은 표기})".', kind='surface')
def web_b2b_notice(S, cart, coupons):
    return (f'기업 회원 {R(S, "B2B_DISCOUNT_RATE")}% 할인가 {b2b_price(S, cart, coupons):,}원 '
            f'(최소 주문 {short(R(S, "B2B_MIN_ORDER"))})')


@feat('web', '"교환 배송비 {교환 배송비(지역 포함):,}원".', kind='surface')
def web_exchange_policy(S, member):
    return f'교환 배송비 {exchange_fee(S, member):,}원'


@feat('web', '소액 주문 수수료가 붙으면 "{소액 주문 기준 금액, 짧은 표기} 미만 주문은 소액 주문 수수료 {수수료:,}원이 붙어요", 아니면 None.', kind='surface')
def web_small_order_notice(S, cart, coupons):
    if small_order_fee(S, cart, coupons) == 0:
        return None
    return f'{short(R(S, "SMALL_ORDER_LIMIT"))} 미만 주문은 소액 주문 수수료 {R(S, "SMALL_ORDER_FEE"):,}원이 붙어요'


@feat('web', '"첫 구매 {첫 구매 쿠폰 할인율}% 할인! 이 장바구니는 {첫 구매 할인액:,}원 할인돼요".', kind='surface')
def web_welcome_banner(S, cart):
    return f'첫 구매 {R(S, "WELCOME_COUPON_RATE")}% 할인! 이 장바구니는 {first_order_discount(S, cart):,}원 할인돼요'


# ---------------------------------------------------------------- mobile app
@feat('mobile', '앱 장바구니 배지 dict: total(결제 금액), free_shipping(무료배송 대상), points(적립 포인트).', kind='surface')
def app_cart_badge(S, cart, coupons, member):
    return {'total': grand_total(S, cart, coupons, member), 'free_shipping': free_shipping_eligible(S, cart, coupons),
            'points': points_earned(S, cart, coupons, member)}


@feat('mobile', '결제 요약 줄 목록: [["상품 금액", ..], ["할인", −총 할인액], ["배송비", ..], ["부가세", ..], ["결제 금액", ..]].', kind='surface')
def app_checkout_lines(S, cart, coupons, member):
    return [['상품 금액', item_total(S, cart)], ['할인', -discount_amount(S, cart, coupons)],
            ['배송비', shipping_fee(S, cart, coupons, member)], ['부가세', vat(S, cart, coupons, member)],
            ['결제 금액', grand_total(S, cart, coupons, member)]]


@feat('mobile', '"{적립 포인트:,}P 적립 예정".', kind='surface')
def app_points_preview(S, cart, coupons, member):
    return f'{points_earned(S, cart, coupons, member):,}P 적립 예정'


@feat('mobile', '구독 배지 "{주기 이름} -{할인율}%".', kind='surface')
def app_sub_badge(S, sub):
    return f'{CYCLE_KO[sub["cycle"]]} -{sub_discount_rate(S, sub["cycle"])}%'


@feat('mobile', '배송 소요일이 1이면 "내일 도착", 아니면 "{소요일}일 배송".', kind='surface')
def app_delivery_badge(S, member):
    days = delivery_days(S, member)
    return '내일 도착' if days == 1 else f'{days}일 배송'


@feat('mobile', '등급 카드 dict: tier(등급), rate(적립률), gap(다음 등급까지 남은 금액).', kind='surface')
def app_tier_card(S, annual_spend):
    tier = member_tier(S, annual_spend)
    return {'tier': tier, 'rate': point_rate(S, tier), 'gap': tier_upgrade_gap(S, annual_spend)}


@feat('mobile', '"쿠폰 {받은 수}장 중 {적용 수}장 적용 · {적용 할인율}%".', kind='surface')
def app_coupon_badge(S, coupons):
    return f'쿠폰 {len(coupons)}장 중 {len(applied_coupons(S, coupons))}장 적용 · {coupon_rate(S, coupons)}%'


@feat('mobile', '선물 배지: 기한이 지났으면 "기한 만료", 아니면 "수락 대기 ({수락 기한}까지)".', kind='surface')
def app_gift_badge(S, sent_date, today):
    if gift_expired(S, sent_date, today):
        return '기한 만료'
    return f'수락 대기 ({gift_accept_deadline(S, sent_date)}까지)'


# ---------------------------------------------------------------- customer service answers
@feat('cs', 'FAQ 배송: "{무료배송 기준:,}원 이상 주문하면 무료배송이고, 그 미만은 배송비 {기본 배송비:,}원입니다. 가구는 {가구 배송비:,}원이 추가됩니다."', kind='surface')
def faq_shipping(S):
    return (f'{R(S, "FREE_SHIPPING_THRESHOLD"):,}원 이상 주문하면 무료배송이고, 그 미만은 배송비 '
            f'{R(S, "FLAT_SHIPPING_FEE"):,}원입니다. 가구는 {R(S, "FURNITURE_SHIPPING_FEE"):,}원이 추가됩니다.')


@feat('cs', 'FAQ 환불: "구매 후 {환불 가능 기간}{일|영업일} 이내 환불할 수 있고, 환불 금액이 {최소 환불 금액:,}원 미만이면 환불되지 않습니다."', kind='surface')
def faq_refund(S):
    return (f'구매 후 {R(S, "REFUND_WINDOW_DAYS")}{day_word(S)} 이내 환불할 수 있고, 환불 금액이 '
            f'{R(S, "PARTIAL_REFUND_MIN"):,}원 미만이면 환불되지 않습니다.')


@feat('cs', 'FAQ 적립: "적립률은 {일반} {율}%, 실버 {율}%, 골드 {율}%, VIP {율}%이고, {최소 사용:,}포인트부터 결제 금액의 {최대 비율}%까지 쓸 수 있습니다."', kind='surface')
def faq_points(S):
    return (f'적립률은 {C(S, "basic_name_ko")} {R(S, "POINT_RATE_BASIC")}%, 실버 {R(S, "POINT_RATE_SILVER")}%, '
            f'골드 {R(S, "POINT_RATE_GOLD")}%, VIP {R(S, "POINT_RATE_VIP")}%이고, {R(S, "POINT_REDEEM_MIN"):,}포인트부터 '
            f'결제 금액의 {R(S, "POINT_REDEEM_MAX_RATE")}%까지 쓸 수 있습니다.')


@feat('cs', 'FAQ 등급: "연간 구매액 {실버:,}원 이상은 실버, {골드:,}원 이상은 골드, {VIP:,}원 이상은 VIP 등급입니다."', kind='surface')
def faq_tiers(S):
    return (f'연간 구매액 {R(S, "SILVER_TIER_SPEND"):,}원 이상은 실버, {R(S, "GOLD_TIER_SPEND"):,}원 이상은 골드, '
            f'{R(S, "VIP_SPEND"):,}원 이상은 VIP 등급입니다.')


@feat('cs', 'FAQ 할부: "{할부 가능 최소 금액:,}원 이상 결제하면 최대 {최대 할부 개월 수}개월 할부가 됩니다."', kind='surface')
def faq_installment(S):
    return f'{R(S, "INSTALLMENT_MIN"):,}원 이상 결제하면 최대 {R(S, "MAX_INSTALLMENT_MONTHS")}개월 할부가 됩니다.'


@feat('cs', 'FAQ 쿠폰: 쿠폰 중복 사용 개수와 최대 쿠폰 할인율, 1회 최대 할인 금액 안내(가장 큰 쿠폰 1장만 적용되는 정책이면 그렇게 안내).', kind='surface')
def faq_coupons(S):
    if F(S, 'coupon_max_only'):
        head = '쿠폰은 할인율이 가장 큰 1장만 적용되며'
    else:
        head = f'쿠폰은 {R(S, "COUPON_STACK_LIMIT")}장까지 함께 쓸 수 있고'
    return f'{head} 할인율은 최대 {R(S, "MAX_DISCOUNT_RATE")}%, 한 번에 최대 {R(S, "COUPON_CAP_AMOUNT"):,}원까지 할인됩니다.'


@feat('cs', 'FAQ 구독: "주간 {율}%, 격주 {율}%, 월간 {율}% 할인되고, {최소 유지 회차}회 전에 해지하면 수수료 {해지 수수료:,}원이 있습니다."', kind='surface')
def faq_subscription(S):
    return (f'주간 {R(S, "SUB_DISCOUNT_WEEKLY")}%, 격주 {R(S, "SUB_DISCOUNT_BIWEEKLY")}%, 월간 {R(S, "SUB_DISCOUNT_MONTHLY")}% '
            f'할인되고, {R(S, "SUB_MIN_CYCLES")}회 전에 해지하면 수수료 {R(S, "SUB_CANCEL_FEE"):,}원이 있습니다.')


@feat('cs', 'FAQ 판매 수수료: "판매 수수료는 일반 {율}%, 플러스 {율}%, 프리미엄 {율}%이며 정산은 주문 {지연 일수}일 뒤입니다."', kind='surface')
def faq_seller_fees(S):
    return (f'판매 수수료는 일반 {R(S, "COMMISSION_STANDARD")}%, 플러스 {R(S, "COMMISSION_PLUS")}%, '
            f'프리미엄 {R(S, "COMMISSION_PREMIUM")}%이며 정산은 주문 {R(S, "SETTLEMENT_DELAY_DAYS")}일 뒤입니다.')


@feat('cs', 'FAQ 기업 회원: "기업 회원은 {할인율}% 할인, 후불 한도 {한도:,}원, 결제 기한 {기한}일입니다."', kind='surface')
def faq_b2b(S):
    return (f'기업 회원은 {R(S, "B2B_DISCOUNT_RATE")}% 할인, 후불 한도 {R(S, "B2B_CREDIT_LIMIT"):,}원, '
            f'결제 기한 {R(S, "B2B_PAYMENT_TERMS_DAYS")}일입니다.')


@feat('cs', 'FAQ 선물: "선물 포장은 상품 줄마다 {포장비:,}원, 메시지 카드는 {카드 비용:,}원이고, 받는 분은 {수락 기한}일 안에 수락해야 합니다."', kind='surface')
def faq_gift(S):
    return (f'선물 포장은 상품 줄마다 {R(S, "GIFT_WRAP_FEE"):,}원, 메시지 카드는 {R(S, "GIFT_MESSAGE_FEE"):,}원이고, '
            f'받는 분은 {R(S, "GIFT_ACCEPT_DAYS")}일 안에 수락해야 합니다.')


# ---------------------------------------------------------------- partner and public API
@feat('api', '배송 규칙 dict: free_threshold, flat_fee, furniture_fee, jeju_surcharge, remote_surcharge, small_order_limit, small_order_fee.', kind='surface')
def api_shipping_rules(S):
    return {'free_threshold': R(S, 'FREE_SHIPPING_THRESHOLD'), 'flat_fee': R(S, 'FLAT_SHIPPING_FEE'),
            'furniture_fee': R(S, 'FURNITURE_SHIPPING_FEE'), 'jeju_surcharge': R(S, 'JEJU_SURCHARGE'),
            'remote_surcharge': R(S, 'REMOTE_SURCHARGE'), 'small_order_limit': R(S, 'SMALL_ORDER_LIMIT'),
            'small_order_fee': R(S, 'SMALL_ORDER_FEE')}


@feat('api', '주문 payload dict: items([{"sku","qty","amount"}]), shipping, vat, total.', kind='surface')
def api_order_payload(S, cart, coupons, member):
    return {'items': [{'sku': line['sku'], 'qty': line['qty'], 'amount': line['price'] * line['qty']} for line in cart],
            'shipping': shipping_fee(S, cart, coupons, member), 'vat': vat(S, cart, coupons, member),
            'total': grand_total(S, cart, coupons, member)}


@feat('api', '반품 견적 dict: refundable, restocking_fee, refund.', kind='surface')
def api_return_quote(S, line, order_date, request_date):
    return {'refundable': refund_window_open(S, order_date, request_date), 'restocking_fee': restocking_fee(S, line),
            'refund': refund_amount(S, line, order_date, request_date)}


@feat('api', '정산 payload dict: gross(할인 후 금액), commission, hold, net(지급액), commission_rate, settle_on.', kind='surface')
def api_settlement_payload(S, cart, coupons, grade, order_date):
    return {'gross': discounted_total(S, cart, coupons), 'commission': commission(S, cart, coupons, grade),
            'hold': settlement_hold(S, cart, coupons, grade), 'net': settlement_amount(S, cart, coupons, grade),
            'commission_rate': commission_rate(S, grade), 'settle_on': settlement_date(S, order_date)}


@feat('api', '등급별 수수료율 dict {"standard","plus","premium"}.', kind='surface')
def api_commission_rates(S):
    return {'standard': R(S, 'COMMISSION_STANDARD'), 'plus': R(S, 'COMMISSION_PLUS'),
            'premium': R(S, 'COMMISSION_PREMIUM')}


@feat('api', '회원 등급 기준 dict {"silver","gold","vip"}(연간 구매액).', kind='surface')
def api_tier_rules(S):
    return {'silver': R(S, 'SILVER_TIER_SPEND'), 'gold': R(S, 'GOLD_TIER_SPEND'), 'vip': R(S, 'VIP_SPEND')}


@feat('api', '포인트 규칙 dict: rates({"basic","silver","gold","vip"}), redeem_min, redeem_max_rate, expiry_days.', kind='surface')
def api_point_rules(S):
    return {'rates': {t: point_rate(S, t) for t in ('basic', 'silver', 'gold', 'vip')},
            'redeem_min': R(S, 'POINT_REDEEM_MIN'), 'redeem_max_rate': R(S, 'POINT_REDEEM_MAX_RATE'),
            'expiry_days': R(S, 'POINT_EXPIRY_DAYS')}


@feat('api', '구독 상품 목록: [{"cycle","days","discount"}] weekly·biweekly·monthly 순.', kind='surface')
def api_sub_plans(S):
    return [{'cycle': c, 'days': CYCLE_DAYS[c], 'discount': sub_discount_rate(S, c)}
            for c in ('weekly', 'biweekly', 'monthly')]


@feat('api', '환불 규칙 dict: window_days, legal_days, restocking_rate, furniture_restocking_rate, min_refund, inspection_days.', kind='surface')
def api_refund_rules(S):
    return {'window_days': R(S, 'REFUND_WINDOW_DAYS'), 'legal_days': R(S, 'LEGAL_WITHDRAWAL_DAYS'),
            'restocking_rate': R(S, 'RESTOCKING_FEE_RATE'), 'furniture_restocking_rate': R(S, 'FURNITURE_RESTOCK_RATE'),
            'min_refund': R(S, 'PARTIAL_REFUND_MIN'), 'inspection_days': R(S, 'INSPECTION_DAYS')}


@feat('api', '기업 회원 조건 dict: discount_rate, credit_limit, payment_terms_days, min_order.', kind='surface')
def api_b2b_terms(S):
    return {'discount_rate': R(S, 'B2B_DISCOUNT_RATE'), 'credit_limit': R(S, 'B2B_CREDIT_LIMIT'),
            'payment_terms_days': R(S, 'B2B_PAYMENT_TERMS_DAYS'), 'min_order': R(S, 'B2B_MIN_ORDER')}


@feat('api', '선물 규칙 dict: wrap_fee, message_fee, accept_days.', kind='surface')
def api_gift_rules(S):
    return {'wrap_fee': R(S, 'GIFT_WRAP_FEE'), 'message_fee': R(S, 'GIFT_MESSAGE_FEE'),
            'accept_days': R(S, 'GIFT_ACCEPT_DAYS')}


@feat('api', '배송 일정 dict: metro_days, local_days, remote_days, cutoff_hour, scheduled_fee.', kind='surface')
def api_delivery_rules(S):
    return {'metro_days': R(S, 'DELIVERY_DAYS_METRO'), 'local_days': R(S, 'DELIVERY_DAYS_LOCAL'),
            'remote_days': R(S, 'DELIVERY_DAYS_REMOTE'), 'cutoff_hour': R(S, 'SAME_DAY_CUTOFF_HOUR'),
            'scheduled_fee': R(S, 'SCHEDULED_DELIVERY_FEE')}


# ---------------------------------------------------------------- CSV exports
@helper('exports')
def csv_rows(S, rows):
    sep = C(S, 'csv_sep')
    return '\n'.join(sep.join(str(x) for x in row) for row in rows)


@feat('exports', 'CSV 한 줄(머리글 없음): 상품 금액,총 할인액,배송비,부가세,결제 금액,적립 포인트. 모든 export_* CSV는 쉼표 구분, 줄은 "\\n"으로 잇고 끝 줄바꿈 없음.', kind='surface')
def export_order_csv_row(S, cart, coupons, member):
    return csv_rows(S, [[item_total(S, cart), discount_amount(S, cart, coupons), shipping_fee(S, cart, coupons, member),
                         vat(S, cart, coupons, member), grand_total(S, cart, coupons, member),
                         points_earned(S, cart, coupons, member)]])


@feat('exports', '머리글 "orders,gross,net,shipping,vat,points" 다음 줄에 daily_sales 값.', kind='surface')
def export_daily_summary_csv(S, orders):
    d = daily_sales(S, orders)
    keys = ['orders', 'gross', 'net', 'shipping', 'vat', 'points']
    return csv_rows(S, [keys, [d[k] for k in keys]])


@feat('exports', '머리글 "basic,silver,gold,vip" 다음 줄에 tier_distribution 값.', kind='surface')
def export_tier_csv(S, spends):
    d = tier_distribution(S, spends)
    return csv_rows(S, [['basic', 'silver', 'gold', 'vip'], [d['basic'], d['silver'], d['gold'], d['vip']]])


@feat('exports', '주문마다 한 줄: gross,commission,hold,net,settle_on(api_settlement_payload 값). 머리글 없음.', kind='surface')
def export_settlement_csv(S, orders, grade, order_date):
    rows = []
    for o in orders:
        p = api_settlement_payload(S, o['cart'], o['coupons'], grade, order_date)
        rows.append([p['gross'], p['commission'], p['hold'], p['net'], p['settle_on']])
    return csv_rows(S, rows)


@feat('exports', '줄마다 한 줄: sku,재입고 수수료,환불 금액. 머리글 없음.', kind='surface')
def export_refund_csv(S, lines, order_date, request_date):
    return csv_rows(S, [[line['sku'], restocking_fee(S, line), refund_amount(S, line, order_date, request_date)]
                        for line in lines])


@feat('exports', '구독마다 한 줄: cycle,구독 가격,해지 수수료. 머리글 없음.', kind='surface')
def export_sub_csv(S, subs):
    return csv_rows(S, [[s['cycle'], sub_price(S, s), sub_cancel_fee(S, s)] for s in subs])


@feat('exports', '머리글 "standard,plus,premium" 다음 줄에 seller_grade_distribution 값.', kind='surface')
def export_seller_csv(S, sales_list):
    d = seller_grade_distribution(S, sales_list)
    return csv_rows(S, [['standard', 'plus', 'premium'], [d['standard'], d['plus'], d['premium']]])


# ---------------------------------------------------------------- admin reports (admin.report(name, params))
REPORTS = {}   # report name -> function name


def report(name, doc, params=(), later=False):
    def deco(fn):
        feat('admin', doc, later=later, kind='report')(fn)
        REPORTS[name] = {'fn': fn.__name__, 'params': list(params)}
        return fn
    return deco


SETTINGS_GROUPS = {
    'shipping': ['FREE_SHIPPING_THRESHOLD', 'FLAT_SHIPPING_FEE', 'FURNITURE_SHIPPING_FEE', 'JEJU_SURCHARGE',
                 'REMOTE_SURCHARGE', 'SMALL_ORDER_LIMIT', 'SMALL_ORDER_FEE'],
    'delivery': ['DELIVERY_DAYS_METRO', 'DELIVERY_DAYS_LOCAL', 'DELIVERY_DAYS_REMOTE', 'SAME_DAY_CUTOFF_HOUR',
                 'SCHEDULED_DELIVERY_FEE'],
    'coupons': ['MAX_DISCOUNT_RATE', 'COUPON_STACK_LIMIT', 'COUPON_CAP_AMOUNT', 'WELCOME_COUPON_RATE',
                'BIRTHDAY_COUPON_RATE'],
    'pricing': ['PRICE_ROUNDING_UNIT', 'BULK_QTY', 'BULK_DISCOUNT_RATE'],
    'points': ['POINT_RATE_BASIC', 'POINT_RATE_SILVER', 'POINT_RATE_GOLD', 'POINT_RATE_VIP', 'POINT_REDEEM_MIN',
               'POINT_REDEEM_MAX_RATE', 'POINT_EXPIRY_DAYS', 'REVIEW_POINTS', 'PHOTO_REVIEW_POINTS'],
    'membership': ['SILVER_TIER_SPEND', 'GOLD_TIER_SPEND', 'VIP_SPEND'],
    'returns': ['REFUND_WINDOW_DAYS', 'LEGAL_WITHDRAWAL_DAYS', 'RESTOCKING_FEE_RATE', 'FURNITURE_RESTOCK_RATE',
                'PARTIAL_REFUND_MIN', 'EXCHANGE_FEE', 'INSPECTION_DAYS'],
    'billing': ['MAX_INSTALLMENT_MONTHS', 'INSTALLMENT_MIN', 'PAYMENT_RETRY_COUNT', 'PAYMENT_RETRY_INTERVAL_DAYS'],
    'subscription': ['SUB_DISCOUNT_WEEKLY', 'SUB_DISCOUNT_BIWEEKLY', 'SUB_DISCOUNT_MONTHLY', 'SUB_MIN_CYCLES',
                     'SUB_CANCEL_FEE', 'SUB_PAUSE_MAX_WEEKS', 'SUB_FREE_SHIP_MIN'],
    'sellers': ['COMMISSION_STANDARD', 'COMMISSION_PLUS', 'COMMISSION_PREMIUM', 'SELLER_PLUS_SALES',
                'SELLER_PREMIUM_SALES', 'LATE_SHIP_PENALTY'],
    'settlement': ['SETTLEMENT_DELAY_DAYS', 'SETTLEMENT_HOLD_RATE'],
    'tax': ['VAT_RATE', 'TAX_INVOICE_MIN'],
    'b2b': ['B2B_DISCOUNT_RATE', 'B2B_CREDIT_LIMIT', 'B2B_PAYMENT_TERMS_DAYS', 'B2B_MIN_ORDER'],
    'gift': ['GIFT_WRAP_FEE', 'GIFT_MESSAGE_FEE', 'GIFT_ACCEPT_DAYS'],
}


def settings_keys(S, group):
    """Live rules shown on one settings screen (requests that add a rule also add it to its screen)."""
    return [k for k in S['settings'][group] if rule_live(S, k)]


def _settings_report(group):
    def fn(S):
        return {k.lower(): R(S, k) for k in settings_keys(S, group)}
    fn.__name__ = f'settings_{group}'
    return fn


@report('policy.coupons', '쿠폰 정책 dict: max_rate, stack, cap, label("최대 {율}% · {장}장까지 · 1회 {상한:,}원").')
def policy_coupons(S):
    return {'max_rate': R(S, 'MAX_DISCOUNT_RATE'), 'stack': R(S, 'COUPON_STACK_LIMIT'),
            'cap': R(S, 'COUPON_CAP_AMOUNT'),
            'label': f'최대 {R(S, "MAX_DISCOUNT_RATE")}% · {R(S, "COUPON_STACK_LIMIT")}장까지 · 1회 {R(S, "COUPON_CAP_AMOUNT"):,}원'}


@report('policy.shipping', '배송 정책 dict: label("{무료배송 기준:,}원 이상 무료 · 기본 {배송비:,}원 · 도서산간 +{추가:,}원 · 제주 +{추가:,}원").')
def policy_shipping(S):
    return {'label': (f'{R(S, "FREE_SHIPPING_THRESHOLD"):,}원 이상 무료 · 기본 {R(S, "FLAT_SHIPPING_FEE"):,}원 · '
                      f'도서산간 +{R(S, "REMOTE_SURCHARGE"):,}원 · 제주 +{R(S, "JEJU_SURCHARGE"):,}원')}


@report('policy.tiers', '등급 정책 dict: label("실버 {기준:,}원 · 골드 {기준:,}원 · VIP {기준:,}원").')
def policy_tiers(S):
    return {'label': (f'실버 {R(S, "SILVER_TIER_SPEND"):,}원 · 골드 {R(S, "GOLD_TIER_SPEND"):,}원 · '
                      f'VIP {R(S, "VIP_SPEND"):,}원')}


@report('policy.points', '적립 정책 dict: label("일반 {율}% · 실버 {율}% · 골드 {율}% · VIP {율}% · 유효 {유효기간}일").')
def policy_points(S):
    return {'label': (f'일반 {R(S, "POINT_RATE_BASIC")}% · 실버 {R(S, "POINT_RATE_SILVER")}% · 골드 '
                      f'{R(S, "POINT_RATE_GOLD")}% · VIP {R(S, "POINT_RATE_VIP")}% · 유효 {R(S, "POINT_EXPIRY_DAYS")}일')}


@report('policy.returns', '반품 정책 dict: label("{환불 가능 기간}일 이내 · 청약철회 {법정}일 · 의류 {율}% · 가구 {율}% · 최소 {금액:,}원").')
def policy_returns(S):
    return {'label': (f'{R(S, "REFUND_WINDOW_DAYS")}일 이내 · 청약철회 {R(S, "LEGAL_WITHDRAWAL_DAYS")}일 · 의류 '
                      f'{R(S, "RESTOCKING_FEE_RATE")}% · 가구 {R(S, "FURNITURE_RESTOCK_RATE")}% · 최소 '
                      f'{R(S, "PARTIAL_REFUND_MIN"):,}원')}


@report('policy.subscription', '구독 정책 dict: label("주간 {율}% · 격주 {율}% · 월간 {율}% · 최소 {회차}회 · 해지 {수수료:,}원").')
def policy_subscription(S):
    return {'label': (f'주간 {R(S, "SUB_DISCOUNT_WEEKLY")}% · 격주 {R(S, "SUB_DISCOUNT_BIWEEKLY")}% · 월간 '
                      f'{R(S, "SUB_DISCOUNT_MONTHLY")}% · 최소 {R(S, "SUB_MIN_CYCLES")}회 · 해지 {R(S, "SUB_CANCEL_FEE"):,}원')}


@report('policy.sellers', '판매자 정책 dict: label("일반 {율}% · 플러스 {율}%({기준:,}원~) · 프리미엄 {율}%({기준:,}원~)").')
def policy_sellers(S):
    return {'label': (f'일반 {R(S, "COMMISSION_STANDARD")}% · 플러스 {R(S, "COMMISSION_PLUS")}%'
                      f'({R(S, "SELLER_PLUS_SALES"):,}원~) · 프리미엄 {R(S, "COMMISSION_PREMIUM")}%'
                      f'({R(S, "SELLER_PREMIUM_SALES"):,}원~)')}


@report('policy.b2b', '기업 정책 dict: label("할인 {율}% · 한도 {한도:,}원 · {기한}일 후불 · 최소 {금액:,}원").')
def policy_b2b(S):
    return {'label': (f'할인 {R(S, "B2B_DISCOUNT_RATE")}% · 한도 {R(S, "B2B_CREDIT_LIMIT"):,}원 · '
                      f'{R(S, "B2B_PAYMENT_TERMS_DAYS")}일 후불 · 최소 {R(S, "B2B_MIN_ORDER"):,}원')}


@report('daily_sales', '주문 목록 합계(daily_sales와 같은 값).', ['orders'])
def report_daily_sales(S, orders):
    return daily_sales(S, orders)


@report('free_shipping_ratio', '무료배송 비율 dict: ratio.', ['orders'])
def report_free_shipping_ratio(S, orders):
    return {'ratio': free_shipping_ratio(S, orders)}


@report('tier_distribution', '등급 분포(tier_distribution과 같은 값).', ['spends'])
def report_tier_distribution(S, spends):
    return tier_distribution(S, spends)


@report('vip_share', 'VIP·골드 매출 비중 dict: share.', ['orders'])
def report_vip_share(S, orders):
    return {'share': vip_revenue_share(S, orders)}


@report('commission', '수수료 보고(commission_report와 같은 값).', ['orders', 'grade'])
def report_commission(S, orders, grade):
    return commission_report(S, orders, grade)


@report('seller_grades', '판매자 등급 분포(seller_grade_distribution과 같은 값).', ['sales_list'])
def report_seller_grades(S, sales_list):
    return seller_grade_distribution(S, sales_list)


@report('points_liability', '포인트 부채 dict: total.', ['balances'])
def report_points_liability(S, balances):
    return {'total': points_liability(S, balances)}


@report('refunds', '환불 요약(refund_summary와 같은 값).', ['lines', 'order_date', 'request_date'])
def report_refunds(S, lines, order_date, request_date):
    return refund_summary(S, lines, order_date, request_date)


@report('b2b_credit', '기업 후불 한도 dict: limit, used, available.', ['account'])
def report_b2b_credit(S, account):
    return {'limit': R(S, 'B2B_CREDIT_LIMIT'), 'used': account['credit_used'],
            'available': b2b_credit_available(S, account)}


@report('sub_revenue', '구독 매출 dict: count, revenue(구독 1회 청구액 합, 회원은 metro·basic 기준).', ['subs'])
def report_sub_revenue(S, subs):
    member = {'tier': 'basic', 'region': 'metro'}
    return {'count': len(subs), 'revenue': sum(sub_charge(S, s, member) for s in subs)}


@report('settlement_calendar', '정산 일정 dict: dates(정산일 목록).', ['order_dates'])
def report_settlement_calendar(S, order_dates):
    return {'dates': settlement_schedule(S, order_dates)}


@report('rule_sheet', '운영 규칙표 dict: 규칙 id(소문자) → 현재 값, 모든 설정 그룹 합침.')
def report_rule_sheet(S):
    out = {}
    for group in S['settings']:
        for k in settings_keys(S, group):
            out[k.lower()] = R(S, k)
    return out


for _group in SETTINGS_GROUPS:
    report(f'settings.{_group}', f'{_group} 설정 dict: 규칙 id(소문자) → 현재 값.')(_settings_report(_group))
