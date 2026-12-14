"""Measure retry savings and exercise clean-tree and report boundaries with real commands."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import unittest
from unittest import mock

from kit.tests import test_merge_execution_accounting as accounting


class MergeCheckReuseTest(unittest.TestCase):
    def test_same_fixture_before_and_after_reuse(self):
        fixture = accounting.ExecutionFixture(self)
        fixture.candidate()
        run = subprocess.run

        def without_reuse(args, **kwargs):
            if args[:2] == [sys.executable, '-c']:
                args = list(args)
                args[2] = args[2].replace('import merge;',
                                        'import merge; merge.common.check_pass_state = lambda *a: None;')
            return run(args, **kwargs)

        # The same commands, candidate and cache with the former unconditional retry.
        with mock.patch.object(subprocess, 'run', side_effect=without_reuse):
            for _ in range(2):
                self.assertEqual(fixture.run_merge(refused=True)['rule'], 'merge-refused')
        before = fixture.rows()
        for _ in range(2):
            self.assertEqual(fixture.run_merge(refused=True)['rule'], 'merge-refused')
        after = fixture.rows()[len(before):]
        self.assertEqual([r['category'] for r in before], ['Prepare', 'Test files', 'Check'] * 2)
        self.assertEqual([r['category'] for r in after], ['Prepare', 'Test files', 'Check'])
        self.assertEqual({(r['head'], r['cache'], tuple(r['files'])) for r in before},
                         {(r['head'], r['cache'], tuple(r['files'])) for r in after})
        events = fixture.events()
        records = [e['commands'] for e in events if e.get('step') == 'merge' and e.get('phase') == 'end']
        measurement = dict(
            before_invocations=len(before), after_invocations=len(after),
            before_command_seconds=sum(c['seconds'] for attempt in records[:2] for c in attempt),
            after_command_seconds=sum(c['seconds'] for attempt in records[2:] for c in attempt),
            before_probe_seconds=sum(r['seconds'] for r in before),
            after_probe_seconds=sum(r['seconds'] for r in after),
            attempt_seconds=fixture.elapsed,
            limits='Local probes and fake GitHub; no model, network or production suite timing.')
        # Leave the controlled measurement in this build's scratch folder for its build note.
        if runtime := os.environ.get('LOOP_TMPDIR'):
            Path(runtime, 'merge-check-comparison.json').write_text(json.dumps(measurement))
        attempts = [e for e in events if e.get('step') == 'merge' and e.get('phase') == 'end']
        self.assertTrue(attempts[-1]['checks_reused'], measurement)

    def test_commands_that_dirty_the_check_tree_cannot_supply_a_reusable_pass(self):
        fixture = accounting.ExecutionFixture(self)
        fixture.merge.configure(**{'Prepare command': fixture.command('Prepare') + '; touch generated'})
        fixture.candidate()
        for _ in range(2):
            self.assertEqual(fixture.run_merge(refused=True)['rule'], 'merge-refused')
        self.assertEqual(len(fixture.rows()), 6)
        attempts = [e for e in fixture.events() if e.get('step') == 'merge' and e.get('phase') == 'end']
        self.assertTrue(all(not e['check_tree_clean'] and not e['checks_reused'] for e in attempts))

    def test_disk_retry_records_each_actual_command_execution(self):
        fixture = accounting.ExecutionFixture(self)
        marker = shlex.quote(str(Path(fixture.merge.tmp, 'disk-retry')))
        command = (fixture.command('Test files') + ' {files}; '
                   'if test ! -f %s; then touch %s; echo "No space left on device"; exit 1; fi' %
                   (marker, marker))
        fixture.merge.configure(**{'Test files command': command})
        fixture.candidate()
        run = subprocess.run

        def without_disk_delay(args, **kwargs):
            if args[:2] == [sys.executable, '-c']:
                args = list(args)
                args[2] = args[2].replace('import merge;', 'import merge; merge.common.sleep = lambda seconds: None;')
            return run(args, **kwargs)

        # Exercise the real retry and commands without waiting for imaginary disk recovery.
        with mock.patch.object(subprocess, 'run', side_effect=without_disk_delay):
            self.assertTrue(fixture.run_merge()['ok'])
        self.assertEqual([r['category'] for r in fixture.rows()],
                         ['Prepare', 'Test files', 'Test files', 'Check'])
        records = [c for e in fixture.events() for c in e.get('commands', [])]
        self.assertEqual([r['outcome'] for r in records], ['pass', 'failed', 'pass', 'pass'])
        self.assertEqual(len(records), len(fixture.rows()))

    def test_an_unfinished_attempt_invalidates_the_earlier_pass(self):
        fixture = accounting.ExecutionFixture(self)
        fixture.candidate()
        self.assertEqual(fixture.run_merge(refused=True)['rule'], 'merge-refused')
        accounting.common.event('step', fixture.work, issue=1, step='merge', phase='start')
        self.assertEqual(fixture.run_merge(refused=True)['rule'], 'merge-refused')
        self.assertEqual(len(fixture.rows()), 6)

    def test_supervisor_prepare_keeps_its_budget_when_the_test_budget_is_short(self):
        fixture = accounting.ExecutionFixture(self)
        fixture.candidate()
        result = fixture.run_merge(timeout=0.01)
        self.assertFalse(result['ok'], result)
        records = [c for e in fixture.events() for c in e.get('commands', [])]
        preparations = [c for c in records if c['category'] == 'Prepare']
        self.assertTrue(preparations, records)
        self.assertTrue(all(c['outcome'] == 'pass' and c['limit'] == 1800 for c in preparations), records)
        self.assertTrue(any(c['category'] == 'Test files' and c['outcome'] == 'timeout'
                            and c['limit'] == 0.01 for c in records), records)
        self.assertTrue(fixture.run_merge()['ok'])
        self.assertEqual(len(fixture.rows()), 6)

    def test_final_pull_request_contains_the_current_drain_commands(self):
        fixture = accounting.ExecutionFixture(self)
        fixture.candidate()
        self.assertTrue(fixture.run_merge()['ok'])
        # FakeGh records arguments rather than stdin, so observe the rendered section.
        with mock.patch.object(accounting.loop.report, 'section', wraps=accounting.loop.report.section) as section:
            fixture.drain()
        text = section.call_args.args[0]
        self.assertIn('6 command invocations', text)
        self.assertEqual(text.count('final drain: full suite'), 3)
        self.assertIn('3 tests reported', text)
        self.assertIn('tests unknown (not reported)', text)
