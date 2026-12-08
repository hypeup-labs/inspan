"""Values the docs copy from the code stay equal to the code.

test_agent_docs checks that documented commands parse and links resolve; it cannot see a list that names a constant's
members in prose, and such a copy goes stale when a constant gains a member (`drafts` in the merge gate,
`resolves_question` in the default explicit risks, `RETRY_LATER`). Each pin below names one copy in a shipped doc, an
agent instruction or a skill, and the code value it must equal; when a pin fails, update that sentence (and grep for
its other copies) rather than the pin.
"""
import _paths  # noqa: F401  (puts src/ first on sys.path)
import re
import unittest
from pathlib import Path

from test_agent_docs import CHECKED_DOCS
from inspan.ai import agent_adapter
from inspan.cli import apply as cli_apply, finish, main
from inspan.core import approval, project
from inspan.report import open_items, scope_gate

ROOT = Path(__file__).resolve().parents[1]
TOKEN = re.compile(r'`([A-Za-z][\w.-]*)`')
GATES = {alias: tuple(value.split(',')) for alias, value in open_items.GATE_ALIASES.items()}
LOOP_PLUS = tuple(name for name in GATES['merge'] if name not in GATES['loop'])  # "merge = loop plus …"


def human_terminal_values():
    import json
    schema = json.loads((ROOT / 'schemas' / 'prepared-apply.schema.json').read_text(encoding='utf-8'))

    def find(node):
        if isinstance(node, dict):
            if 'humanTerminal' in node.get('properties', {}):
                return node['properties']['humanTerminal']['items']['enum']
            for value in node.values():
                found = find(value)
                if found:
                    return found
        if isinstance(node, list):
            for value in node:
                found = find(value)
                if found:
                    return found
        return None
    return tuple(find(schema))


HUMAN_TERMINAL = human_terminal_values()

# (file, pattern whose group 1 holds the copy, code value, how to compare)
#   exact: the copy names exactly these members; ordered: and in this order; present: every member is named.
PINS = (
    ('docs/open-items.md', r'범주는 항상 (.+?) 순서다', open_items.CATEGORIES, 'ordered'),
    ('docs/open-items.md', r'((?:`\w+`, )+`\w+`)\(`FOLDABLE`\)', open_items.FOLDABLE, 'exact'),
    ('docs/open-items.md', r'`FOLDABLE` 범주\(([^()]*)\)', open_items.FOLDABLE, 'exact'),
    ('docs/gui.md', r'`open_items\.FOLDABLE` 범주\(([^()]*)\)', open_items.FOLDABLE, 'exact'),
    ('docs/open-items.md', r'((?:`\w+`, )+`\w+`)는\s+들지 않는다\(`scope_gate\.UNSCOPED`\)', scope_gate.UNSCOPED, 'exact'),
    ('docs/open-items.md', r'\(([^()]*), `CHANGED_FILE_ERRORS`\)', open_items.CHANGED_FILE_ERRORS, 'exact'),
    ('docs/open-items.md', r'게이트 별칭 (\S+)\(`GATE_ALIASES`', tuple(open_items.GATE_ALIASES), 'ordered'),
    ('docs/implementation-workflow.md', r'고정 순서\(([^()]*)\)', finish.BLOCKED_ON, 'ordered'),
    ('docs/operation-approval.md', r'\| `blockedBy` \| 미루지 않는 이유 \|\n((?:\|.*\n)+)', approval.DEFER_BLOCKS, 'present'),
    ('agents/common.md', r'its notes list `blockedBy` \(([^()]*)\)', approval.DEFER_BLOCKS, 'exact'),
    ('docs/operation-approval.md', r'\| AI가 결정 \| 사람이 결정\(`notDecidable`\) \|\n\| --- \| --- \|\n\|[^|\n]*\|([^\n]*)',
     approval.NOT_DECIDABLE, 'present'),
    ('docs/cli.md', r'\((`destructive_change`[^()]*)\)의 별도 명시 승인', tuple(approval.DEFAULT_EXPLICIT_RISKS), 'present'),
    ('docs/cli.md', r'\| `approval\.requiresExplicitApprovalFor` \|([^\n]*)', tuple(approval.DEFAULT_EXPLICIT_RISKS),
     'present'),
    ('docs/operation-approval.md', r'`approvalRequirement\.humanTerminal`이 붙는다\.(.*?)읽기만 하고', HUMAN_TERMINAL, 'present'),
    ('docs/gui.md', r'요청\(`approvalRequirement\.humanTerminal`:(.*?)\)도 카드에',
     tuple(value for value in HUMAN_TERMINAL if value != 'approval.important'), 'present'),
)


def copies(path, pattern):
    text = (ROOT / path).read_text(encoding='utf-8')
    return [match.group(1) for match in re.finditer(pattern, text, re.S)]


class EnumerationCopyTests(unittest.TestCase):
    def test_each_pinned_copy_names_the_code_value(self):
        for path, pattern, value, mode in PINS:
            with self.subTest(file=path, pattern=pattern):
                found = copies(path, pattern)
                self.assertTrue(found, f'{path}: the pinned sentence is gone; move the pin to where the value now is')
                for copy in found:
                    tokens = TOKEN.findall(copy)
                    if mode == 'present':
                        self.assertEqual(sorted(set(value) - set(tokens)), [], f'{path}: copy leaves members out')
                    elif mode == 'exact':
                        self.assertEqual(sorted(set(tokens)), sorted(set(value)))
                    else:
                        self.assertEqual(tuple(tokens), tuple(value))

    def test_gate_strings_copied_into_docs_equal_a_gate(self):
        # `--fail-on` values written out (`code,implementation,…`) are literal copies of a gate.
        known = {*GATES.values(), LOOP_PLUS}
        literal = re.compile(r'`([a-z]+(?:,[a-z]+){2,})`')
        seen = 0
        for path in CHECKED_DOCS:
            for value in literal.findall(path.read_text(encoding='utf-8')):
                names = tuple(value.split(','))
                if not set(names) <= set(open_items.CATEGORIES):
                    continue
                seen += 1
                with self.subTest(file=str(path.relative_to(ROOT)), value=value):
                    self.assertIn(names, known)
        self.assertGreater(seen, 10, 'gate string extraction found too few copies')

    def test_gate_aliases_are_the_project_gates(self):
        self.assertEqual(open_items.GATE_ALIASES['loop'], project.MANAGED_GATE)
        self.assertEqual(open_items.GATE_ALIASES['merge'], project.MERGE_GATE)


class ExitCodeCopyTests(unittest.TestCase):
    def test_exit_code_tables_list_every_status(self):
        codes = {0, 1, 2, 3, 4, cli_apply.OBSERVE_INCOMPLETE, main.USAGE_ERROR, main.RETRY_LATER, 130}
        rows = re.compile(r'^\| (\d+) \|', re.M)
        table = {int(code) for code in rows.findall((ROOT / 'docs' / 'cli.md').read_text(encoding='utf-8'))}
        self.assertEqual(sorted(codes - table), [], 'docs/cli.md exit code table')
        architecture = (ROOT / 'docs' / 'architecture.md').read_text(encoding='utf-8')
        for code, name in ((main.USAGE_ERROR, 'USAGE_ERROR'), (main.RETRY_LATER, 'RETRY_LATER')):
            with self.subTest(code=code):
                self.assertRegex(architecture, rf'(?m)^\| {code} \|.*`{name}`')

    def test_skills_name_the_usage_and_retry_statuses(self):
        for host in ('.claude', '.agents'):
            text = (ROOT / host / 'skills' / 'inspan-cli-change' / 'SKILL.md').read_text(encoding='utf-8')
            with self.subTest(host=host):
                self.assertIn(f'{main.USAGE_ERROR}', text)
                self.assertIn(f'{main.RETRY_LATER}', text)


class PresetCopyTests(unittest.TestCase):
    def test_preset_table_matches_init_presets(self):
        text = (ROOT / 'docs' / 'cli.md').read_text(encoding='utf-8')
        header = re.search(r'^\| 설정 \| (.+) \|$', text, re.M)
        self.assertIsNotNone(header, 'docs/cli.md preset table header')
        presets = [cell.split()[0] for cell in header.group(1).split(' | ')]
        self.assertEqual(sorted(presets), sorted(project.INIT_PRESETS))

        def cells(key):
            row = re.search(rf'^\| `{re.escape(key)}` \| (.+) \|$', text, re.M)
            self.assertIsNotNone(row, f'docs/cli.md preset row {key}')
            values = row.group(1).split(' | ')
            # 「같음」 repeats the cell to its left; 「greenfield와 같음」 the greenfield cell.
            for i, cell in enumerate(values):
                if cell == '같음':
                    values[i] = values[i - 1]
                elif cell.startswith('greenfield와 같음'):
                    values[i] = values[presets.index('greenfield')]
            return dict(zip(presets, values))
        for name, preset in project.INIT_PRESETS.items():
            with self.subTest(preset=name):
                self.assertIn(f"`{preset['defaultMode']}`", cells('approval.defaultMode')[name])
                for key, config in (('approval.deferReview', preset.get('deferReview')), ('ai', preset.get('ai'))):
                    for field, value in (config or {}).items():
                        self.assertIn(f'{field}: {value}', cells(key)[name])
                if preset.get('keyScheme'):
                    self.assertIn(f"`{preset['keyScheme']}`", cells('keyScheme')[name])


class HookCopyTests(unittest.TestCase):
    def test_permission_rule_count(self):
        words = {4: '넷', 5: '다섯', 6: '여섯', 7: '일곱'}
        text = (ROOT / 'docs' / 'ai-adapters.md').read_text(encoding='utf-8')
        self.assertIn(f'권한 규칙 {words[len(agent_adapter.PERMISSION_DENY)]}(`PERMISSION_DENY`)', text)


if __name__ == '__main__':
    unittest.main()
