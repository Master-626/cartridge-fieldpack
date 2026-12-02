"""Exercise local-file selection and a real browser→JSON→CLI→sealed-desk handoff."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

from fieldpack.web import render

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/course.imscc"
START = ROOT / "examples/selection.json"


def cli(*args):
    p = subprocess.run([sys.executable, "-B", "-m", "fieldpack", *map(str,args)], cwd=ROOT,
                       capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(p.stdout+p.stderr)


class FieldEditor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not sync_playwright:
            if "1" in {os.environ.get("LANE_REQUIRE_BROWSER"), os.environ.get("ATLAS_REQUIRE_BROWSER")}:
                raise RuntimeError("Browser gate requires Playwright and Chromium")
            raise unittest.SkipTest("Optional browser developer dependency not installed")
        cls.work = tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.work.cleanup)
        cls.tmp = Path(cls.work.name)
        cli("review",SOURCE,"--selection",START,"--out",cls.tmp/"review")
        cls.pw = sync_playwright().start(); cls.addClassCleanup(cls.pw.stop)
        cls.browser = cls.pw.chromium.launch(executable_path=os.getenv("ATLAS_BROWSER_EXE") or None)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.ctx=self.browser.new_context(offline=True,viewport={"width":1280,"height":860})
        self.addCleanup(self.ctx.close)
        self.p=self.ctx.new_page(); self.errors=[];self.outbound=[]
        self.p.on("pageerror",lambda e:self.errors.append(str(e)))
        self.p.on("request",lambda req:self.outbound.append(req.url) if req.url.startswith(("http:","https:")) else None)
        self.p.goto((self.tmp/"review/index.html").as_uri())
        self.p.locator("#lessons input").first.wait_for()

    def tearDown(self):
        self.assertEqual(self.errors,[]);self.assertEqual(self.outbound,[])

    def test_shared_reasons_keyboard_toggle_and_omissions(self):
        p=self.p
        self.assertEqual(p.locator("#lessons input:checked").count(),2)
        self.assertEqual(p.locator("#route strong").all_text_contents(),["2","4","4"])
        png=p.locator("summary").filter(has_text="shared/transect.png")
        png.focus();p.keyboard.press("Enter")
        png.locator("..").get_by_text("Local reference:",exact=False).first.wait_for()
        self.assertIn("Local reference:",png.locator("..").inner_text())
        self.assertIn("Shared · 2 lessons",png.inner_text())
        p.locator("#omitted").click();self.assertIn("staff/key.html",p.locator("#panel").inner_text())
        p.locator('input[value="I-COUNT"]').press("Space")
        self.assertEqual(p.locator("#route strong").all_text_contents(),["1","3","3"])
        p.locator("#clear").click();self.assertTrue(p.locator("#save").is_disabled())
        p.locator("#restore").click();self.assertEqual(p.locator("#lessons input:checked").count(),2)

    def test_stale_import_download_and_exact_subset(self):
        p=self.p; obj=json.loads(START.read_text(encoding="utf-8"))
        p.locator("#load").click(); f=p.locator("#jsonfile")
        def upload(data):
            f.set_input_files({"name":"selection.json","mimeType":"application/json","buffer":json.dumps(data).encode()})
        upload(dict(obj,source_sha256="0"*64));p.get_by_text("Source fingerprint does not match.",exact=False).wait_for()
        self.assertTrue(p.get_by_role("button",name="Apply imported selection").is_disabled())
        self.assertEqual(p.locator("#lessons input:checked").count(),2)
        upload(dict(obj,items=["I-INDEX"]));p.get_by_role("button",name="Apply imported selection").click()
        self.assertEqual(p.locator("#lessons input:checked").input_value(),"I-INDEX")
        p.locator("#save").click()
        with p.expect_download() as event:p.get_by_role("button",name="Download selection JSON").click()
        selection=self.tmp/"downloaded.json";event.value.save_as(selection)
        self.assertEqual(json.loads(selection.read_text()),dict(obj,items=["I-INDEX"]))
        dest=self.tmp/"subset";cli("pack",SOURCE,selection,"--out",dest);cli("verify",SOURCE,dest)
        with zipfile.ZipFile(dest/"subset.imscc") as z:self.assertNotIn("staff/key.html",z.namelist())
        p.goto((dest/"index.html").as_uri())
        self.assertEqual(p.locator("#lessons input").count(),1)
        self.assertNotIn("staff/key.html",(dest/"index.html").read_text("utf-8"))

    def test_synthetic_blocked_lesson_and_text_boundary(self):
        # Test a blocked model independent of the publishable, fully valid sample.
        p=self.p
        model=json.loads(p.locator("#inventory").text_content())
        mark=next(l for l in model["lessons"] if l["id"]=="I-MARK")
        literal='</script><img src=x onerror="document.body.dataset.executed=1">'
        mark["title"]=literal;mark["issues"]=["Missing referenced file: local/diagram.png"]
        path=self.tmp/"blocked-model.html";path.write_text(render(model),encoding="utf-8")
        p.goto(path.as_uri())
        self.assertEqual(p.locator(".lesson img").count(),0)
        self.assertIsNone(p.locator("body").get_attribute("data-executed"))
        self.assertIn(literal,p.locator("#lessons").inner_text())
        self.assertTrue(p.locator("#save").is_disabled());p.locator("#blocked").click()
        self.assertIn("Missing referenced file",p.locator("#panel").inner_text())
        p.locator('input[value="I-MARK"]').uncheck()
        self.assertTrue(p.locator("#save").is_enabled())
        self.assertIn("No recorded blockers",p.locator("#panel").inner_text())

    def test_narrow_screen_and_dialog_escape(self):
        p=self.p;p.set_viewport_size({"width":360,"height":750})
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        p.locator("#load").focus();p.keyboard.press("Enter");self.assertTrue(p.locator("#dialog").is_visible())
        p.keyboard.press("Escape");self.assertFalse(p.locator("#dialog").is_visible())
        self.assertTrue(p.locator("#load").evaluate("e=>e===document.activeElement"))
        self.assertEqual(p.get_by_role("checkbox",name="Mark a starting point").count(),1)

    def test_actual_example_figure_route_delta_static_and_motion_modes(self):
        p=self.p
        self.assertEqual(p.locator(".asset img").evaluate("i=>i.complete&&i.naturalWidth===500"),True)
        self.assertEqual(p.locator(".stop").all_text_contents(),["Mark a starting point","Count a short transect"])
        self.assertIn("1 lesson / 2 files",p.locator("#delta").inner_text())
        p.get_by_role("button",name="shared/transect.png").press("Enter")
        p.locator("#panel details[open]").get_by_text("Local reference:",exact=False).first.wait_for()
        self.assertIn("Local reference:",p.locator("#panel details[open]").inner_text())
        p.emulate_media(reduced_motion="reduce")
        self.assertEqual(p.locator(".flowlink i").evaluate("i=>getComputedStyle(i).animationName"),"none")
        self.assertTrue(p.locator(".flowlink").is_visible())
        p.emulate_media(reduced_motion="no-preference")
        self.assertEqual(p.locator(".flowlink i").evaluate("i=>getComputedStyle(i).animationName"),"trace-route")

