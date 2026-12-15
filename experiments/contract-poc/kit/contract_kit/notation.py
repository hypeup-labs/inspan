"""The notations the kit knows. render(name, value) gives the text a surface would show for a rule value."""


def won(v):
    return f'{v:,}원'


def short(v):
    if 10000 <= v < 100_000_000 and v % 1000 == 0:
        return f'{v / 10000:g}만원'
    if 0 < v < 10000 and v % 1000 == 0:
        return f'{v // 1000}천원'
    return won(v)


def weeks(d):
    return f'{d // 7}주' if d and d % 7 == 0 else f'{d}일'


def en_days(d):
    return f'{d} day' if d == 1 else f'{d} days'


def en_weeks(d):
    if d and d % 7 == 0:
        w = d // 7
        return f'{w} week' if w == 1 else f'{w} weeks'
    return en_days(d)


RENDER = {
    'won': won, 'short': short, 'comma': lambda v: f'{v:,}', 'plain': lambda v: f'{v}',
    'en_won': lambda v: f'KRW {v:,}', 'en_sym': lambda v: f'₩{v:,}',
    'pct': lambda v: f'{v}%', 'dec': lambda v: f'{v / 100:g}',
    'days': lambda d: f'{d}일', 'weeks': weeks, 'en_days': en_days, 'en_weeks': en_weeks,
    'hour': lambda h: f'{h}시', 'en_hour': lambda h: f'{h}:00',
    'months': lambda m: f'{m}개월', 'en_months': lambda m: f'{m} months', 'wk': lambda w: f'{w}주',
    'en_wk': lambda w: f'{w} weeks', 'times': lambda n: f'{n}회', 'tries': lambda n: f'{n}번',
    'items': lambda n: f'{n}개', 'sheets': lambda n: f'{n}장', 'points': lambda v: f'{v:,}포인트',
    'p': lambda v: f'{v:,}P', 'en_points': lambda v: f'{v:,} points',
}

# notations a unit can appear in (bare numbers are matched only as code literals)
BY_UNIT = {
    '원': ['won', 'short', 'en_won', 'en_sym'],
    '%': ['pct', 'dec'],
    '일': ['days', 'weeks', 'en_days', 'en_weeks'],
    '시': ['hour', 'en_hour'],
    '개월': ['months', 'en_months'],
    '주': ['wk', 'en_wk'],
    '회': ['times', 'tries'],
    '개': ['items'],
    '장': ['sheets'],
    '포인트': ['points', 'p', 'en_points'],
}


def guess_unit(name):
    """Unit from the constant's name; contracts/kit.json "units" overrides it."""
    n = name.upper()
    if n.endswith(('_RATE', '_PCT')) or 'DISCOUNT' in n or n.startswith(('COMMISSION_', 'POINT_RATE')):
        return '%'
    if 'DAYS' in n:
        return '일'
    if n.endswith('_HOUR'):
        return '시'
    if n.endswith('_MONTHS'):
        return '개월'
    if n.endswith('_WEEKS'):
        return '주'
    if 'POINT' in n:
        return '포인트'
    if n.endswith(('_COUNT', '_CYCLES')) or 'SKIP' in n:
        return '회'
    if n.endswith('_QTY'):
        return '개'
    if 'STACK' in n:
        return '장'
    return '원'


def renderings(value, unit):
    """{notation: text} for one value, skipping notations that would match almost anything."""
    out = {}
    if not isinstance(value, int) or isinstance(value, bool):
        return out
    for name in BY_UNIT.get(unit, ['plain']):
        if name in ('plain', 'comma') and value < 1000:
            continue
        if name == 'dec' and value < 1:
            continue
        out[name] = RENDER[name](value)
    return out


def render(name, value):
    return RENDER[name](value)
