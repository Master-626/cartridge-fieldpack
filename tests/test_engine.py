"""Exercise the public fixture and original in-memory edge cases; never open lesson markup."""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

from fieldpack import engine as e


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/"examples"/"course.imscc"
SELECTION = ROOT/"examples"/"selection.json"


def zipped(entries):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream,"w") as z:
        for name,data in entries.items():
            z.writestr(name,data)
    return stream.getvalue()


def variant(change):
    with zipfile.ZipFile(SOURCE) as z:
        entries = {p:z.read(p) for p in z.namelist()}
    change(entries)
    return zipped(entries)


def add_resource(entries, rid="R-MAP",path="shared/map.txt",data=b"MAP"):
    root = ET.fromstring(entries[e.MANIFEST])
    node = ET.SubElement(root.find(e.Q+"resources"),e.Q+"resource",
                         {"type":"webcontent","identifier":rid,"href":path})
    ET.SubElement(node,e.Q+"file",{"href":path})
    entries[path] = data
    entries[e.MANIFEST] = ET.tostring(root,encoding="utf-8")


def choose(cart, *items):
    return {"format":e.FORMAT,"source_sha256":cart.source_sha256,"items":list(items)}


def runcli(*args):
    return subprocess.run([sys.executable,"-B","-m","fieldpack",*map(str,args)],
                          cwd=ROOT, capture_output=True,text=True,encoding="utf-8")


class EngineCase(unittest.TestCase):
    def test_fixture_closure_and_receipt(self):
        cart = e.load(SOURCE)
        output = cart.pack(e.request(SELECTION))
        self.assertEqual(set(output),{"index.html","selection.json","receipt.json","subset.imscc"})
        r = json.loads(output["receipt.json"])
        self.assertEqual(r["items"],["I-MARK","I-COUNT"])
        self.assertCountEqual(r["resources"],["R-MARK","R-COUNT","R-CARD","R-STYLE"])
        self.assertEqual({x["kind"] for x in r["reasons"]},{"selected","reference","dependency"})
        self.assertEqual(r["subset_sha256"], e.digest(output["subset.imscc"]))
        with zipfile.ZipFile(io.BytesIO(output["subset.imscc"])) as z, zipfile.ZipFile(SOURCE) as old:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()), {x["path"] for x in r["files"]}|{e.MANIFEST})
            for x in r["files"]:
                data = z.read(x["path"])
                self.assertEqual((data, e.digest(data),len(data)),
                                 (old.read(x["path"]),x["sha256"],x["bytes"]))
        # The handoff does not name unrelated files/resources/lessons either.
        for content in output.values():
            for marker in (b"staff/key.html", b"lessons/index.html", b"R-KEY"):
                self.assertNotIn(marker,content)
        rebuilt = e.Cartridge(output["subset.imscc"])
        self.assertEqual([x["id"] for x in rebuilt.lessons],["I-MARK","I-COUNT"])
        self.assertTrue(all(not x["issues"] for x in rebuilt.lessons))

    def test_reverse_selection_is_canonical_and_same_bytes(self):
        cart = e.load(SOURCE)
        normal = cart.pack(e.request(SELECTION))
        reverse = cart.pack(choose(cart,"I-COUNT","I-MARK"))
        self.assertEqual(normal,reverse)

    def test_ids_may_not_be_duplicated_nonleaf_or_unknown(self):
        cart = e.load(SOURCE)
        for ids in [[],["TRAIL"],["R-MARK"],["missing"],["I-MARK","I-MARK"],[True],[1]]:
            with self.subTest(ids=ids),self.assertRaises(e.FieldError):
                cart.selection(choose(cart,*ids))
        with self.assertRaises(e.FieldError):
            cart.selection({**choose(cart,"I-MARK"), "note":"extra"})
        with self.assertRaises(e.FieldError):
            e.parse_json(b'{"items":[],"items":[]}')

    def test_block_only_damaged_closure(self):
        for markup in (b'<p><a href="unwritten.html">next</a></p>',
                       b'<p><a href="https://example.invalid/">remote</a></p>',
                       b'<base>', b'<img srcset="alternate.png" alt="">', b'<form></form>',
                       b'<p style="background:var(--unresolved)">text</p>'):
            with self.subTest(markup=markup):
                c = e.Cartridge(variant(lambda x: x.update({"lessons/mark.html":markup})))
                self.assertTrue(c.lessons[0]["issues"])
                self.assertFalse(c.lessons[1]["issues"])
                with self.assertRaisesRegex(e.FieldError,"blocked"):
                    c.pack(choose(c,"I-MARK"))
                self.assertIn("subset.imscc", c.pack(choose(c,"I-COUNT")))

    def test_missing_owner_or_ambiguous_owner(self):
        def orphan(x):
            x["lessons/mark.html"] = b'<a href="../shared/extra.txt">extra</a>'
            x["shared/extra.txt"] = b"extra"
        c = e.Cartridge(variant(orphan))
        self.assertIn("no declared owner", str(c.lessons[0]["issues"]))
        def ambiguous(x):
            orphan(x)
            add_resource(x,"R-ONE","shared/extra.txt")
            add_resource(x,"R-TWO","shared/extra.txt")
        c = e.Cartridge(variant(ambiguous))
        self.assertIn("ambiguous owners", str(c.lessons[0]["issues"]))

    def test_transitive_css_imports_cycle_and_inline_assets(self):
        def more(x):
            add_resource(x,"R-EXTRA","shared/extra.css",b'@import "notebook.css"; p{color:red}')
            x["shared/notebook.css"] = b"@import url('extra.css'); p{background:url(transect.png)}"
            x["lessons/mark.html"] = b'<p style="background:url(../shared/transect.png)">Map</p>'
        c = e.Cartridge(variant(more))
        lesson = c.lessons[0]
        self.assertFalse(lesson["issues"])
        self.assertIn("R-EXTRA",lesson["closure"])
        self.assertEqual(len(lesson["files"]),len(set(lesson["files"])))
        self.assertIn("subset.imscc",c.pack(choose(c,"I-MARK")))

    def test_opaque_unselected_content_is_not_shipped(self):
        def extra(x):
            add_resource(x,"R-NOTSELECTED","staff/offline.bin",b"LOCAL_ONLY_SENTINEL")
            x["private-unowned.txt"] = b"LOCAL_ONLY_SENTINEL"
        c = e.Cartridge(variant(extra))
        out = c.pack(choose(c,"I-MARK"))
        self.assertTrue(all(b"LOCAL_ONLY_SENTINEL" not in data for data in out.values()))
        self.assertTrue(all(b"staff/offline.bin" not in data for data in out.values()))

    def test_missing_dependency_and_file(self):
        def missing(x):
            x[e.MANIFEST] = x[e.MANIFEST].replace(b'identifierref="R-STYLE"',b'identifierref="R-VOID"',1)
            del x["shared/transect.png"]
        cart = e.Cartridge(variant(missing))
        self.assertIn("missing dependency", str(cart.lessons[0]["issues"]))
        self.assertIn("missing",str(cart.lessons[1]["issues"]))

    def test_duplicate_xml_ids_or_nested_scope_not_guessed(self):
        for old,new in [(b'identifier="R-KEY"',b'identifier="R-MARK"'),
                        (b'structure="rooted-hierarchy"',b'structure="other"'),
                        (b'<resources>',b'<resources xml:base="rel/">'),
                        (b'IMS Common Cartridge',b'Not Our Format')]:
            with self.subTest(old=old), self.assertRaises(e.FieldError):
                e.Cartridge(variant(lambda x: x.update({e.MANIFEST:x[e.MANIFEST].replace(old,new)})))

    def test_portable_paths_signatures_and_profile_boundaries(self):
        for path in ["/notes", "a\\notes", "../notes", "AUX.txt", "a/b.", "a//b", "a%2eb"]:
            with self.subTest(path=path),self.assertRaises(e.FieldError):
                e.safe_path(path)
        for val in ["../a.txt","/a.txt","//example.invalid/a","a.html?topic=x","a%20b.png"]:
            with self.subTest(val=val),self.assertRaises(e.FieldError):
                e.target("index.html",val)
        self.assertEqual(e.target("lesson/page.html","../img/a.png#node"),"img/a.png")
        self.assertEqual(e.target("lesson/page.html","#section"),"lesson/page.html")
        for name,content in [("img.png",b"text"),("side.svg",b""),("paper.pdf",b""),
                             ("a.html",b'<meta charset="windows-1252">'),("a.html",b"<main>")]:
            with self.subTest(name=name),self.assertRaises(e.FieldError):
                e.references(name,content)
        self.assertEqual(e.references("a.html",b"<p>Count &lt; 5</p>"),[])

    def test_archive_collisions_invalid_zip_limits_and_links(self):
        for p in ["LessonS/x.txt","shared","bad/../name"]:
            with self.subTest(p=p), self.assertRaises(e.FieldError):
                e.Cartridge(variant(lambda x: x.update({p:b"text"})))
        inf = zipfile.ZipInfo("local.txt")
        inf.create_system = 3
        inf.external_attr = (stat.S_IFLNK | 0o777) << 16
        with self.assertRaises(e.FieldError):
            e.open_members(zipped({inf:b"ignored"}))
        for data in (b"",b"not an archive"):
            with self.assertRaises(e.FieldError):
                e.Cartridge(data)
        with patch.object(e,"MEMBER_LIMIT",12),self.assertRaises(e.FieldError):
            e.load(SOURCE)
        with patch.object(e,"RESOURCE_COUNT",2),self.assertRaises(e.FieldError):
            e.load(SOURCE)
        with patch.object(e,"MODEL_BUDGET",300),self.assertRaises(e.FieldError):
            e.load(SOURCE)

    def test_cli_stale_request_no_output_then_recover_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            req = json.loads(SELECTION.read_bytes())
            req["source_sha256"] = "0"*64
            (d/"stale.json").write_text(json.dumps(req),encoding="utf-8")
            out = d/"sealed"
            bad = runcli("pack",SOURCE,d/"stale.json","--out",out)
            self.assertEqual(bad.returncode,2)
            self.assertIn("different source bytes",bad.stderr)
            self.assertFalse(out.exists())
            good = runcli("pack",SOURCE,SELECTION,"--out",out)
            self.assertEqual(good.returncode,0,good.stderr)
            snapshot = {p.name:p.read_bytes() for p in out.iterdir()}
            self.assertEqual(runcli("verify",SOURCE,out).returncode,0)
            self.assertEqual(runcli("pack",SOURCE,SELECTION,"--out",out).returncode,2)
            self.assertEqual({p.name:p.read_bytes() for p in out.iterdir()},snapshot)
            for name,original in snapshot.items():
                with self.subTest(name=name):
                    path = out/name
                    path.write_bytes(original+b" ")
                    self.assertEqual(runcli("verify",SOURCE,out).returncode,2)
                    path.write_bytes(original)
            (out/"extraneous.txt").write_bytes(b"")
            self.assertEqual(runcli("verify",SOURCE,out).returncode,2)

    def test_cli_review_without_and_with_bound_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for i,options in enumerate([[],["--selection",SELECTION]]):
                out = d/str(i)
                r = runcli("review",SOURCE,*options,"--out",out)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertEqual([p.name for p in out.iterdir()],["index.html"])
                self.assertEqual((out/"index.html").read_bytes(),
                    e.load(SOURCE).review(e.request(SELECTION) if i else None)["index.html"])

    def test_staging_failure_rolls_back_only_new_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/"new"
            original_rename = os.rename
            def trouble(src,dst):
                if Path(dst).parent == dest and Path(dst).name == "two":
                    raise OSError("simulated disk error")
                return original_rename(src,dst)
            with patch.object(e.os,"rename",side_effect=trouble), self.assertRaises(OSError):
                e.publish_new(dest, {"one":b"1","two":b"2"})
            self.assertFalse(dest.exists())
            self.assertEqual(list(Path(tmp).iterdir()),[])
            e.publish_new(dest, {"one":b"1","two":b"2"})
            self.assertEqual((dest/"one").read_bytes(),b"1")


if __name__=="__main__":
    unittest.main()
