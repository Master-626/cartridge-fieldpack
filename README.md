# Cartridge Fieldpack

[中文](README.zh-CN.md) · [Working selection desk](https://master-626.github.io/cartridge-fieldpack/demo.html) · [Download the offline edition](https://github.com/Master-626/cartridge-fieldpack/releases/tag/v1.0.0) · [Watch a real packing session](https://master-626.github.io/cartridge-fieldpack/#watch)

![A real selection desk and packing inventory from the included course](docs/media/cover.png)

**Send the two field lessons, not the whole staff edition.** Cartridge Fieldpack helps a course editor choose organization items in a static Common Cartridge 1.1 and see what has to travel with them. The output is another cartridge plus a separate staff receipt. The inputs stay untouched; there is no LMS login, installation of course code, or network request.

Source → sealed delivery. Open the real [full-source selection](docs/media/source-selection.png) and [delivered pack](docs/media/sealed-pack.png) side by side; [text walkthrough](docs/media/README.md).

| Full source selection | Sealed student pack |
| --- | --- |
| ![Three lessons are available in the originating course](docs/media/source-selection.png) | ![Only the two selected lessons remain in the sealed course](docs/media/sealed-pack.png) |

## Try a complete handoff

Download the **offline ZIP**, extract it, and open `docs/demo.html` for an interactive example. With Python 3.10+ available, run these commands in the extracted directory. No pip install or online service is required.

```sh
python cartridge-fieldpack.pyz review examples/course.imscc --out field-desk
# Open field-desk/index.html. Pick lessons, inspect their files, then export a selection.
# For this first run, use the bound selection supplied with the example:
python cartridge-fieldpack.pyz pack examples/course.imscc examples/selection.json --out class-set
python cartridge-fieldpack.pyz verify examples/course.imscc class-set
```

Send **class-set/subset.imscc** to your colleague. For another choice, replace the second positional argument to `pack` with the selection exported by the desk and use a **new** output directory. In a source checkout, replace `python cartridge-fieldpack.pyz` with `python -m fieldpack`. Use `--help` for the accepted arguments.

In the original *Pocket Transects* exercise, the first two lessons both use a notebook stylesheet and a transect illustration. The third lesson and a separate staff key are not selected. Inspect the [built cartridge](docs/field-kit/subset.imscc), [selection](docs/field-kit/selection.json), and [receipt](docs/field-kit/receipt.json) or reconstruct them yourself. The [fixture notes](docs/example.md) explain the independent checks.

## When the pack is refused

| Symptom | Next step |
|---|---|
| Selection belongs to a different source | Open a new desk for the actual source and explicitly reselect. Editing just the digest defeats the review. |
| Unsupported resource or unresolved local reference | Inspect the declared resource and link. Correct or re-export a **copy** of the course within the [supported profile](docs/format.md), then make a new selection. |
| Destination already exists | Keep the existing edition and use a new path. |
| Verification fails after a transfer | Keep the suspect transfer separate, regenerate from the original or send a fresh copy, and verify again. |

**A dependency is not a privacy classification.** If a selected lesson links the answer key, it may need to travel; correct the source if that was not intended. Share the subset, not the entire review folder. The desk and receipt are editorial materials, not learner-safe redactions. There is no claim of certification, full support for external tools/quizzes, or import testing on a live LMS.

## Evidence, development and license

[Canvas documents selective imports and a linked-file limitation](https://community.instructure.com/en/instructure/kb/articles/660735-how-do-i-select-specific-content-as-part-of-a-course-import). Its [Content Exports API](https://github.com/instructure/canvas-lms/blob/master/app/controllers/content_exports_api_controller.rb) already supports platform-side exports. Fieldpack addresses a different stage: offline review and delivery of a smaller, independently inspectable static cartridge. The reference format is the [1EdTech Common Cartridge 1.1 profile](https://www.imsglobal.org/cc/ccv1p1/imscc_profilev1p1-Implementation.html).

```sh
python -m unittest discover -s tests -v
python tools/build_demo.py --check
python tools/replay_release.py
```

See the [architecture](docs/architecture.md), [format limits](docs/format.md), [media capture notes](docs/media/README.md), and [CI](https://github.com/Master-626/cartridge-fieldpack/actions). Source, original teaching materials, and demonstration media are [MIT licensed](LICENSE). AI-assisted implementation and original sample writing; screenshots and film show the actual application.
