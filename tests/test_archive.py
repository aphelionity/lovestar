import json
import tempfile
import unittest
from pathlib import Path

from lovestar import archive as ar


class StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "archive.json"

    def test_missing_file_is_an_empty_archive(self) -> None:
        self.assertEqual(ar.load_archive(self.path), ([], None))

    def test_round_trip_and_no_temp_file_left_behind(self) -> None:
        entries = [
            ar.Entry("a1", "link", "https://example.com"),
            ar.Entry("b2", "snippet", "print(1)", tags=["py"], language="py", created=5.0),
        ]
        self.assertIsNone(ar.save_archive(entries, self.path))
        loaded, error = ar.load_archive(self.path)
        self.assertIsNone(error)
        self.assertEqual([e.to_dict() for e in loaded], [e.to_dict() for e in entries])
        self.assertFalse(self.path.with_name("archive.json.tmp").exists())

    def test_unreadable_files_are_reported_not_replaced(self) -> None:
        cases = {
            "{oops": "valid json",
            "[]": "layout",
            '{"version": 99, "entries": []}': "newer",
            '{"entries": [1]}': "entry 1",
        }
        for text, fragment in cases.items():
            with self.subTest(text=text):
                self.path.write_text(text, encoding="utf-8")
                entries, error = ar.load_archive(self.path)
                self.assertEqual(entries, [])
                self.assertIsNotNone(error)
                self.assertIn(fragment, error or "")

    def test_hand_edited_entries_are_forgiven(self) -> None:
        entry = ar.Entry.from_dict({"type": "nonsense", "tags": "nope", "created": "x"})
        self.assertEqual((entry.type, entry.tags, entry.created), ("other", [], 0.0))
        self.assertTrue(entry.id)

    def test_file_is_valid_json_on_disk(self) -> None:
        ar.save_archive([ar.Entry("a1", "other", "é漢")], self.path)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], ar.FORMAT_VERSION)
        self.assertEqual(data["entries"][0]["content"], "é漢")


class HelperTests(unittest.TestCase):
    def test_tags(self) -> None:
        self.assertEqual(ar.parse_tags("#Lua, math  lua"), ["lua", "math"])
        self.assertEqual(ar.parse_tags("  "), [])

    def test_urls(self) -> None:
        self.assertEqual(ar.normalize_url("example.com"), "https://example.com")
        self.assertEqual(ar.normalize_url("http://x.org"), "http://x.org")
        self.assertEqual(ar.normalize_url("mailto:a@b.c"), "mailto:a@b.c")

    def test_languages(self) -> None:
        self.assertEqual(ar.resolve_language("py"), "python")
        self.assertEqual(ar.resolve_language(".LUA"), "lua")
        self.assertEqual(ar.resolve_language("python"), "python")
        self.assertEqual(ar.resolve_language("klingon"), "text")
        self.assertEqual(ar.resolve_language(""), "text")

    def test_automatic_titles(self) -> None:
        self.assertEqual(ar.Entry("1", "link", "https://www.example.com/a/b/").shown_title(), "example.com/a/b")
        self.assertEqual(ar.Entry("2", "file", "/home/me/notes/todo.md").shown_title(), "todo.md")
        self.assertEqual(ar.Entry("3", "snippet", "\n\n  first line  \nsecond").shown_title(), "first line")
        self.assertEqual(ar.Entry("4", "other", "").shown_title(), "untitled")
        self.assertEqual(ar.Entry("5", "other", "x", title="Mine").shown_title(), "Mine")

    def test_line_input_editing(self) -> None:
        field = ar.LineInput("ab")
        field.insert("é")
        field.handle_key(ord("c"))
        self.assertEqual((field.text, field.cursor), ("abéc", 4))
        field.handle_key(127)
        field.handle_key(1)  # ctrl+a goes to the start
        field.handle_key(ord("X"))
        self.assertEqual(field.text, "Xabé")


if __name__ == "__main__":
    unittest.main()
