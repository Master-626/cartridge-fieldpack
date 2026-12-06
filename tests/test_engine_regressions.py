"""Regressions for supported fragments and portable cartridge paths."""

import io
from pathlib import Path
import unittest
import zipfile

from fieldpack import engine


SOURCE = Path(__file__).resolve().parents[1] / "examples" / "course.imscc"


def cartridge_bytes(changes):
    """Repack the public fixture with a small, explicit content variation."""
    with zipfile.ZipFile(SOURCE) as source:
        entries = {name: source.read(name) for name in source.namelist()}
    entries.update(changes)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as output:
        for name, data in entries.items():
            output.writestr(name, data)
    return stream.getvalue()


class ReferenceRegressions(unittest.TestCase):
    def test_colons_in_supported_fragments(self):
        for url, expected in [
            ("#section:one", "lessons/mark.html"),
            ("count.html#section:two", "lessons/count.html"),
            ("../shared/notes.txt#part:1", "shared/notes.txt"),
        ]:
            with self.subTest(url=url):
                self.assertEqual(engine.target("lessons/mark.html", url), expected)

    def test_fragment_links_preserve_files_and_transitive_closure(self):
        mark = (
            b'<p id="section:one"><a href="#section:one">Here</a>'
            b'<a href="count.html#section:two">Next lesson</a></p>'
        )
        count = b'<p id="section:two">Count the stations.</p>'
        cart = engine.Cartridge(cartridge_bytes({
            "lessons/mark.html": mark,
            "lessons/count.html": count,
        }))
        selection = {
            "format": engine.FORMAT,
            "source_sha256": cart.source_sha256,
            "items": ["I-MARK"],
        }
        output = cart.pack(selection)
        rebuilt = engine.Cartridge(output["subset.imscc"])
        self.assertEqual([lesson["id"] for lesson in rebuilt.lessons], ["I-MARK"])
        self.assertFalse(rebuilt.lessons[0]["issues"])
        self.assertIn("R-COUNT", rebuilt.lessons[0]["closure"])
        self.assertEqual(rebuilt.members["lessons/mark.html"], mark)
        self.assertEqual(rebuilt.members["lessons/count.html"], count)
        self.assertNotIn("staff/key.html", rebuilt.members)

    def test_fragment_fix_keeps_unsupported_references_blocked(self):
        remote = "remote, dynamic or unsupported reference"
        for url, message in [
            ("https://example.invalid/page.html#section:one", remote),
            ("file:count.html#section:one", remote),
            ("count.html?lesson=1#section:one", remote),
            ("count.html#section%3Aone", remote),
            ("count.html#section/one", "unsupported fragment"),
            ("../../outside.html#section:one", "unsafe or unsupported archive path"),
        ]:
            with self.subTest(url=url):
                with self.assertRaisesRegex(engine.FieldError, f"^{message}$"):
                    engine.target("lessons/mark.html", url)


class PortablePathRegressions(unittest.TestCase):
    def test_windows_device_names_with_spaces_before_extension_are_rejected(self):
        for path in ["CON .txt", "prn  .css", "shared/COM1 .png", "LPT9 .gif", "aux .html"]:
            with self.subTest(path=path):
                with self.assertRaisesRegex(engine.FieldError, "^unsafe or unsupported archive path$"):
                    engine.safe_path(path)

    def test_reserved_device_member_rejects_archive_even_when_unselected(self):
        with self.assertRaisesRegex(engine.FieldError, "^unsafe or unsupported archive path$"):
            engine.Cartridge(cartridge_bytes({"staff/NUL .txt": b"not portable"}))

    def test_ordinary_names_with_spaces_or_device_prefixes_still_work(self):
        for path in ["Course Notes/notes .txt", "console.txt", "com10.txt", "shared/conductor.txt"]:
            with self.subTest(path=path):
                self.assertEqual(engine.safe_path(path), path)


if __name__ == "__main__":
    unittest.main()
