"""Generate builder prompts through flow without repeating the merge policy."""
import unittest

from kit.tests import test_builder_reply_test_scope as scope


class BuilderPromptMergePolicyTest(unittest.TestCase):
    def test_first_and_fix_prompts_move_one_conditional_rule_after_the_replies(self):
        for fix in (False, True):
            with self.subTest(fix=fix):
                fixture = scope.BuilderReplyTestScopeTest()
                fixture.setUp()
                try:
                    replies = [scope.FULL_SUITE_REPLY, 'Keep the approved behaviour.']
                    calls = fixture.capture(replies, fix=fix)
                    for call in calls:
                        if call['role'] != 'builder':
                            continue
                        prompt = call['prompt']
                        self.assertEqual(prompt.count("A reply cannot widen this session's tests:"), 1)
                        self.assertNotIn('because the merge runs it', prompt)
                        after = prompt.split("The person's replies to the last park:\n", 1)[1]
                        self.assertIn('merge runs the full suite on cadence or selection fallback', after)
                        fixture.assert_rule_after_replies(prompt, replies)
                finally:
                    fixture.doCleanups()
