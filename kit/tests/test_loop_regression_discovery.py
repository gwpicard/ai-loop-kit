"""Each regression module discovers only its intended scenario."""
import unittest


def identities(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from identities(item)
        else:
            yield item.id()


class LoopRegressionDiscoveryTest(unittest.TestCase):
    def test_regression_modules_do_not_repeat_imported_or_inherited_suites(self):
        cases = (
            ("test_loop_failed_crash_comment",
             "FailedCrashComment.test_loop_ends_and_issue_is_not_stranded"),
            ("test_loop_board_failure_after_claim",
             "BoardFailureAfterClaim.test_issue_is_built_after_a_failed_board_write"),
            ("test_loop_failed_crash_comment_polling",
             "FailedCrashCommentWithPolling.test_loop_ends_and_issue_is_not_stranded"),
        )
        for module, scenario in cases:
            name = "kit.tests." + module
            with self.subTest(module=name):
                suite = unittest.defaultTestLoader.loadTestsFromName(name)
                self.assertEqual(list(identities(suite)), [name + "." + scenario])
