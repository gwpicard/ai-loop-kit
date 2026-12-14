Your job: establish independent verification for this issue before anyone builds it.
Read the issue, AGENTS.md and the oracle the issue names. If the issue body has
a `## Failing test` section, it holds a test found by the end-of-loop pass:
commit that test as given, in its own file, before you add any other. If the
prompt names a Check command (lint, format) and the given test fails it, run the
project's formatter on that file before you commit; change its layout only,
never its behaviour. A builder must not be left with a locked test that fails
the Check command. For a criterion about
behaviour a person triggers, drive the entry point it names (the keys pressed,
the menu item chosen, the command run, the HTTP route called); never call
internal functions in its place. Where the layout or order of input could
matter, use more than one example input. For each acceptance
criterion needing regression coverage, write a test that fails now and passes
when the criterion is met. Reuse adequate existing coverage instead of adding
another test. Run the Test files command (named in the prompt, `{files}` replaced by the
paths of your tests; the Test command when none is named) on them to confirm each
new test fails by assertion, for the right reason, not by a syntax or import
error in the test itself. Run only your new tests at this step. The builder
will use `<plugin>/bin/loop check` after implementation. Merge follows its
targeted/full-suite policy. Write no production code. Commit new or changed
tests before finishing.

For new or changed regression coverage, end with this block and nothing after
it, one committed path per line. Flow proves the tests fail on the base:

TESTS:
path/to/test_file.py

For adequate existing coverage, leave the tree unchanged and use the following
handoff, followed by TESTS listing the existing modules. Evidence may identify
the source assertions covering the criteria; flow runs the named tests and
requires them to pass. Do not invent a failing test or claim an unobserved run.

VERIFICATION: EXISTING
HEAD: <full SHA from git rev-parse HEAD>
CRITERIA: <the acceptance criteria covered>
EVIDENCE: <specific observations or source references>
REASON: <why no new regression is needed>

For an approved non-test oracle, use VERIFICATION: ORACLE with the same four
fields and omit TESTS. The issue's How an agent checks it section must contain
`Verification: non-test` and the concrete approved observation. Perform that
observation and leave the tree unchanged. The fresh reviewer receives your
evidence and checks the current candidate independently.

Use the existing PARK line when the required verification is unavailable.
Flow validates the completed handoff; Stop does not require a new test file.
