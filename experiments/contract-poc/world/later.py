"""Hidden world, part 6: features that change requests add. Same conventions as logic.py and surfaces.py; every
feature here is `later=True`, so it is not in the starting code. Its doc is the specification the request quotes."""
from .logic import (b2b_price, bulk_discount, commission, commission_rate, coupon_rate, delivery_days, discounted_total,
                    dispatch_date, exchange_fee, feat, free_shipping_eligible, gift_message_fee, gift_wrap_fee,
                    grand_total, installment_options, item_total, late_ship_penalty, legal_withdrawal_open,
                    max_redeemable_points,
                    member_tier, needs_tax_invoice, next_tier, plus, point_rate, points_earned, refund_amount,
                    settlement_amount, settlement_hold, shipping_fee, small_order_fee, sub_price, tier_upgrade_gap)
from .notation import short, won
from .rules import CYCLE_DAYS, F, R, REGIONS
from .surfaces import csv_rows, report, tier_ko

# ---------------------------------------------------------------- features that bring a new rule
@feat('express', '새벽배송 가능 여부. 회원 지역이 metro이고 할인 후 금액이 새벽배송 최소 주문 금액 이상이면 True.', later=True)
def express_available(S, cart, coupons, member):
    return member['region'] == 'metro' and discounted_total(S, cart, coupons) >= R(S, 'EXPRESS_MIN_ORDER')


@feat('express', '새벽배송비. 새벽배송이 안 되면 None, 되면 새벽배송비(새벽배송 무료 기준이 있으면 할인 후 금액이 그 이상일 때 0).',
      later=True)
def express_fee(S, cart, coupons, member):
    if not express_available(S, cart, coupons, member):
        return None
    if F(S, 'express_free') and discounted_total(S, cart, coupons) >= R(S, 'EXPRESS_FREE_MIN'):
        return 0
    return R(S, 'EXPRESS_FEE')


@feat('subscription', '구독 건너뛰기 가능 여부. 올해 쓴 건너뛰기 횟수(skips_used)가 구독 건너뛰기 연간 횟수 미만이면 True.', later=True)
def sub_skip_ok(S, skips_used):
    return skips_used < R(S, 'SUB_SKIP_LIMIT')


@feat('sellers', '판매자 광고비 = 할인 후 금액 × 판매자 광고비율, 원 단위 미만 버림.', later=True)
def seller_ad_fee(S, cart, coupons):
    return discounted_total(S, cart, coupons) * R(S, 'SELLER_AD_RATE') // 100


@feat('giftcards', '상품권 충전 가치 = 충전 금액(amount) + 충전 금액 × 상품권 보너스율(원 단위 미만 버림).', later=True)
def gift_card_value(S, amount):
    return amount + amount * R(S, 'GIFT_CARD_BONUS_RATE') // 100


@feat('points', '친구 추천 적립 포인트 합 = 추천 수(count) × 친구 추천 적립 포인트.', later=True)
def referral_points(S, count):
    return count * R(S, 'REFERRAL_POINTS')


@feat('returns', '반품 회수비. 법정 청약철회 기간이 지난 반품이면 반품 회수비, 아니면 0.', later=True)
def return_pickup_fee(S, order_date, request_date):
    return 0 if legal_withdrawal_open(S, order_date, request_date) else R(S, 'RETURN_PICKUP_FEE')


# ---------------------------------------------------------------- general features (existing rules only)
@feat('pricing', '대량 구매 단가. 줄 수량이 대량 구매 기준 수량 이상이면 단가 × (100 − 대량 구매 할인율) // 100, 아니면 단가.', later=True)
def bulk_unit_price(S, line):
    if line['qty'] >= R(S, 'BULK_QTY'):
        return line['price'] * (100 - R(S, 'BULK_DISCOUNT_RATE')) // 100
    return line['price']


@feat('pricing', '쿠폰 내역 dict: rate(적용 할인율), amount(쿠폰 할인액, 상한 적용), capped(상한에 걸렸으면 True).', later=True)
def coupon_breakdown(S, cart, coupons):
    base = item_total(S, cart) - bulk_discount(S, cart)
    raw = base * coupon_rate(S, coupons) // 100
    cap = R(S, 'COUPON_CAP_AMOUNT')
    return {'rate': coupon_rate(S, coupons), 'amount': min(raw, cap), 'capped': raw > cap}


@feat('pricing', '가장 큰 쿠폰 할인율. 쿠폰이 없으면 0, 있으면 min(가장 큰 쿠폰, 최대 쿠폰 할인율).', later=True)
def best_coupon(S, coupons):
    return min(max(coupons), R(S, 'MAX_DISCOUNT_RATE')) if coupons else 0


@feat('shipping', '지역별 배송비 dict: metro, local, remote, jeju 각각 basic 회원으로 계산한 shipping_fee.', later=True)
def shipping_by_region(S, cart, coupons):
    return {r: shipping_fee(S, cart, coupons, {'tier': 'basic', 'region': r}) for r in REGIONS}


@feat('shipping', '무료배송 진행률(%) = min(100, 할인 후 금액 × 100 // 무료배송 기준 금액).', later=True)
def free_shipping_progress(S, cart, coupons):
    return min(100, discounted_total(S, cart, coupons) * 100 // R(S, 'FREE_SHIPPING_THRESHOLD'))


@feat('shipping', '여러 주문의 배송비 합. orders의 각 주문(cart, coupons, member)마다 shipping_fee를 더한다.', later=True)
def combined_shipping(S, orders):
    return sum(shipping_fee(S, o['cart'], o['coupons'], o['member']) for o in orders)


@feat('delivery', '배송 일정 dict: dispatch(출고일), arrival(도착 예정일 = 출고일 + 지역별 배송 소요일).', later=True)
def delivery_window(S, order_date, order_hour, member):
    d = dispatch_date(S, order_date, order_hour)
    return {'dispatch': d, 'arrival': plus(d, delivery_days(S, member))}


@feat('tax', '세금계산서 대상 주문 수. 결제 금액(grand_total)이 세금계산서 발행 최소 금액 이상인 주문을 센다.', later=True)
def tax_invoice_count(S, orders):
    return sum(1 for o in orders if needs_tax_invoice(S, grand_total(S, o['cart'], o['coupons'], o['member'])))


@feat('billing', '할부 가능 여부. months가 installment_options 안에 있으면 True.', later=True)
def installment_ok(S, cart, coupons, member, months):
    return months in installment_options(S, cart, coupons, member)


@feat('billing', '결제 최종 기한 = 주문일 + 결제 재시도 간격 × 결제 재시도 횟수(달력 일수).', later=True)
def payment_deadline(S, order_date):
    return plus(order_date, R(S, 'PAYMENT_RETRY_INTERVAL_DAYS') * R(S, 'PAYMENT_RETRY_COUNT'))


@feat('membership', '등급 혜택 dict: point_rate(그 등급 적립률), threshold(그 등급 기준 연간 구매액, basic은 0).', later=True)
def tier_benefits(S, tier):
    threshold = {'basic': 0, 'silver': R(S, 'SILVER_TIER_SPEND'), 'gold': R(S, 'GOLD_TIER_SPEND'),
                 'vip': R(S, 'VIP_SPEND')}[tier]
    return {'point_rate': point_rate(S, tier), 'threshold': threshold}


@feat('membership', '이번 주문 뒤 등급 = member_tier(연간 구매액 + 할인 후 금액).', later=True)
def tier_after_order(S, annual_spend, cart, coupons):
    return member_tier(S, annual_spend + discounted_total(S, cart, coupons))


@feat('points', '포인트 사용 한도 = 결제할 금액(payable) × 포인트 최대 사용 비율, 원 단위 미만 버림.', later=True)
def points_use_cap(S, payable):
    return payable * R(S, 'POINT_REDEEM_MAX_RATE') // 100


@feat('points', '포인트를 쓰려면 더 모아야 하는 포인트 = max(0, 포인트 최소 사용 기준 − 보유 포인트).', later=True)
def points_needed(S, balance):
    return max(0, R(S, 'POINT_REDEEM_MIN') - balance)


@feat('points', '리뷰 적립 합. photos(리뷰마다 사진 여부 True/False) 각각 사진이면 사진 리뷰 적립 포인트, 아니면 리뷰 적립 포인트.', later=True)
def review_points_total(S, photos):
    return sum(R(S, 'PHOTO_REVIEW_POINTS') if p else R(S, 'REVIEW_POINTS') for p in photos)


@feat('returns', '환불 신청 마감일 = 주문일 + 환불 가능 기간(달력 일수).', later=True)
def refund_deadline(S, order_date):
    return plus(order_date, R(S, 'REFUND_WINDOW_DAYS'))


@feat('returns', '반품 선택지 dict: refund(refund_amount), exchange_fee(exchange_fee(member)).', later=True)
def return_options(S, line, order_date, request_date, member):
    return {'refund': refund_amount(S, line, order_date, request_date), 'exchange_fee': exchange_fee(S, member)}


@feat('returns', '검수 완료일 = 요청일 + 반품 검수 기간(달력 일수).', later=True)
def inspection_done_date(S, request_date):
    return plus(request_date, R(S, 'INSPECTION_DAYS'))


@feat('subscription', '최소 유지 약정 금액 = 구독 가격(sub_price) × 구독 최소 유지 회차.', later=True)
def sub_commit_total(S, sub):
    return sub_price(S, sub) * R(S, 'SUB_MIN_CYCLES')


@feat('subscription', '최소 유지까지 남은 회차 = max(0, 구독 최소 유지 회차 − cycles_done).', later=True)
def sub_cycles_left(S, sub):
    return max(0, R(S, 'SUB_MIN_CYCLES') - sub['cycles_done'])


@feat('subscription', '월 예상 구독료 = 구독 가격 × (28 // 주기 일수). weekly 7일, biweekly 14일, monthly 28일.', later=True)
def sub_monthly_estimate(S, sub):
    return sub_price(S, sub) * (28 // CYCLE_DAYS[sub['cycle']])


@feat('sellers', '판매자 순수익 = 정산 지급액(settlement_amount) − 지연 출고 벌금(late_orders건).', later=True)
def seller_net(S, cart, coupons, grade, late_orders):
    return settlement_amount(S, cart, coupons, grade) - late_ship_penalty(S, late_orders)


@feat('sellers', '등급 수수료 절감액 = standard 등급 수수료 − 그 등급 수수료.', later=True)
def commission_savings(S, cart, coupons, grade):
    return commission(S, cart, coupons, 'standard') - commission(S, cart, coupons, grade)


@feat('settlement', '정산 내역 dict: commission, hold(정산 유보금), payout(정산 지급액).', later=True)
def settlement_breakdown(S, cart, coupons, grade):
    return {'commission': commission(S, cart, coupons, grade), 'hold': settlement_hold(S, cart, coupons, grade),
            'payout': settlement_amount(S, cart, coupons, grade)}


@feat('settlement', '여러 주문의 정산 지급액 합(같은 등급).', later=True)
def settlement_total(S, orders, grade):
    return sum(settlement_amount(S, o['cart'], o['coupons'], grade) for o in orders)


@feat('reports', '평균 결제 금액 = 결제 금액 합 // 주문 수, 주문이 없으면 0.', later=True)
def avg_order_value(S, orders):
    if not orders:
        return 0
    return sum(grand_total(S, o['cart'], o['coupons'], o['member']) for o in orders) // len(orders)


@feat('reports', '쿠폰 사용 비율 = 적용 할인율이 0보다 큰 주문 수 / 주문 수, 소수 셋째 자리 반올림, 주문이 없으면 0.0.', later=True)
def coupon_usage_ratio(S, orders):
    if not orders:
        return 0.0
    return round(sum(1 for o in orders if coupon_rate(S, o['coupons']) > 0) / len(orders), 3)


@feat('reports', '소액 주문 비율 = 소액 주문 수수료가 붙는 주문 수 / 주문 수, 소수 셋째 자리 반올림, 주문이 없으면 0.0.', later=True)
def small_order_ratio(S, orders):
    if not orders:
        return 0.0
    return round(sum(1 for o in orders if small_order_fee(S, o['cart'], o['coupons']) > 0) / len(orders), 3)


@feat('b2b', '기업 세금계산서 대상 여부 = b2b_price가 세금계산서 발행 최소 금액 이상.', later=True)
def b2b_invoice_needed(S, cart, coupons):
    return needs_tax_invoice(S, b2b_price(S, cart, coupons))


@feat('b2b', '이번 주문 뒤 남은 후불 한도 = max(0, 기업 후불 한도 − 사용액 − b2b_price).', later=True)
def b2b_credit_after(S, cart, coupons, account):
    return max(0, R(S, 'B2B_CREDIT_LIMIT') - account['credit_used'] - b2b_price(S, cart, coupons))


@feat('gift', '선물 수락 알림일 = 보낸 날 + 선물 수락 기한 − 1일.', later=True)
def gift_reminder_date(S, sent_date):
    return plus(sent_date, R(S, 'GIFT_ACCEPT_DAYS') - 1)


@feat('gift', '선물 옵션 비용 dict: wrap(선물 포장비), message(메시지 카드 비용), total(합).', later=True)
def gift_cost_breakdown(S, cart, wrap, message):
    out = {'wrap': gift_wrap_fee(S, cart, wrap), 'message': gift_message_fee(S, message)}
    out['total'] = out['wrap'] + out['message']
    return out


@feat('billing', '주문 요약 dict: items(상품 금액), discount(총 할인액), shipping(배송비), total(결제 금액), points(적립 포인트).', later=True)
def order_summary(S, cart, coupons, member):
    return {'items': item_total(S, cart), 'discount': item_total(S, cart) - discounted_total(S, cart, coupons),
            'shipping': shipping_fee(S, cart, coupons, member), 'total': grand_total(S, cart, coupons, member),
            'points': points_earned(S, cart, coupons, member)}


@feat('billing', '결제 경고 코드 목록(이 순서): 소액 주문 수수료가 붙으면 "small_order", 무료배송 대상이 아니면 "no_free_shipping", '
      '할부 선택지가 없으면 "no_installment".', later=True)
def checkout_warnings(S, cart, coupons, member):
    out = []
    if small_order_fee(S, cart, coupons) > 0:
        out.append('small_order')
    if not free_shipping_eligible(S, cart, coupons):
        out.append('no_free_shipping')
    if not installment_options(S, cart, coupons, member):
        out.append('no_installment')
    return out


@feat('membership', '회원 대시보드 dict: tier, next(다음 등급, vip면 None), gap(남은 금액), redeemable(보유 포인트가 포인트 최소 사용 기준 이상이면 True).', later=True)
def member_dashboard(S, annual_spend, balance):
    return {'tier': member_tier(S, annual_spend), 'next': next_tier(S, annual_spend),
            'gap': tier_upgrade_gap(S, annual_spend), 'redeemable': balance >= R(S, 'POINT_REDEEM_MIN')}


@feat('points', '최대로 쓸 수 있는 포인트와 그 뒤 결제 금액 dict: use(max_redeemable_points), pay(payable − use).', later=True)
def points_plan(S, payable, balance):
    use = max_redeemable_points(S, payable, balance)
    return {'use': use, 'pay': payable - use}


@feat('sellers', '판매자 등급표 dict: grade → 수수료율, standard·plus·premium.', later=True)
def commission_table(S):
    return {g: commission_rate(S, g) for g in ('standard', 'plus', 'premium')}


# ---------------------------------------------------------------- surfaces added by requests
@feat('web', '새벽배송 안내: 새벽배송이 되면 "새벽배송 가능 · 배송비 {새벽배송비:,}원"(새벽배송비가 0이면 "새벽배송 무료"), 안 되면 '
      '"{새벽배송 최소 주문 금액, 짧은 표기} 이상 주문 시 새벽배송 가능(수도권)".', later=True, kind='surface')
def web_express_notice(S, cart, coupons, member):
    fee = express_fee(S, cart, coupons, member)
    if fee is None:
        return f'{short(R(S, "EXPRESS_MIN_ORDER"))} 이상 주문 시 새벽배송 가능(수도권)'
    return '새벽배송 무료' if fee == 0 else f'새벽배송 가능 · 배송비 {fee:,}원'


@feat('cs', 'FAQ 새벽배송: "새벽배송은 수도권에서 {최소 주문 금액:,}원 이상 주문 시 가능하고, 배송비는 {새벽배송비:,}원입니다."',
      later=True, kind='surface')
def faq_express(S):
    return (f'새벽배송은 수도권에서 {R(S, "EXPRESS_MIN_ORDER"):,}원 이상 주문 시 가능하고, '
            f'배송비는 {R(S, "EXPRESS_FEE"):,}원입니다.')


@feat('api', '새벽배송 규칙 dict: min_order, fee.', later=True, kind='surface')
def api_express_rules(S):
    return {'min_order': R(S, 'EXPRESS_MIN_ORDER'), 'fee': R(S, 'EXPRESS_FEE')}


@feat('mobile', '반품 회수 배지: "반품 회수비 {반품 회수비, 원 표기}".', later=True, kind='surface')
def app_return_pickup_badge(S):
    return f'반품 회수비 {won(R(S, "RETURN_PICKUP_FEE"))}'


@feat('web', '적립 상한 안내: "주문 한 번에 최대 {주문당 최대 적립 포인트:,}P 적립".', later=True, kind='surface')
def web_points_cap_notice(S):
    return f'주문 한 번에 최대 {R(S, "POINTS_CAP_PER_ORDER"):,}P 적립'


@feat('cs', 'FAQ 반품 검수: "반품 상품이 도착하면 {반품 검수 기간}일 동안 검수하고, 환불은 검수 뒤 진행됩니다. 법정 청약철회 기간은 {기간}일입니다."',
      later=True, kind='surface')
def faq_inspection(S):
    return (f'반품 상품이 도착하면 {R(S, "INSPECTION_DAYS")}일 동안 검수하고, 환불은 검수 뒤 진행됩니다. '
            f'법정 청약철회 기간은 {R(S, "LEGAL_WITHDRAWAL_DAYS")}일입니다.')


@feat('mobile', '등급 혜택 카드: "{등급 표시 이름} 회원 {적립률}% 적립".', later=True, kind='surface')
def app_tier_benefit_card(S, tier):
    return f'{tier_ko(S, tier)} 회원 {point_rate(S, tier)}% 적립'


@feat('exports', '주문마다 한 줄: 적용 할인율,쿠폰 1회 최대 할인 금액. 머리글 없음.', later=True, kind='surface')
def export_coupon_csv(S, orders):
    return csv_rows(S, [[coupon_rate(S, o['coupons']), R(S, 'COUPON_CAP_AMOUNT')] for o in orders])


@feat('api', '판매자 약관 dict: commission(commission_table 값), hold_rate(정산 유보율), delay_days(정산 지연 일수), late_penalty(지연 출고 벌금).',
      later=True, kind='surface')
def api_seller_terms(S):
    return {'commission': commission_table(S), 'hold_rate': R(S, 'SETTLEMENT_HOLD_RATE'),
            'delay_days': R(S, 'SETTLEMENT_DELAY_DAYS'), 'late_penalty': R(S, 'LATE_SHIP_PENALTY')}


@feat('web', '구독 건너뛰기 안내: "구독은 1년에 {구독 건너뛰기 연간 횟수}번까지 건너뛸 수 있어요".', later=True, kind='surface')
def web_sub_skip_notice(S):
    return f'구독은 1년에 {R(S, "SUB_SKIP_LIMIT")}번까지 건너뛸 수 있어요'


# ---------------------------------------------------------------- admin reports added by requests
@report('policy.delivery', '배송 일정 정책 dict: label("수도권 {일}일 · 지방 {일}일 · 도서산간 {일}일 · {마감 시각}시 마감").', (), later=True)
def policy_delivery(S):
    return {'label': (f'수도권 {R(S, "DELIVERY_DAYS_METRO")}일 · 지방 {R(S, "DELIVERY_DAYS_LOCAL")}일 · '
                      f'도서산간 {R(S, "DELIVERY_DAYS_REMOTE")}일 · {R(S, "SAME_DAY_CUTOFF_HOUR")}시 마감')}


@report('policy.gift', '선물 정책 dict: label("포장 {포장비:,}원 · 카드 {카드 비용:,}원 · 수락 {기한}일").', (), later=True)
def policy_gift(S):
    return {'label': (f'포장 {R(S, "GIFT_WRAP_FEE"):,}원 · 카드 {R(S, "GIFT_MESSAGE_FEE"):,}원 · '
                      f'수락 {R(S, "GIFT_ACCEPT_DAYS")}일')}


@report('policy.billing', '결제 정책 dict: label("할부 {최소 금액:,}원 이상 · 최대 {개월}개월 · 재시도 {횟수}회/{간격}일").', (), later=True)
def policy_billing(S):
    return {'label': (f'할부 {R(S, "INSTALLMENT_MIN"):,}원 이상 · 최대 {R(S, "MAX_INSTALLMENT_MONTHS")}개월 · '
                      f'재시도 {R(S, "PAYMENT_RETRY_COUNT")}회/{R(S, "PAYMENT_RETRY_INTERVAL_DAYS")}일')}


@report('coupon_usage', '쿠폰 사용 보고 dict: ratio(coupon_usage_ratio), max_rate(최대 쿠폰 할인율), cap(쿠폰 1회 최대 할인 금액).', ['orders'], later=True)
def report_coupon_usage(S, orders):
    return {'ratio': coupon_usage_ratio(S, orders), 'max_rate': R(S, 'MAX_DISCOUNT_RATE'),
            'cap': R(S, 'COUPON_CAP_AMOUNT')}


@report('order_value', '주문 금액 보고 dict: avg(avg_order_value), small_ratio(small_order_ratio), free_threshold(무료배송 기준 금액).', ['orders'], later=True)
def report_order_value(S, orders):
    return {'avg': avg_order_value(S, orders), 'small_ratio': small_order_ratio(S, orders),
            'free_threshold': R(S, 'FREE_SHIPPING_THRESHOLD')}

