import os, tempfile, unittest
from concurrent.futures import ProcessPoolExecutor
from gate_client import ask, number, send


def one(job):
    folder, i = job
    return ask(folder, 1 + i % 3, 700, i)["allowed"]


class Wallet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "w")

    def tearDown(self):
        self.tmp.cleanup()

    def test_it_remembers_between_calls(self):
        self.assertEqual(ask(self.dir, 1, 3850, 2041)["left"], 6150)
        self.assertEqual(ask(self.dir, 1, 3850, 2041)["reason"], "already-paid")
        self.assertEqual(ask(self.dir, 2, 6150, 9)["reason"], "over-the-cap")
        self.assertEqual(ask(self.dir, 2, 6000, 9)["spent"], 9850)
        self.assertEqual(ask(self.dir, 3, 151, 10)["reason"], "over-budget")
        self.assertEqual(ask(self.dir, 3, 150, 10)["left"], 0)

    def test_limits_cannot_be_moved(self):
        self.assertEqual(send(self.dir, "budget 999999"), "no limits-are-locked")
        self.assertEqual(ask(self.dir, 1, 5000, 1, limits="budget 1\ncap 1\n")["allowed"], True)   # fixed by the first call
        self.assertEqual(ask(self.dir, 9, 1, 2)["reason"], "not-on-the-list")

    def test_a_second_line_cannot_be_smuggled_in(self):
        self.assertEqual(ask(self.dir, 1, 100, "5\npay 1 5000 6")["reason"], "unreadable")
        self.assertEqual(ask(self.dir, 1, 100, 5)["spent"], 100)

    def test_many_callers_at_once(self):
        with ProcessPoolExecutor(16) as pool:
            allowed = sum(pool.map(one, [(self.dir, i) for i in range(200)]))
        self.assertEqual(allowed, 14)                                    # 14 times $7 is $98, and a 15th would be $105
        self.assertEqual(ask(self.dir, 1, 200, 999)["spent"], 10000)

    def test_names_become_numbers(self):
        self.assertEqual(number("2041"), 2041)
        self.assertNotEqual(number("INV-204"), number("inv 204"))
        self.assertTrue(ask(self.dir, 1, 100, number("INV-204"))["allowed"])


if __name__ == "__main__":
    unittest.main()
