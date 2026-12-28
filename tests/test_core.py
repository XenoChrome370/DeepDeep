"""Offline tests for DeepDeep's core services and web API (no model needed)."""

from __future__ import annotations

import io
import json
import tempfile
import time
import unittest
from pathlib import Path

from application import ConversationService, read_attachments
from config import DB_PATH, INDEX_PATH, MODEL_ID
from gui import create_app
from memory import SQLiteMemory
from rag import LocalRAG
from websearch import _BingParser, _TextParser


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.memory = SQLiteMemory(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.memory.close()
        self.tmp.cleanup()

    def test_conversation_lifecycle_and_auto_title(self):
        cid = self.memory.create_conversation("u1")
        self.assertTrue(self.memory.conversation_belongs_to_user("u1", cid))
        self.assertFalse(self.memory.conversation_belongs_to_user("u2", cid))
        self.memory.add_message("u1", cid, "user", "Intro to C++")
        self.memory.add_message("u1", cid, "assistant", "C++ is…")
        conv = self.memory.list_conversations("u1")[0]
        self.assertEqual(conv["title"], "Intro to C++")
        self.assertEqual(len(self.memory.conversation_messages(cid)), 2)

        self.memory.rename_conversation("u1", cid, "My manual title")
        self.memory.add_message("u1", cid, "user", "something else")
        self.assertEqual(self.memory.list_conversations("u1")[0]["title"], "My manual title")

        self.memory.clear_history("u1", cid)
        self.assertEqual(self.memory.conversation_messages(cid), [])
        self.assertEqual(self.memory.list_conversations("u1")[0]["title"], "New conversation")

        self.memory.delete_conversation("u1", cid)
        self.assertEqual(self.memory.list_conversations("u1"), [])

    def test_facts_round_trip(self):
        self.memory.set_fact("u1", "favorite editor", "Neovim")
        self.assertEqual(self.memory.facts("u1"), {"favorite editor": "Neovim"})


class RagTests(unittest.TestCase):
    def test_add_and_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / "index.json"
            rag = LocalRAG(index)
            rag.add_text("Photosynthesis converts light energy into chemical energy in plants.", "bio")
            rag.add_text("Docker packages applications into containers with dependencies.", "docker")
            hits = rag.search("containers docker image")
            self.assertTrue(hits)
            self.assertEqual(hits[0]["source"], "docker")
            self.assertEqual(LocalRAG(index).sources(), ["bio", "docker"])


class ParserTests(unittest.TestCase):
    def test_bing_parser_extracts_results(self):
        html = (
            '<ol><li class="b_algo"><h2><a href="https://example.com/a">Title A</a></h2>'
            '<p>First snippet.</p></li>'
            '<li class="b_algo"><h2><a href="https://example.com/b">Title B</a></h2>'
            '<div class="b_lineclamp2">Second snippet.</div></li></ol>'
        )
        parser = _BingParser()
        parser.feed(html)
        results = parser.finish()
        self.assertEqual([r.url for r in results], ["https://example.com/a", "https://example.com/b"])
        self.assertEqual(results[0].title, "Title A")
        self.assertIn("First snippet.", results[0].snippet)

    def test_bing_redirect_urls_are_decoded(self):
        from websearch import _decode_bing_url
        import base64

        encoded = base64.urlsafe_b64encode(b"https://docs.python.org/3/").decode().rstrip("=")
        href = f"https://www.bing.com/ck/a?!&&p=abc&u=a1{encoded}&ntb=1"
        self.assertEqual(_decode_bing_url(href), "https://docs.python.org/3/")

    def test_relevance_rejects_unrelated_results(self):
        from websearch import SearchResult, _is_relevant

        good = SearchResult("Python 3.13 release notes", "https://python.org", "What's new")
        bad = SearchResult("Unrelated spam", "https://spam.example", "Buy cheap things")
        self.assertTrue(_is_relevant(good, "python 3.13 release notes"))
        self.assertFalse(_is_relevant(bad, "python 3.13 release notes"))

    def test_readable_text_skips_scripts(self):
        parser = _TextParser()
        parser.feed("<html><body><script>hidden()</script><p>Visible text</p></body></html>")
        text = "".join(parser.parts)
        self.assertIn("Visible text", text)
        self.assertNotIn("hidden", text)


class FakeBrain:
    """In-memory stand-in for the real model, used by service and API tests."""

    model = object()
    tokenizer = object()
    device = "cpu"
    model_source = MODEL_ID
    web_enabled = False

    def __init__(self, directory: str, chat_reply):
        self.memory = SQLiteMemory(Path(directory) / "db.sqlite")
        self.rag = LocalRAG(Path(directory) / "index.json")
        self.chat_reply = chat_reply
        self.replied = []

    def load_model(self, allow_download=False):
        pass

    def remember_fact(self, user_id, key, value):
        self.memory.set_fact(user_id, key, value)

    def chat(self, user_id, cid, message, attachments=None, progress=None):
        if progress:
            progress("Generating answer")
        self.memory.add_message(user_id, cid, "user", message)
        if callable(self.chat_reply):
            reply = self.chat_reply(message, attachments or [])
        else:
            reply = self.chat_reply
        self.memory.add_message(user_id, cid, "assistant", reply)
        self.replied.append((message, attachments or []))
        return reply

    def close(self):
        self.memory.close()


def make_service(chat_reply="hello"):
    tmp = tempfile.mkdtemp()
    brain = FakeBrain(tmp, chat_reply)
    service = ConversationService(brain, "tester")
    service.load_model()
    return service, brain


class ApplicationTests(unittest.TestCase):
    def _service(self, chat_reply="hello"):
        return make_service(chat_reply)

    def test_commands_and_chat_with_progress(self):
        service, brain = self._service(lambda message, att: f"echo:{message}:{len(att)}")
        cid = service.create_conversation()
        service.handle_message(cid, "/remember favorite=blue")
        self.assertEqual(brain.memory.facts("tester").get("favorite"), "blue")
        service.handle_message(cid, "/sources")
        messages = service.conversation_messages(cid)
        self.assertIn("No local documents indexed.", messages[-1]["content"])

        stages = []
        upload = io.BytesIO(b"attached notes")
        upload.filename = "notes.md"
        service.handle_message(cid, "hi there", [upload], progress=stages.append)
        self.assertEqual(stages, ["Generating answer"])
        self.assertEqual(service.conversation_messages(cid)[-1]["content"], "echo:hi there:1")

    def test_attachment_validation(self):
        bad = io.BytesIO(b"x")
        bad.filename = "evil.exe"
        with self.assertRaises(ValueError):
            read_attachments([bad])


class WebApiTests(unittest.TestCase):
    def setUp(self):
        _, self.brain = make_service("echo:ok:0")
        self.app = create_app(self.brain, "tester")
        self.client = self.app.test_client()

    def test_index_and_status(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"DeepDeep", page.data)
        status = self.client.get("/api/status").get_json()
        self.assertTrue(status["loaded"])
        self.assertEqual(status["status"], "Local · ready")

    def test_conversation_flow(self):
        created = self.client.post("/api/conversations").get_json()
        cid = created["conversation_id"]
        renamed = self.client.patch(
            f"/api/conversations/{cid}", json={"title": "Renamed chat"}
        )
        self.assertEqual(renamed.status_code, 200)

        response = self.client.post(
            f"/api/conversations/{cid}/messages",
            data={"message": "hello"},
            content_type="multipart/form-data",
        )
        body = response.get_data(as_text=True)
        self.assertIn('"type": "done"', body)
        self.assertIn("echo:ok:0", body)

        messages = self.client.get(f"/api/conversations/{cid}/messages").get_json()["messages"]
        self.assertEqual([m["role"] for m in messages], ["user", "assistant"])
        cleared = self.client.post(f"/api/conversations/{cid}/clear")
        self.assertEqual(cleared.status_code, 200)
        self.assertEqual(
            self.client.get(f"/api/conversations/{cid}/messages").get_json()["messages"], []
        )
        deleted = self.client.delete(f"/api/conversations/{cid}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f"/api/conversations/{cid}/messages").status_code, 404)


if __name__ == "__main__":
    unittest.main()
