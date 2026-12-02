"""Producer-independent witness checks for the original classroom specimen."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from tools import build_example, independent_check

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/course.imscc"
SELECTION = ROOT / "examples/selection.json"


def cli(*args):
    return subprocess.run([sys.executable, "-m", "fieldpack", *map(str, args)], cwd=ROOT,
                          text=True, capture_output=True, check=False, timeout=25)


def modify(archive, dest, changes):
    with zipfile.ZipFile(archive) as src, zipfile.ZipFile(dest, "w") as new:
        for item in src.infolist():
            payload = changes.get(item.filename, src.read(item))
            if payload is not None:
                new.writestr(item, payload)


class Specimen(unittest.TestCase):
    def test_regenerated_source_and_selection_are_byte_identical(self):
        expected = {name: (ROOT / "examples" / name).read_bytes()
                    for name in ("course.imscc", "selection.json")}
        self.assertEqual(build_example.products(), expected)
        self.assertEqual(build_example.products(), expected)
        binding = json.loads(expected["selection.json"])
        self.assertEqual(binding["source_sha256"], hashlib.sha256(expected["course.imscc"]).hexdigest())
        readback = independent_check.verify(SOURCE)
        self.assertEqual(readback["source"]["items"], ["I-MARK", "I-COUNT", "I-INDEX"])

    def test_real_handoff_receipt_leak_and_byte_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "teaching-pack"
            run = cli("pack", SOURCE, SELECTION, "--out", out)
            self.assertEqual(run.returncode, 0, run.stderr)
            subset = out / "subset.imscc"
            result = independent_check.verify(SOURCE, subset)
            self.assertEqual(result["source_bytes_preserved"], 4)
            self.assertFalse(result["private_marker_in_subset"])
            objects = {p.name for p in out.iterdir()}
            self.assertEqual(objects, {"receipt.json", "selection.json", "index.html", "subset.imscc"})
            # Students receive these files, not the course-wide review desk or original specimen.
            for name in objects - {"subset.imscc"}:
                contents = (out / name).read_bytes()
                for marker in (independent_check.PRIVATE, b"staff/key.html", b"R-KEY", b"lessons/index.html", b"I-INDEX"):
                    self.assertNotIn(marker, contents, name)
            verify = cli("verify", SOURCE, out)
            self.assertEqual(verify.returncode, 0, verify.stderr)
            receipt = json.loads((out / "receipt.json").read_bytes())
            self.assertEqual(receipt["subset_sha256"], result["subset"]["sha256"])
            reasons = {(r["kind"],r["from"],r["to"]) for r in receipt["reasons"]}
            for lesson in ("R-MARK", "R-COUNT"):
                self.assertIn(("dependency", lesson, "R-STYLE"), reasons)
                self.assertIn(("reference", lesson, "R-CARD"), reasons)

    def test_default_pack_blocks_damaged_and_stale_sources_then_recovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            source = path / "broken.imscc"
            modify(SOURCE, source, {"shared/transect.png": None})
            raw = source.read_bytes()
            # Bind to the damaged specimen deliberately: this must not fail merely on an old hash.
            request = json.loads(SELECTION.read_bytes())
            request["source_sha256"] = hashlib.sha256(raw).hexdigest()
            new_selection = path / "rebased.json"
            new_selection.write_text(json.dumps(request), encoding="utf-8")
            out = path / "classroom"
            damaged = cli("pack", source, new_selection, "--out", out)
            self.assertNotEqual(damaged.returncode, 0)
            self.assertFalse(out.exists())
            self.assertEqual(source.read_bytes(), raw)
            stale = cli("pack", SOURCE, new_selection, "--out", out)
            self.assertNotEqual(stale.returncode, 0)
            self.assertFalse(out.exists())
            good = cli("pack", SOURCE, SELECTION, "--out", out)
            self.assertEqual(good.returncode, 0, good.stderr)
            independent_check.verify(SOURCE, out / "subset.imscc")

    def test_independent_reader_catches_disclosure_and_text_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            out = path / "good"
            ok = cli("pack", SOURCE, SELECTION, "--out", out)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            artifact = out / "subset.imscc"
            with zipfile.ZipFile(artifact) as good:
                css = good.read("shared/notebook.css")
            for name, addition, error in (("leak", independent_check.PRIVATE, "non-selected"),
                                          ("edit", b"nonprivate changed text", "retained bytes differ")):
                bad = path / (name + ".imscc")
                modify(artifact, bad, {"shared/notebook.css": css + b"\n/* " + addition + b" */\n"})
                with self.assertRaisesRegex(ValueError, error):
                    independent_check.verify(SOURCE, bad)
            independent_check.verify(SOURCE, artifact)


if __name__ == "__main__":
    unittest.main()
