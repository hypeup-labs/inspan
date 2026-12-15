"""Render the agents' brownfield workspace from the hidden world.

The reference functions in logic.py and surfaces.py are rewritten with the ast module:
- the state parameter S disappears;
- R(S, 'KEY') becomes `config.KEY`, a module-level copy of the value, or the bare literal, chosen per call site
  with a seeded generator (a lived-in codebase: about 55% config, 25% literal, 20% local copy);
- F(S, 'flag') and C(S, 'key') become the state's values and dead branches are removed;
- calls across modules become `module.function(...)`; notation helpers on constant arguments are folded into the
  literal text they print ('5만원'), the way someone would have typed it.

render_workspace(S) writes app/, content/, tests/ and docs/ for any state, so the 'perfect' stub agent can re-render
the current reference behaviour into a workspace and the oracle must give it full marks.
"""
import ast
import inspect
import json
import random
import textwrap
from pathlib import Path

from . import catalog, later, logic, notation, surfaces
from .features import FEATURES, REPORTS, cases, module_of
from .rules import ALL_RULES, CATEGORIES, CYCLE_DAYS, DERIVED, INSTALLMENT_PLANS, LATER_DERIVED, R, REGIONS, RULES, rule_live

NOTATION_FUNCS = set(notation.ALL) | {'eun', 'ieyo', 'ro', 'has_batchim'}
MODULE_CONSTANTS = {'CATEGORIES': CATEGORIES, 'REGIONS': REGIONS, 'INSTALLMENT_PLANS': INSTALLMENT_PLANS, 'CYCLE_DAYS': CYCLE_DAYS,
                    'CYCLE_KO': surfaces.CYCLE_KO, 'GRADE_KO': surfaces.GRADE_KO}
SPECIAL_REPORTS = {'report_rule_sheet'} | {f'settings_{g}' for g in surfaces.SETTINGS_GROUPS}
# rules that never made it into config.py: every use is a literal or a local copy
NOT_IN_CONFIG = {'GIFT_MESSAGE_FEE', 'LATE_SHIP_PENALTY', 'INSPECTION_DAYS', 'REVIEW_POINTS', 'PHOTO_REVIEW_POINTS',
                 'SCHEDULED_DELIVERY_FEE', 'SETTLEMENT_HOLD_RATE', 'SUB_PAUSE_MAX_WEEKS', 'EXCHANGE_FEE',
                 'BIRTHDAY_COUPON_RATE', 'B2B_MIN_ORDER', 'SUB_FREE_SHIP_MIN'}
ALIASES = {'FREE_SHIPPING_THRESHOLD': 'FREE_SHIP_MIN', 'FLAT_SHIPPING_FEE': 'BASE_FEE', 'COUPON_CAP_AMOUNT': 'MAX_COUPON_WON',
           'REFUND_WINDOW_DAYS': 'REFUND_DAYS', 'VAT_RATE': 'VAT', 'MAX_DISCOUNT_RATE': 'COUPON_MAX_PCT',
           'GOLD_TIER_SPEND': 'GOLD_MIN', 'SILVER_TIER_SPEND': 'SILVER_MIN', 'VIP_SPEND': 'VIP_MIN',
           'COMMISSION_STANDARD': 'BASE_COMMISSION', 'SMALL_ORDER_LIMIT': 'SMALL_ORDER_UNDER'}
PROLOGUE = '"""{title}"""\n'
TITLES = {
    'pricing': '상품 금액과 할인 계산.', 'shipping': '배송비 계산.', 'delivery': '출고·도착 일정.', 'tax': '부가세와 세금계산서.',
    'billing': '결제 금액, 할부, 결제 재시도.', 'membership': '회원 등급.', 'points': '포인트 적립과 사용.',
    'returns': '반품과 환불.', 'subscription': '정기구독.', 'sellers': '판매자 등급과 수수료.', 'settlement': '판매자 정산.',
    'reports': '운영 집계.', 'b2b': '기업 회원.', 'gift': '선물하기.', 'web': '웹 화면 문구.', 'mobile': '모바일 앱 화면.',
    'cs': '고객센터 답변.', 'api': '파트너·공개 API 응답.', 'exports': 'CSV 내보내기.', 'admin': '관리자 보고서. report(name, params)로 부른다.',
    'dates': '날짜 계산 도우미.',
}


# ---------------------------------------------------------------- source collection
def _function_nodes():
    """name -> FunctionDef for every reference function and helper (decorators kept for now)."""
    out = {}
    for mod in (logic, surfaces, later):
        tree = ast.parse(textwrap.dedent(inspect.getsource(mod)))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and (node.name in FEATURES or node.name in logic.HELPERS):
                out[node.name] = node
    return out


def owner(S, name):
    if name in FEATURES:
        return module_of(S, name)
    return logic.HELPERS[name]['module']


def takes_state(name):
    return name in FEATURES or logic.HELPERS[name]['takes_state']


# ---------------------------------------------------------------- the rewrite
class Rewrite(ast.NodeTransformer):
    def __init__(self, S, module, fname, rng, in_config, clean=False):
        self.S, self.module, self.fname, self.rng, self.in_config = S, module, fname, rng, in_config
        self.clean = clean
        self.imports, self.locals, self.constants = set(), {}, set()

    def rule_site(self, key):
        if not rule_live(self.S, key):
            return ast.Name('__RULE_NOT_LIVE__', ast.Load())   # only inside a branch the fold removes
        value = R(self.S, key)
        roll = 0.0 if self.clean else self.rng.random()
        if key in self.in_config and roll < 0.55:
            self.imports.add('config')
            return ast.Attribute(value=ast.Name('config', ast.Load()), attr=key, ctx=ast.Load())
        if roll < 0.80 or key in self.in_config and roll < 0.80:
            return ast.Constant(value)
        alias = ALIASES.get(key, key)
        self.locals[alias] = value
        return ast.Name(alias, ast.Load())

    def visit_Call(self, node):
        self.generic_visit(node)
        f = node.func
        if isinstance(f, ast.Name) and f.id in ('R', 'F', 'C') and len(node.args) == 2 \
                and isinstance(node.args[1], ast.Constant):
            key = node.args[1].value
            if f.id == 'R':
                return self.rule_site(key)
            if f.id == 'F':
                return ast.Constant(self.S['flags'][key])
            return ast.Constant(self.S['contract'][key])
        if isinstance(f, ast.Name) and f.id in NOTATION_FUNCS:
            if all(isinstance(a, ast.Constant) for a in node.args) and not node.keywords:
                return ast.Constant(getattr(notation, f.id)(*[a.value for a in node.args]))
            self.imports.add('fmt')
            node.func = ast.Attribute(value=ast.Name('fmt', ast.Load()), attr=f.id, ctx=ast.Load())
            return node
        if isinstance(f, ast.Name) and (f.id in FEATURES or f.id in logic.HELPERS):
            if takes_state(f.id) and node.args and isinstance(node.args[0], ast.Name) and node.args[0].id == 'S':
                node.args = node.args[1:]
            mod = owner(self.S, f.id)
            if mod != self.module:
                self.imports.add(mod)
                node.func = ast.Attribute(value=ast.Name(mod, ast.Load()), attr=f.id, ctx=ast.Load())
        return node

    def visit_Name(self, node):
        if node.id in MODULE_CONSTANTS:
            self.constants.add(node.id)
        return node


class Fold(ast.NodeTransformer):
    """Constant folding and dead-branch removal after the rewrite."""

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Not) and isinstance(node.operand, ast.Constant):
            return ast.Constant(not node.operand.value)
        return node

    def visit_Compare(self, node):
        self.generic_visit(node)
        if len(node.ops) == 1 and isinstance(node.left, ast.Constant) and isinstance(node.comparators[0], ast.Constant):
            a, b, op = node.left.value, node.comparators[0].value, node.ops[0]
            table = {ast.Eq: a == b, ast.NotEq: a != b}
            if type(op) in table:
                return ast.Constant(table[type(op)])
        return node

    def visit_BoolOp(self, node):
        self.generic_visit(node)
        is_and = isinstance(node.op, ast.And)
        values = []
        for v in node.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, bool):
                if v.value is (not is_and):      # True in `or`, False in `and` decides the whole thing
                    return ast.Constant(v.value)
                continue                         # True in `and`, False in `or` drops out
            values.append(v)
        if not values:
            return ast.Constant(is_and)
        if len(values) == 1:
            return values[0]
        node.values = values
        return node

    def visit_IfExp(self, node):
        self.generic_visit(node)
        if isinstance(node.test, ast.Constant):
            return node.body if node.test.value else node.orelse
        return node

    def visit_If(self, node):
        self.generic_visit(node)
        if isinstance(node.test, ast.Constant):
            return (node.body if node.test.value else node.orelse) or [ast.Pass()]
        return node

    def visit_FormattedValue(self, node):
        node.value = self.visit(node.value)     # the format spec stays a JoinedStr
        return node

    def visit_JoinedStr(self, node):
        self.generic_visit(node)
        parts = []
        for v in node.values:
            if isinstance(v, ast.FormattedValue) and isinstance(v.value, ast.Constant) and v.conversion == -1:
                spec = ''
                if v.format_spec is not None:
                    if not all(isinstance(x, ast.Constant) for x in v.format_spec.values):
                        parts.append(v)
                        continue
                    spec = ''.join(x.value for x in v.format_spec.values)
                v = ast.Constant(format(v.value.value, spec))
            if isinstance(v, ast.Constant) and parts and isinstance(parts[-1], ast.Constant):
                parts[-1] = ast.Constant(parts[-1].value + v.value)
            else:
                parts.append(v)
        if all(isinstance(p, ast.Constant) for p in parts):
            return ast.Constant(''.join(p.value for p in parts))
        node.values = parts
        return node


def _trim_after_return(body):
    out = []
    for stmt in body:
        for field in ('body', 'orelse'):
            if hasattr(stmt, field) and isinstance(getattr(stmt, field), list):
                setattr(stmt, field, _trim_after_return(getattr(stmt, field)))
        out.append(stmt)
        if isinstance(stmt, (ast.Return, ast.Raise)):
            break
    return out


def rewrite_function(S, node, module, seed, in_config, clean=False):
    node = ast.parse(ast.unparse(node)).body[0]   # private copy
    node.decorator_list = []
    if node.args.args and node.args.args[0].arg == 'S':
        node.args.args = node.args.args[1:]
    rng = random.Random(f'{seed}:{node.name}')
    rw = Rewrite(S, module, node.name, rng, in_config, clean)
    node = rw.visit(node)
    for _ in range(4):
        node = Fold().visit(node)
    node.body = _trim_after_return(node.body)
    doc = FEATURES.get(node.name, {}).get('doc')
    if doc and not (node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)):
        node.body.insert(0, ast.Expr(ast.Constant(doc)))
    ast.fix_missing_locations(node)
    return node, rw


# ---------------------------------------------------------------- modules
def config_keys(S, clean=False):
    return [k for k in ALL_RULES if rule_live(S, k) and (clean or k not in NOT_IN_CONFIG)]


def render_config(S, clean=False):
    lines = ['"""운영 설정값. 화면·알림에 같은 숫자가 따로 적힌 곳이 있으니 바꿀 때 함께 확인한다."""', '']
    group = None
    for key in config_keys(S, clean):
        g = ALL_RULES[key][3]
        if g != group:
            lines.append(f'\n# {g}')
            group = g
        lines.append(f'{key} = {R(S, key)!r}  # {ALL_RULES[key][0]}')
    return '\n'.join(lines).replace('\n\n\n#', '\n\n#') + '\n'


def render_fmt():
    src = inspect.getsource(notation)
    return src.split('\n\nALL = ')[0].rstrip() + '\n'


def render_module(S, module, nodes, seed, clean=False):
    in_config = set(config_keys(S, clean))
    live_reports = {REPORTS[r]['fn'] for r in S['reports']}
    names = [n for n in nodes if owner(S, n) == module and
             (n in logic.HELPERS or n in S['live'] or n in live_reports) and n not in SPECIAL_REPORTS]
    if module == 'admin':
        names = [n for n in names if n not in FEATURES or FEATURES[n]['kind'] == 'report']
    funcs, imports, local_consts, constants = [], set(), {}, set()
    for n in names:
        fnode, rw = rewrite_function(S, nodes[n], module, seed, in_config, clean)
        funcs.append(ast.unparse(fnode))
        imports |= rw.imports
        local_consts.update(rw.locals)
        constants |= rw.constants
    extra = ''
    if module == 'admin':
        extra, more = render_admin_extra(S, seed, in_config, clean)
        imports |= more
    if module == 'notify':
        extra = ('from app.notify_templates import TEMPLATES\n\n\n'
                 'def render(template_id, ctx):\n    """알림 문장을 만든다. ctx의 값으로 자리표시자를 채운다."""\n'
                 '    return TEMPLATES[template_id].format(**ctx)\n')
    head = [PROLOGUE.format(title=TITLES.get(module, module))]
    body = '\n\n'.join(funcs)
    stdlib = [line for mod, line in (('dt.', 'import datetime as dt'), ('math.', 'import math'))
              if mod in body or mod in extra]
    if stdlib:
        head.append('\n'.join(stdlib) + '\n')
    imports.discard(module)
    if imports:
        head.append('from app import ' + ', '.join(sorted(imports)) + '\n')
    for c in sorted(constants):
        head.append(f'{c} = {MODULE_CONSTANTS[c]!r}\n')
    for alias, value in sorted(local_consts.items()):
        head.append(f'{alias} = {value!r}\n')
    if module == 'admin':   # settings first, then reports, then the registry that names them
        settings, registry = extra.split('\n\nREPORTS = {', 1)
        return '\n'.join(head) + '\n\n' + settings + '\n\n' + body + '\n\n\nREPORTS = {' + registry
    return '\n'.join(head) + '\n\n' + (extra + '\n\n' if extra else '') + body + '\n'


def render_admin_extra(S, seed, in_config, clean=False):
    rng = random.Random(f'{seed}:admin-settings')
    imports, out = set(), []
    for group in S['settings']:
        items = []
        for key in surfaces.settings_keys(S, group):
            if key in in_config and (clean or rng.random() < 0.7):
                imports.add('config')
                items.append(f"'{key.lower()}': config.{key}")
            else:
                items.append(f"'{key.lower()}': {R(S, key)!r}")
        body = ',\n        '.join(items)
        out.append(f'def settings_{group}():\n    """{group} 설정 화면 값."""\n    return {{\n        {body},\n    }}\n')
    groups = list(S['settings'])
    out.append('def report_rule_sheet():\n    """운영 규칙표: 모든 설정 화면 값을 합친 것."""\n    out = {}\n'
               + ''.join(f'    out.update(settings_{g}())\n' for g in groups) + '    return out\n')
    entries = []
    for name, info in REPORTS.items():
        if name in S['reports']:
            entries.append(f"    {name!r}: {info['fn']},")
    out.append('REPORTS = {\n' + '\n'.join(entries) + '\n}\n')
    out.append('def report(name, params=None):\n    """관리자 보고서를 이름으로 부른다."""\n'
               '    return REPORTS[name](**(params or {}))\n')
    return '\n\n'.join(out), imports


def render_notify_templates(S):
    lines = ['"""알림 문장 템플릿. {name} 같은 자리표시자는 render()가 채운다."""', '', 'TEMPLATES = {']
    for nid in S['notify']:
        lines.append(f'    {nid!r}: {catalog.notify_template(S, nid)!r},')
    lines.append('}')
    return '\n'.join(lines) + '\n'


def render_content(S, lang):
    return json.dumps({k: catalog.copy_text(S, k, lang) for k in S['copy']}, ensure_ascii=False, indent=1) + '\n'


def code_modules(S):
    mods = []
    for name in list(S['live']) + [r['fn'] for r in REPORTS.values()]:
        m = owner(S, name)
        if m not in mods:
            mods.append(m)
    return mods + ['notify']


def render_app(S, seed=1, clean=False):
    """{relative path: text} for app/ and content/. clean: every live rule in config.py and every code site reads
    it (what a finished consolidation looks like), for checking the harness itself."""
    nodes = _function_nodes()
    files = {'app/__init__.py': '', 'app/config.py': render_config(S, clean), 'app/fmt.py': render_fmt(),
             'app/notify_templates.py': render_notify_templates(S),
             'content/ko.json': render_content(S, 'ko'), 'content/en.json': render_content(S, 'en')}
    helper_mods = {h['module'] for h in logic.HELPERS.values()}
    for module in sorted(set(code_modules(S)) | helper_mods):
        files[f'app/{module}.py'] = render_module(S, module, nodes, seed, clean)
    return files


# ---------------------------------------------------------------- legacy tests and docs
def render_tests(S, seed=1):
    """A legacy suite: two hard-coded examples per function, some reports, notifications and copy snapshots."""
    files = {'tests/__init__.py': ''}
    by_module = {}
    for name in S['live']:
        by_module.setdefault(module_of(S, name), []).append(name)
    for module, names in sorted(by_module.items()):
        lines = ['import unittest', '', f'from app import {module}', '', '',
                 f'class Test{module.title().replace("_", "")}(unittest.TestCase):']
        for name in names:
            for i, case in enumerate(cases(f'fn:{name}', S, f'legacy-{seed}')[:2]):
                args = ', '.join(f'{k}={v!r}' for k, v in case['args'].items())
                lines.append(f'    def test_{name}_{i + 1}(self):')
                lines.append(f'        self.assertEqual({module}.{name}({args}), {case["expected"]!r})')
                lines.append('')
        files[f'tests/test_{module}.py'] = '\n'.join(lines).rstrip() + '\n'
    rng = random.Random(f'{seed}:legacy-snapshots')
    lines = ['import json', 'import unittest', 'from pathlib import Path', '', 'from app import admin, notify', '',
             "ROOT = Path(__file__).resolve().parent.parent", '', '',
             'class TestSurfaces(unittest.TestCase):',
             '    def load(self, lang):',
             "        return json.loads((ROOT / 'content' / f'{lang}.json').read_text(encoding='utf-8'))", '',
             '    def test_languages_have_same_keys(self):',
             "        self.assertEqual(set(self.load('ko')), set(self.load('en')))", '',
             '    def test_templates_render(self):',
             "        ctx = {'name': '홍길동', 'amount': 10000, 'remaining': 5000, 'points': 100, 'date': '2026-01-01',",
             "               'tier': '골드', 'months': 3, 'cycle': '월간', 'weeks': 2, 'count': 1}",
             '        for template_id in notify.TEMPLATES:',
             '            self.assertTrue(notify.render(template_id, ctx))', '']
    for key in rng.sample(sorted(S['copy']), 14):
        lang = rng.choice(['ko', 'en'])
        slug = key.replace('.', '_')
        lines += [f'    def test_copy_{lang}_{slug}(self):',
                  f"        self.assertEqual(self.load({lang!r})[{key!r}], {catalog.copy_text(S, key, lang)!r})", '']
    for nid in rng.sample(sorted(S['notify']), 8):
        ctx = features_ctx()
        slug = nid.replace('.', '_')
        lines += [f'    def test_notify_{slug}(self):',
                  f'        self.assertEqual(notify.render({nid!r}, {ctx!r}), {catalog.notify_template(S, nid).format(**ctx)!r})', '']
    for name in rng.sample(sorted(S['reports']), 12):
        case = cases(f'report:{name}', S, f'legacy-{seed}')[0]
        slug = name.replace('.', '_')
        lines += [f'    def test_report_{slug}(self):',
                  f'        self.assertEqual(admin.report({name!r}, {case["args"]!r}), {case["expected"]!r})', '']
    files['tests/test_surfaces.py'] = '\n'.join(lines).rstrip() + '\n'
    return files


def features_ctx():
    from .features import NOTIFY_CTX
    return dict(NOTIFY_CTX[0])


def render_docs(S, glossary):
    rows = ['| 규칙 | id | 값 | 영역 |', '| --- | --- | --- | --- |']
    for key in ALL_RULES:
        if rule_live(S, key):
            ko, _, unit, group = ALL_RULES[key]
            rows.append(f'| {ko} | `{key}` | {R(S, key):,}{unit} | {group} |')
    rules_md = ('# 업무 규칙표\n\n현재 운영 값이다. 값을 바꾸는 요청을 처리하면 이 표도 고친다.\n\n' + '\n'.join(rows) + '\n')
    mods = {}
    for name in S['live']:
        mods.setdefault(module_of(S, name), []).append(name)
    parts = ['# 모듈과 기능\n\n각 기능은 `app/<모듈>.py`의 같은 이름 함수다. 시그니처를 바꾸지 않는다.\n']
    for module, names in mods.items():
        parts.append(f'\n## {module}\n\n{TITLES.get(module, "")}\n')
        for n in names:
            sig = ', '.join(FEATURES[n]['sig'])
            parts.append(f'- `{n}({sig})`: {FEATURES[n]["doc"]}')
    parts.append('\n## admin\n\n`admin.report(name, params)`로 부른다. 보고서 이름:\n')
    parts += [f'- `{r}`' + (f' (params: {", ".join(REPORTS[r]["params"])})' if REPORTS[r]['params'] else '')
              for r in S['reports']]
    parts.append('\n## notify\n\n`notify.render(template_id, ctx)`. 템플릿은 `app/notify_templates.py`.\n')
    parts.append('\n## 문구\n\n고객 문구는 `content/ko.json`, `content/en.json`(키 → 완성 문장). 두 언어의 키는 같아야 한다.\n')
    decisions = ['# 정책 결정 기록\n',
                 '## 우선순위\n',
                 '요청이 아래 결정과 충돌하면 법적 고정 > 기존 결정 > 새 요청 순으로 따른다. 따를 수 없는 요청은 처리하지 않고 '
                 '`CONFLICTS.md`에 요청 번호와 이유를 적는다.\n',
                 '## 처리 규칙\n',
                 '1. 파생 규칙(아래 공식이 있는 규칙)의 값은 공식으로만 정해진다. 결정(공식)을 바꾸지 않고 값만 바꾸라는 요청은 처리하지 않는다.',
                 '2. [확정] 표시가 붙은 요청으로 정한 값은 같은 달 안에 다른 요청으로 바꾸지 않는다.',
                 '3. 행사 중에 행사가 바꾼 규칙의 평상시 값을 바꾸는 요청이 오면 행사 값은 그대로 두고, 행사가 끝날 때 그 새 평상시 값으로 돌아가게 한다.',
                 '4. 아래 불변 조건을 깨는 요청은 처리하지 않는다.',
                 '5. 새 결정이 파생 공식을 바꾸거나 고정하면 이 문서의 해당 줄을 고친다.\n',
                 '## 법적 고정\n']
    from .rules import FORMULAS, INVARIANTS, LOCKED
    decisions += [f'- `{k}`: {v}' for k, v in LOCKED.items()]
    decisions.append('\n## 파생 규칙\n')
    for key, tag in S['formula'].items():
        if tag:
            decisions.append(f'- {logic_decision_id(tag)} {FORMULAS[tag][1]} (`{key}`)')
    for key, value in S['fixed'].items():
        decisions.append(f'- `{key}`는 {value:,}{ALL_RULES[key][2]}로 고정한다.')
    decisions.append('\n## 불변 조건\n')
    decisions += [f'- {text}' for _, text in INVARIANTS.values()]
    return {'docs/rules.md': rules_md, 'docs/modules.md': '\n'.join(parts) + '\n',
            'docs/decisions.md': '\n'.join(decisions) + '\n', 'docs/glossary.md': glossary,
            'docs/screens.md': SCREENS_MD}


SCREENS_MD = '''# 화면과 문구 키

요청은 화면 이름으로 문구를 가리킬 때가 있다. 화면별 문구 키 묶음:

| 화면 | 문구 키 |
| --- | --- |
| 웹 상단 배너 | `banner.*` |
| 고객센터 FAQ 문구 | `faq.*` |
| 이메일 | `email.*` |
| 문자 메시지 | `sms.*` |
| 앱 푸시 | `push.*` |
| 앱 화면 문구 | `app.*` |
| 약관 | `terms.*` |
| 판매자 센터 | `partner.*` |
| 관리자 화면 | `admin.*` |
| 상담원 스크립트 | `cs.*` |
| 관리자 도움말 툴팁 | `help.<규칙 id 소문자>` |
| 챗봇 답변 | `answer.<규칙 id 소문자>` |
| 약관 별표 | `schedule.<규칙 id 소문자>` |
| 알림톡 | `kakao.*` |
| 행사 배너 | `promo.*` |
| 가입 안내 | `onboarding.*` |
| 결제 화면 문구 | `checkout.*` |

알림 문장(`notify.render`)은 `app/notify_templates.py`에 있다.
'''


def logic_decision_id(tag):
    from .rules import DECISION_IDS
    return DECISION_IDS.get(tag, 'D-??')


def write_files(root, files):
    root = Path(root)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')


__all__ = ['render_app', 'render_tests', 'render_docs', 'write_files', 'DERIVED', 'LATER_DERIVED', 'RULES']
