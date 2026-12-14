"""Keep command evidence through the real landing caller and its internal retry."""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from kit.tests import test_merge_execution_accounting as accounting
from kit.tests.helpers import run_git
import common
import flow
import merge


LAND = (
    "import json, sys; sys.path.insert(0, sys.argv[1]); import flow; "
    "r = flow.land(1, sys.argv[3], 'VERDICT: APPROVE\\nHEAD: ' + sys.argv[4], "
    "sys.argv[2], sys.argv[2], flow.common.read_settings(sys.argv[2])).result; "
    "print(json.dumps(r._asdict()))"
)


class FlowMergeAccountingTest(unittest.TestCase):
    def test_refused_landings_retain_the_pass_and_reuse_it_across_processes(self):
        fixture = accounting.ExecutionFixture(self)
        fixture.candidate()
        run = subprocess.run

        def land(args, **kwargs):
            if args[:2] == [sys.executable, '-c'] and 'r = merge.merge(' in args[2]:
                args = list(args)
                args[2] = LAND
            return run(args, **kwargs)

        with mock.patch.object(subprocess, 'run', side_effect=land):
            for _ in range(2):
                self.assertEqual(fixture.run_merge(refused=True)['rule'], 'merge-refused')
            self.assertTrue(fixture.run_merge()['ok'])
        self.assertEqual([r['category'] for r in fixture.rows()], ['Prepare', 'Test files', 'Check'])
        attempts = [e for e in fixture.events() if e.get('step') == 'merge' and e.get('phase') == 'end']
        self.assertEqual([len(e['commands']) for e in attempts], [3, 0, 0])
        self.assertEqual([e['checks_reused'] for e in attempts], [False, True, True])
        self.assertTrue(all(e['checks_passed'] and e['check_state'] for e in attempts))
        report = fixture.report()
        self.assertIn('3 command invocations', report)
        self.assertIn('2 reused passes', report)

    def loop_movement(self, seed=False):
        fixture = accounting.ExecutionFixture(self)
        fixture.candidate()
        fixture.merge.scenario([
            {'match': 'issue view', 'responses': [{'stdout': json.dumps({
                'body': 'A fixture change.', 'comments': [{'body': 'TESTS:\ntests/test_locked.py\n'}]})}]},
            {'match': 'pr view', 'responses': [{'stdout': '{"comments": []}'}]},
            {'match': 'pr comment', 'responses': [{}]},
            {'match': 'pr merge', 'responses': [{'code': 1, 'stderr': 'Fixture merge refusal'}]},
        ])
        calls = []
        real_merge = merge.merge

        def move_loop(*args, **kwargs):
            result = real_merge(*args, **kwargs)
            calls.append(result)
            if len(calls) == 1:
                base = common.git(['rev-parse', 'origin/loop/main'], fixture.work)
                tree = common.git(['rev-parse', base + '^{tree}'], fixture.work)
                moved = common.git(['commit-tree', tree, '-p', base, '-m', 'Advance fixture loop'], fixture.work)
                run_git(['push', 'origin', moved + ':loop/main'], fixture.work)
            return result

        review = 'VERDICT: APPROVE\nHEAD: ' + fixture.merge.sha
        with mock.patch.object(merge, 'find_pr', return_value={'number': 7, 'state': 'OPEN'}), \
                mock.patch.dict(os.environ, LOOP_CACHE_DIR=fixture.cache):
            if seed:
                initial = flow.land(1, fixture.merge.branch, review, fixture.work, fixture.work,
                                    common.read_settings(fixture.work))
                self.assertEqual(initial.result.rule, 'merge-refused', initial)
            with mock.patch.object(merge, 'merge', side_effect=move_loop):
                landed = flow.land(1, fixture.merge.branch, review, fixture.work, fixture.work,
                                   common.read_settings(fixture.work))
        self.assertEqual(landed.result.rule, 'merge-refused', landed)
        self.assertEqual(len(calls), 2)
        rows = fixture.rows()
        self.assertEqual([r['category'] for r in rows], ['Prepare', 'Test files', 'Check'] * 2)
        self.assertNotEqual(rows[0]['head'], rows[3]['head'])
        ends = [e for e in fixture.events() if e.get('step') == 'merge' and e.get('phase') == 'end']
        self.assertEqual(len(ends), 2 if seed else 1)
        self.assertEqual([c['head'] for e in ends for c in e['commands']], [r['head'] for r in rows])
        self.assertTrue(ends[-1]['checks_passed'])
        self.assertEqual(ends[-1]['check_state']['candidate'], landed.head)
        self.assertFalse(ends[-1]['checks_reused'])
        self.assertEqual(len(ends[-1]['commands']), 3 if seed else 6)
        if seed:
            self.assertEqual(ends[-1]['reused_checks'][0]['candidate'], fixture.merge.sha)
            fixture.merge.sha = landed.head
            self.assertTrue(fixture.run_merge()['ok'])
            self.assertEqual(len(fixture.rows()), 6)
            self.assertIn('2 reused passes', fixture.report())

    def test_loop_movement_keeps_the_commands_from_both_attempts(self):
        self.loop_movement()

    def test_reuse_before_loop_movement_is_retained_in_the_report(self):
        self.loop_movement(seed=True)
