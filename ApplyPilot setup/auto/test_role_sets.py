"""Role sets (auto/role_sets.py): round-robin search order, the weighted apply mix, and rewriting searches.yaml."""
import unittest

import role_sets as rs

SETS = [{"name": "Backend", "priority": 1, "queries": ["Software Engineer", "Backend Engineer", "Java Developer"]},
        {"name": "Full stack", "priority": 2, "queries": ["Full Stack Engineer", "software engineer"]},
        {"name": "AI", "priority": 3, "queries": ["AI Engineer"]}]


class RoundRobin(unittest.TestCase):
    def test_one_query_from_each_set_in_turn(self):
        self.assertEqual(rs.round_robin(SETS), [("Software Engineer", 1), ("Full Stack Engineer", 2), ("AI Engineer", 3),
                                                ("Backend Engineer", 1), ("Java Developer", 1)])  # duplicate dropped

    def test_queries_block(self):
        block = rs.queries_block(SETS)
        self.assertTrue(block.startswith("queries:"))
        self.assertIn('  - {query: "AI Engineer", tier: 3}', block)


class Interleave(unittest.TestCase):
    def test_three_two_one(self):
        a, b, c = list("aaaaaa"), list("bbbb"), list("cc")
        self.assertEqual("".join(rs.interleave([a, b, c], [3, 2, 1])), "aaabbcaaabbc")

    def test_a_list_that_runs_out_drops_out(self):
        self.assertEqual("".join(rs.interleave([list("a"), list("bbbbb"), []], [3, 2, 1])), "abbbbb")

    def test_missing_weights_count_as_one(self):
        self.assertEqual(rs.interleave([[1, 2], [3, 4]], [2]), [1, 2, 3, 4])


class ReplaceQueries(unittest.TestCase):
    def test_only_the_queries_block_changes(self):
        text = "# head\nqueries:\n  - {query: \"old\", tier: 1}\n\nlocations:\n  - {location: \"Remote\"}\n"
        out = rs.replace_queries(text, "queries:\n  - {query: \"new\", tier: 1}\n")
        self.assertIn("new", out)
        self.assertNotIn("old", out)
        self.assertTrue(out.startswith("# head\n"))
        self.assertIn("locations:\n  - {location: \"Remote\"}", out)


if __name__ == "__main__":
    unittest.main()
