import os
import unittest


class ScaffoldTest(unittest.TestCase):
    def test_contract_present(self):
        root = os.path.join(os.path.dirname(__file__), "..")
        self.assertTrue(os.path.exists(os.path.join(root, "CONTRACT.md")))


if __name__ == "__main__":
    unittest.main()
