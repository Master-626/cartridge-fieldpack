# The editor’s desk

[Play the silent recording](walkthrough.mp4) · [See the full-size workbench](workbench.png) · [Cover](cover.png)

The sample is **Pocket Transects**, the original three-lesson course in
`examples/course.imscc`. This is a recording of that course’s real selection
desk in an offline browser. The still shows a shared file’s provenance. The
cover uses the same live packing sheet and its map decoration; it is not a
mock-up of the interface.

**Compare the two desks:** the [source selection](source-selection.png) starts
with three lessons and six files; the [sealed handoff](sealed-pack.png) knows
only its two delivered lessons and four payload files. The original
observation plate is a built-in derivative of this project's own
`shared/transect.png`. The renderer never opens input course contents or derives
thumbnails from a user's cartridge. For any other source it draws a text-only
dependency route. The [phone view](narrow-screen.png) and [keyboard focus
view](keyboard-focus.png) show the same route. Its moving trace explains the
flow on selection change; reduced motion retains the route and all the text.

### Text equivalent of the walkthrough

| Approximate time | Action and result |
| --- | --- |
| 0–4 s | Start with **Mark a starting point** and **Count a short transect** selected. Expand `shared/transect.png`: both lessons use the same image; the manifest counts it once. |
| 4–7 s | Switch to **Left behind**. The staff answer key is outside the selected lessons’ file closure and will not travel. |
| 7–10 s | Use the keyboard to uncheck **Count a short transect**. The totals drop to one lesson, three resources and three payload files. Open **Blockers**: this edited selection has none. |
| 10–13 s | Open **Export selection**, inspect the fingerprint and item IDs, and download the JSON. No cartridge bytes are included in the selection. |
| 13–16 s | Restore the two opening lessons. Import a deliberately stale copy of the JSON: its fingerprint does not match, so the draft stays unchanged. |
| 16–18 s | Choose the matching file downloaded earlier. Apply it, then return to **Travelling files** to see the restored one-lesson selection. |
| 18–21 s | Open the actual sealed desk, built and verified by the CLI from that downloaded selection. It shows one delivered lesson, three files, and nothing else in its own inventory. |

The isolated browser performs the clicks, keyboard presses, download and
reimport shown. There is no audio, LMS, remote fetch or student data.

### Re-record

The product runtime is Python standard library only. For a new capture, use
the optional Playwright Python SDK and its Chromium/FFmpeg binaries, plus an
FFmpeg executable with libx264:

```sh
python -m playwright install chromium ffmpeg
python tools/ui_media.py --out docs/media --ffmpeg ffmpeg
```

Set `ATLAS_BROWSER_EXE` if using an already-installed Chrome. Add
`--cover-only` to regenerate the cover without overwriting the still or film.
The script first invokes Fieldpack's real CLI with the shipped source and
selection, opens the resulting local-file desk, and converts the browser
recording to H.264 MP4. Font rendering and timings may vary by machine.

