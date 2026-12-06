"""Capture the real Pocket Transects selection desk in a network-disabled browser."""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def data(path):
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def cover(sheet, chart):
    return """<!doctype html><meta charset=utf-8><style>
*{box-sizing:border-box}body{margin:0;background:#f1ecda;color:#153a72;font:20px/1.35 "Segoe UI",Arial,sans-serif}
main{width:1280px;height:640px;position:relative;overflow:hidden}
.left{position:absolute;inset:0 auto 0 0;width:465px;background:#163e80;color:#fffdf5;padding:45px 36px}
.series{display:flex;align-items:center;gap:10px;font-size:17px;font-weight:650}.icon{width:30px;height:30px;border:2px solid #ffda61;transform:rotate(45deg);display:grid;place-items:center;margin-right:5px}.icon:before{content:"";width:9px;height:9px;background:#ffda61;border-radius:50%}
h1{font:600 76px/.97 Georgia,serif;letter-spacing:-4.5px;margin:68px 0 18px}.sub{max-width:380px;font-size:25px;line-height:1.25;margin:0;color:#e3ecf6}
.chart{position:absolute;bottom:53px;left:36px;width:357px;height:101px;object-fit:cover;border:1px solid #b5c6da}
.foot{position:absolute;bottom:18px;left:36px;color:#dce9f8;font-size:14px}
.proof{position:absolute;left:505px;right:40px;top:40px;bottom:40px}
.tabs{border-bottom:2px solid #173c74;display:flex;align-items:flex-end;justify-content:space-between;gap:12px}.tabs b{display:block;padding:7px 18px;background:#ffda61;font-size:16px}.tabs span{font-size:14px;padding-bottom:8px}.caption{margin:20px 0 13px;font:600 30px/1.15 Georgia,serif;letter-spacing:-.9px}
.frame{height:375px;overflow:hidden;border:1px solid #bac1bf;background:#fffdf5;box-shadow:5px 5px 0 #d8d2bd}.frame img{width:100%;height:100%;object-fit:contain;display:block}.bottom{border-top:1px solid #a4abac;margin-top:19px;padding-top:9px;display:flex;justify-content:space-between;gap:14px;font-size:14px;color:#40536a}
</style><main><div class=left><div class=series><i class=icon></i>Course editor’s field series</div><h1>Cartridge<br>Fieldpack</h1><p class=sub>Pack the lesson.<br>Trace every file.</p><img class=chart src='""" + data(chart) + """' alt=''><div class=foot>Offline selection desk for Common Cartridge</div></div><div class=proof><div class=tabs><b>Field notebook</b><span>Source study / Pocket Transects</span></div><div class=caption>What actually travels?</div><div class=frame><img src='""" + data(sheet) + """' alt='Real selection and shared resources'></div><div class=bottom><span>Original course · Actual interface</span><span>Fieldpack / edition 01</span></div></div></main>"""


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--ffmpeg",default="ffmpeg")
    ap.add_argument("--cover-only",action="store_true")
    opt=ap.parse_args()
    out=opt.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as d,sync_playwright() as pw:
        tmp=Path(d)
        subprocess.run([sys.executable,"-B","-m","fieldpack","review","examples/course.imscc","--selection",
                        "examples/selection.json","--out",str(tmp/"desk")],cwd=ROOT,check=True)
        uri=(tmp/"desk/index.html").as_uri()
        def cli(*args):
            subprocess.run([sys.executable,"-B","-m","fieldpack",*map(str,args)],cwd=ROOT,check=True)
        cli("pack","examples/course.imscc","examples/selection.json","--out",tmp/"sealed")
        cli("verify","examples/course.imscc",tmp/"sealed")
        b=pw.chromium.launch(executable_path=os.getenv("ATLAS_BROWSER_EXE") or None)
        ctx=b.new_context(offline=True,viewport={"width":1440,"height":1060},device_scale_factor=1,reduced_motion="reduce")
        p=ctx.new_page()
        p.goto(uri)
        p.locator("#lessons input").first.wait_for()
        png=p.locator("summary").filter(has_text="shared/transect.png")
        png.click()
        if not opt.cover_only:
            p.screenshot(path=out/"workbench.png")
        # Frame an actual span of the desktop UI, from the lesson-to-plate drawing
        # through both inventories. Do not synthesize data or modify the DOM.
        flow=p.locator("#flow").bounding_box()
        last=png.bounding_box()
        p.screenshot(path=tmp/"sheet.png",clip={"x":flow["x"],"y":flow["y"],"width":flow["width"],
                     "height":last["y"]+last["height"]-flow["y"]})
        p.locator(".map").screenshot(path=tmp/"chart.png")
        if not opt.cover_only:
            p.locator("#omitted").click()
            p.screenshot(path=out/"source-selection.png")
            p.locator("#included").click()
            p.locator('input[value="I-MARK"]').focus()
            p.keyboard.press("Tab")
            p.screenshot(path=out/"keyboard-focus.png")
            p.set_viewport_size({"width":375,"height":820})
            p.screenshot(path=out/"narrow-screen.png",full_page=True)
            p.set_viewport_size({"width":1440,"height":1060})
            p.goto((tmp/"sealed/index.html").as_uri())
            p.locator("#omitted").click()
            p.screenshot(path=out/"sealed-pack.png")
        q=ctx.new_page()
        q.set_viewport_size({"width":1280,"height":640})
        q.set_content(cover(tmp/"sheet.png",tmp/"chart.png"))
        q.locator("img").evaluate_all("imgs=>Promise.all(imgs.map(i=>i.decode()))")
        q.screenshot(path=out/"cover.png")
        ctx.close()
        if opt.cover_only:
            b.close()
            return
        size={"width":1280,"height":900}
        ctx=b.new_context(offline=True,viewport=size,device_scale_factor=1,record_video_dir=tmp/"raw",record_video_size=size)
        p=ctx.new_page()
        p.goto(uri)
        p.locator("#lessons input").first.wait_for()
        def hold(t):p.wait_for_timeout(int(1000*t))
        hold(2)
        p.get_by_role("button",name="shared/transect.png").click()
        hold(2.3)
        p.locator("#omitted").click()
        p.locator("summary").filter(has_text="staff/key.html").click()
        hold(2.3)
        p.locator('input[value="I-COUNT"]').press("Space")
        p.locator("#included").click()
        hold(1.8)
        p.locator("#blocked").click()
        hold(1.7)
        p.locator("#save").click()
        p.get_by_text("Inspect JSON").click()
        hold(2.3)
        with p.expect_download() as dl:
            p.get_by_role("button",name="Download selection JSON").click()
        real=tmp/"selection.json"
        dl.value.save_as(real)
        p.keyboard.press("Escape")
        p.locator("#restore").click()
        p.locator("#load").click()
        stale=json.loads(real.read_text())
        stale["source_sha256"]="0"*64
        p.locator("#jsonfile").set_input_files({"name":"stale-example.json","mimeType":"application/json","buffer":json.dumps(stale).encode()})
        p.get_by_text("Source fingerprint does not match.",exact=False).wait_for()
        hold(2.3)
        p.locator("#jsonfile").set_input_files(real)
        p.get_by_role("button",name="Apply imported selection").click()
        p.locator("#included").click()
        hold(1.8)
        cli("pack","examples/course.imscc",real,"--out",tmp/"from-browser")
        cli("verify","examples/course.imscc",tmp/"from-browser")
        p.goto((tmp/"from-browser/index.html").as_uri())
        p.locator("#lessons input").first.wait_for()
        p.locator("#omitted").click()
        hold(2.5)
        video=p.video
        ctx.close()
        subprocess.run([opt.ffmpeg,"-hide_banner","-loglevel","error","-y","-i",str(video.path()),"-an","-c:v","libx264",
                        "-crf","19","-pix_fmt","yuv420p","-movflags","+faststart","-map_metadata","-1",str(out/"walkthrough.mp4")],check=True)
        b.close()


if __name__=="__main__":
    main()

