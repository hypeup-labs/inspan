"""`finish --ran ... --settle promote|approve`: the drafts of a done finish settled in the same call, through the
draft-settle Proposal and the path of `change`, with the approval policy of `answers` + `change`."""
import _paths  # noqa: F401
import json
from pathlib import Path

from test_ai_decides import turn_ai_decides
from test_finish import FinishFixture, OUTPUT
from inspan.code.test_runs import list_test_runs
from inspan.core.artifact_observation import get_artifact_status
from inspan.core.model_store import encode_json
from inspan.core.project import MANAGED_GATE

# The categories a further finish would be needed for: none of them may gain an item from the settlement.
WORK_CATEGORIES = ('code', 'implementation', 'coverage', 'tests', 'impact', 'unreviewed', 'stale', 'edits')


class FinishSettleTests(FinishFixture):
    def first(self, *binds):
        self.finish('--bind', f'app.py={self.key}', '--bind', f'test_app.py={self.key}', *binds)
        (self.directory / 'design' / 'test.out').write_text(OUTPUT)

    def lifecycle(self, key):
        return json.loads(self.execute('get', key).stdout)['lifecycle']

    def items(self):
        report = json.loads(self.execute('open-items', '--format', 'json').stdout)
        return {name: report['categories'].get(name, {}).get('items', []) for name in WORK_CATEGORIES}

    def related(self, **content):
        path = self.directory / 'design' / 'spec.proposal.json'
        path.write_bytes(encode_json({
            'schemaVersion': '0.0.1', 'kind': 'modeling_proposal', 'proposalId': 'prop_settle_spec',
            'status': 'ready', 'summary': 'Addition specification', 'questions': [],
            'operations': [self.node('spec', 'L6', 'feature_specification', 'Addition specification', **content)]}))
        change = json.loads(self.execute('change', path, '--format', 'json').stdout)['changeSetId']
        [node] = json.loads(self.execute('search', 'Addition specification').stdout)
        return change, node['key']

    def test_promote_under_ai_decision_mode_settles_in_the_call_and_leaves_nothing_stale(self):
        self.first()
        turn_ai_decides(self.store, 'on')
        result = self.record('--settle', 'promote', '--ai', 'tester')
        self.assertEqual((result['status'], result['exitCode'], result['blockedOn']), ('done', 0, []), result)
        settle = result['settle']
        self.assertEqual((settle['mode'], settle['status'], settle['to']), ('promote', 'settled', ['review']))
        [part] = settle['parts']
        self.assertEqual((part['status'], part['route'], part['keys'], part['to'], part['approvedBy']),
                         ('applied', 'ai', [self.key], 'review', 'ai:tester'))
        self.assertIn(result['testRun']['id'], settle['reason'])
        self.assertEqual([item['nodeId'] for item in settle['applied']], [self.node_id])
        self.assertEqual((settle['pending'], settle['refused'], settle['skipped']), ([], [], []))
        self.assertNotIn('drafts', result)  # read again after the apply: nothing left to settle
        self.assertEqual(self.lifecycle(self.key), 'review')
        # The decision is listed for the person with the reason and evidence derived from the finish.
        feed = json.loads(self.execute('decisions', '--format', 'json').stdout)
        self.assertTrue(any(part['changeSetId'] in json.dumps(item) for item in feed['items']), feed)
        # No further finish: the lifecycle-only apply kept observations, run and coverage current.
        self.assertEqual(self.items(), {name: [] for name in WORK_CATEGORIES})
        self.execute('open-items', '--fail-on', MANAGED_GATE)
        [run] = list_test_runs(self.store, self.change_id)['items']
        self.assertEqual(run['freshness'], 'current')
        for artifact in json.loads(self.execute('artifacts').stdout):
            self.assertEqual(get_artifact_status(self.store, artifact['id'])['state'], 'current')

    def test_approve_goes_on_to_approved_with_a_reason_override(self):
        self.first()
        turn_ai_decides(self.store, 'on')
        result = self.record('--settle', 'approve', '--ai', 'tester', '--reason', 'Matches the checked code',
                             '--evidence', 'app.py', 'implements the screen')
        settle = result['settle']
        self.assertEqual((result['status'], settle['status'], settle['reason']),
                         ('done', 'settled', 'Matches the checked code'), result)
        self.assertEqual([(part['to'], part['status']) for part in settle['parts']],
                         [('review', 'applied'), ('approved', 'applied')])
        self.assertEqual(self.lifecycle(self.key), 'approved')
        self.assertEqual(self.items(), {name: [] for name in WORK_CATEGORIES})
        text = self.execute('finish', self.change_id, '--ran', '0', '--output', 'design/test.out', '--settle',
                            'approve', '--ai', 'tester', '--', 'python', '-m', 'unittest').stdout
        self.assertIn('settle (approve: draft -> review -> approved): nothing', text)

    def test_text_output_reports_the_settled_part(self):
        self.first()
        turn_ai_decides(self.store, 'on')
        text = self.execute('finish', self.change_id, '--ran', '0', '--output', 'design/test.out', '--settle',
                            'promote', '--ai', 'tester', '--', 'python', '-m', 'unittest').stdout
        self.assertIn('settle (promote: draft -> review): settled', text)
        self.assertRegex(text, rf'  applied chg_\S+: {self.key} -> review \(approved by ai:tester\)')
        self.assertNotIn('draft(s) this work made', text)

    def test_under_the_person_decider_a_part_that_needs_approval_waits_for_the_person(self):
        self.first()
        result = self.record('--settle', 'promote')
        settle = result['settle']
        self.assertEqual((result['status'], result['exitCode'], settle['status']), ('done', 0, 'pending'), result)
        [part] = settle['parts']
        self.assertEqual((part['status'], part['route']), ('approval_required', 'person'))
        [waiting] = settle['pending']
        self.assertEqual((waiting['nodeId'], waiting['code']), (self.node_id, 'APPROVAL_REQUIRED'))
        self.assertIn('inspan apply', waiting['line'])
        self.assertIn('--approve', waiting['line'])  # the person's own line: never self-approved
        self.assertEqual(self.lifecycle(self.key), 'draft')
        self.assertIn('drafts', result)  # still a draft: listed again
        # Run again: the waiting request is not prepared twice.
        again = self.record('--settle', 'promote')['settle']
        self.assertEqual((again['status'], again['parts'], [row['code'] for row in again['pending']]),
                         ('pending', [], ['SETTLE_PENDING_ELSEWHERE']))
        # The person approves it; the next --settle call applies the approved request.
        prepared = self.directory / 'design' / Path(part['proposal']).name.replace('.proposal.', '.prepared.')
        request = json.loads(prepared.read_text())
        self.save(f'design/{prepared.name.replace(".prepared.", ".approval.")}', {
            'status': 'approved', 'requestHash': request['requestHash'],
            'approvedBy': 'test-only-synthetic-human', 'approvedAt': '2026-11-12T12:00:00Z'})
        applied = self.record('--settle', 'promote')['settle']
        self.assertEqual((applied['status'], [(row['nodeId'], row['key'], row['to']) for row in applied['applied']]),
                         ('settled', [(self.node_id, self.key, 'review')]), applied)
        self.assertEqual(self.lifecycle(self.key), 'review')

    def test_ai_words_are_checked_before_anything_is_recorded(self):
        self.first()
        refused = self.record('--settle', 'promote', '--ai', 'tester', code=2)
        self.assertEqual(refused['error']['code'], 'AI_DECIDES_OFF')
        turn_ai_decides(self.store, 'on')
        missing = self.record('--settle', 'promote', code=2)
        self.assertEqual(missing['error']['code'], 'INVALID_INPUT')
        self.assertIn('--ai', missing['error']['message'])
        self.assertEqual(list_test_runs(self.store, self.change_id)['items'], [])
        self.assertEqual(self.finish('--settle', 'promote', code=2)['error']['code'], 'INVALID_INPUT')  # needs --ran

    def test_a_finish_that_is_not_done_settles_nothing(self):
        self.first()
        turn_ai_decides(self.store, 'on')
        result = self.finish('--ran', '1', '--output', 'design/test.out', '--settle', 'promote', '--ai', 'tester',
                             '--', 'python', '-m', 'unittest', code=1)
        self.assertEqual((result['status'], result['settle']['status']), ('open', 'not_run'), result)
        self.assertEqual(self.lifecycle(self.key), 'draft')

    def test_the_include_change_set_is_settled_and_an_estimate_is_skipped(self):
        estimate = {'id': 'qi_rounding', 'status': 'open', 'blocking': False, 'guess': 'Integers only',
                    'question': 'Does addition accept decimals?'}
        related, spec = self.related(description='Add two numbers', **{'x-inferred': [estimate]})
        plain, other = self.related_plain()
        turn_ai_decides(self.store, 'on')  # before the scope is frozen: the decider is part of its inputs
        self.finish('--include-change', related, '--include-change', plain,
                    '--bind', f'app.py={self.key},{spec},{other}', '--bind', f'test_app.py={self.key},{spec},{other}',
                    '--ai', 'tester', '--reason', 'Bound the files written for the three Nodes',
                    '--evidence', 'app.py', 'implements addition')
        (self.directory / 'design' / 'test.out').write_text(OUTPUT)
        result = self.record('--settle', 'promote', '--ai', 'tester')
        settle = result['settle']
        self.assertEqual((result['status'], settle['status']), ('done', 'partial'), result)
        self.assertEqual(sorted(item['key'] for item in settle['applied']), sorted([self.key, other]))
        self.assertEqual([(item['key'], item['code']) for item in settle['skipped']], [(spec, 'ESTIMATE_NOT_DRAFT')])
        self.assertEqual((self.lifecycle(self.key), self.lifecycle(other), self.lifecycle(spec)),
                         ('review', 'review', 'draft'))
        self.assertEqual(self.items(), {name: [] for name in WORK_CATEGORIES})

    def related_plain(self):
        path = self.directory / 'design' / 'rule.proposal.json'
        path.write_bytes(encode_json({
            'schemaVersion': '0.0.1', 'kind': 'modeling_proposal', 'proposalId': 'prop_settle_rule',
            'status': 'ready', 'summary': 'Subtraction specification', 'questions': [],
            'operations': [self.node('rule', 'L6', 'feature_specification', 'Subtraction specification')]}))
        change = json.loads(self.execute('change', path, '--format', 'json').stdout)['changeSetId']
        [node] = [n for n in json.loads(self.execute('search', 'Subtraction specification').stdout)
                  if n['title'] == 'Subtraction specification']
        return change, node['key']


if __name__ == '__main__':
    import unittest
    unittest.main()
