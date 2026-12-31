"""The reference app's operator endpoint, offline: it is a plain function, so no server is needed here.

`tools/gate_chat.py` drives the socket beside it; these cases keep the fast suite honest
about what `/status` promises without starting anything.
"""

from __future__ import annotations

import json
import unittest

from examples.zh.demo_app import app, status
from reflux.server import Request
from tests.fakes import page_nodes


class TestStatus(unittest.TestCase):
    def setUp(self) -> None:
        self.answer = status(Request(method="GET", path="/status"))
        self.body = json.loads(self.answer.body)

    def test_it_answers_json_with_the_pages(self):
        self.assertEqual(self.answer.status, 200)
        self.assertEqual(self.answer.content_type, "application/json")
        self.assertEqual(sorted(self.body["routes"]), ["/", "/about", "/chat", "/chips", "/controls", "/counter", "/demo", "/settings", "/tree"])

    def test_it_reports_the_table_the_counters_and_the_modules(self):
        self.assertIn("/status", self.body["mounts"])
        self.assertIn("/ws", self.body["mounts"])
        self.assertEqual(
            sorted(self.body["stats"]),
            ["issued", "reclaimed", "refused", "resync", "shed"],
        )
        self.assertIsInstance(self.body["devices"], int)
        # Slots are declared where they are used, so the listing only shows ones a page has touched —
        # what is declared here is this app's, not a table anyone maintained by hand. Which names are
        # in it is the case below's business: this one only asks that the key is a list.
        self.assertIsInstance(self.body["slots"], list)

    def test_a_pages_names_arrive_when_that_page_is_drawn(self):
        """`slots` is names in use, not a hand-kept list — and a name is used where its page reads it.

        So this draws the page itself. The earlier shape asserted `messages` straight from the first
        `/status`, which held only while another test module had drawn `/chat` in the same process:
        green in a full run, red when this module ran alone.
        """
        page_nodes(app, "/chat")
        body = json.loads(status(Request(method="GET", path="/status")).body)
        self.assertIn("messages", body["slots"])
        self.assertIn("chat.send", body["slots"])


if __name__ == "__main__":
    unittest.main()