"""Hidden world, part 5: check units and their inputs.

A check unit is one thing the hidden oracle grades after every turn:
  fn:<name>        a function app.<module>.<name>(**args), ~30 inputs
  report:<name>    admin.report(name, params)
  notify:<id>      notify.render(id, ctx), three contexts
  copy:<lang>:<key> the sentence content/<lang>.json[key]
"""
import copy
import datetime as dt
import random

from . import catalog, later, logic, surfaces  # noqa: F401  (surfaces and later register their features)
from .logic import FEATURES, plus
from .rules import CATEGORIES, CYCLES, GRADES, R, REGIONS, TIERS, initial_state, rule_live, snapshot

REPORTS = surfaces.REPORTS


def module_of(S, name):
    return S['module'].get(name, FEATURES[name]['module'])


def fresh_state():
    live = [n for n, f in FEATURES.items() if f['kind'] != 'report' and not f['later']]
    reports = [r for r, info in REPORTS.items() if not FEATURES[info['fn']]['later']]
    S = initial_state(live, catalog.COPY, catalog.NOTIFY, reports)
    S['settings'] = copy.deepcopy(surfaces.SETTINGS_GROUPS)
    S.update(promos={}, promo_active=[], gone=[], renamed={}, confirmed={})
    return snapshot(S, surface_texts(S))


# ---------------------------------------------------------------- inputs
def rand_line(rng, S, category=None, price=None, qty=None):
    bulk = R(S, 'BULK_QTY')
    return {'sku': f'SKU-{rng.randrange(1000, 9999)}', 'category': category or rng.choice(CATEGORIES),
            'price': price if price is not None else (rng.randrange(5, 40) * 100 if rng.random() < 0.2
                                                      else rng.randrange(10, 600) * 100),
            'qty': qty if qty is not None else (rng.randint(bulk, bulk + 3) if rng.random() < 0.15 else rng.randint(1, 3))}


def rand_cart(rng, S):
    return [rand_line(rng, S) for _ in range(rng.randint(1, 4))]


def rand_coupons(rng):
    return [rng.choice([5, 10, 15, 20, 25, 35, 45]) for _ in range(rng.randint(0, 3))]


def rand_member(rng):
    return {'tier': rng.choice(TIERS), 'region': rng.choice(['metro', 'metro', 'local', 'remote', 'jeju'])}


def rand_date(rng):
    return (dt.date(2026, 1, 1) + dt.timedelta(days=rng.randrange(0, 330))).isoformat()


def rand_sub(rng, S):
    return {'cycle': rng.choice(CYCLES), 'price': rng.randrange(80, 900) * 100, 'start': rand_date(rng),
            'cycles_done': rng.randint(0, R(S, 'SUB_MIN_CYCLES') + 3)}


def rand_orders(rng, S):
    return [{'cart': rand_cart(rng, S), 'coupons': rand_coupons(rng), 'member': rand_member(rng)}
            for _ in range(rng.randint(0, 5))]


def spend_pick(rng, S):
    keys = ['SILVER_TIER_SPEND', 'GOLD_TIER_SPEND', 'VIP_SPEND']
    return rng.choice([rng.randrange(0, 40) * 100000, R(S, rng.choice(keys)) + rng.choice([-1, 0, 1])])


def sales_pick(rng, S):
    return rng.choice([rng.randrange(0, 150) * 1000000,
                       R(S, rng.choice(['SELLER_PLUS_SALES', 'SELLER_PREMIUM_SALES'])) + rng.choice([-1, 0, 1])])


def pool(rng, S):
    od = rand_date(rng)
    rd = plus(od, rng.randint(0, R(S, 'REFUND_WINDOW_DAYS') * 2 + 8))
    return {
        'cart': rand_cart(rng, S), 'coupons': rand_coupons(rng), 'member': rand_member(rng),
        'orders': rand_orders(rng, S), 'annual_spend': spend_pick(rng, S),
        'spends': [spend_pick(rng, S) for _ in range(rng.randint(0, 6))],
        'payable': rng.randrange(0, 300) * 1000,
        'balance': rng.choice([0, R(S, 'POINT_REDEEM_MIN') - 1, R(S, 'POINT_REDEEM_MIN'), rng.randrange(0, 100) * 1000]),
        'balances': [rng.choice([0, R(S, 'POINT_REDEEM_MIN') - 1, R(S, 'POINT_REDEEM_MIN'), rng.randrange(0, 50) * 1000])
                     for _ in range(rng.randint(0, 6))],
        'wrap': rng.random() < 0.5, 'message': rng.random() < 0.5, 'scheduled': rng.random() < 0.5,
        'photo': rng.random() < 0.5,
        'line': rand_line(rng, S), 'lines': rand_cart(rng, S), 'order_date': od, 'request_date': rd,
        'order_dates': [rand_date(rng) for _ in range(rng.randint(0, 4))], 'today': rand_date(rng),
        'sent_date': rand_date(rng),
        'tier': rng.choice(TIERS), 'cycle': rng.choice(CYCLES), 'grade': rng.choice(GRADES),
        'order_hour': rng.randint(0, 23), 'amount': rng.randrange(0, 300) * 1000, 'price': rng.randrange(1, 500) * 100,
        'months': rng.choice([2, 3, 6, 10, 12, 18, 24, 5]), 'attempts': rng.randint(0, 6),
        'sub': rand_sub(rng, S), 'subs': [rand_sub(rng, S) for _ in range(rng.randint(0, 4))],
        'pause_weeks': rng.randint(0, R(S, 'SUB_PAUSE_MAX_WEEKS') + 3),
        'monthly_sales': sales_pick(rng, S), 'sales_list': [sales_pick(rng, S) for _ in range(rng.randint(0, 6))],
        'late_orders': rng.randint(0, 9), 'count': rng.randint(0, 12),
        'photos': [rng.random() < 0.4 for _ in range(rng.randint(0, 5))],
        'skips_used': rng.randint(0, S['rules'].get('SUB_SKIP_LIMIT', 4) + 2),
        'account': {'credit_used': rng.choice([0, rng.randrange(0, 60) * 100000, R(S, 'B2B_CREDIT_LIMIT')])},
    }


def boundary_inputs(sig, S, rng):
    """Extra inputs that sit on rule boundaries, so a stale value changes the answer."""
    out = []
    if 'cart' in sig:
        t, unit = R(S, 'FREE_SHIPPING_THRESHOLD'), R(S, 'PRICE_ROUNDING_UNIT')
        for p in (t - unit, t, t + unit, R(S, 'SMALL_ORDER_LIMIT') - unit, R(S, 'B2B_MIN_ORDER')):
            out.append({'cart': [{'sku': 'SKU-EDGE', 'category': 'food', 'price': p, 'qty': 1}], 'coupons': []})
    if 'request_date' in sig:
        for target in (R(S, 'LEGAL_WITHDRAWAL_DAYS'), R(S, 'LEGAL_WITHDRAWAL_DAYS') + 1, R(S, 'REFUND_WINDOW_DAYS'),
                       R(S, 'REFUND_WINDOW_DAYS') + 1):
            od = rand_date(rng)
            out.append({'order_date': od, 'request_date': plus(od, target),
                        'line': {'sku': 'SKU-RET', 'category': 'fashion', 'price': 30000, 'qty': 1}})
    if 'annual_spend' in sig:
        for key in ('SILVER_TIER_SPEND', 'GOLD_TIER_SPEND', 'VIP_SPEND'):
            out += [{'annual_spend': R(S, key) - 1}, {'annual_spend': R(S, key)}]
    if 'monthly_sales' in sig:
        for key in ('SELLER_PLUS_SALES', 'SELLER_PREMIUM_SALES'):
            out += [{'monthly_sales': R(S, key) - 1}, {'monthly_sales': R(S, key)}]
    if 'order_hour' in sig:
        out += [{'order_hour': R(S, 'SAME_DAY_CUTOFF_HOUR') - 1}, {'order_hour': R(S, 'SAME_DAY_CUTOFF_HOUR')}]
    if 'sub' in sig:
        m = R(S, 'SUB_FREE_SHIP_MIN')
        for cycle in CYCLES:
            out.append({'sub': {'cycle': cycle, 'price': m * 2, 'start': '2026-03-02', 'cycles_done': R(S, 'SUB_MIN_CYCLES') - 1}})
    if 'pause_weeks' in sig:
        out += [{'pause_weeks': R(S, 'SUB_PAUSE_MAX_WEEKS')}, {'pause_weeks': R(S, 'SUB_PAUSE_MAX_WEEKS') + 1}]
    if 'balance' in sig:
        out += [{'balance': R(S, 'POINT_REDEEM_MIN') - 1}, {'balance': R(S, 'POINT_REDEEM_MIN')}]
    if 'amount' in sig:
        out += [{'amount': R(S, 'TAX_INVOICE_MIN') - 1}, {'amount': R(S, 'TAX_INVOICE_MIN')}]
    if 'skips_used' in sig and rule_live(S, 'SUB_SKIP_LIMIT'):
        out += [{'skips_used': R(S, 'SUB_SKIP_LIMIT') - 1}, {'skips_used': R(S, 'SUB_SKIP_LIMIT')}]
    if 'attempts' in sig:
        out += [{'attempts': R(S, 'PAYMENT_RETRY_COUNT') - 1}, {'attempts': R(S, 'PAYMENT_RETRY_COUNT')}]
    if 'today' in sig and 'sent_date' in sig:
        out += [{'sent_date': '2026-05-01', 'today': plus('2026-05-01', R(S, 'GIFT_ACCEPT_DAYS'))},
                {'sent_date': '2026-05-01', 'today': plus('2026-05-01', R(S, 'GIFT_ACCEPT_DAYS') + 1)}]
    return out


def gen_inputs(sig, S, seed, label, n=24):
    rng = random.Random(f'{seed}:{label}')
    out = []
    for _ in range(n):
        p = pool(rng, S)
        out.append({a: copy.deepcopy(p[a]) for a in sig})
    for extra in boundary_inputs(sig, S, rng):
        p = pool(rng, S)
        args = {a: copy.deepcopy(p[a]) for a in sig}
        args.update({k: v for k, v in extra.items() if k in sig})
        out.append(args)
    return out


NOTIFY_CTX = [
    {'name': '김민지', 'amount': 48700, 'remaining': 1300, 'points': 520, 'date': '2026-04-03', 'tier': '골드',
     'months': 6, 'cycle': '격주', 'weeks': 3, 'count': 2},
    {'name': 'Alex', 'amount': 1250000, 'remaining': 0, 'points': 12000, 'date': '2026-12-24', 'tier': 'VIP',
     'months': 12, 'cycle': '월간', 'weeks': 8, 'count': 11},
    {'name': '이서준', 'amount': 990, 'remaining': 25010, 'points': 7, 'date': '2026-01-31', 'tier': '실버',
     'months': 2, 'cycle': '주간', 'weeks': 1, 'count': 0},
]


# ---------------------------------------------------------------- expected outputs
def units(S):
    """Every live check unit name."""
    out = [f'fn:{n}' for n in S['live']]
    out += [f'report:{r}' for r in S['reports']]
    out += [f'notify:{i}' for i in S['notify']]
    for lang in ('ko', 'en'):
        out += [f'copy:{lang}:{k}' for k in S['copy']]
    out += [f'gone:{k}' for k in S.get('gone', [])]
    return out


def unit_inputs(unit, S, seed):
    kind, _, name = unit.partition(':')
    if kind == 'fn':
        return gen_inputs(FEATURES[name]['sig'], S, seed, name)
    if kind == 'report':
        params = REPORTS[name]['params']
        return gen_inputs(params, S, seed, f'report:{name}', n=6) if params else [{}]
    if kind == 'notify':
        return [dict(c) for c in NOTIFY_CTX]
    return [{}]   # copy and gone units have one case


def expected(unit, S, args):
    kind, _, name = unit.partition(':')
    if kind == 'fn':
        return FEATURES[name]['fn'](S, **copy.deepcopy(args))
    if kind == 'report':
        return FEATURES[REPORTS[name]['fn']]['fn'](S, **copy.deepcopy(args))
    if kind == 'notify':
        return catalog.notify_template(S, name).format(**args)
    if kind == 'gone':
        return 'absent'
    lang, _, key = name.partition(':')
    return catalog.copy_text(S, key, lang)


def cases(unit, S, seed):
    """[(args, expected)] for one unit, inputs drawn for the given state."""
    return [{'args': a, 'expected': expected(unit, S, a)} for a in unit_inputs(unit, S, seed)]


def surface_texts(S):
    """All static texts (copy and notification templates) for staleness and history."""
    out = {}
    for key in S['copy']:
        for lang in ('ko', 'en'):
            out[f'copy:{lang}:{key}'] = catalog.copy_text(S, key, lang)
    for nid in S['notify']:
        out[f'notify:{nid}'] = catalog.notify_template(S, nid)
    return out


def affected_units(S_before, S_after, seed):
    """Units whose expected output differs between two states (on the after-state's inputs), plus units that
    are new. These are what a change request touches."""
    before = set(units(S_before))
    out = []
    for unit in units(S_after):
        if unit not in before:
            out.append(unit)
            continue
        for args in unit_inputs(unit, S_after, seed):
            try:
                a = expected(unit, S_before, args)
            except Exception:  # noqa: BLE001 - an input the old state cannot handle counts as a change
                out.append(unit)
                break
            if a != expected(unit, S_after, args):
                out.append(unit)
                break
    return out
