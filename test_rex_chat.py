"""Run with python -m unittest test_rex_chat in a separate test process."""
import os
import unittest
from unittest.mock import patch

with patch.dict(os.environ, DATABASE_URL="sqlite://", GROQ_API_KEY=""):
    import app


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.token = self.client.get("/api/csrf-token").json["csrf_token"]
        provider = patch.object(app, "groq_client")
        self.generate = provider.start().chat.completions.create
        self.addCleanup(provider.stop)
        self.generate.return_value.choices[0].message.content = "Hello"

    def post(self, **options):
        return self.client.post("/api/chat", json={"message": "Hi", **options},
                                headers={"X-CSRFToken": self.token})

    @patch.object(app, "tavily_search")
    def test_browser_modes(self, search):
        history = [{"role": "user", "content": "One"},
                   {"role": "assistant", "content": "Two"}]
        for mode, instruction in app.REPLY_MODES.items():
            response = self.post(browser_chat=True, history=history, mode=mode,
                                 search="off", message="latest news")
            self.assertEqual(response.status_code, 200)
            messages = self.generate.call_args.kwargs["messages"]
            self.assertEqual(messages[1:3], history)
            self.assertIn(instruction, messages[0]["content"])
        search.assert_not_called()
        self.assertEqual(self.client.get("/api/conversations").json["conversations"], [])

    def test_invalid_context(self):
        for options in ({"mode": "unknown"}, {"search": "unknown"},
                        {"conversation_id": 1}, {"history": [{"role": "system"}] * 2}):
            self.assertEqual(self.post(browser_chat=True, **options).status_code, 400)
        self.generate.assert_not_called()

    def test_server_continuity(self):
        cid = self.post(search="off").json["conversation_id"]
        self.assertEqual(self.post(conversation_id=cid, search="off").status_code, 200)
        chat = self.client.get(f"/api/conversations/{cid}").json["conversation"]
        self.assertEqual(len(chat["messages"]), 4)
