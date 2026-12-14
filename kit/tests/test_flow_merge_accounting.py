"""Keep command evidence through the real landing caller."""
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
    def test_each_landing_attempt_records_its_actual_commands(self):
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
        self.assertEqual([r['category'] for r in fixture.rows()], ['Prepare', 'Test files', 'Check'] * 3)
        records = [e for e in fixture.events() if e.get('kind') == 'check']
        self.assertEqual([r['head'] for r in records], [r['head'] for r in fixture.rows()])
        self.assertEqual(len(records), 9)
        self.assertIn('9 command invocations', fixture.report())

    def test_loop_movement_keeps_commands_from_both_internal_attempts(self):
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

        with mock.patch.object(merge, 'find_pr', return_value={'number': 7, 'state': 'OPEN'}), \
                mock.patch.object(merge, 'merge', side_effect=move_loop), \
                mock.patch.dict(os.environ, LOOP_CACHE_DIR=fixture.cache):
            landed = flow.land(1, fixture.merge.branch, 'VERDICT: APPROVE\nHEAD: ' + fixture.merge.sha,
                               fixture.work, fixture.work, common.read_settings(fixture.work))
        self.assertEqual(landed.result.rule, 'merge-refused', landed)
        self.assertEqual(len(calls), 2)
        rows = fixture.rows()
        self.assertEqual([r['category'] for r in rows], ['Prepare', 'Test files', 'Check'] * 2)
        self.assertNotEqual(rows[0]['head'], rows[3]['head'])
        fixture.merge.sha = landed.head
        self.assertTrue(fixture.run_merge()['ok'])
        records = [e for e in fixture.events() if e.get('kind') == 'check']
        self.assertEqual([r['head'] for r in records], [r['head'] for r in fixture.rows()])
        self.assertIn('9 command invocations', fixture.report())
