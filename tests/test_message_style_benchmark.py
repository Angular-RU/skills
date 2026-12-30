import unittest

from evals.message_style import CASES, evaluate


class MessageStyleBenchmarkTests(unittest.TestCase):
    def test_failed_first_response_is_retried_in_same_session(self):
        def complete(messages):
            return "Проверь \u00abфильтр\u00bb" if len(messages) == 2 else 'Проверь "фильтр"'
        records = evaluate(complete, "Synthetic skill")
        self.assertEqual(len(records), len(CASES))
        for row in records:
            self.assertEqual(row["status"], "PASS")
            self.assertEqual(len(row["attempts"]), 2)
            self.assertTrue(row["attempts"][0]["issues"])
            self.assertEqual(row["attempts"][-1]["issues"], [])

    def test_never_passes_a_persistent_violation(self):
        records = evaluate(lambda _: "\u00abфильтр\u00bb", "Synthetic skill", repeats=2)
        self.assertEqual(len(records), 2 * len(CASES))
        self.assertTrue(all(row["status"] == "FAIL" and len(row["attempts"]) == 3 for row in records))


if __name__ == "__main__":
    unittest.main()
