# Loop regression discovery evidence

Observed on 14 December 2026. Discovery used `kit.tests.run.jobs`, which
loads the modules through `unittest` without executing their tests. The
before snapshot came from the session's starting tree, including the locked
discovery assertion. The after snapshot came from the fixture refactor.

## Invocations and scenarios

| Module under `kit/tests/` | Before invocations | After invocations | Intended coverage |
| --- | ---: | ---: | --- |
| `test_loop.py` | 49 | 49 | 49 ordinary test methods |
| `test_loop_failed_crash_comment.py` | 71 | 1 | Crash-comment failure |
| `test_loop_board_failure_after_claim.py` | 71 | 1 | Board failure after claim |
| `test_loop_failed_crash_comment_polling.py` | 72 | 1 | Crash-comment failure with subprocess polling |
| Total | 263 | 52 | 51 scenarios and one deliberate environment variant |

The regression modules alone fall from 214 invocations to three. The 211
surplus invocations comprise 210 repeated ordinary methods and one repeated
crash-comment scenario, discovered through imported or inherited test classes.
Counts here describe test methods, not individual `subTest` cases.
The refactor preserves their bodies and all existing assertion conditions.

The four edited existing test modules preserve existing scenarios during a
fixture refactor. They therefore pass when non-test changes are reverted:
the refactor lives in the test modules and does not change production
behaviour. The locked `kit/tests/test_loop_regression_discovery.py`
assertion supplies the fails-first check against duplicate discovery.

## Discovery identities

Prefix each entry below with `kit.tests.test_loop.` for the ordinary
suite's full identities, identical before and after. Let `L` be the 35
method names belonging to `LoopTest` in this list.

```text
GitTest.test_a_pass_that_raises_does_not_block_the_pull_request
GitTest.test_a_pass_with_errors_is_retried_at_the_next_drain
GitTest.test_an_old_pass_file_ignores_rounds_and_keeps_its_report
GitTest.test_conflict_is_shown_and_parks_nothing
GitTest.test_default_branch_ahead_is_merged_into_the_loop_branch
GitTest.test_drain_creates_the_pull_request_once_then_refreshes
GitTest.test_drain_runs_the_pass_only_after_new_merges_and_reports_in_the_body
GitTest.test_loop_exit_cleans_up_and_names_what_is_left
GitTest.test_no_pass_when_the_tests_fail
LoopTest.test_a_failing_clean_up_is_logged_and_leaves_no_lock
LoopTest.test_a_live_loop_of_kit_2_0_0_in_lite_refuses
LoopTest.test_a_needs_you_comment_without_the_loop_marker_is_no_park
LoopTest.test_a_path_named_only_in_the_recommendation_is_not_granted
LoopTest.test_a_path_the_stops_list_covers_is_never_granted
LoopTest.test_a_reply_that_does_not_clearly_agree_adds_nothing
LoopTest.test_a_yes_grants_every_test_path_except_protected_paths
LoopTest.test_a_yes_grants_test_paths_whatever_the_permission_verb
LoopTest.test_a_yes_to_a_park_about_one_test_path_adds_that_path_to_the_issue
LoopTest.test_any_exception_in_a_cycle_is_one_line_and_the_loop_goes_on
LoopTest.test_board_body_renders_every_section
LoopTest.test_board_is_not_rewritten_when_unchanged
LoopTest.test_board_sections_come_from_the_issue_list
LoopTest.test_build_swaps_ready_for_building
LoopTest.test_command_allows_unknown_runtime_files_before_reading_settings
LoopTest.test_command_refuses_legacy_layouts_before_reading_json_or_checking_codex
LoopTest.test_crash_is_retried_once_then_succeeds
LoopTest.test_dead_pid_lock_is_taken_over
LoopTest.test_disk_full_waits_without_spending_a_crash_attempt
LoopTest.test_every_comment_the_loop_posts_carries_the_marker
LoopTest.test_failed_result_counts_as_a_crash
LoopTest.test_github_trouble_is_not_a_crash_and_building_is_restored
LoopTest.test_idle_exit_says_why
LoopTest.test_live_pid_refuses
LoopTest.test_missing_factory_prints_refused_and_continues
LoopTest.test_no_reply_or_a_stranger_leaves_it_parked
LoopTest.test_only_a_park_naming_test_paths_and_asking_to_change_them_counts
LoopTest.test_picks_lowest_buildable_skipping_the_rest
LoopTest.test_reply_requeues_a_parked_issue_and_reaches_the_build
LoopTest.test_second_crash_parks
LoopTest.test_stale_stop_file_is_removed_at_start
LoopTest.test_stop_file_exits
LoopTest.test_the_loops_own_comment_or_a_stranger_never_grants_a_path
LoopTest.test_the_path_joins_an_existing_paths_section
LoopTest.test_unknown_settings_are_refused_before_the_loop_starts
StartCheckTest.test_a_missing_factory_issue_refuses_at_start
StartCheckTest.test_a_missing_label_refuses_at_start
StartCheckTest.test_a_missing_loop_branch_refuses_at_start
StartCheckTest.test_a_set_up_project_starts
StartCheckTest.test_no_remote_refuses_at_start
```

These aliases specify the regression identities without repeating the
ordinary method names:

| Alias | Full class identity |
| --- | --- |
| `O` | `kit.tests.test_loop.LoopTest` |
| `F` | `kit.tests.test_loop_failed_crash_comment.FailedCrashComment` |
| `B` | `kit.tests.test_loop_board_failure_after_claim.BoardFailureAfterClaim` |
| `P` | `kit.tests.test_loop_failed_crash_comment_polling.FailedCrashCommentWithPolling` |

For a class alias `C`, `C.L` means each full identity `C.method` for
`method` in `L`. Let `r` mean
`test_loop_ends_and_issue_is_not_stranded` and `b` mean
`test_issue_is_built_after_a_failed_board_write`. Each identity in the
following sets occurs once in that module's discovery.

| Module | Before identities | After identities |
| --- | --- | --- |
| Failed crash comment | `O.L + F.L + F.r` | `F.r` |
| Board failure after claim | `O.L + B.L + B.b` | `B.b` |
| Failed crash comment with polling | `F.L + F.r + P.L + P.r` | `P.r` |

The locked `kit/tests/test_loop_regression_discovery.py` assertion compares
complete identity multisets. It failed on all three original regression
modules. It also names all 49 ordinary identities, so moving fixture setup
cannot silently remove an ordinary scenario. Discovery and runner failure
handling remain unchanged; no loader filter hides inherited tests or failures.

## Targeted execution and timing

The supported command, run before and after, was:

```sh
python3 kit/tests/run.py kit/tests/test_loop.py kit/tests/test_loop_failed_crash_comment.py kit/tests/test_loop_board_failure_after_claim.py kit/tests/test_loop_failed_crash_comment_polling.py
```

Both runs passed. The runner reported 263 tests in 30.6 seconds before and
52 tests in 15.4 seconds after. This was macOS on arm64, Python 3.9.6, with
10 logical CPUs and `LOOP_TEST_WORKERS=10`. The available jobs permitted
10 workers before and eight after. Nearby one-minute load observations were
3.45 before and 6.40 after; the machine was not isolated from other work.
These are observations from two runs, not a fixed speed-up claim.

## Controlled reversals

Reversals ran only in a scratch copy under the build's `TMPDIR`, using
`python3 kit/tests/run.py` with the affected file arguments. No reversal
was applied to the implementation tree. Each scratch reversal was restored.

| Retained regression | Reversal | Observed result |
| --- | --- | --- |
| Crash-comment failure | Remove the `GitHubError` handler around the first crash comment in production `loop.build_attempts` | The single retained test hangs in shutdown waiting for a simulated build that never finishes. |
| Crash-comment failure with polling | Same production reversal | The single retained polling test hangs in the same shutdown path. |
| Board failure after claim | Remove the board-write exception handler in the existing `Base.start_build` fixture | The retained test fails: built issue numbers are `[]`, expected `[2]`. |
| Polling environment variant | Count every sleep in the shared crash assertion, including injected 0.01-second subprocess polling | The polling test fails with its existing stranded-build assertion. |

The initial production reversal required stopping both hung test processes
after capturing their stacks. A repeat used the existing runner with a
scratch-only five-second `JOB_TIMEOUT`: it reported both modules hung,
captured their stacks and killed their process groups, exiting non-zero in
6.0 seconds. The board and polling-filter reversals failed with assertions
in 0.5 and 0.4 seconds respectively.

The crash watchdog counts waits of at least one second, whereas the current
shutdown loop waits for 0.2 seconds. Detection of this production reversal is
therefore verified through the runner's timeout, not a prompt assertion.
The board reproducer verifies the historical failure in the fixture, which
replaces `loop.start_builds`; the original synchronous production
`build_once` no longer exists. Coverage of the current production worker
startup against board failure remains unverified by this retained test.
Native Linux execution and the full integration/release suite were not run
in this builder slice.

## Fixture and guidance changes

`LoopFixture` contains setup without test methods. The ordinary suite and
all three regression modules reuse it. A function shares crash assertions,
and the polling class declares its own test method. The regression modules no
longer import test-bearing base classes or the unused repository-template
module hooks. The ordinary Git tests still use those hooks.

`CONTRIBUTING.md` and the runner's help describe targeted development
checks and fixture reuse. The contributing guide no longer gives a fixed
suite duration or directs every development step to run the full suite.
