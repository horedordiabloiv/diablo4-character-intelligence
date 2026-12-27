"""Disposable branch protection probe. Do not merge."""

import unittest


class BranchProtectionTest(unittest.TestCase):
    def test_intentional_failure(self):
        self.fail("Intentional failure to verify required status check enforcement")
