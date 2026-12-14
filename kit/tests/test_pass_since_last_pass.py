"""Incremental passes review new loop work; unfinished ranges remain retryable."""
import json
from pathlib import Path
import re
import shlex
from unittest import mock

from kit.tests.fake_claude import FakeClaudeGh
from kit.tests.helpers import finish_pass, make_repo, run_git, write_exe
import common
import loop
import pass_
import pass_worker


NONE = {"reply": "FINDINGS:\nnone\n\nLESSONS:\nnone\n\nGUARDRAILS:\nnone\n\nSIMPLIFY:\nnone"}
SURFACES = ["the command line", "the input parser"]
RANGE_ONLY = (r"(?i)\bonly\s+(?:the\s+)?(?:changes|changed (?:code|files))\b|"
              r"(?i:restrict|limit)[^\n]*(?:review|attack)[^\n]*(?:range|diff)")


class PassSinceLastPassTest(FakeClaudeGh):
    def setUp(self):
        super().setUp()
        self.bodies = []
        patch = mock.patch.object(common, "_run_gh", side_effect=self.github)
        patch.start()
        self.addCleanup(patch.stop)
        # These fake sessions have no children to discover or terminate.
        write_exe(str(Path(self.tmp, "bin", "ps")), "#!PYTHON\n")
        self.claude({"pass": [NONE]})

    def github(self, args, input=None, **kwargs):
        if args[:2] == ["issue", "view"]:
            value = dict(title="Piece " + args[2], body="", comments=[{
                "body": "## Built\n\nBuilt the piece.\n\nDeviations: none\n"}])
        elif args[:2] == ["issue", "list"]:
            value = []
        elif args[:2] == ["pr", "list"]:
            value = ([] if args[-1] == "comments" else
                     [{"number": 9, "url": "https://example.test/pull/9"}])
        elif args[:2] == ["pr", "view"]:
            value = {"body": self.bodies[-1] if self.bodies else ""}
        elif args[:2] == ["pr", "edit"]:
            self.bodies.append(input)
            value = ""
        else:
            raise AssertionError("unexpected GitHub call: %r" % args)
        return 0, json.dumps(value), ""

    def project(self):
        self.work, _ = make_repo(self.tmp, {
            "loop.json": json.dumps({"Test command": "true", "Red-team surfaces": SURFACES}),
            ".gitignore": ".loop/\n",
            "src/keep.py": "value = 1\n", "src/remove.py": "obsolete = True\n"})
        self.root = Path(self.work)
        run_git(["checkout", "-b", "loop/main"], self.work)
        self.previous = self.commit({"old/previous-only.txt": "earlier piece\n"}, "Issue 3")
        self.settings = common.read_settings(self.work)
        self.state = loop.new_state()

    def commit(self, files, subject, branch="loop/main"):
        for name, content in files.items():
            path = self.root / name
            if content is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
        run_git(["add", "-A"], self.work)
        run_git(["commit", "-qm", subject], self.work)
        run_git(["push", "origin", "HEAD:" + branch], self.work)
        return common.git(["rev-parse", "HEAD"], cwd=self.work)

    def review_prompts(self):
        calls = self.claude_calls()
        self.assertEqual(len(calls), 4 + len(SURFACES), calls)
        return [c["prompt"] for c in calls[:2 + len(SURFACES)]]

    def first_pass_prompts(self):
        result, _ = pass_.run_pass(self.work, self.settings, "origin/main", head=self.previous)
        self.assertEqual(result["errors"], [])
        context = ("\n\nLoop branch: loop/main\nTest command: true\nRed-team surfaces: %s\n"
                   "Batch diff: git diff origin/main...HEAD\n" % json.dumps(SURFACES))
        kinds = ["drift", "rubric"] + ["redteam"] * len(SURFACES)
        prompts = self.review_prompts()
        for index, (kind, prompt) in enumerate(zip(kinds, prompts)):
            extra = "\nSurface: %s\n" % SURFACES[index - 2] if index >= 2 else ""
            self.assertEqual(prompt, pass_.flow.brief("pass-" + kind) + context + extra)
            self.assertNotRegex(prompt, RANGE_ONLY)
            self.assertNotIn("old/previous-only.txt", prompt)

    def drain(self):
        # Keep drain, pass, saved report, history and the Test command real;
        # replace only the background worker and unrelated summary generation.
        with mock.patch.object(loop, "start_pass", side_effect=finish_pass), \
                mock.patch.object(loop, "summary", return_value=""):
            loop.drain(self.work, self.settings, self.state)
        return json.loads((self.root / ".loop/pass.json").read_text(encoding="utf-8"))

    def mark_drains(self):
        self.marker = self.root.parent / "drain-runs"
        self.settings["Test command"] = "printf 'drain\\n' >> " + shlex.quote(str(self.marker))

    def test_later_review_prompts_limit_the_range_and_list_its_files(self):
        layouts = [
            {"src/keep.py": "value = 2\n", "src/new.py": "added = True\n",
             "src/remove.py": None},
            {"docs/new note.md": "another layout\n", "src/remove.py": None,
             "src/keep.py": "value = 3\n", "nested/added.py": "added = True\n"},
        ]
        for files in layouts:
            with self.subTest(files=list(files)):
                self.project()
                self.claude({"pass": [NONE]})
                self.first_pass_prompts()
                head = self.commit(files, "Issue 4")
                self.claude({"pass": [NONE]})
                result, _ = pass_.run_pass(self.work, self.settings, self.previous, head=head)
                self.assertEqual(result["errors"], [])
                for index, prompt in enumerate(self.review_prompts()):
                    with self.subTest(session=index):
                        self.assertIn("git diff %s...HEAD" % self.previous, prompt)
                        self.assertNotIn("git diff origin/main...HEAD", prompt)
                        self.assertNotIn("old/previous-only.txt", prompt)
                        for name in files:
                            self.assertIn(name, prompt, "the range's changed files must be listed")
                        self.assertRegex(prompt, RANGE_ONLY,
                                         "the review must explicitly cover only this range's changes")

    def test_later_report_names_the_range_and_only_the_issues_it_covers(self):
        self.project()
        self.commit({"src/keep.py": "value = 2\n"}, "Issue 4")
        head = self.commit({"nested/added.py": "added = True\n"}, "Issue 5")
        saved = pass_worker.result(self.work, self.settings, head, self.previous)
        text = saved["text"]
        self.assertIn(head, text)
        self.assertIn("Piece 4", text)
        self.assertIn("Piece 5", text)
        self.assertNotIn("Piece 3", text)
        self.assertIn(self.previous[:7], text, "the report must name the preceding pass's head")
        self.assertRegex(text, r"(?i)since[^\n]*" + re.escape(self.previous[:7]))

    def test_only_a_new_issue_merge_invalidates_the_last_completed_report(self):
        for change in ("issue", "default branch"):
            with self.subTest(change=change):
                self.project()
                self.mark_drains()
                saved = self.drain()
                self.assertEqual(saved["head"], self.previous)
                self.assertIn(saved["text"], self.bodies[-1])
                self.claude({"pass": [NONE]})
                if change == "issue":
                    head = self.commit({"src/keep.py": "value = 2\n"}, "Issue 4")
                else:
                    run_git(["checkout", "main"], self.work)
                    # The upstream subject must not masquerade as loop work.
                    self.commit({"default.txt": "upstream change\n"}, "Issue 8", branch="main")
                    run_git(["checkout", "loop/main"], self.work)
                    run_git(["merge", "--no-edit", "origin/main"], self.work)
                    run_git(["push", "origin", "loop/main"], self.work)
                    head = common.git(["rev-parse", "HEAD"], cwd=self.work)
                self.assertNotEqual(head, self.previous)
                latest = self.drain()
                self.assertEqual(self.marker.read_text().splitlines(), ["drain", "drain"],
                                 "each final drain must still run the Test command")
                if change == "issue":
                    self.assertEqual(latest["head"], head)
                    for prompt in self.review_prompts():
                        self.assertIn("git diff %s...HEAD" % self.previous, prompt)
                else:
                    self.assertEqual(self.claude_calls(), [],
                                     "a default-branch merge must keep the previous pass")
                    self.assertEqual(latest, saved)
                    self.assertIn(saved["text"], self.bodies[-1])
                    # The next real loop piece invalidates that completed
                    # range, but the upstream issue subject is not its work.
                    head = self.commit({"src/keep.py": "value = 2\n"}, "Issue 4")
                    latest = self.drain()
                    self.assertEqual(latest["head"], head)
                    self.assertIn(head, latest["text"])
                    self.assertIn(self.previous[:7], latest["text"])
                    self.assertIn("Piece 4", latest["text"])
                    self.assertNotIn("Piece 3", latest["text"])
                    self.assertNotIn("Piece 8", latest["text"],
                                     "upstream issue subjects are not newly merged loop pieces")
                    for prompt in self.review_prompts():
                        self.assertIn("git diff %s...HEAD" % self.previous, prompt)
                    self.assertEqual(self.marker.read_text().splitlines(), ["drain"] * 3)

    def test_session_errors_retry_the_unfinished_range_until_it_completes(self):
        self.project()
        self.mark_drains()
        completed = self.drain()
        self.assertEqual(completed["head"], self.previous)
        head = self.commit({"src/keep.py": "value = 2\n"}, "Issue 4")
        self.claude({"pass": [{"error": "drift session failed"}, NONE]})
        failed = self.drain()
        attempted = self.review_prompts()
        self.assertIn("drift session", failed["text"])
        self.assertIn(head, failed["text"], "the failed report identifies the actual attempted head")
        self.assertEqual(failed["head"], self.previous,
                         "a failed pass must not advance the completed-range boundary")
        self.claude({"pass": [NONE]})
        retried = self.drain()
        self.assertEqual(self.review_prompts(), attempted,
                         "without new work, recovery retries the same unfinished review range")
        self.assertEqual(retried["head"], head)
        self.assertNotIn("drift session failed", retried["text"])
        self.assertIn(retried["text"], self.bodies[-1])
        self.claude({"pass": [NONE]})
        reused = self.drain()
        self.assertEqual(self.claude_calls(), [], "only the completed result may be reused")
        self.assertEqual(reused, retried)
        self.assertIn(retried["text"], self.bodies[-1])
        self.assertEqual(self.marker.read_text().splitlines(), ["drain"] * 4,
                         "success, failed review, recovery and reuse all retain the full drain")
