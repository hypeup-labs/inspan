"""Structured estimates are advisory only while draft; malformed notes never create standing."""
import _paths  # noqa: F401
from copy import deepcopy
import json
import unittest

from inspan.core.inferred_record import (FIELD, MAX_ENTRIES, inferred_errors, open_inferred, question_changes,
    read_inferred, settle_errors, source_form, standing, stored_warnings, write_errors, write_warnings)
from inspan.core.proposal_compiler import CompileError, compile_proposal, new_id
from inspan.core.validate_proposal import check_proposal
from inspan.core.query import ModelQuery
from inspan.code.scanner import scan_inventory
from inspan.core.scan_refs import resolution_evidence
from test_deferred_review import LoopJourney


def estimate(identifier='qi_window', **extra):
    return {'id': identifier, 'status': 'open', 'blocking': False, 'guess': 'The refund window is seven days',
            'question': 'Is the refund window measured in calendar days?', **extra}


def node(value=None, lifecycle='draft'):
    return {'id': 'n_order', 'lifecycle': lifecycle, 'content': {'description': 'Refund after seven days',
             **({FIELD: value} if value is not None else {})}}


class InferredRecordTests(unittest.TestCase):
    def test_well_formed_entries_and_each_invalid_pointer(self):
        value = [estimate(path='/content/description')]
        self.assertEqual(inferred_errors(value, node(value)), [])
        cases = [([estimate(id='not_a_question')], '/0/id'),
                 ([estimate(), estimate()], '/1/id'),
                 ([estimate(status='resolved')], '/0'),
                 ([estimate(resolution={'text': 'Yes', 'sources': ['person:Ada']})], '/0'),
                 ([estimate(path='/content/x-other')], '/0/path'),
                 ([estimate(path='/content/missing')], '/0/path'),
                 ([estimate(path='/content/description~2')], '/0/path'),
                 ([estimate(question=' ')], '/0/question'),
                 ([estimate(f'qi_{i}') for i in range(MAX_ENTRIES + 1)], '')]
        for entries, pointer in cases:
            with self.subTest(pointer=pointer, entries=entries[:2]):
                errors = inferred_errors(entries, node(entries))
                self.assertTrue(any(path == pointer or path.startswith(pointer + '/') for path, _ in errors), errors)

    def test_legacy_notes_remain_readable_without_estimate_standing(self):
        for value in ('uncertain', {'guess': 'seven days'}, ['uncertain'], [estimate(), 'uncertain']):
            with self.subTest(value=value):
                self.assertEqual(read_inferred(node(value))[0]['state'], 'legacy')
                self.assertEqual(standing(node(value)), 'draft')
                self.assertEqual(write_errors(None, node(value)), [])
                self.assertIn('INFERRED_LEGACY_FORM', write_warnings(None, node(value))[0])
        self.assertTrue(stored_warnings({'n_order': node([{'status': 'open'}])}))
        self.assertEqual(open_inferred(node([{'status': 'open'}])), [])

    def test_standing_table_does_not_demote_confirmed_questions(self):
        for lifecycle in ('draft', 'review', 'approved', 'deprecated'):
            for entries in ([], [estimate()], [{'status': 'open'}]):
                expected = ('deprecated' if lifecycle == 'deprecated' else 'confirmed' if lifecycle in ('review', 'approved') else
                            'estimate' if entries == [estimate()] else 'draft')
                self.assertEqual(standing(node(entries, lifecycle)), expected)
        with self.assertRaises(ValueError):
            standing(None)

    def test_source_forms_and_resolution_evidence(self):
        cases = {'scan:sf_0123456789abcdef': 'scan', 'scan:sf_0123456789abcdef.2': 'scan',
                 'src/order.py@abcdef1': 'commit', 'intake:brief.json#q_' + 'a' * 32: 'intake', 'person:Ada': 'person',
                 'scan:f_0123456789abcdef': None, 'src/order.py': None, '../secret@abcdef1': None,
                 '/absolute@abcdef1': None, 'PATH@short': None, 'person: ': None, 'person:Ada\n': None}
        for value, expected in cases.items():
            self.assertEqual(source_form(value), expected, value)
        before = node([estimate()])
        resolved = estimate(status='resolved', resolution={'text': 'Calendar days', 'sources': ['person:Ada']})
        self.assertEqual(settle_errors(before, node([resolved]), decider='person'), [])
        self.assertEqual(settle_errors(before, node([resolved]), decider='ai')[0][0], 'EVIDENCE_UNVERIFIABLE')
        for after in (node([]), node('legacy text'), node()):
            self.assertEqual(settle_errors(before, after)[0][0], 'INFERRED_OPEN_REMOVED')

    def test_question_changes_distinguish_answers_ownership_and_retirement(self):
        before = node([estimate(owner='human')])
        resolved = node([estimate(owner='human', status='resolved', resolution={'text': 'Calendar days', 'sources': ['person:Ada']})])
        cases = [(None, False, 'node_deleted'), (node([estimate(owner='human')], 'deprecated'), False, 'node_deprecated'),
                 (before, True, 'restructured'), (node([]), False, 'removed'), (resolved, False, 'resolved'),
                 (node([estimate()]), False, 'owner_removed')]
        for after, restructured, change in cases:
            result = question_changes(before, after, node_id='n_order', restructured=restructured)
            self.assertEqual(result[0]['change'], change)
            self.assertTrue(result[0]['ownerHuman'])

    def test_only_new_proposal_answer_is_answered_new(self):
        for kind in ('proposal', 'ledger', 'interview', 'drift', 'implementation', None):
            entry = estimate(status='resolved', resolution={'text': 'Calendar days', 'sources': ['person:Ada']})
            if kind:
                entry['source'] = {'kind': kind, 'ref': 'prop_one#q_window'}
            result = question_changes(None, node([entry]), node_id='n_order')
            self.assertEqual([row['change'] for row in result], ['answered_new'] if kind == 'proposal' else [])


class InferredCompilerJourney(LoopJourney):
    def proposal(self, *operations, suffix='one'):
        return {'schemaVersion': '0.0.1', 'kind': 'modeling_proposal', 'proposalId': 'prop_inferred_' + suffix,
                'status': 'ready', 'summary': 'Estimate the checkout policy', 'questions': [], 'operations': list(operations)}

    def assert_refusal(self, proposal, code):
        checked = check_proposal(proposal, self.store)
        self.assertEqual(checked['errors'], [], checked)
        self.assertTrue(any(code in line and 'compile refuses this' in line for line in checked['warnings']), checked)
        with self.assertRaises(CompileError) as error:
            compile_proposal(proposal, self.store)
        self.assertEqual(error.exception.code, code)

    def test_unmarked_inferred_design_is_refused_but_annotation_only_edit_is_allowed(self):
        op = self.node('feature', 'L6', 'feature_specification', 'Refund', description='Refund the order')
        op['basis'] = 'inferred'
        self.assert_refusal(self.proposal(op), 'INFERRED_UNMARKED')
        op['node']['content'][FIELD] = 'free-form legacy note'
        self.assert_refusal(self.proposal(op), 'INFERRED_UNMARKED')
        op['basis'] = 'user_explicit'
        key = self.created(op)['tmp:feature']
        edit = {'opId': 'op_note', 'action': 'update_node', 'basis': 'inferred', 'reason': 'Record a review note',
                'nodeId': key, 'expectedRevision': 1, 'changes': [{'op': 'add', 'path': '/content/x-note', 'value': 'Review context'}]}
        plan, _ = compile_proposal(self.proposal(edit, suffix='note'), self.store)
        self.assertEqual(plan['operations'][0]['basis'], 'inferred')

    def test_estimate_must_be_answered_before_promotion_but_can_be_deprecated(self):
        op = self.node('feature', 'L6', 'feature_specification', 'Refund', description='Refund the order', **{FIELD: [estimate()]})
        op['basis'] = 'inferred'
        key = self.created(op)['tmp:feature']
        transition = {'opId': 'op_promote', 'action': 'transition_node', 'basis': 'user_explicit', 'reason': 'Review design',
                      'nodeId': key, 'expectedRevision': 1, 'fromLifecycle': 'draft', 'toLifecycle': 'review'}
        self.assert_refusal(self.proposal(transition), 'ESTIMATE_NOT_DRAFT')
        transition['toLifecycle'] = 'deprecated'
        plan, _ = compile_proposal(self.proposal(transition, suffix='deprecate'), self.store)
        self.assertEqual(plan['operations'][0]['basis'], 'user_explicit')

    def test_removal_and_unverifiable_answer_preview_the_same_compile_codes(self):
        key = self.created(self.node('feature', 'L6', 'feature_specification', 'Refund', description='Refund the order',
                                     **{FIELD: [estimate()]}))['tmp:feature']
        edit = {'opId': 'op_answer', 'action': 'update_node', 'basis': 'user_explicit', 'reason': 'Answer the question',
                'nodeId': key, 'expectedRevision': 1, 'changes': [{'op': 'remove', 'path': '/content/' + FIELD}]}
        self.assert_refusal(self.proposal(edit), 'INFERRED_OPEN_REMOVED')
        edit['changes'] = [{'op': 'replace', 'path': '/content/' + FIELD + '/0', 'value': estimate(status='resolved', resolution={'text': 'Calendar days', 'sources': ['unsupported reference']})}]
        self.assert_refusal(self.proposal(edit), 'EVIDENCE_UNVERIFIABLE')

    def test_an_ai_records_its_own_inference_resolved_under_the_ai_decider_only(self):
        from test_ai_decides import turn_ai_decides
        key = self.created(self.node('feature', 'L6', 'feature_specification', 'Refund',
                                     description='Refund the order'))['tmp:feature']

        def proposal(suffix, ref=None, decided='ai:test'):
            value = self.proposal(suffix=suffix)
            ref = ref or f'proposal:{value["proposalId"]}#op_infer'
            entry = {'id': 'qi_window', 'status': 'resolved', 'blocking': False,
                     'guess': 'The refund window is seven calendar days',
                     'question': 'Is the refund window measured in calendar days?',
                     'resolution': {'text': 'Seven calendar days, as the ticket implies', 'sources': [ref],
                                    'decidedBy': decided}}
            value['operations'] = [{'opId': 'op_infer', 'action': 'update_node', 'basis': 'inferred',
                                    'reason': 'The ticket implies calendar days', 'nodeId': key,
                                    'expectedRevision': 1,
                                    'changes': [{'op': 'replace', 'path': '/content/description',
                                                 'value': 'Refund within seven calendar days'},
                                                {'op': 'add', 'path': '/content/' + FIELD, 'value': [entry]}]}]
            value['aiDecisions'] = [{'kind': 'question', 'questionId': 'qi_window',
                                     'nodeId': ModelQuery(self.store).get_node(key)['id'], 'decidedBy': 'ai:test',
                                     'decision': 'Seven calendar days', 'reason': 'Only the ticket states the rule',
                                     'evidence': [{'reference': 'ticket', 'description': 'says seven days'}]}]
            return value

        # A person decider: the request is no verifiable source (and aiDecisions needs the AI decider).
        person = proposal('person', decided='person:Ada')
        person.pop('aiDecisions')
        with self.assertRaises(CompileError) as error:
            compile_proposal(person, self.store)
        self.assertEqual(error.exception.code, 'EVIDENCE_UNVERIFIABLE')
        turn_ai_decides(self.store, 'on')
        # Without its aiDecisions entry the resolution is refused, so `inspan decisions` lists every one.
        value = proposal('unrecorded')
        value.pop('aiDecisions')
        with self.assertRaises(CompileError) as error:
            compile_proposal(value, self.store)
        self.assertEqual(error.exception.code, 'AI_DECISION_UNRECORDED')
        for ref, code in (('proposal:prop_inferred_other#op_infer', 'EVIDENCE_UNVERIFIABLE'),
                          (None, None)):
            with self.subTest(ref=ref):
                value = proposal('ai' if ref is None else 'mismatch', ref=ref)
                if code:
                    with self.assertRaises(CompileError) as error:
                        compile_proposal(value, self.store)
                    self.assertEqual(error.exception.code, code)
                else:
                    self.assertEqual(check_proposal(value, self.store)['errors'], [])
                    plan, _ = compile_proposal(value, self.store)
                    self.assertEqual(plan['operations'][0]['basis'], 'inferred')
                    path = self.save('self-resolved.proposal.json', value)
                    applied = json.loads(self.execute('change', path, '--format', 'json', '--ai-decide', 'ai:test',
                                                      '--reason', 'The ticket implies calendar days',
                                                      '--evidence', 'ticket', 'says seven days').stdout)
                    self.assertEqual(applied['status'], 'applied', applied)
                    feed = json.loads(self.execute('decisions', '--format', 'json').stdout)
                    self.assertTrue(any(item['kind'] == 'question' and item['subject'].get('questionId') == 'qi_window'
                                        for item in feed['items']), feed)
        # An open question is still not closed by citing the request.
        open_key = self.created(self.node('open', 'L6', 'feature_specification', 'Refund window',
                                          description='Refund the order', **{FIELD: [estimate()]}),
                                )['tmp:open']
        answer = self.proposal(suffix='answer')
        answer['operations'] = [{'opId': 'op_answer', 'action': 'update_node', 'basis': 'user_explicit',
                                 'reason': 'Answer it', 'nodeId': open_key, 'expectedRevision': 1,
                                 'changes': [{'op': 'replace', 'path': '/content/' + FIELD + '/0',
                                              'value': estimate(status='resolved', resolution={
                                                  'text': 'Calendar days', 'decidedBy': 'ai:test',
                                                  'sources': [f'proposal:{answer["proposalId"]}#op_answer']})}]}]
        with self.assertRaises(CompileError) as error:
            compile_proposal(answer, self.store)
        self.assertEqual(error.exception.code, 'EVIDENCE_UNVERIFIABLE')

    def test_unmarked_under_the_ai_decider_carries_a_ready_to_paste_example(self):
        from test_ai_decides import turn_ai_decides
        op = self.node('feature', 'L6', 'feature_specification', 'Refund', description='Refund the order')
        op['basis'] = 'inferred'
        with self.assertRaises(CompileError) as person:
            compile_proposal(self.proposal(op, suffix='person'), self.store)
        self.assertEqual(person.exception.code, 'INFERRED_UNMARKED')
        self.assertNotIn('example', person.exception.as_dict())  # the person decider's message stays as it is
        self.assertNotIn('Ready to paste', str(person.exception))
        turn_ai_decides(self.store, 'on')
        value = self.proposal(op, suffix='example')
        with self.assertRaises(CompileError) as error:
            compile_proposal(value, self.store)
        self.assertEqual(error.exception.code, 'INFERRED_UNMARKED')
        example = error.exception.as_dict()['example']
        entry, decision = example['xInferred'], example['aiDecision']
        self.assertRegex(entry['id'], r'^qi_[A-Za-z0-9_-]+$')
        self.assertEqual((entry['status'], entry['resolution']['sources'], entry['resolution']['decidedBy']),
                         ('resolved', [f'proposal:prop_inferred_example#{op["opId"]}'], 'ai:<name>'))
        # A created Node's ID is derived from the Proposal and operation, so the example names it already.
        self.assertEqual((decision['kind'], decision['nodeId'], decision['questionId']),
                         ('question', new_id('n', 'prop_inferred_example', op['opId']), entry['id']))
        self.assertIn('Ready to paste', str(error.exception))
        self.assertIn(json.dumps(entry, ensure_ascii=False), str(error.exception))
        # Filled in, the pasted entries compile.
        filled = json.loads(json.dumps(example).replace('ai:<name>', 'ai:test').replace(
            '<what you inferred>', 'Refunds go back to the original card').replace(
            '<what a person would have been asked>', 'Do refunds go back to the original card?').replace(
            '<what you concluded>', 'The original card').replace('<why the evidence settles it>', 'The ticket says so').replace(
            '<what you checked>', 'ticket').replace('<what it showed>', 'names the original card'))
        op['node']['content']['x-inferred'] = [filled['xInferred']]
        value['aiDecisions'] = [filled['aiDecision']]
        plan, _ = compile_proposal(value, self.store)
        self.assertEqual(plan['operations'][0]['basis'], 'inferred')
        # An update names the change to append.
        key = self.created(self.node('plain', 'L6', 'feature_specification', 'Plain', description='Plain'))['tmp:plain']
        edit = {'opId': 'op_edit', 'action': 'update_node', 'basis': 'inferred', 'reason': 'Guess the rule',
                'nodeId': key, 'expectedRevision': 1,
                'changes': [{'op': 'replace', 'path': '/content/description', 'value': 'Guessed rule'}]}
        with self.assertRaises(CompileError) as error:
            compile_proposal(self.proposal(edit, suffix='edit'), self.store)
        example = error.exception.as_dict()['example']
        self.assertEqual(example['placement']['change'],
                         {'op': 'add', 'path': '/content/x-inferred', 'value': [example['xInferred']]})
        self.assertEqual(example['aiDecision']['nodeId'], ModelQuery(self.store).get_node(key)['id'])

    def test_nested_scan_answers_are_checked_for_every_write_shape(self):
        from test_ai_decides import turn_ai_decides
        source = self.directory / 'refund.py'
        original = 'def refund():\n    return "calendar days"\n'
        source.write_text(original)
        inventory = scan_inventory(self.directory)
        fact = next(item for item in inventory['facts'] if item['path'] == 'refund.py' and item['kind'] == 'unit')
        key = self.created(self.node('feature', 'L6', 'feature_specification', 'Refund', description='Refund the order',
                                     **{FIELD: [estimate()]}))['tmp:feature']
        turn_ai_decides(self.store, 'on')

        def operation(shape, ref):
            resolution = {'text': 'Calendar days', 'sources': [ref], 'decidedBy': 'ai:test'}
            answer = estimate(status='resolved', resolution=resolution)
            if shape == 'create':
                return self.node('new', 'L6', 'feature_specification', 'Refund answer', description='Refund the order',
                                 **{FIELD: [answer]})
            changes = ([{'op': 'replace', 'path': '/content/' + FIELD, 'value': [answer]}] if shape == 'array' else
                       [{'op': 'replace', 'path': '/content/' + FIELD + '/0', 'value': answer}] if shape == 'entry' else
                       [{'op': 'replace', 'path': '/content/' + FIELD + '/0/status', 'value': 'resolved'},
                        {'op': 'add', 'path': '/content/' + FIELD + '/0/resolution', 'value': resolution}])
            return {'opId': 'op_answer', 'action': 'update_node', 'basis': 'user_explicit', 'reason': 'Answer the question',
                    'nodeId': key, 'expectedRevision': 1, 'changes': changes}

        for shape in ('create', 'array', 'entry', 'resolution'):
            with self.subTest(shape=shape):
                proposal = self.proposal(operation(shape, 'scan:' + fact['id']), suffix=shape)
                target = new_id('n', proposal['proposalId'], 'op_new') if shape == 'create' else key
                proposal['aiDecisions'] = [{'kind': 'question', 'questionId': 'qi_window', 'nodeId': target,
                    'decidedBy': 'ai:test', 'decision': 'Calendar days', 'reason': 'Read the refund source',
                    'evidence': [{'reference': 'scan:' + fact['id'], 'description': 'Refund implementation'}]}]
                before = deepcopy(proposal)
                self.assertEqual(check_proposal(proposal, self.store, inventory=inventory)['errors'], [])
                compile_proposal(proposal, self.store, inventory=inventory)
                self.assertEqual(proposal, before, 'derived evidence must not alter the submitted Proposal')
                with self.assertRaises(CompileError) as error:
                    compile_proposal(proposal, self.store)
                self.assertEqual(error.exception.code, 'SCAN_REFS_UNCHECKED')
                unknown = self.proposal(operation(shape, 'scan:sf_deadbeefdeadbeef'), suffix=shape)
                unknown['aiDecisions'] = deepcopy(proposal['aiDecisions'])
                with self.assertRaises(CompileError) as error:
                    compile_proposal(unknown, self.store, inventory=inventory)
                self.assertIn('unknown scan reference sf_deadbeefdeadbeef', str(error.exception))
                source.write_text('def refund():\n    return "changed evidence"\n')
                with self.assertRaises(CompileError) as error:
                    compile_proposal(proposal, self.store, inventory=inventory)
                self.assertEqual(error.exception.code, 'SCAN_REF_STALE')
                source.unlink()
                with self.assertRaises(CompileError) as error:
                    compile_proposal(proposal, self.store, inventory=inventory)
                self.assertEqual(error.exception.code, 'SCAN_REF_STALE')
                source.write_text(original)

    def test_unrelated_update_does_not_recheck_historical_answer_sources(self):
        answered = node([estimate(status='resolved', resolution={'text': 'Calendar days', 'sources': ['scan:sf_deadbeefdeadbeef']})])
        update = {'opId': 'op_note', 'action': 'update_node', 'nodeId': 'n_order',
                  'changes': [{'op': 'add', 'path': '/content/x-note', 'value': 'Reviewed wording'}]}
        proposal = self.proposal(update)
        self.assertIs(resolution_evidence(proposal, {'n_order': answered}), proposal)
