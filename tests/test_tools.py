"""Run from the repository root: python -m unittest discover tests"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tools  # noqa: E402
from tools import knowledge, network  # noqa: E402

tools.load_all()


class Spreadsheets(unittest.TestCase):
    def test_finds_computer_by_name(self):
        self.assertIn("10.0.5.14", tools.run("search_ip_spreadsheet", {"term": "fin-pc03"}))

    def test_complete_ip_matches_exactly(self):
        result = tools.run("search_ip_spreadsheet", {"term": "10.0.5.1"})
        self.assertIn("1 result(s)", result)
        self.assertIn("GW-CORE", result)

    def test_partial_ip_lists_the_range(self):
        self.assertIn("10 result(s)", tools.run("search_ip_spreadsheet", {"term": "10.0.5."}))

    def test_free_ips_skip_used_ones(self):
        result = tools.run("list_free_ips", {"network": "10.0.5", "amount": "3"})
        self.assertIn("10.0.5.2, 10.0.5.3, 10.0.5.4.", result)

    def test_invalid_range(self):
        self.assertIn("Invalid range", tools.run("list_free_ips", {"network": "abc"}))


class Knowledge(unittest.TestCase):
    def test_returns_the_whole_issue(self):
        excerpt = knowledge.search("printer offline, stuck in the queue", limit=1)[0][1]
        self.assertIn("Printer does not print", excerpt["title"])
        self.assertIn("### Solution", excerpt["text"])

    def test_template_is_ignored(self):
        self.assertFalse(any("_TEMPLATE" in e["file"] for _, e in knowledge.search("issue title symptom", 50)))

    def test_saves_and_finds_a_note(self):
        with tempfile.TemporaryDirectory() as folder:
            original = knowledge.FOLDER, knowledge.LEARNED_FILE
            knowledge.FOLDER, knowledge.LEARNED_FILE = folder, os.path.join(folder, "learned.md")
            try:
                tools.run("save_knowledge", {"subject": "HR printer", "information": "Toner TN-3472"})
                self.assertIn("TN-3472", tools.run("search_knowledge", {"question": "toner"}))
            finally:
                knowledge.FOLDER, knowledge.LEARNED_FILE = original

    def test_refuses_passwords(self):
        self.assertIn("Not saved", tools.run("save_knowledge", {"subject": "x", "information": "the password is 123"}))
        with self.assertRaises(ValueError):
            knowledge.save("Wi-Fi password", "123")


class Safety(unittest.TestCase):
    def test_ping_refuses_options_and_commands(self):
        for host in ("-t 1.1.1.1", "1.1.1.1 & dir", "", "a;b"):
            self.assertIn("Invalid host", network.ping(host))

    def test_unknown_tool_and_parameters(self):
        self.assertIn("does not exist", tools.run("missing", {}))
        self.assertIn("result(s)", tools.run("search_ip_spreadsheet", {"term": "HR", "invented": 1}))

    def test_grouping_uses_a_fixed_list(self):
        self.assertIn("Invalid criterion", tools.run("count_computers_ocs", {"group_by": "1; DROP TABLE x"}))

    def test_ocs_off(self):
        self.assertIn("not configured", tools.run("search_computer_ocs", {"term": "x"}))


if __name__ == "__main__":
    unittest.main()
