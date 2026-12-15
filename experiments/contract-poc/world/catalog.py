"""Hidden world, part 4: static text surfaces. Notification templates (app/notify_templates.py in the starting
code, Korean) and the copy catalog (content/ko.json, content/en.json). Both state rule values as literal text,
in several notations, which is where earlier runs lost changes."""
from .notation import (dec, eun, en_days, en_spelled_days, en_sym, en_weeks, en_won, hangul_won, ieyo, ro, short,
                       weeks, won)
from .rules import ALL_RULES, C, DERIVED, R, RULES


def _r(key):
    return lambda S: R(S, key)


T, FLAT = _r('FREE_SHIPPING_THRESHOLD'), _r('FLAT_SHIPPING_FEE')

# ---------------------------------------------------------------- notifications: id -> (template(S), ctx keys)
# templates are str.format strings: {{name}} etc. stay as placeholders filled from ctx at render time.
NOTIFY = {
    # orders
    'order.confirmed': (lambda S: '{name}님, 주문이 접수됐어요. 결제 금액 {amount:,}원', ['name', 'amount']),
    'order.free_shipping_applied': (lambda S: f'{short(T(S))} 이상 구매로 무료배송이 적용됐어요.', []),
    'order.small_order_fee': (lambda S: f'{won(R(S, "SMALL_ORDER_LIMIT"))} 미만 주문이라 소액 주문 수수료 {won(R(S, "SMALL_ORDER_FEE"))}이 포함됐어요.', []),
    'order.installment': (lambda S: f'{{months}}개월 할부로 결제됐어요. 할부는 {won(R(S, "INSTALLMENT_MIN"))} 이상, 최대 {R(S, "MAX_INSTALLMENT_MONTHS")}개월까지 가능해요.', ['months']),
    'order.payment_failed': (lambda S: f'결제가 실패했어요. {R(S, "PAYMENT_RETRY_INTERVAL_DAYS")}일 간격으로 {R(S, "PAYMENT_RETRY_COUNT")}번 다시 시도해요.', []),
    'order.payment_final_fail': (lambda S: f'{R(S, "PAYMENT_RETRY_COUNT")}번 재시도했지만 결제되지 않아 주문이 취소됐어요.', []),
    'order.tax_invoice': (lambda S: f'{won(R(S, "TAX_INVOICE_MIN"))} 이상 주문이라 세금계산서를 발행했어요.', []),
    'order.vat_notice': (lambda S: f'결제 금액에는 부가세 {R(S, "VAT_RATE")}%가 포함돼 있어요.', []),
    # shipping and delivery
    'cart.free_ship_reminder': (lambda S: f'{{name}}님, {{remaining:,}}원만 더 담으면 무료배송! ({short(T(S))} 이상 무료배송)', ['name', 'remaining']),
    'cart.abandoned': (lambda S: f'장바구니에 담아 둔 상품이 있어요. {short(T(S))} 이상이면 배송비 0원!', []),
    'ship.dispatched': (lambda S: '{date}에 출고됐어요.', ['date']),
    'ship.cutoff': (lambda S: f'오늘 {R(S, "SAME_DAY_CUTOFF_HOUR")}시 전에 주문하면 오늘 출고돼요.', []),
    'ship.metro_eta': (lambda S: f'수도권은 {R(S, "DELIVERY_DAYS_METRO")}일, 지방은 {R(S, "DELIVERY_DAYS_LOCAL")}일 안에 도착해요.', []),
    'ship.remote_eta': (lambda S: f'도서산간 지역은 {R(S, "DELIVERY_DAYS_REMOTE")}일 정도 걸리고 추가 배송비 {won(R(S, "REMOTE_SURCHARGE"))}이 있어요.', []),
    'ship.jeju_fee': (lambda S: f'제주 지역은 추가 배송비 {won(R(S, "JEJU_SURCHARGE"))}이 붙어요.', []),
    'ship.scheduled': (lambda S: f'{{date}} 지정일 배송으로 접수됐어요. 지정일 배송비 {won(R(S, "SCHEDULED_DELIVERY_FEE"))}', ['date']),
    # coupons and promotions
    'coupon.welcome': (lambda S: f'{{name}}님 환영해요! 첫 구매 {R(S, "WELCOME_COUPON_RATE")}% 쿠폰을 드려요(1회 최대 {short(R(S, "COUPON_CAP_AMOUNT"))}).', ['name']),
    'coupon.birthday': (lambda S: f'생일 축하해요, {{name}}님! {R(S, "BIRTHDAY_COUPON_RATE")}% 생일 쿠폰이 도착했어요.', ['name']),
    'coupon.issued': (lambda S: f'쿠폰이 발급됐어요. 최대 {R(S, "MAX_DISCOUNT_RATE")}%, 한 번에 {R(S, "COUPON_STACK_LIMIT")}장까지 쓸 수 있어요.', []),
    'coupon.capped': (lambda S: f'쿠폰 할인은 한 번에 최대 {won(R(S, "COUPON_CAP_AMOUNT"))}까지라 일부만 적용됐어요.', []),
    'coupon.stack_limit': (lambda S: f'쿠폰은 {R(S, "COUPON_STACK_LIMIT")}장까지 함께 쓸 수 있어요.', []),
    'promo.bulk': (lambda S: f'같은 상품을 {R(S, "BULK_QTY")}개 이상 담으면 {R(S, "BULK_DISCOUNT_RATE")}% 더 할인돼요.', []),
    'promo.weekend': (lambda S: f'주말 특가! {short(T(S))} 이상 무료배송에 최대 {R(S, "MAX_DISCOUNT_RATE")}% 쿠폰까지.', []),
    'promo.gift_season': (lambda S: f'선물 시즌이에요. 선물 포장 {won(R(S, "GIFT_WRAP_FEE"))}, 메시지 카드 {won(R(S, "GIFT_MESSAGE_FEE"))}', []),
    # membership and points
    'tier.upgraded': (lambda S: '{name}님, {tier} 등급이 되셨어요!', ['name', 'tier']),
    'tier.silver_rule': (lambda S: f'연간 {short(R(S, "SILVER_TIER_SPEND"))} 이상 구매하면 실버, 적립률 {R(S, "POINT_RATE_SILVER")}%', []),
    'tier.gold_rule': (lambda S: f'연간 {short(R(S, "GOLD_TIER_SPEND"))} 이상 구매하면 골드, 적립률 {R(S, "POINT_RATE_GOLD")}%', []),
    'tier.vip_rule': (lambda S: f'연간 {short(R(S, "VIP_SPEND"))} 이상 구매하면 VIP, 적립률 {R(S, "POINT_RATE_VIP")}%', []),
    'tier.gap': (lambda S: '{name}님, {remaining:,}원 더 구매하면 다음 등급이에요.', ['name', 'remaining']),
    'points.earned': (lambda S: '{points:,}P가 적립됐어요.', ['points']),
    'points.expiring': (lambda S: f'{{points:,}}P가 곧 사라져요. 포인트 유효기간은 {R(S, "POINT_EXPIRY_DAYS")}일이에요.', ['points']),
    'points.use_rule': (lambda S: f'포인트는 {R(S, "POINT_REDEEM_MIN"):,}P부터, 결제 금액의 {R(S, "POINT_REDEEM_MAX_RATE")}%까지 쓸 수 있어요.', []),
    'points.review': (lambda S: f'리뷰를 쓰면 {R(S, "REVIEW_POINTS")}P, 사진 리뷰는 {R(S, "PHOTO_REVIEW_POINTS")}P를 드려요.', []),
    'points.basic_rate': (lambda S: f'{C(S, "basic_name_ko")} 회원은 구매 금액의 {R(S, "POINT_RATE_BASIC")}%를 적립해요.', []),
    # returns
    'return.received': (lambda S: f'반품 요청을 받았어요. 검수에 {R(S, "INSPECTION_DAYS")}일 걸려요.', []),
    'return.refund_done': (lambda S: '{amount:,}원 환불이 완료됐어요.', ['amount']),
    'return.expired': (lambda S: f'구매 후 {weeks(R(S, "REFUND_WINDOW_DAYS"))}이 지나 환불할 수 없어요.', []),
    'return.below_min': (lambda S: f'환불 금액이 {won(R(S, "PARTIAL_REFUND_MIN"))} 미만이라 환불되지 않아요.', []),
    'return.restock_fee': (lambda S: f'의류 반품은 재입고 수수료 {R(S, "RESTOCKING_FEE_RATE")}%, 가구는 {R(S, "FURNITURE_RESTOCK_RATE")}%가 차감돼요.', []),
    'return.withdrawal': (lambda S: f'구매 후 {R(S, "LEGAL_WITHDRAWAL_DAYS")}일 이내 청약철회라 수수료 없이 환불돼요.', []),
    'return.exchange': (lambda S: f'교환 배송비 {won(R(S, "EXCHANGE_FEE"))}이 청구돼요.', []),
    'return.policy': (lambda S: f'환불은 구매 후 {R(S, "REFUND_WINDOW_DAYS")}일 안에 신청할 수 있어요.', []),
    # subscription
    'sub.started': (lambda S: '{cycle} 구독이 시작됐어요. 첫 배송일은 {date}이에요.', ['cycle', 'date']),
    'sub.discounts': (lambda S: f'구독 할인: 주간 {R(S, "SUB_DISCOUNT_WEEKLY")}%, 격주 {R(S, "SUB_DISCOUNT_BIWEEKLY")}%, 월간 {R(S, "SUB_DISCOUNT_MONTHLY")}%', []),
    'sub.free_shipping': (lambda S: f'구독 주문은 {short(R(S, "SUB_FREE_SHIP_MIN"))} 이상이면 무료배송이에요.', []),
    'sub.cancel_fee': (lambda S: f'{R(S, "SUB_MIN_CYCLES")}회차 전에 해지하면 중도 해지 수수료 {won(R(S, "SUB_CANCEL_FEE"))}이 있어요.', []),
    'sub.paused': (lambda S: f'구독을 {{weeks}}주 쉬어요. 최대 {R(S, "SUB_PAUSE_MAX_WEEKS")}주까지 쉴 수 있어요.', ['weeks']),
    'sub.charge_failed': (lambda S: f'구독 결제가 실패했어요. {R(S, "PAYMENT_RETRY_INTERVAL_DAYS")}일 뒤 다시 시도해요.', []),
    'sub.renewal': (lambda S: '다음 구독 결제는 {date}, {amount:,}원이에요.', ['date', 'amount']),
    'sub.monthly_pitch': (lambda S: f'월간 구독으로 바꾸면 {R(S, "SUB_DISCOUNT_MONTHLY")}% 할인돼요.', []),
    # sellers
    'seller.settled': (lambda S: '{date} 정산 {amount:,}원이 지급됐어요.', ['date', 'amount']),
    'seller.commission': (lambda S: f'판매 수수료율: 일반 {R(S, "COMMISSION_STANDARD")}%, 플러스 {R(S, "COMMISSION_PLUS")}%, 프리미엄 {R(S, "COMMISSION_PREMIUM")}%', []),
    'seller.grade_rule': (lambda S: f'월 매출 {short(R(S, "SELLER_PLUS_SALES"))} 이상 플러스, {short(R(S, "SELLER_PREMIUM_SALES"))} 이상 프리미엄 판매자예요.', []),
    'seller.hold': (lambda S: f'정산 금액의 {R(S, "SETTLEMENT_HOLD_RATE")}%는 유보 후 30일 뒤 지급돼요.', []),
    'seller.late_penalty': (lambda S: f'지연 출고 {{count}}건으로 건당 {won(R(S, "LATE_SHIP_PENALTY"))} 벌금이 부과됐어요.', ['count']),
    'seller.settle_delay': (lambda S: f'정산은 주문일로부터 {R(S, "SETTLEMENT_DELAY_DAYS")}일 뒤에 진행돼요.', []),
    # business accounts and gifts
    'b2b.approved': (lambda S: f'기업 회원 승인 완료! {R(S, "B2B_DISCOUNT_RATE")}% 할인, 후불 한도 {won(R(S, "B2B_CREDIT_LIMIT"))}', []),
    'b2b.due': (lambda S: f'후불 결제 기한은 주문 후 {R(S, "B2B_PAYMENT_TERMS_DAYS")}일이에요. 이번 기한: {{date}}', ['date']),
    'gift.sent': (lambda S: f'선물을 보냈어요. 받는 분은 {R(S, "GIFT_ACCEPT_DAYS")}일 안에 수락해야 해요.', []),
    'gift.expired': (lambda S: f'{R(S, "GIFT_ACCEPT_DAYS")}일 동안 수락하지 않아 선물이 취소됐어요.', []),
}

# ---------------------------------------------------------------- copy catalog: key -> (ko(S), en(S))
COPY = {
    # banners
    'banner.free_shipping': (lambda S: f'{short(T(S))} 이상 구매 시 무료배송!', lambda S: f'Free shipping on orders over {en_won(T(S))}!'),
    'banner.shipping_fee': (lambda S: f'{short(T(S))}부터 배송비 0원, 그 아래는 {won(FLAT(S))}', lambda S: f'Free shipping from {en_won(T(S))}; otherwise {en_won(FLAT(S))}'),
    'banner.small_order': (lambda S: f'{short(R(S, "SMALL_ORDER_LIMIT"))} 미만 주문은 소액 주문 수수료 {won(R(S, "SMALL_ORDER_FEE"))}', lambda S: f'Orders under {en_won(R(S, "SMALL_ORDER_LIMIT"))} pay a {en_won(R(S, "SMALL_ORDER_FEE"))} small order fee'),
    'banner.remote': (lambda S: f'도서산간 지역은 배송비 {short(R(S, "REMOTE_SURCHARGE"))} 추가', lambda S: f'Remote areas: +{en_won(R(S, "REMOTE_SURCHARGE"))} shipping'),
    'banner.jeju': (lambda S: f'제주는 배송비 {short(R(S, "JEJU_SURCHARGE"))} 추가', lambda S: f'Jeju: +{en_won(R(S, "JEJU_SURCHARGE"))} shipping'),
    'banner.furniture': (lambda S: f'가구는 배송비 {short(R(S, "FURNITURE_SHIPPING_FEE"))}이 따로 있어요', lambda S: f'Furniture ships for {en_won(R(S, "FURNITURE_SHIPPING_FEE"))}'),
    'banner.coupon_cap': (lambda S: f'쿠폰은 한 번에 최대 {short(R(S, "COUPON_CAP_AMOUNT"))}까지 할인!', lambda S: f'Coupons save up to {en_won(R(S, "COUPON_CAP_AMOUNT"))} per order!'),
    'banner.coupon_rate': (lambda S: f'쿠폰 할인율은 최대 {R(S, "MAX_DISCOUNT_RATE")}%', lambda S: f'Coupons up to {R(S, "MAX_DISCOUNT_RATE")}% off'),
    'banner.bulk': (lambda S: f'같은 상품 {R(S, "BULK_QTY")}개 이상이면 {R(S, "BULK_DISCOUNT_RATE")}% 더 할인', lambda S: f'Buy {R(S, "BULK_QTY")} or more of an item for an extra {R(S, "BULK_DISCOUNT_RATE")}% off'),
    'banner.welcome': (lambda S: f'첫 구매 {R(S, "WELCOME_COUPON_RATE")}% 할인 쿠폰', lambda S: f'{R(S, "WELCOME_COUPON_RATE")}% off your first order'),
    'banner.gold_points': (lambda S: f'골드 회원은 {R(S, "POINT_RATE_GOLD")}% 적립', lambda S: f'Gold members earn {R(S, "POINT_RATE_GOLD")}% back'),
    'banner.vip_points': (lambda S: f'VIP 회원은 {R(S, "POINT_RATE_VIP")}% 적립', lambda S: f'VIP members earn {R(S, "POINT_RATE_VIP")}% back'),
    'banner.vip': (lambda S: f'연간 {short(R(S, "VIP_SPEND"))} 이상 구매하면 VIP', lambda S: f'Spend {en_won(R(S, "VIP_SPEND"))} a year to become VIP'),
    'banner.installment': (lambda S: f'{short(R(S, "INSTALLMENT_MIN"))} 이상 결제 시 최대 {R(S, "MAX_INSTALLMENT_MONTHS")}개월 할부', lambda S: f'Up to {R(S, "MAX_INSTALLMENT_MONTHS")} monthly installments on {en_won(R(S, "INSTALLMENT_MIN"))}+'),
    'banner.gift_wrap': (lambda S: f'선물 포장 {short(R(S, "GIFT_WRAP_FEE"))}', lambda S: f'Gift wrap {en_won(R(S, "GIFT_WRAP_FEE"))}'),
    'banner.subscription': (lambda S: f'정기구독하면 최대 {R(S, "SUB_DISCOUNT_MONTHLY")}% 할인', lambda S: f'Subscribe and save up to {R(S, "SUB_DISCOUNT_MONTHLY")}%'),
    'banner.sub_free_ship': (lambda S: f'구독 주문은 {short(R(S, "SUB_FREE_SHIP_MIN"))}부터 무료배송', lambda S: f'Subscription orders ship free from {en_won(R(S, "SUB_FREE_SHIP_MIN"))}'),
    'banner.cutoff': (lambda S: f'{R(S, "SAME_DAY_CUTOFF_HOUR")}시 전 주문은 오늘 출고', lambda S: f'Order before {R(S, "SAME_DAY_CUTOFF_HOUR")}:00 to ship today'),
    'banner.next_day': (lambda S: f'수도권 {R(S, "DELIVERY_DAYS_METRO")}일 배송', lambda S: f'{en_days(R(S, "DELIVERY_DAYS_METRO"))} delivery in the metro area'),
    'banner.b2b': (lambda S: f'기업 회원 {R(S, "B2B_DISCOUNT_RATE")}% 할인', lambda S: f'Business accounts save {R(S, "B2B_DISCOUNT_RATE")}%'),
    'banner.review': (lambda S: f'사진 리뷰 쓰면 {R(S, "PHOTO_REVIEW_POINTS")}P', lambda S: f'Earn {R(S, "PHOTO_REVIEW_POINTS")} points for a photo review'),
    'banner.hero': (lambda S: f'{hangul_won(T(S))} 이상이면 배송비 무료', lambda S: f'Free delivery over {en_sym(T(S))}'),
    # FAQ answers
    'faq.shipping': (lambda S: f'배송비는 {won(FLAT(S))}이고, {won(T(S))} 이상이면 무료예요.', lambda S: f'Shipping costs {en_won(FLAT(S))} and is free on orders of {en_won(T(S))} or more.'),
    'faq.remote': (lambda S: f'도서산간 지역은 {won(R(S, "REMOTE_SURCHARGE"))}이 추가돼요.', lambda S: f'Remote areas add {en_won(R(S, "REMOTE_SURCHARGE"))}.'),
    'faq.jeju': (lambda S: f'제주 지역은 {won(R(S, "JEJU_SURCHARGE"))}이 추가돼요.', lambda S: f'Jeju adds {en_won(R(S, "JEJU_SURCHARGE"))}.'),
    'faq.small_order': (lambda S: f'{won(R(S, "SMALL_ORDER_LIMIT"))} 미만 주문에는 소액 주문 수수료 {won(R(S, "SMALL_ORDER_FEE"))}이 붙습니다.', lambda S: f'Orders under {en_won(R(S, "SMALL_ORDER_LIMIT"))} pay a {en_won(R(S, "SMALL_ORDER_FEE"))} small order fee.'),
    'faq.coupon': (lambda S: f'쿠폰은 최대 {R(S, "MAX_DISCOUNT_RATE")}%, 한 번에 최대 {won(R(S, "COUPON_CAP_AMOUNT"))}까지 할인돼요.', lambda S: f'Coupons take up to {R(S, "MAX_DISCOUNT_RATE")}% off, capped at {en_won(R(S, "COUPON_CAP_AMOUNT"))} per order.'),
    'faq.coupon_stack': (lambda S: f'쿠폰은 {R(S, "COUPON_STACK_LIMIT")}장까지 함께 쓸 수 있어요.', lambda S: f'You can combine up to {R(S, "COUPON_STACK_LIMIT")} coupons.'),
    'faq.refund': (lambda S: f'구매 후 {weeks(R(S, "REFUND_WINDOW_DAYS"))} 안에 환불할 수 있어요.', lambda S: f'You can get a refund within {en_weeks(R(S, "REFUND_WINDOW_DAYS"))} of purchase.'),
    'faq.withdrawal': (lambda S: f'구매 후 {R(S, "LEGAL_WITHDRAWAL_DAYS")}일 안에는 수수료 없이 청약철회할 수 있어요.', lambda S: f'You may withdraw without a fee within {en_days(R(S, "LEGAL_WITHDRAWAL_DAYS"))} of purchase.'),
    'faq.refund_fee': (lambda S: f'의류 반품비는 {R(S, "RESTOCKING_FEE_RATE")}%, 가구 반품비는 {R(S, "FURNITURE_RESTOCK_RATE")}%예요.', lambda S: f'Returns cost {R(S, "RESTOCKING_FEE_RATE")}% for clothing and {R(S, "FURNITURE_RESTOCK_RATE")}% for furniture.'),
    'faq.min_refund': (lambda S: f'환불 금액이 {won(R(S, "PARTIAL_REFUND_MIN"))} 미만이면 환불되지 않아요.', lambda S: f'Refunds under {en_won(R(S, "PARTIAL_REFUND_MIN"))} are not issued.'),
    'faq.inspection': (lambda S: f'반품 상품은 {R(S, "INSPECTION_DAYS")}일 동안 검수한 뒤 환불해요.', lambda S: f'Returns are inspected for {en_days(R(S, "INSPECTION_DAYS"))} before the refund.'),
    'faq.exchange': (lambda S: f'교환 배송비는 {won(R(S, "EXCHANGE_FEE"))}이에요.', lambda S: f'Exchanges cost {en_won(R(S, "EXCHANGE_FEE"))} in shipping.'),
    'faq.points': (lambda S: f'적립률은 {C(S, "basic_name_ko")} {R(S, "POINT_RATE_BASIC")}%, 실버 {R(S, "POINT_RATE_SILVER")}%, 골드 {R(S, "POINT_RATE_GOLD")}%, VIP {R(S, "POINT_RATE_VIP")}%예요.', lambda S: f'Points: {C(S, "basic_name_en")} {R(S, "POINT_RATE_BASIC")}%, Silver {R(S, "POINT_RATE_SILVER")}%, Gold {R(S, "POINT_RATE_GOLD")}%, VIP {R(S, "POINT_RATE_VIP")}%.'),
    'faq.points_use': (lambda S: f'포인트는 {R(S, "POINT_REDEEM_MIN"):,}포인트부터, 결제 금액의 {R(S, "POINT_REDEEM_MAX_RATE")}%까지 쓸 수 있어요.', lambda S: f'Redeem from {R(S, "POINT_REDEEM_MIN"):,} points, up to {R(S, "POINT_REDEEM_MAX_RATE")}% of the payment.'),
    'faq.points_expiry': (lambda S: f'포인트 유효기간은 적립 후 {R(S, "POINT_EXPIRY_DAYS")}일이에요.', lambda S: f'Points expire {en_days(R(S, "POINT_EXPIRY_DAYS"))} after they are earned.'),
    'faq.tiers': (lambda S: f'연간 {short(R(S, "SILVER_TIER_SPEND"))} 이상 구매하면 실버, {short(R(S, "GOLD_TIER_SPEND"))} 이상이면 골드예요.', lambda S: f'Spend {en_won(R(S, "SILVER_TIER_SPEND"))} a year for Silver and {en_won(R(S, "GOLD_TIER_SPEND"))} for Gold.'),
    'faq.vip': (lambda S: f'VIP 기준은 연간 구매액 {won(R(S, "VIP_SPEND"))}이에요.', lambda S: f'VIP status starts at {en_won(R(S, "VIP_SPEND"))} of annual spend.'),
    'faq.installment': (lambda S: f'할부는 {won(R(S, "INSTALLMENT_MIN"))} 이상, 최대 {R(S, "MAX_INSTALLMENT_MONTHS")}개월까지 돼요.', lambda S: f'Installments are available from {en_won(R(S, "INSTALLMENT_MIN"))}, up to {R(S, "MAX_INSTALLMENT_MONTHS")} months.'),
    'faq.payment_retry': (lambda S: f'결제가 실패하면 {R(S, "PAYMENT_RETRY_INTERVAL_DAYS")}일마다 {R(S, "PAYMENT_RETRY_COUNT")}번 다시 시도해요.', lambda S: f'Failed payments are retried {R(S, "PAYMENT_RETRY_COUNT")} times, every {en_days(R(S, "PAYMENT_RETRY_INTERVAL_DAYS"))}.'),
    'faq.subscription': (lambda S: f'정기구독은 주간 {R(S, "SUB_DISCOUNT_WEEKLY")}%, 격주 {R(S, "SUB_DISCOUNT_BIWEEKLY")}%, 월간 {R(S, "SUB_DISCOUNT_MONTHLY")}% 할인돼요.', lambda S: f'Subscriptions save {R(S, "SUB_DISCOUNT_WEEKLY")}% weekly, {R(S, "SUB_DISCOUNT_BIWEEKLY")}% biweekly and {R(S, "SUB_DISCOUNT_MONTHLY")}% monthly.'),
    'faq.sub_cancel': (lambda S: f'{R(S, "SUB_MIN_CYCLES")}회차 전에 해지하면 {won(R(S, "SUB_CANCEL_FEE"))}의 수수료가 있어요.', lambda S: f'Cancelling before cycle {R(S, "SUB_MIN_CYCLES")} costs {en_won(R(S, "SUB_CANCEL_FEE"))}.'),
    'faq.sub_pause': (lambda S: f'구독은 최대 {R(S, "SUB_PAUSE_MAX_WEEKS")}주까지 쉴 수 있어요.', lambda S: f'You can pause a subscription for up to {R(S, "SUB_PAUSE_MAX_WEEKS")} weeks.'),
    'faq.settlement': (lambda S: f'입점사 정산은 주문 후 {R(S, "SETTLEMENT_DELAY_DAYS")}일 뒤, 판매 수수료는 일반 {R(S, "COMMISSION_STANDARD")}%예요.', lambda S: f'Sellers are paid {en_days(R(S, "SETTLEMENT_DELAY_DAYS"))} after the order; the standard commission is {R(S, "COMMISSION_STANDARD")}%.'),
    'faq.gift': (lambda S: f'선물 포장은 상품마다 {won(R(S, "GIFT_WRAP_FEE"))}이에요.', lambda S: f'Gift wrap costs {en_won(R(S, "GIFT_WRAP_FEE"))} per item.'),
    'faq.gift_accept': (lambda S: f'선물은 {R(S, "GIFT_ACCEPT_DAYS")}일 안에 수락해야 해요.', lambda S: f'Gifts must be accepted within {en_days(R(S, "GIFT_ACCEPT_DAYS"))}.'),
    'faq.b2b': (lambda S: f'기업 회원은 {won(R(S, "B2B_MIN_ORDER"))} 이상 주문할 수 있어요.', lambda S: f'Business accounts can order from {en_won(R(S, "B2B_MIN_ORDER"))}.'),
    'faq.tax_invoice': (lambda S: f'{won(R(S, "TAX_INVOICE_MIN"))} 이상 주문은 세금계산서를 발행해요.', lambda S: f'Tax invoices are issued for orders of {en_won(R(S, "TAX_INVOICE_MIN"))} or more.'),
    # emails
    'email.welcome': (lambda S: f'가입을 환영해요! {short(T(S))} 이상 사면 무료배송, 적립은 {R(S, "POINT_RATE_BASIC")}%부터 시작해요.', lambda S: f'Welcome! Free shipping over {en_won(T(S))}, and you start earning {R(S, "POINT_RATE_BASIC")}% back.'),
    'email.cart_reminder': (lambda S: f'장바구니를 {short(T(S))}까지 채우면 배송비가 무료예요.', lambda S: f'Fill your cart to {en_won(T(S))} and shipping is on us.'),
    'email.vip_invite': (lambda S: f'올해 구매액이 {short(R(S, "VIP_SPEND"))}을 넘으면 VIP가 돼요.', lambda S: f'Pass {en_won(R(S, "VIP_SPEND"))} this year to become VIP.'),
    'email.refund_policy': (lambda S: f'환불은 구매 후 {weeks(R(S, "REFUND_WINDOW_DAYS"))} 안에 신청해 주세요. 반품비는 의류 {R(S, "RESTOCKING_FEE_RATE")}%, 가구 {R(S, "FURNITURE_RESTOCK_RATE")}%예요.', lambda S: f'Request refunds within {en_spelled_days(R(S, "REFUND_WINDOW_DAYS"))} of purchase. Return fees: {R(S, "RESTOCKING_FEE_RATE")}% clothing, {R(S, "FURNITURE_RESTOCK_RATE")}% furniture.'),
    'email.points_expiry': (lambda S: f'적립 포인트는 {R(S, "POINT_EXPIRY_DAYS")}일 뒤 사라져요.', lambda S: f'Points expire after {en_days(R(S, "POINT_EXPIRY_DAYS"))}.'),
    'email.sub_welcome': (lambda S: f'구독을 시작했어요. {R(S, "SUB_MIN_CYCLES")}회는 유지해 주세요(이전 해지 시 수수료 {short(R(S, "SUB_CANCEL_FEE"))}).', lambda S: f'Your subscription has started. Please keep it for {R(S, "SUB_MIN_CYCLES")} cycles (early cancellation fee {en_won(R(S, "SUB_CANCEL_FEE"))}).'),
    'email.seller_onboarding': (lambda S: f'입점을 환영합니다. 판매 수수료는 {R(S, "COMMISSION_STANDARD")}%이며 월 매출 {short(R(S, "SELLER_PLUS_SALES"))}부터 {R(S, "COMMISSION_PLUS")}%로 낮아져요.', lambda S: f'Welcome aboard. Commission is {R(S, "COMMISSION_STANDARD")}%, dropping to {R(S, "COMMISSION_PLUS")}% from {en_won(R(S, "SELLER_PLUS_SALES"))} in monthly sales.'),
    'email.b2b_terms': (lambda S: f'기업 회원 후불 한도는 {won(R(S, "B2B_CREDIT_LIMIT"))}, 결제 기한은 {R(S, "B2B_PAYMENT_TERMS_DAYS")}일이에요.', lambda S: f'Your business credit limit is {en_won(R(S, "B2B_CREDIT_LIMIT"))} with {en_days(R(S, "B2B_PAYMENT_TERMS_DAYS"))} payment terms.'),
    'email.birthday': (lambda S: f'생일 축하해요! {R(S, "BIRTHDAY_COUPON_RATE")}% 쿠폰을 보냈어요.', lambda S: f'Happy birthday! Here is a {R(S, "BIRTHDAY_COUPON_RATE")}% coupon.'),
    # text messages and pushes
    'sms.free_shipping': (lambda S: f'{C(S, "sms_prefix")} 오늘도 {short(T(S))} 이상 무료배송', lambda S: f'[{C(S, "brand_en")}] Free shipping over {en_won(T(S))} today'),
    'sms.coupon': (lambda S: f'{C(S, "sms_prefix")} 최대 {R(S, "MAX_DISCOUNT_RATE")}% 쿠폰 도착(1회 {short(R(S, "COUPON_CAP_AMOUNT"))}까지)', lambda S: f'[{C(S, "brand_en")}] Up to {R(S, "MAX_DISCOUNT_RATE")}% coupon (max {en_won(R(S, "COUPON_CAP_AMOUNT"))})'),
    'sms.installment': (lambda S: f'{C(S, "sms_prefix")} {short(R(S, "INSTALLMENT_MIN"))}부터 {R(S, "MAX_INSTALLMENT_MONTHS")}개월 할부', lambda S: f'[{C(S, "brand_en")}] {R(S, "MAX_INSTALLMENT_MONTHS")}-month installments from {en_won(R(S, "INSTALLMENT_MIN"))}'),
    'sms.cutoff': (lambda S: f'{C(S, "sms_prefix")} {R(S, "SAME_DAY_CUTOFF_HOUR")}시까지 주문하면 오늘 출발', lambda S: f'[{C(S, "brand_en")}] Order by {R(S, "SAME_DAY_CUTOFF_HOUR")}:00 to ship today'),
    'sms.sub_reminder': (lambda S: f'{C(S, "sms_prefix")} 월간 구독 {R(S, "SUB_DISCOUNT_MONTHLY")}% 할인 중', lambda S: f'[{C(S, "brand_en")}] Monthly subscriptions {R(S, "SUB_DISCOUNT_MONTHLY")}% off'),
    'push.gold': (lambda S: f'연간 {short(R(S, "GOLD_TIER_SPEND"))}이면 골드! 골드는 {R(S, "POINT_RATE_GOLD")}% 적립', lambda S: f'Reach {en_won(R(S, "GOLD_TIER_SPEND"))} a year for Gold and earn {R(S, "POINT_RATE_GOLD")}%'),
    'push.silver': (lambda S: f'실버 등급은 연간 {short(R(S, "SILVER_TIER_SPEND"))}부터, 적립 {R(S, "POINT_RATE_SILVER")}%', lambda S: f'Silver starts at {en_won(R(S, "SILVER_TIER_SPEND"))} a year, {R(S, "POINT_RATE_SILVER")}% back'),
    'push.bulk': (lambda S: f'{R(S, "BULK_QTY")}개 이상 담으면 {R(S, "BULK_DISCOUNT_RATE")}% 할인', lambda S: f'{R(S, "BULK_DISCOUNT_RATE")}% off when you buy {R(S, "BULK_QTY")}+'),
    'push.review': (lambda S: f'리뷰 쓰고 {R(S, "REVIEW_POINTS")}P 받으세요', lambda S: f'Write a review, get {R(S, "REVIEW_POINTS")} points'),
    'push.gift': (lambda S: f'선물이 도착했어요. {R(S, "GIFT_ACCEPT_DAYS")}일 안에 받아 주세요', lambda S: f'A gift is waiting. Accept it within {en_spelled_days(R(S, "GIFT_ACCEPT_DAYS"))}'),
    # app store, legal and partner pages
    'app.store_description': (lambda S: f'{short(T(S))} 이상 무료배송, 최대 {R(S, "MAX_INSTALLMENT_MONTHS")}개월 할부, 구매 후 {weeks(R(S, "REFUND_WINDOW_DAYS"))} 환불 보장', lambda S: f'Free shipping over {en_won(T(S))}, up to {R(S, "MAX_INSTALLMENT_MONTHS")} monthly installments, {en_weeks(R(S, "REFUND_WINDOW_DAYS"))} refund guarantee'),
    'app.onboarding_points': (lambda S: f'구매할 때마다 {R(S, "POINT_RATE_BASIC")}~{R(S, "POINT_RATE_VIP")}% 적립', lambda S: f'Earn {R(S, "POINT_RATE_BASIC")}-{R(S, "POINT_RATE_VIP")}% on every order'),
    'terms.refund': (lambda S: f'제12조(환불) 회원은 구매일로부터 {R(S, "REFUND_WINDOW_DAYS")}일 이내에 환불을 요청할 수 있다.', lambda S: f'Article 12 (Refunds). Members may request a refund within {en_days(R(S, "REFUND_WINDOW_DAYS"))} of purchase.'),
    'terms.points': (lambda S: f'제15조(포인트) 포인트의 유효기간은 {R(S, "POINT_EXPIRY_DAYS")}일로 한다.', lambda S: f'Article 15 (Points). Points are valid for {en_days(R(S, "POINT_EXPIRY_DAYS"))}.'),
    'terms.shipping': (lambda S: f'제9조(배송비) 주문 금액이 {won(T(S))} 미만인 경우 {won(FLAT(S))}의 배송비를 부과한다.', lambda S: f'Article 9 (Shipping). Orders under {en_won(T(S))} are charged {en_won(FLAT(S))} for shipping.'),
    'terms.small_order': (lambda S: f'제9조의2(소액 주문) 주문 금액이 {won(R(S, "SMALL_ORDER_LIMIT"))} 미만인 경우 {won(R(S, "SMALL_ORDER_FEE"))}의 수수료를 부과한다.', lambda S: f'Article 9-2 (Small orders). Orders under {en_won(R(S, "SMALL_ORDER_LIMIT"))} incur a {en_won(R(S, "SMALL_ORDER_FEE"))} fee.'),
    'terms.withdrawal': (lambda S: f'제13조(청약철회) 회원은 구매일로부터 {R(S, "LEGAL_WITHDRAWAL_DAYS")}일 이내에 청약을 철회할 수 있다.', lambda S: f'Article 13 (Withdrawal). Members may withdraw within {en_days(R(S, "LEGAL_WITHDRAWAL_DAYS"))} of purchase.'),
    'terms.subscription': (lambda S: f'제20조(구독 해지) {R(S, "SUB_MIN_CYCLES")}회차 이전 해지 시 {won(R(S, "SUB_CANCEL_FEE"))}의 수수료를 부과한다.', lambda S: f'Article 20 (Cancellation). Cancelling before cycle {R(S, "SUB_MIN_CYCLES")} incurs a {en_won(R(S, "SUB_CANCEL_FEE"))} fee.'),
    'terms.b2b': (lambda S: f'제25조(후불) 기업 회원의 후불 결제 기한은 주문일로부터 {R(S, "B2B_PAYMENT_TERMS_DAYS")}일로 한다.', lambda S: f'Article 25 (Credit). Business invoices are due {en_days(R(S, "B2B_PAYMENT_TERMS_DAYS"))} after the order.'),
    'partner.commission': (lambda S: f'판매 수수료율은 {dec(R(S, "COMMISSION_STANDARD"))}입니다.', lambda S: f'The commission rate is {dec(R(S, "COMMISSION_STANDARD"))}.'),
    'partner.commission_tiers': (lambda S: f'플러스 {dec(R(S, "COMMISSION_PLUS"))}, 프리미엄 {dec(R(S, "COMMISSION_PREMIUM"))}', lambda S: f'Plus {dec(R(S, "COMMISSION_PLUS"))}, Premium {dec(R(S, "COMMISSION_PREMIUM"))}'),
    'partner.settlement': (lambda S: f'정산은 주문일로부터 {R(S, "SETTLEMENT_DELAY_DAYS")}일 후에 진행됩니다.', lambda S: f'Settlement runs {en_days(R(S, "SETTLEMENT_DELAY_DAYS"))} after the order date.'),
    'partner.hold': (lambda S: f'정산 유보율 {dec(R(S, "SETTLEMENT_HOLD_RATE"))}', lambda S: f'Holdback rate {dec(R(S, "SETTLEMENT_HOLD_RATE"))}'),
    'partner.restock': (lambda S: f'반품 재입고 수수료율: 의류 {dec(R(S, "RESTOCKING_FEE_RATE"))}, 가구 {dec(R(S, "FURNITURE_RESTOCK_RATE"))}', lambda S: f'Restocking rates: clothing {dec(R(S, "RESTOCKING_FEE_RATE"))}, furniture {dec(R(S, "FURNITURE_RESTOCK_RATE"))}'),
    'partner.late_penalty': (lambda S: f'지연 출고 1건당 {hangul_won(R(S, "LATE_SHIP_PENALTY"))}의 벌금이 있습니다.', lambda S: f'Each late dispatch costs {en_sym(R(S, "LATE_SHIP_PENALTY"))}.'),
    'partner.grades': (lambda S: f'월 매출 {won(R(S, "SELLER_PLUS_SALES"))} 이상 플러스, {won(R(S, "SELLER_PREMIUM_SALES"))} 이상 프리미엄', lambda S: f'Plus from {en_won(R(S, "SELLER_PLUS_SALES"))}, Premium from {en_won(R(S, "SELLER_PREMIUM_SALES"))} monthly'),
    'admin.vat_help': (lambda S: f'부가세율 {dec(R(S, "VAT_RATE"))} 적용', lambda S: f'VAT rate {dec(R(S, "VAT_RATE"))} applied'),
    'admin.points_help': (lambda S: f'적립률 설정값(소수): 일반 {dec(R(S, "POINT_RATE_BASIC"))}, 실버 {dec(R(S, "POINT_RATE_SILVER"))}, 골드 {dec(R(S, "POINT_RATE_GOLD"))}, VIP {dec(R(S, "POINT_RATE_VIP"))}', lambda S: f'Point rates (decimal): basic {dec(R(S, "POINT_RATE_BASIC"))}, silver {dec(R(S, "POINT_RATE_SILVER"))}, gold {dec(R(S, "POINT_RATE_GOLD"))}, VIP {dec(R(S, "POINT_RATE_VIP"))}'),
    'admin.sub_help': (lambda S: f'구독 할인율(소수): 주간 {dec(R(S, "SUB_DISCOUNT_WEEKLY"))}, 격주 {dec(R(S, "SUB_DISCOUNT_BIWEEKLY"))}, 월간 {dec(R(S, "SUB_DISCOUNT_MONTHLY"))}', lambda S: f'Subscription discounts (decimal): weekly {dec(R(S, "SUB_DISCOUNT_WEEKLY"))}, biweekly {dec(R(S, "SUB_DISCOUNT_BIWEEKLY"))}, monthly {dec(R(S, "SUB_DISCOUNT_MONTHLY"))}'),
    'cs.refund_denied': (lambda S: f'구매 후 {R(S, "REFUND_WINDOW_DAYS")}일이 지나 환불이 어려워요.', lambda S: f'It has been more than {en_days(R(S, "REFUND_WINDOW_DAYS"))} since purchase, so we cannot refund.'),
    'cs.small_refund': (lambda S: f'환불 금액이 {short(R(S, "PARTIAL_REFUND_MIN"))} 미만이라 환불되지 않았어요.', lambda S: f'The refund was below {en_won(R(S, "PARTIAL_REFUND_MIN"))}, so it was not issued.'),
    'cs.remote_fee': (lambda S: f'도서산간 추가 배송비 {won(R(S, "REMOTE_SURCHARGE"))}이 포함되었어요.', lambda S: f'A remote-area surcharge of {en_won(R(S, "REMOTE_SURCHARGE"))} was included.'),
    'cs.sub_cancel': (lambda S: f'{R(S, "SUB_MIN_CYCLES")}회 이용 전 해지라 {short(R(S, "SUB_CANCEL_FEE"))}이 청구돼요.', lambda S: f'You cancelled before {R(S, "SUB_MIN_CYCLES")} cycles, so a {en_won(R(S, "SUB_CANCEL_FEE"))} fee applies.'),
    'cs.b2b_limit': (lambda S: f'후불 한도 {short(R(S, "B2B_CREDIT_LIMIT"))}을 넘어 주문할 수 없어요.', lambda S: f'This order exceeds your {en_won(R(S, "B2B_CREDIT_LIMIT"))} credit limit.'),
    'cs.exchange_fee': (lambda S: f'교환은 왕복 배송비 {hangul_won(R(S, "EXCHANGE_FEE"))}이 들어요.', lambda S: f'Exchanges cost {en_sym(R(S, "EXCHANGE_FEE"))} round trip.'),
}

# ---------------------------------------------------------------- generated families (admin help tooltips, terms
# glossary lines and short answers), one per rule: the long tail of places that state a value


def ko_value(key, value):
    unit = ALL_RULES[key][2]
    if unit == '원':
        return won(value)
    if unit == '%':
        return f'{value}%'
    if unit == '포인트':
        return f'{value:,}포인트'
    if unit == '시':
        return f'{value}시'
    return f'{value}{unit}'


def en_value(key, value):
    unit = ALL_RULES[key][2]
    if unit == '원':
        return en_won(value)
    if unit == '%':
        return f'{value}%'
    if unit == '일':
        return en_days(value)
    if unit == '포인트':
        return f'{value:,} points'
    if unit == '시':
        return f'{value}:00'
    if unit == '개월':
        return f'{value} months'
    if unit == '주':
        return f'{value} weeks'
    return f'{value}'


def _help(key):
    ko_name, en_name = ALL_RULES[key][0], ALL_RULES[key][1]
    return (lambda S: f'{ko_name}: {ko_value(key, R(S, key))}',
            lambda S: f'{en_name[0].upper()}{en_name[1:]}: {en_value(key, R(S, key))}')


def _answer(key):
    ko_name, en_name = ALL_RULES[key][0], ALL_RULES[key][1]

    def ko(S):
        val = ko_value(key, R(S, key))
        return f'{ko_name}{eun(ko_name)} {val}{ieyo(val)}.'

    return ko, (lambda S: f'The {en_name} is {en_value(key, R(S, key))}.')


def _rule_line(key, number):
    ko_name, en_name = ALL_RULES[key][0], ALL_RULES[key][1]

    def ko(S):
        val = ko_value(key, R(S, key))
        return f'별표 {number}. {ko_name}{eun(ko_name)} {val}{ro(val)} 한다.'

    return ko, (lambda S: f'Schedule {number}. The {en_name} shall be {en_value(key, R(S, key))}.')


BASE_KEYS = list(RULES) + list(DERIVED)
for _k in BASE_KEYS:
    COPY[f'help.{_k.lower()}'] = _help(_k)
ANSWER_KEYS = [k for k in BASE_KEYS if RULES.get(k, ('', '', '', 0, ''))[4] not in ('tax',)][:48]
for _k in ANSWER_KEYS:
    COPY[f'answer.{_k.lower()}'] = _answer(_k)
SCHEDULE_KEYS = ['FREE_SHIPPING_THRESHOLD', 'FLAT_SHIPPING_FEE', 'FURNITURE_SHIPPING_FEE', 'JEJU_SURCHARGE',
                 'REMOTE_SURCHARGE', 'SMALL_ORDER_FEE', 'SMALL_ORDER_LIMIT', 'MAX_DISCOUNT_RATE', 'COUPON_CAP_AMOUNT',
                 'COUPON_STACK_LIMIT', 'WELCOME_COUPON_RATE', 'POINT_REDEEM_MIN', 'POINT_REDEEM_MAX_RATE',
                 'POINT_EXPIRY_DAYS', 'REFUND_WINDOW_DAYS', 'LEGAL_WITHDRAWAL_DAYS', 'RESTOCKING_FEE_RATE',
                 'FURNITURE_RESTOCK_RATE', 'PARTIAL_REFUND_MIN', 'EXCHANGE_FEE', 'INSPECTION_DAYS',
                 'MAX_INSTALLMENT_MONTHS', 'INSTALLMENT_MIN', 'SUB_MIN_CYCLES', 'SUB_CANCEL_FEE',
                 'SUB_PAUSE_MAX_WEEKS', 'COMMISSION_STANDARD', 'COMMISSION_PLUS', 'COMMISSION_PREMIUM',
                 'SETTLEMENT_DELAY_DAYS', 'SETTLEMENT_HOLD_RATE', 'LATE_SHIP_PENALTY', 'B2B_CREDIT_LIMIT',
                 'B2B_PAYMENT_TERMS_DAYS', 'B2B_MIN_ORDER', 'GIFT_ACCEPT_DAYS', 'SILVER_TIER_SPEND',
                 'GOLD_TIER_SPEND', 'VIP_SPEND', 'TAX_INVOICE_MIN']
for _i, _k in enumerate(SCHEDULE_KEYS, start=1):
    COPY[f'schedule.{_k.lower()}'] = _rule_line(_k, _i)


def copy_text(S, key, lang):
    """Current expected sentence of a live copy key in one language."""
    tid = S['copy'][key]
    return COPY_TEMPLATES[tid][0 if lang == 'ko' else 1](S)


def notify_template(S, nid):
    return NOTIFY_TEMPLATES[S['notify'][nid]][0](S)


# requests add template variants under new ids (changes.py fills these in)
COPY_TEMPLATES = dict(COPY)
NOTIFY_TEMPLATES = dict(NOTIFY)
