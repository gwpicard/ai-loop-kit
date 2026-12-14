"""Reconcile supervisor checks with real command executions."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time
import unittest
from unittest import mock

from kit.tests import test_merge_full_suite_cadence as cadence
from kit.tests.helpers import run_git
import common
import loop


KIT = Path(__file__).resolve().parents[1]
PROBE = r"""
import json, os, subprocess, sys, time
trace, category, *files = sys.argv[1:]
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
began = time.monotonic()
time.sleep(0.02)
with open(trace, 'a') as stream:
    stream.write(json.dumps(dict(category=category, files=files, head=head,
                                 seconds=time.monotonic() - began,
                                 cache=os.environ.get('LOOP_CACHE_DIR', ''))) + '\n')
if category == 'Test':
    print('Ran 3 tests in 0.02s\n\nOK')
else:
    print(category + ' finished')
"""


class ExecutionFixture:
    def __init__(self, case, **settings):
        # Compose the existing fixture without importing or inheriting its test suite.
        self.merge = cadence.FullSuiteCadenceTest()
        self.merge.setUp()
        case.addCleanup(self.merge.doCleanups)
        self.work = self.merge.work
        self.trace = Path(self.merge.tmp, 'execution trace.jsonl')
        self.elapsed = []
        self.merge.configure(**dict({
            'Prepare command': self.command('Prepare'),
            'Test command': self.command('Test'),
            'Test files command': self.command('Test files') + ' {files}',
            'Check command': self.command('Check'),
        }, **settings))
        cache = Path(self.merge.tmp, 'cache')
        cache.mkdir()
        self.cache = str(cache)

    def command(self, category):
        return shlex.join([sys.executable, '-c', PROBE, str(self.trace), category])

    def candidate(self, files=None):
        self.merge.candidate(files)
        # Give the existing report a landed issue commit, as a real merge would.
        run_git(['commit', '--allow-empty', '-m', 'Issue 1'], self.work)
        self.merge.sha = common.git(['rev-parse', 'HEAD'], self.work)
        run_git(['push', 'origin', self.merge.branch], self.work)
        return self.merge.sha

    def run_merge(self, refused=False, locked=None, timeout=None):
        scenario = self.merge.scenario

        def replies(rules):
            if locked is not None:
                rules[0]['responses'][0]['stdout'] = json.dumps({
                    'body': 'A fixture change.', 'comments': [
                        {'body': 'TESTS:\n' + '\n'.join(locked) + '\n'}]})
            if refused:
                for rule in rules:
                    if rule['match'] == 'pr list':
                        rule['responses'][-1] = rule['responses'][0]
                    if rule['match'] == 'pr merge':
                        rule['responses'] = [{'code': 1, 'stderr': 'Fixture merge refusal'}]
            scenario(rules)

        run = subprocess.run

        def launch(args, **kwargs):
            if timeout is not None and args[:2] == [sys.executable, '-c']:
                args = list(args)
                args[2] = args[2].replace('import merge;',
                    "import merge; original_timeout = merge.command_timeout; "
                    "merge.command_timeout = lambda name, project=None: %r "
                    "if name in ('Test', 'Test files') else original_timeout(name, project);" % timeout)
            return run(args, **kwargs)

        began = time.monotonic()
        with mock.patch.object(self.merge, 'scenario', side_effect=replies), \
                mock.patch.object(subprocess, 'run', side_effect=launch), \
                mock.patch.dict(os.environ, LOOP_CACHE_DIR=self.cache):
            result = self.merge.merge_process()
        self.elapsed.append(time.monotonic() - began)
        return result

    def rows(self):
        return [json.loads(line) for line in self.trace.read_text().splitlines()] if self.trace.exists() else []

    def events(self):
        return [json.loads(line) for line in Path(self.work, '.loop/events.jsonl').read_text().splitlines()]

    def drain(self):
        self.merge.scenario([
            {'match': 'pr list', 'responses': [{'stdout': '[]'}]},
            {'match': 'pr create', 'responses': [{}]},
            {'match': 'issue view', 'responses': [{'stdout': '{}'}]},
        ])
        with mock.patch.object(loop, 'start_pass'), \
                mock.patch.dict(os.environ, LOOP_CACHE_DIR=self.cache):
            loop.drain(self.work, common.read_settings(self.work), loop.new_state())

    def report(self):
        result = subprocess.run([str(KIT / 'bin/loop'), 'report'], cwd=self.work,
                                capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        return result.stdout


class MergeExecutionAccountingTest(unittest.TestCase):
    def assert_reconciled(self, fixture, reason):
        rows, events = fixture.rows(), fixture.events()
        # These are command observations in the existing event file, not test counts.
        commands = [event for event in events if event.get('kind') == 'check']
        self.assertEqual(len(commands), len(rows),
                         'Every real invocation needs one completed command record: %r' % events)
        for index, (row, record) in enumerate(zip(rows, commands)):
            with self.subTest(category=row['category'], head=row['head']):
                self.assertIn(row['head'], json.dumps(record), 'Identify the tested candidate')
                self.assertIn('merge' if index < 3 else 'drain', record.values(),
                              'Identify the supervisor stage')
                self.assertIn(row['category'], json.dumps(record), 'Identify the command category')
                self.assertRegex(record['command'], re.escape(str(fixture.trace)))
                self.assertIsInstance(record['seconds'], (int, float))
                self.assertGreaterEqual(record['seconds'], 0)
                self.assertIn(record.get('outcome'), ('pass', 'passed'))
                for path in row['files']:
                    self.assertIn(path, json.dumps(record), 'Record the actual selection')
        self.assertRegex(' '.join(record['reason'] for record in commands).lower(), reason)

    def test_merge_and_drain_records_reconcile_selection_cadence_and_fallbacks(self):
        examples = (
            ('targeted', {}, ['tests/test_locked.py'],
             {'tests/test z.py': '# z\n', 'tests/test_a.py': '# a\n'}, r'test files|targeted|select'),
            ('cadence', {'Full suite every': 1}, ['tests/test_locked.py'], None, r'cadence'),
            ('no selectable command', {'Test files command': ''}, ['tests/test_locked.py'], None,
             r'no.*(?:files|select)|(?:files|select).*command|without.*command'),
            ('missing placeholder', {'Test files command': 'true'}, ['tests/test_locked.py'], None,
             r'no selectable test files command'),
            ('missing locks', {}, [], None, r'no locked|missing.*lock'),
            ('selection cap', {}, ['tests/test_locked.py'],
             {'tests/test_%02d.py' % n: '# test\n' for n in range(41)}, r'cap'),
        )
        for name, settings, locked, files, reason in examples:
            with self.subTest(case=name):
                fixture = ExecutionFixture(self, **settings)
                head = fixture.candidate(files)
                result = fixture.run_merge(locked=locked)
                self.assertTrue(result['ok'], result['reason'])
                rows = fixture.rows()
                expected = 'Test files' if name == 'targeted' else 'Test'
                self.assertEqual([r['category'] for r in rows], ['Prepare', expected, 'Check'])
                if name == 'targeted':
                    self.assertEqual(rows[1]['files'], sorted(files.keys() | set(locked)))
                    fixture.drain()
                    self.assertEqual([r['category'] for r in fixture.rows()[3:]], ['Prepare', 'Test', 'Check'])
                    self.assertTrue(all(r['head'] == head for r in fixture.rows()))
                self.assert_reconciled(fixture, reason)

    def test_report_shows_executions_reasons_time_and_unknown_test_counts(self):
        fixture = ExecutionFixture(self)
        head = fixture.candidate({'tests/test b.py': '# b\n', 'tests/test_a.py': '# a\n'})
        result = fixture.run_merge()
        self.assertTrue(result['ok'], result['reason'])
        with mock.patch.object(loop.report, 'section', wraps=loop.report.section) as section:
            fixture.drain()
        self.assertIn('6 command invocations', section.call_args.args[0])
        self.assertEqual(section.call_args.args[0].count('final drain: full suite'), 3)
        before = fixture.rows()
        text = fixture.report()
        self.assertEqual(fixture.rows(), before, 'Rendering a report must run no checks')
        for expected in (head[:7], 'tests/test b.py', 'tests/test_a.py', 'tests/test_locked.py'):
            with self.subTest(fact=expected):
                self.assertIn(expected, text)
        with self.subTest(fact='invocation total'):
            self.assertRegex(text.lower(), r'(?:6 (?:command )?(?:invocations|executions)|(?:invocations|executions):?\s+6)')
        with self.subTest(fact='elapsed check time'):
            self.assertRegex(text.lower(), r'\d+(?:\.\d+)?\s*(?:s\b|seconds)')
        with self.subTest(fact='unknown executed test count'):
            self.assertRegex(text.lower(), r'(?:tests?[^\n]*(?:unknown|not reported)|(?:unknown|not reported)[^\n]*tests?)')
        with self.subTest(fact='reported test count'):
            self.assertRegex(text.lower(), r'(?:3 tests?|tests?[^\n]*\b3\b)')
        with self.subTest(fact='drain and selection reasons'):
            self.assertIn('drain', text.lower())
            self.assertRegex(text.lower(), r'targeted|test files|select')

    def test_timeouts_and_unrunnable_commands_are_recorded_and_cannot_authorise_a_merge(self):
        observations = []
        for outcome, suffix, timeout in (('timeout', '; sleep 60', 0.3),
                                         ('unrunnable', '; exit 127', None)):
            with self.subTest(outcome=outcome):
                fixture = ExecutionFixture(self)
                fixture.merge.configure(**{'Test files command': fixture.command('Test files') + ' {files}' + suffix})
                fixture.candidate()
                for attempt in range(2):
                    before = len(fixture.rows())
                    result = fixture.run_merge(timeout=timeout)
                    self.assertFalse(result['ok'], result)
                    self.assertGreater(len(fixture.rows()), before,
                                       'An unverified command cannot authorise a later merge')
                    self.assertFalse(any(c[:2] == ['pr', 'merge'] for c in fixture.merge.calls()))
                # Land the issue after a verified run, so the existing merged-issue report
                # must retain the unsuccessful attempts in this issue's history.
                settings = dict(fixture.merge.settings)
                settings['Test files command'] = fixture.command('Test files') + ' {files}'
                Path(fixture.work, 'loop.json').write_text(json.dumps(settings))
                result = fixture.run_merge()
                self.assertTrue(result['ok'], result['reason'])
                observations.append((fixture, outcome))
        for fixture, outcome in observations:
            with self.subTest(recorded=outcome):
                outcomes = [event.get('outcome') for event in fixture.events()
                            if event.get('kind') == 'check']
                self.assertIn(outcome, outcomes, 'Keep the command outcome separate from its diagnostics')
                self.assertRegex(fixture.report().lower(), 'timeout|timed out' if outcome == 'timeout' else outcome)

    def test_disk_retry_records_each_actual_command_execution(self):
        fixture = ExecutionFixture(self)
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
        records = [e for e in fixture.events() if e.get('kind') == 'check']
        self.assertEqual([r['outcome'] for r in records], ['pass', 'failed', 'pass', 'pass'])
        self.assertEqual(len(records), len(fixture.rows()))
