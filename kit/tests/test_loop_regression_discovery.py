"""Discover each loop scenario once, including the subprocess polling variant."""
import unittest


# Keep the ordinary suite's distinct scenarios when separating fixtures from tests.
EXPECTED = {
    "test_loop": """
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
    """.split(),
    "test_loop_failed_crash_comment": [
        "FailedCrashComment.test_loop_ends_and_issue_is_not_stranded",
    ],
    "test_loop_board_failure_after_claim": [
        "BoardFailureAfterClaim.test_issue_is_built_after_a_failed_board_write",
    ],
    "test_loop_failed_crash_comment_polling": [
        "FailedCrashCommentWithPolling.test_loop_ends_and_issue_is_not_stranded",
    ],
}


def identities(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from identities(test)
        else:
            yield test.id()


class LoopRegressionDiscoveryTest(unittest.TestCase):
    def test_only_intended_scenarios_are_discovered_in_each_module(self):
        # Inspect discovery without executing the suites or creating their repositories.
        for name, scenarios in EXPECTED.items():
            with self.subTest(module=name):
                module = "kit.tests." + name
                suite = unittest.TestLoader().loadTestsFromName(module)
                actual = list(identities(suite))
                expected = [module + "." + scenario for scenario in scenarios]
                self.assertCountEqual(actual, expected,
                                      "%s: discovered %d invocations, expected %d"
                                      % (name, len(actual), len(expected)))


if __name__ == "__main__":
    unittest.main()
