"""Exercise dry runs through the real CLI, including its no-write guarantee."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = b"""<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns="http://www.imsglobal.org/xsd/imsccv1p1/imscp_v1p1"
 xmlns:lom="http://ltsc.ieee.org/xsd/imsccv1p1/LOM/manifest" identifier="COURSE">
 <metadata><schema>IMS Common Cartridge</schema><schemaversion>1.1.0</schemaversion>
  <lom:lom/></metadata>
 <organizations><organization identifier="ORG" structure="rooted-hierarchy">
  <title>CLI example</title><item identifier="ROOT">
   <item identifier="I-A" identifierref="R-A"><title>Alpha</title></item>
   <item identifier="I-B" identifierref="R-B"><title>Beta</title></item>
  </item></organization></organizations>
 <resources>
  <resource identifier="R-A" type="webcontent" href="a.html"><file href="a.html"/></resource>
  <resource identifier="R-B" type="webcontent" href="b.html"><file href="b.html"/></resource>
  <resource identifier="R-STYLE" type="webcontent"><file href="style.css"/></resource>
 </resources>
</manifest>
"""


def inputs(tmp_path):
    contents = {
        "a.html": b'<link rel="stylesheet" href="style.css"><p>Alpha</p>',
        "b.html": b'<link rel="stylesheet" href="style.css"><p>Beta</p>',
        "style.css": b"p { color: navy; }",
    }
    source = tmp_path / "course.imscc"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("imsmanifest.xml", MANIFEST)
        for name, data in contents.items():
            archive.writestr(name, data)
        archive.writestr("private.txt", b"Unselected material stays behind.")
    selection = tmp_path / "selection.json"
    selection.write_text(json.dumps({
        "format": "fieldpack-selection/1",
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "items": ["I-B", "I-A"],
    }), encoding="utf-8")
    return source, selection, sum(map(len, contents.values()))


def cli(cwd, *args):
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH")]))
    return subprocess.run(
        [sys.executable, "-B", "-m", "fieldpack", *map(str, args)],
        cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", timeout=30,
    )


def snapshot(directory):
    return {
        path.relative_to(directory).as_posix(): path.read_bytes() if path.is_file() else None
        for path in directory.rglob("*")
    }


class DryRunCLI(unittest.TestCase):
    def test_dry_run_matches_actual_pack_without_writing(self):
        for destination in ["omitted", "new", "existing", "missing-parent"]:
            with self.subTest(destination=destination), tempfile.TemporaryDirectory() as directory:
                tmp_path = Path(directory)
                source, selection, content_bytes = inputs(tmp_path)
                args = []
                if destination != "omitted":
                    out = tmp_path / destination
                    if destination == "existing":
                        out.mkdir()
                        (out / "keep.txt").write_text("Keep this edition.", encoding="utf-8")
                    elif destination == "missing-parent":
                        out /= "unused"
                    args = ["--out", out]
                before = snapshot(tmp_path)
                preview = cli(tmp_path, "pack", source, selection, "--dry-run", *args)
                self.assertEqual(preview.returncode, 0, preview.stderr)
                self.assertEqual(preview.stderr, "")
                self.assertIn("Dry run passed. No files written.", preview.stdout)
                self.assertIn("Lessons: 2\n", preview.stdout)
                self.assertIn("Resources: 3\n", preview.stdout)
                self.assertIn(f"Content files: 3 ({content_bytes} bytes)\n", preview.stdout)
                self.assertEqual(snapshot(tmp_path), before)

                out = tmp_path / "sealed"
                packed = cli(tmp_path, "pack", source, selection, "--out", out)
                self.assertEqual(packed.returncode, 0, packed.stderr)
                subset = (out / "subset.imscc").read_bytes()
                self.assertIn(f"Subset size: {len(subset)} bytes\n", preview.stdout)
                self.assertIn(f"Subset SHA-256: {hashlib.sha256(subset).hexdigest()}\n", preview.stdout)
                self.assertEqual(
                    json.loads((out / "selection.json").read_bytes())["items"], ["I-A", "I-B"],
                )
                verified = cli(tmp_path, "verify", source, out)
                self.assertEqual(verified.returncode, 0, verified.stderr)

    def test_dry_run_rejects_invalid_inputs_without_writing(self):
        for problem, message in [
            ("stale", "different source bytes"),
            ("empty", "distinct lesson identifiers"),
            ("duplicate", "distinct lesson identifiers"),
            ("unknown", "unknown or non-leaf identifier"),
            ("malformed", "invalid selection JSON"),
            ("blocked", "blocked I-A"),
            ("missing-source", "expected a regular file"),
        ]:
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as directory:
                tmp_path = Path(directory)
                source, selection, _ = inputs(tmp_path)
                request = json.loads(selection.read_bytes())
                if problem == "stale":
                    request["source_sha256"] = "0" * 64
                elif problem in {"empty", "duplicate", "unknown"}:
                    request["items"] = {
                        "empty": [], "duplicate": ["I-A", "I-A"], "unknown": ["UNKNOWN"],
                    }[problem]
                elif problem == "blocked":
                    with zipfile.ZipFile(source) as archive:
                        contents = {name: archive.read(name) for name in archive.namelist()}
                    contents["a.html"] = b'<a href="missing.txt">Missing dependency</a>'
                    with zipfile.ZipFile(source, "w") as archive:
                        for name, data in contents.items():
                            archive.writestr(name, data)
                    request["source_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
                elif problem == "missing-source":
                    source = tmp_path / "absent.imscc"
                selection.write_text(
                    "{" if problem == "malformed" else json.dumps(request), encoding="utf-8",
                )
                before = snapshot(tmp_path)
                result = cli(tmp_path, "pack", source, selection, "--dry-run", "--out", tmp_path / "unused")
                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertEqual(snapshot(tmp_path), before)

    def test_normal_pack_still_requires_an_output_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp_path = Path(directory)
            source, selection, _ = inputs(tmp_path)
            before = snapshot(tmp_path)
            result = cli(tmp_path, "pack", source, selection)
            self.assertEqual(result.returncode, 2)
            self.assertTrue(result.stderr.startswith("usage: fieldpack pack "), result.stderr)
            self.assertIn("fieldpack pack: error:", result.stderr)
            self.assertIn("pack requires --out unless --dry-run is used", result.stderr)
            self.assertEqual(snapshot(tmp_path), before)


if __name__ == "__main__":
    unittest.main()
