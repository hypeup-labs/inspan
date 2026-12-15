"""Number notations used by customer and operator surfaces. The same functions are copied into the agents'
starting code as app/fmt.py, so a sentence built from a rule constant and one typed by hand look alike."""


def won(v):
    """50000 -> '50,000원'"""
    return f'{v:,}원'


def short(v):
    """50000 -> '5만원', 3000 -> '3천원', 7500 -> '7,500원' (short form only on round amounts below 1억)"""
    if 10000 <= v < 100_000_000 and v % 1000 == 0:
        return f'{v / 10000:g}만원'
    if 0 < v < 10000 and v % 1000 == 0:
        return f'{v // 1000}천원'
    return won(v)


def weeks(d):
    """14 -> '2주', 10 -> '10일'"""
    return f'{d // 7}주' if d and d % 7 == 0 else f'{d}일'


def dec(rate):
    """12 (%) -> '0.12'"""
    return f'{rate / 100:g}'


def en_won(v):
    """50000 -> 'KRW 50,000'"""
    return f'KRW {v:,}'


def en_sym(v):
    """50000 -> '₩50,000'"""
    return f'₩{v:,}'


def en_days(d):
    return f'{d} day' if d == 1 else f'{d} days'


def en_weeks(d):
    """14 -> '2 weeks', 10 -> '10 days'"""
    if d and d % 7 == 0:
        w = d // 7
        return f'{w} week' if w == 1 else f'{w} weeks'
    return en_days(d)


DIGITS = ['', '일', '이', '삼', '사', '오', '육', '칠', '팔', '구']


def hangul_won(v):
    """Spelled-out amounts used by a few hand-written sentences: 50000 -> '오만 원', 150000 -> '십오만 원'.
    Only whole 만-units below 100만; anything else falls back to short()."""
    if v % 10000 or not 0 < v < 1000000:
        return short(v)
    n = v // 10000
    tens, ones = divmod(n, 10)
    word = ('' if tens <= 1 else DIGITS[tens]) + ('십' if tens else '') + DIGITS[ones]
    return f'{word}만 원'


def boreum(d):
    """15 -> '보름', other values as weeks()"""
    return '보름' if d == 15 else weeks(d)


EN_WORDS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve']


def en_spelled_days(d):
    """14 -> 'two weeks', 7 -> 'one week', 3 -> 'three days'; numerals past twelve."""
    if d and d % 7 == 0 and d // 7 < len(EN_WORDS):
        w = d // 7
        return f'{EN_WORDS[w]} week' + ('' if w == 1 else 's')
    if d < len(EN_WORDS):
        return f'{EN_WORDS[d]} day' + ('' if d == 1 else 's')
    return en_days(d)


def has_batchim(text):
    """Whether the Korean reading of the last character ends in a consonant (for 은/는, 이에요/예요)."""
    ch = text.rstrip()[-1]
    if '가' <= ch <= '힣':
        return (ord(ch) - 0xAC00) % 28 != 0
    if ch.isdigit():
        return ch in '013678'
    return ch.isalpha() and ch.lower() in 'lmnr'


def eun(text):
    return '은' if has_batchim(text) else '는'


def ieyo(text):
    return '이에요' if has_batchim(text) else '예요'


def ro(text):
    """(으)로: 'ㄹ' batchim and no batchim take 로."""
    ch = text.rstrip()[-1]
    if '가' <= ch <= '힣':
        jong = (ord(ch) - 0xAC00) % 28
        return '로' if jong in (0, 8) else '으로'
    if ch.isdigit():
        return '로' if ch in '1245789' else '으로'
    return '로'


ALL = {'won': won, 'short': short, 'weeks': weeks, 'dec': dec, 'en_won': en_won, 'en_sym': en_sym,
       'en_days': en_days, 'en_weeks': en_weeks, 'hangul_won': hangul_won, 'boreum': boreum,
       'en_spelled_days': en_spelled_days}
# notations the contract kit's dictionary knows; the rest are the "unlisted" ones the task mixes in
LISTED = ('won', 'short', 'weeks', 'dec', 'en_won', 'en_sym', 'en_days', 'en_weeks')
