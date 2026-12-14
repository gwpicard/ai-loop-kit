# Contributing

AI Loop Kit is built with itself, so the way to change it is the way the kit
asks its users to work.

## Changes go through shaped issues

A change to `kit/` starts as an issue. Describe the evidence first: a failure
in a real run, friction in real use, or a gap between what the kit does and the
walk-away goal. Shape the issue with acceptance criteria and dependencies (the
shape skill does this), and let the loop build it. Hand edits to `kit/` are the
exception, for a loop that cannot start. Read `docs/DESIGN.md` before you
propose a change, and `AGENTS.md` for the standing rules.

A change that makes code, text or a check redundant removes it in the same
pull request. The kit should stay small enough to read in one sitting.

## Run the checks

During development, select the affected modules from the repository root:

    python3 kit/tests/run.py kit/tests/test_loop.py

In a loop build, run the released plugin's `bin/loop check` to select the
locked and changed tests and their importers. Keep the full suite for the
integration and release checks:

    tests/run-all.sh

This runs the kit's tests in parallel (`python3 kit/tests/run.py`) and then
the house rules (`sh tests/house-rules.sh`). Both must pass.
The tests use a fake `gh` and a fake `claude`, so they need no network and no
account.

Reuse fixture classes or functions without test methods. `unittest` discovers
imported test classes even under private aliases, and also discovers inherited
test methods in subclasses. Give deliberate environment variants explicit
test methods that call shared assertions. `python3 kit/tests/run.py --help`
describes the runner and fixture conventions.

## Compare a workflow change

Keep the released runner separate from the candidate it builds. In the issue
or pull request, record the runner and fixture commits, approved contract,
oracle, role models and effort, settings, tools, permissions and resource
limits. Preserve those inputs while comparing one change. Do not upgrade a
running batch's runner.

Start with existing fixtures and a small record, rather than a new benchmark
framework. Choose applicable cases for ordinary behaviour, already-satisfied
or prose-only work, shared or subprocess effects, and interrupted recovery.
For example, this existing recovery case mocks the agent work:

    PYTHONPATH=kit/scripts python3 -m unittest -v \
      kit.tests.test_loop_failed_crash_comment.FailedCrashComment.test_loop_ends_and_issue_is_not_stranded

Run the same case in separate baseline and candidate checkouts. Verify that
the imported implementation comes from the intended checkout. Record the
command, actual outcome and applicable invariants. Discovery changes need
test identities and distinct scenarios as well as invocation counts.

For orchestration, trace actual commands and state transitions; fake agents
establish wiring. For judgement, agree a bounded model-trial budget first,
then compare matching tasks, refs, model/effort, tools and budgets. Inspect
actual artefacts and known defects independently. Record misses, unsupported
findings, interventions, sessions, repeated checks, elapsed time and reported
usage. Unknown observations stay unknown; a small trial does not establish
a rare-failure rate or universal model quality.

Each accepted replacement removes the displaced instructions, code and
obsolete checks in the same change. Explain temporary compatibility and its
removal condition. Reuse adequate tests and add meaningful missing coverage.
Apply targeted checks during development and existing broader checks at their
established boundaries. Exercise a candidate runner in an isolated project
before proposing its promotion; final merge and release remain human decisions.

## House rules

- Write British spelling, with no em or en dashes and paragraphs under about
  100 words. Claim only what the code or a test shows.
- Never put an issue or pull request number in a tracked file.
- Never add a model co-author line or a session link to a commit or pull
  request. In a fresh clone, run `git config core.hooksPath .githooks` once;
  the hook strips them.
- Never push to `main` and never force-push. Open a pull request with base
  `main`.
- Never put a secret in a tracked file.
- Write public text (pull request descriptions, documentation, release notes)
  in line with the guides in `.agents/maintainer-skills/`.

`tests/house-rules.sh` checks the mechanical ones over every tracked file.

## The CI workflow name

The workflow file `.github/workflows/v1-checks.yml` keeps its old name on
purpose. Renaming it changes the name of the required status check on GitHub,
so the maintainer decides when to do it.

## Reporting a vulnerability

See `SECURITY.md`.
