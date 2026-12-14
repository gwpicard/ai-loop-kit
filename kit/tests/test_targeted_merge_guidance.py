"""Keep the merge policy consistent in the overview and affected role guidance."""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]


class TargetedMergeGuidanceTest(unittest.TestCase):
    def test_guidance_does_not_promise_a_full_suite_at_every_merge(self):
        paths = ('README.md', 'kit/briefs/builder.md', 'kit/briefs/reviewer.md',
                 'kit/briefs/pass-confirm.md', 'docs/DESIGN.md', 'kit/README.md')
        stale = []
        for name in paths:
            text = ' '.join((ROOT / name).read_text().lower().split())
            claims = (
                r'merge runs the full suite once',
                r'merge has already run the full suite',
                r'after a full test run on that exact commit',
                r'full test command passes on the exact commit',
                r'(?:^|[.;])\s*the merge runs the full suite\.',
                r'because the merge runs it\.',
            )
            stale.extend((name, match.group()) for pattern in claims
                         for match in re.finditer(pattern, text))
        self.assertEqual(stale, [],
                         'Describe targeted merge checks, full-suite cadence and the final drain accurately')
