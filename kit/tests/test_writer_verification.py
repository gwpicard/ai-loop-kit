"""Independent writer boundary checks for the attended verification migration.

Contract: legacy TESTS means new/changed regression coverage and still needs
meaningful fails-first. PARK means unable to verify. The only extension is
VERIFICATION: EXISTING or ORACLE, with full HEAD, CRITERIA, EVIDENCE and REASON
fields. EXISTING also lists unchanged existing modules under TESTS. Flow owns
validation, reruns named coverage, and rejects writer changes or stale HEADs.
ORACLE requires explicit `Verification: non-test` under the issue's existing
`## How an agent checks it` section. Evidence describes an observation, never
authority: a fresh reviewer receives it and rechecks the current candidate.
Stop no longer requires a new file, regardless of the eventual handoff.

Only fake agents/GitHub and actual local fixture commands run. The final merge
is stubbed: these are flow/Stop boundary tests, not independent merge-gate proof.
The fixture's criteria and rejection cases are independent of candidate code.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SOURCE / "kit/scripts"), str(SOURCE)]
from kit.tests import fake_claude, helpers
import common
import flow
import merge

EXISTING = ("import unittest\nfrom app import answer\n"
            "class Existing(unittest.TestCase):\n"
            "    def test_integer_answer(self):\n"
            "        self.assertIsInstance(answer(), int)\n"
            "        self.assertGreaterEqual(answer(), 42)\n")
REGRESSION = ("import unittest\nfrom app import answer\n"
              "class NewBehaviour(unittest.TestCase):\n"
              "    def test_answer_is_43(self):\n"
              "        self.assertEqual(answer(), 43)\n")
CRITERION = "C1: answer() returns an integer of at least 42."
PROSE = "C1: README contains the approved run instruction."
EVIDENCE = "tests/test_existing.py: Existing.test_integer_answer ran; 1 test passed; answer() returned 42."
PROSE_EVIDENCE = "README.md contains the line Run: python app.py."
REASON = "Existing coverage exercises the complete criterion; no behaviour is missing."
PROSE_REASON = "This is documentation checked by the approved text oracle; a new regression test is unnecessary."
APPROVE = {"reply": "VERDICT: APPROVE\nHEAD: {HEAD}\n"}
CHANGES = {"reply": "VERDICT: CHANGES\nHEAD: {HEAD}\n1. app.py:1 answer() is 42, not the required 43.\n"}


def handoff(mode="EXISTING", head="{HEAD}", criterion=CRITERION,
            evidence=EVIDENCE, reason=REASON, tests="tests/test_existing.py"):
    text = ("VERIFICATION: %s\nHEAD: %s\nCRITERIA: %s\nEVIDENCE: %s\nREASON: %s\n"
            % (mode, head, criterion, evidence, reason))
    return text + ("\nTESTS:\n" + tests + "\n" if tests is not None else "")


class WriterBoundaryTest(fake_claude.FakeClaudeGh):
    """The inherited helper has no test methods; no suites are imported."""

    def fixture(self, criterion=CRITERION, oracle=""):
        settings = {"Test command": "python3 -m unittest discover -s tests",
                    "Test files command": "python3 -m unittest {files}", "Max rounds": 2}
        self.work, self.origin = helpers.make_repo(self.tmp, {
            "loop.json": json.dumps(settings), "app.py": "def answer(): return 42\n",
            "tests/__init__.py": "", "tests/test_existing.py": EXISTING,
            "README.md": "Run: python app.py\n"})
        helpers.run_git(["push", "origin", "main:loop/main"], self.work)
        self.base = common.git(["rev-parse", "HEAD"], cwd=self.work)
        body = "## Goal\n\n" + criterion + "\n\n## Acceptance criteria\n\n- [ ] " + criterion
        if oracle:
            body += "\n\n## How an agent checks it\n\n" + oracle
        self.scenario([
            {"match": "issue view 7", "responses": [{"stdout": json.dumps({
                "title": "Verify the approved criterion", "body": body, "comments": []})}]},
            {"match": "issue comment", "responses": [{}]},
            {"match": "issue edit", "responses": [{}]},
            {"match": "issue list", "responses": [{"stdout": "[]"}]},
            {"match": "pr list", "responses": [{"stdout": "[]"}]}])

    def run_flow(self, reply, writer_files=None, builder_files=None, reviewer=None, inspect_review=None,
                 replies=(), merge_results=None):
        self.claude({"test-writer": [{"reply": reply, "files": writer_files or {}}],
                     "builder": [{"files": builder_files or {}, "reply": "BUILT:\nChecked the approved work.\nDEVIATIONS:\nnone"}],
                     "reviewer": [reviewer or APPROVE]})
        self.commands, self.review_heads = [], []
        real_shell, real_session = common.run_shell, flow.session.run

        def observed(command, *args, **kwargs):
            result = real_shell(command, *args, **kwargs)
            self.commands.append((command, result[0], result[1]))
            return result

        def session(*args, **kwargs):
            if args[0] == "reviewer":
                head = common.git(["rev-parse", "HEAD"], cwd=args[2])
                self.review_heads.append(head)
                if inspect_review:
                    inspect_review(args[1], args[2], head)
            return real_session(*args, **kwargs)

        with mock.patch.object(merge, "merge", side_effect=merge_results,
                               return_value=merge.Result(True, False, "merged fixture", "abc")) as gate, \
                mock.patch.object(merge, "find_pr", return_value={"number": 9}), \
                mock.patch.object(common, "run_shell", side_effect=observed), \
                mock.patch.object(flow.session, "run", side_effect=session):
            outcome = flow.build(7, self.work, replies=replies)
            self.gate_calls = gate.call_count
        return outcome

    def roles(self):
        return [call["role"] for call in self.claude_calls()]

    def test_existing_coverage_reaches_fresh_review_and_keeps_builder_lock(self):
        self.fixture()
        outcome = self.run_flow(handoff(), builder_files={"README.md": "Run: python app.py\nCoverage confirmed.\n"})
        self.assertEqual(outcome.status, "merged", outcome.reason)
        self.assertEqual(self.roles(), ["test-writer", "builder", "reviewer"])
        calls = self.claude_calls()
        self.assertEqual(calls[1]["env"]["LOOP_LOCKED"], "tests/test_existing.py")
        self.assertTrue(any("test_existing.py" in command and code == 0
                            for command, code, _ in self.commands), self.commands)
        review = calls[2]
        self.assertNotIn("--resume", review["argv"])
        for observation in (self.base, CRITERION, EVIDENCE, REASON):
            self.assertIn(observation, review["prompt"])
        self.assertNotEqual(self.base, self.review_heads[0], "candidate must differ from the writer's observed HEAD")
        self.assertEqual(common.git(["show", "issue/7:tests/test_existing.py"], cwd=self.origin), EXISTING.strip())

    def test_explicitly_approved_non_test_oracle_needs_no_invented_regression(self):
        self.fixture(PROSE, "Verification: non-test\nInspect README.md for the line Run: python app.py.")
        reply = handoff("ORACLE", criterion=PROSE, evidence=PROSE_EVIDENCE, reason=PROSE_REASON, tests=None)
        outcome = self.run_flow(reply, builder_files={"docs/review.md": "Confirmed the approved run instruction.\n"})
        self.assertEqual(outcome.status, "merged", outcome.reason)
        self.assertEqual(self.roles(), ["test-writer", "builder", "reviewer"])
        review = self.claude_calls()[2]
        for observation in (self.base, PROSE, PROSE_EVIDENCE, PROSE_REASON):
            self.assertIn(observation, review["prompt"])
        self.assertEqual(self.claude_calls()[1]["env"]["LOOP_LOCKED"], "")

    def test_builder_cannot_weaken_reused_coverage_before_review(self):
        self.fixture()
        weakened = EXISTING.replace("self.assertGreaterEqual(answer(), 42)", "pass")
        outcome = self.run_flow(handoff(), builder_files={"tests/test_existing.py": weakened})
        self.assertEqual(outcome.status, "parked", outcome.reason)
        builders = [call for call in self.claude_calls() if call["role"] == "builder"]
        self.assertTrue(builders, "valid reuse must reach the builder before this rejection is exercised")
        self.assertTrue(all(call["env"]["LOOP_LOCKED"] == "tests/test_existing.py" for call in builders))
        self.assertNotIn("reviewer", self.roles())
        self.assertEqual(self.gate_calls, 0)

    def test_invalid_claims_never_reach_builder_or_review(self):
        cases = [
            ("stale HEAD", handoff(head="0" * 40), {}, ""),
            ("missing criteria", handoff(criterion=""), {}, ""),
            ("unsupported evidence", handoff(evidence=""), {}, ""),
            ("unstructured success", "Everything is verified.\nTESTS:\n", {}, ""),
            ("missing reason", handoff(reason=""), {}, ""),
            ("absent existing module", handoff(tests="tests/test_absent.py"), {}, ""),
            ("unknown outcome", handoff(mode="TRUST-ME"), {}, ""),
            ("reuse after writer product edit", handoff(), {"app.py": "def answer(): return 43\n"}, ""),
            ("oracle not approved", handoff("ORACLE", tests=None), {}, "Inspect README.md."),
            ("approval marker outside oracle", handoff("ORACLE", tests=None), {}, "Inspect README.md.\n\n## Notes\nVerification: non-test"),
        ]
        for label, reply, files, oracle in cases:
            with self.subTest(label=label):
                self.fixture(oracle=oracle)
                outcome = self.run_flow(reply, writer_files=files)
                self.assertEqual(outcome.status, "parked", outcome.reason)
                self.assertTrue(self.roles() and set(self.roles()) == {"test-writer"}, self.roles())
                self.assertEqual(self.gate_calls, 0)

    def test_reuse_cannot_claim_a_failed_existing_check_passed(self):
        self.fixture()
        Path(self.work, "app.py").write_text("def answer(): return 41\n")
        helpers.run_git(["commit", "-qam", "Pin failing existing check"], self.work)
        helpers.run_git(["push", "origin", "HEAD:loop/main"], self.work)
        outcome = self.run_flow(handoff())
        self.assertEqual(outcome.status, "parked", outcome.reason)
        self.assertNotIn("builder", self.roles())
        self.assertTrue(any(code and "AssertionError" in output for _, code, output in self.commands), self.commands)
        self.assertEqual(self.gate_calls, 0)

    def test_oracle_evidence_does_not_override_review_of_changed_documentation(self):
        self.fixture(PROSE, "Verification: non-test\nInspect README.md for the line Run: python app.py.")
        reply = handoff("ORACLE", criterion=PROSE, evidence=PROSE_EVIDENCE, reason=PROSE_REASON, tests=None)

        def independent_check(prompt, cwd, head):
            for observation in (self.base, PROSE_EVIDENCE, PROSE_REASON):
                self.assertIn(observation, prompt)
            self.assertNotEqual(head, self.base)
            self.assertNotIn("Run: python app.py", Path(cwd, "README.md").read_text())

        review = {"reply": "VERDICT: CHANGES\nHEAD: {HEAD}\n1. README.md:1 restore the approved run instruction.\n"}
        outcome = self.run_flow(reply, builder_files={"README.md": "No run instruction.\n"},
                                reviewer=review, inspect_review=independent_check)
        self.assertEqual(outcome.status, "parked", outcome.reason)
        self.assertIn("reviewer", self.roles(), "writer evidence must be handed to fresh review of the changed candidate")
        self.assertEqual(self.gate_calls, 0)

    def test_existing_evidence_is_rechecked_against_the_current_candidate(self):
        self.fixture("C1: answer() returns exactly 43.")

        def independent_check(prompt, cwd, head):
            self.assertIn(EVIDENCE, prompt)
            self.assertIn(self.base, prompt)
            check = subprocess.run([sys.executable, "-c", "from app import answer; assert answer() == 43"],
                                   cwd=cwd, capture_output=True, text=True)
            self.assertNotEqual(check.returncode, 0, "the current candidate violates this criterion")

        outcome = self.run_flow(handoff(criterion="C1: answer() returns exactly 43."),
                                reviewer=CHANGES, inspect_review=independent_check)
        self.assertEqual(outcome.status, "parked", outcome.reason)
        self.assertIn("reviewer", self.roles(), "a structurally valid but inadequate claim needs independent judgement")
        self.assertEqual(self.gate_calls, 0)

    def test_builder_cannot_replace_the_writer_handoff_with_an_unsupported_label(self):
        self.fixture("C1: answer() returns exactly 43.")
        outcome = self.run_flow("TESTS:\ntests/test_new.py\n", writer_files={"tests/test_new.py": REGRESSION},
                                builder_files={"README.md": handoff("ORACLE", tests=None)})
        self.assertEqual(outcome.status, "parked", outcome.reason)
        self.assertNotIn("reviewer", self.roles())
        self.assertEqual(self.gate_calls, 0)
        self.assertTrue(any(code and "42 != 43" in output for _, code, output in self.commands))

    def test_legacy_tests_still_need_meaningful_fails_first_and_then_pass(self):
        self.fixture("C1: answer() returns exactly 43.")
        outcome = self.run_flow("TESTS:\ntests/test_new.py\n", writer_files={"tests/test_new.py": REGRESSION},
                                builder_files={"app.py": "def answer(): return 43\n"})
        self.assertEqual(outcome.status, "merged", outcome.reason)
        self.assertEqual(self.roles(), ["test-writer", "builder", "reviewer"])
        runs = [(code, output) for command, code, output in self.commands if "test_new.py" in command]
        self.assertGreaterEqual(len(runs), 2)
        self.assertEqual(runs[0][0], 1)
        self.assertIn("42 != 43", runs[0][1])
        self.assertTrue(any(code == 0 for code, _ in runs[1:]))
        self.assertEqual(self.claude_calls()[1]["env"]["LOOP_LOCKED"], "tests/test_new.py")

    def test_legacy_always_passing_test_is_not_relabelled_existing_implicitly(self):
        self.fixture()
        outcome = self.run_flow("TESTS:\ntests/test_existing.py\n")
        self.assertEqual(outcome.status, "parked", outcome.reason)
        self.assertTrue(set(self.roles()) == {"test-writer"})
        self.assertEqual(self.gate_calls, 0)

    def test_legacy_tests_must_be_committed_before_proof_or_builder(self):
        real_session = flow.session.run
        for staged in (False, True):
            with self.subTest(staged=staged):
                self.fixture("C1: answer() returns exactly 43.")

                def leave_uncommitted_test(*args, **kwargs):
                    result = real_session(*args, **kwargs)
                    if args[0] == "test-writer":
                        Path(args[2], "tests/test_new.py").write_text(REGRESSION)
                        if staged:
                            helpers.run_git(["add", "tests/test_new.py"], args[2])
                    return result

                with mock.patch.object(flow.session, "run", side_effect=leave_uncommitted_test), \
                        mock.patch.object(flow, "post_once", wraps=flow.post_once) as posted:
                    outcome = self.run_flow("TESTS:\ntests/test_new.py\n",
                                            builder_files={"app.py": "def answer(): return 43\n"})
                self.assertEqual(outcome.status, "parked", outcome.reason)
                self.assertTrue(self.roles() and set(self.roles()) == {"test-writer"}, self.roles())
                self.assertFalse(any("test_new.py" in command for command, _, _ in self.commands),
                                 "uncommitted evidence must be refused before fails-first")
                self.assertFalse(any(call.args[1].startswith("TESTS:") for call in posted.call_args_list),
                                 "do not publish a lock baseline that does not contain its test")
                self.assertEqual(self.gate_calls, 0)

    def test_merge_retry_fix_preserves_writer_observations_for_current_candidate_review(self):
        self.fixture()
        helpers.run_git(["switch", "-c", "issue/7"], self.work)
        Path(self.work, "app.py").write_text("def answer(): return 43\n")
        helpers.run_git(["commit", "-qam", "Previously approved candidate"], self.work)
        approved = common.git(["rev-parse", "HEAD"], cwd=self.work)
        helpers.run_git(["push", "origin", "issue/7"], self.work)
        helpers.run_git(["switch", "main"], self.work)
        comments = [{"body": text} for text in (
            "TESTS:\ntests/test_existing.py\n\nCommit: " + self.base + "\n\n"
            + handoff(head=self.base, tests=None) + "\n" + common.MARKER,
            "## Review, round 1\n\nVERDICT: APPROVE\nHEAD: " + approved + "\n\n" + common.MARKER,
            "## Needs you\n\nThe loop refused to merge: Test command timed out.\n\n" + common.MARKER)]
        rules = json.loads(Path(self.scenario_path).read_text())["rules"]
        issue = json.loads(rules[0]["responses"][0]["stdout"])
        issue["comments"] = comments
        rules[0]["responses"][0]["stdout"] = json.dumps(issue)
        rules.append({"match": "pr edit", "responses": [{}]})
        self.scenario(rules)
        attempted = []

        def merge_result(issue, branch, review, project):
            attempted.append(merge.parse_verdict(review)[1])
            if len(attempted) == 1:
                self.assertEqual(self.claude_calls(), [], "the exact approved head should retry merge before starting a session")
                return merge.Result(False, False, "isolated merge test failed", None, "test-command", True)
            return merge.Result(True, False, "merged fixture", "abc")

        def independent_check(prompt, cwd, head):
            self.assertNotIn(head, (self.base, approved), "review the repaired candidate, not an earlier observation")
            check = subprocess.run([sys.executable, "-c", "from app import answer; assert answer() == 44"],
                                   cwd=cwd, capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stderr)

        outcome = self.run_flow("PARK: Unexpected writer restart | This fixture reuses an exact-head approval.",
                                builder_files={"app.py": "def answer(): return 44\n"},
                                replies=["Retry the approved merge."], merge_results=merge_result,
                                inspect_review=independent_check)
        self.assertEqual(outcome.status, "merged", outcome.reason)
        self.assertEqual(self.roles(), ["builder", "reviewer"])
        self.assertEqual(self.gate_calls, 2)
        self.assertEqual(attempted[0], approved)
        self.assertEqual(attempted[1], self.review_heads[0])
        for call in self.claude_calls():
            with self.subTest(role=call["role"]):
                for observation in ("HEAD: " + self.base, CRITERION, EVIDENCE, REASON):
                    self.assertIn(observation, call["prompt"], "recovery must preserve the writer's historical observations")
        self.assertNotIn("--resume", self.claude_calls()[1]["argv"])

    def test_unable_to_verify_preserves_the_existing_park_handoff(self):
        self.fixture()
        outcome = self.run_flow("PARK: The required oracle is unavailable | Supply the approved observation.")
        self.assertEqual(outcome.status, "parked", outcome.reason)
        self.assertEqual(self.roles(), ["test-writer"])
        self.assertEqual(self.gate_calls, 0)

    def test_writer_stop_leaves_outcome_validation_to_flow_without_a_new_file(self):
        self.fixture()
        env = dict(os.environ, LOOP_ROLE="test-writer", LOOP_PROJECT=self.work, LOOP_START=self.base)
        stopped = subprocess.run([sys.executable, str(SOURCE / "kit/hooks/stop.py")], cwd=self.work,
                                 env=env, input=json.dumps({"session_id": "writer-with-existing-evidence"}),
                                 capture_output=True, text=True)
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertNotIn("internal error", stopped.stderr)
        self.assertEqual(stopped.stdout.strip(), "", "Stop must not force a new file or duplicate flow's final validation")
        self.assertFalse(Path(self.work, ".loop/stop-writer-with-existing-evidence").exists())


if __name__ == "__main__":
    unittest.main()
