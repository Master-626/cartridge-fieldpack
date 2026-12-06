# Cartridge Fieldpack

[中文](README.zh-CN.md) · [Working selection desk](https://master-626.github.io/cartridge-fieldpack/demo.html) · [Download the offline edition](https://github.com/Master-626/cartridge-fieldpack/releases/tag/v1.0.0) · [Watch a real packing session](https://master-626.github.io/cartridge-fieldpack/#watch)

![A real selection desk and packing inventory from the included course](docs/media/cover.png)

**Send the two field lessons, not the whole staff edition.** Cartridge Fieldpack helps a course editor choose organization items in a static Common Cartridge 1.1 and see what has to travel with them. The output is another cartridge plus a separate staff receipt. The inputs stay untouched; there is no LMS login, installation of course code, or network request. The command-line tool uses only the Python standard library and runs on **Python 3.10+**.

Source → sealed delivery. Open the real [full-source selection](docs/media/source-selection.png) and [delivered pack](docs/media/sealed-pack.png) side by side; [text walkthrough](docs/media/README.md).

| Full source selection | Sealed student pack |
| --- | --- |
| ![Three lessons are available in the originating course](docs/media/source-selection.png) | ![Only the two selected lessons remain in the sealed course](docs/media/sealed-pack.png) |

## Quick start from source

Run from the repository root; no package installation or online service is required:

```sh
python -m fieldpack review examples/course.imscc --out field-desk
python -m fieldpack pack examples/course.imscc examples/selection.json --out class-set
python -m fieldpack verify examples/course.imscc class-set
```

Open `field-desk/index.html` in your browser, choose lessons, inspect their required files, and download a selection JSON. The commands above first use the bundled selection so you can try a complete handoff. For your own course, replace the source path and use the selection exported from its desk.

When writing files, both `review` and `pack` require a **new output directory whose parent already exists**. They refuse to overwrite an existing edition. A selection is bound to the SHA-256 of the exact source ZIP, so even repacking identical content requires a fresh selection. To reopen a desk with saved choices:

```sh
python -m fieldpack review examples/course.imscc --selection examples/selection.json --out restored-desk
```

### Using the offline release

Download the **offline ZIP**, extract it, and open `docs/demo.html` for an interactive example. The release also includes a self-contained Python application; run these commands from the extracted directory:

```sh
python cartridge-fieldpack.pyz review examples/course.imscc --out field-desk
# Open field-desk/index.html. Pick lessons, inspect their files, then export a selection.
# For this first run, use the bound selection supplied with the example:
python cartridge-fieldpack.pyz pack examples/course.imscc examples/selection.json --out class-set
python cartridge-fieldpack.pyz verify examples/course.imscc class-set
```

Use `python -m fieldpack --help` (or `python cartridge-fieldpack.pyz --help`) for the command list and add `--help` after a command for its arguments. The `.pyz` is included in the offline release; it is not a checked-in source file.

### Check a selection before writing

```sh
python -m fieldpack pack examples/course.imscc examples/selection.json --dry-run
```

`--dry-run` performs the same validation and builds the prospective artifacts in memory. It reports the selected lesson/resource counts, unique content-file count and bytes, and the subset's size and SHA-256. It creates no files or directories, so `--out` is optional. If supplied with `--dry-run`, the output path is neither checked nor used. Run the normal `pack ... --out NEWDIR` command when the selection is ready.

## What to hand off

A successful `pack` creates four files:

| File | Purpose |
| --- | --- |
| `subset.imscc` | The selected lessons and their required local files in a new CC 1.1 cartridge. **This is the learner delivery.** |
| `selection.json` | Canonical, source-bound selection, ordered as in the original course. |
| `receipt.json` | File hashes, byte counts, retained resources, and dependency/reference evidence. |
| `index.html` | An offline desk showing only retained lessons and resources. |

Send **class-set/subset.imscc** to your colleague. Keep the original cartridge and all four outputs if you want to replay verification. `verify` rebuilds the artifacts and compares every byte; missing, added, or modified output files fail verification. Use the same Fieldpack version for an exact replay.

In the original *Pocket Transects* exercise, the first two lessons both use a notebook stylesheet and a transect illustration. The third lesson and a separate staff key are not selected. Inspect the [built cartridge](docs/field-kit/subset.imscc), [selection](docs/field-kit/selection.json), and [receipt](docs/field-kit/receipt.json) or reconstruct them yourself. The [fixture notes](docs/example.md) explain the independent checks.

## Supported courses and troubleshooting

Fieldpack handles a deliberately small **static Common Cartridge 1.1** profile: one rooted organization, `webcontent` resources, supported local HTML/CSS references, UTF-8 text, and PNG/GIF/JPEG assets. Shared dependencies are included once, and every file declared by a retained resource travels with it. Unsupported lessons may remain unselected; a selected lesson that reaches unsupported content is blocked. The full rules and limits are in the format guide below.

Scripts, remote resources, quizzes/LTI tools, PDF, arbitrary HTML/CSS, and live LMS behavior are outside this profile. No course payload is executed to discover dependencies.

| Symptom | Next step |
|---|---|
| Selection belongs to a different source | Open a new desk for the actual source and explicitly reselect. Editing just the digest defeats the review. |
| Unsupported resource or unresolved local reference | Inspect the declared resource and link. Correct or re-export a **copy** of the course within the [supported profile](docs/format.md), then make a new selection. |
| Destination already exists | Keep the existing edition and use a new path. |
| Verification fails after a transfer | Keep the suspect transfer separate, regenerate from the original or send a fresh copy, and verify again. |

Commands return **0** on success and **2** for rejected inputs, invalid arguments, or I/O failures. Errors are written to stderr.

**A dependency is not a privacy classification.** If a selected lesson links the answer key, it may need to travel; correct the source if that was not intended. Share the subset, not the entire review folder. The desk and receipt are editorial materials, not learner-safe redactions. There is no claim of certification, full support for external tools/quizzes, or import testing on a live LMS.

## Evidence and scope

[Canvas documents selective imports and a linked-file limitation](https://community.instructure.com/en/instructure/kb/articles/660735-how-do-i-select-specific-content-as-part-of-a-course-import). Its [Content Exports API](https://github.com/instructure/canvas-lms/blob/master/app/controllers/content_exports_api_controller.rb) already supports platform-side exports. Fieldpack addresses a different stage: offline review and delivery of a smaller, independently inspectable static cartridge. The reference format is the [1EdTech Common Cartridge 1.1 profile](https://www.imsglobal.org/cc/ccv1p1/imscc_profilev1p1-Implementation.html).

## Development and checks

Runtime use, the standard-library unittest suite, and the offline release checks require no third-party tools:

```sh
python -m unittest discover -s tests -v
python tools/build_demo.py --check
python tools/replay_release.py
```

Ruff and pytest are optional developer tools. Install the development extras to run them:

```sh
python -m pip install -e ".[dev]"
python -m ruff check .
python -m pytest
```

Locally, browser tests skip if Playwright or a usable Chromium executable is unavailable, unless either `ATLAS_REQUIRE_BROWSER=1` or `LANE_REQUIRE_BROWSER=1` is set. With either flag set, a missing dependency or browser launch failure fails the suite. The CI browser job sets both flags and requires a real browser; Playwright or Chromium installation failures also fail that job.

CI runs Ruff and pytest on Python 3.10 and 3.12, alongside the standard-library offline release checks, required browser tests, and independent cartridge checks.

See the [architecture](docs/architecture.md), [format limits](docs/format.md), [media capture notes](docs/media/README.md), and [CI](https://github.com/Master-626/cartridge-fieldpack/actions). Source, original teaching materials, and demonstration media are [MIT licensed](LICENSE). AI-assisted implementation and original sample writing; screenshots and film show the actual application.
