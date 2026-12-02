# Fieldpack format and replay guide

Fieldpack answers a handoff question: **if I take these lesson occurrences out of this cartridge, which bytes go with them?** Its answer is a closure under the rules below, not a guess about which files are pedagogically necessary.

## A round trip

Run in an existing working directory with the project on the Python path:

~~~sh
python -m fieldpack review examples/course.imscc --out source-desk
python -m fieldpack pack examples/course.imscc examples/selection.json --out my-review
python -m fieldpack verify examples/course.imscc my-review
~~~

Open **source-desk/index.html** locally to choose lessons and download a replacement selection JSON. No upload, local server or browser access to the cartridge is required. To restore a desk with a saved selection, use **review SOURCE --selection SELECTION --out NEWDIR**. A complete source desk contains *source-side* labels, IDs and paths, including unselected ones; share the sealed output instead.

| Sealed file | What it means |
|---|---|
| subset.imscc | New CC 1.1 cartridge. Only the projected manifest plus files in the selected closure. |
| selection.json | Canonical request for the **original** cartridge, in its organization order. |
| receipt.json | Source, selection and subset SHA-256; kept lesson and resource IDs; byte count/hash per original content file; selected/dependency/reference evidence. The subset hash also binds the generated manifest. |
| index.html | Readable handoff, with **only** the retained lessons and resources. It contains Fieldpack UI code and inert manifest-derived metadata, never lesson HTML/CSS or image payloads. |

A supplied request has **exactly** three keys:

~~~json
{
  "format": "fieldpack-selection/1",
  "source_sha256": "bf56944b71bfec853282c8a803ad3bfcb4464cdddf51c319aa25c7089ba83b92",
  "items": ["I-MARK", "I-COUNT"]
}
~~~

This digest is the actual bundled original. It binds the exact source archive bytes, not the XML alone. Repacking the same course with different ZIP timestamps requires a new selection. Keys must be unique and items must be distinct known leaf IDs. There is no selector syntax, script, wildcard, path or resource ID interpretation.

## Projection and evidence

1. Read one manifest namespace (CC 1.1), one rooted-hierarchy organization and one titleless root container. A selectable leaf is an item with an **identifierref**. Branches and empty folders aren't selectable. Two items that reference one resource are still two editorial choices.
2. Start at the resource of each chosen leaf. Follow all declared **dependency** edges. A selected leaf requires a declared entry point. Include **every file** of every retained resource, not just its entry point.
3. Scan supported HTML and CSS files for static local file references. If the current resource declares the target, no other owner is needed. Otherwise follow the target's **unique** declaring resource and consider all of its files and dependencies too. Missing paths, undeclared/ambiguous owners and unsupported content block that lesson. A visited set makes cycles finite. Same-document anchors add no extra file. No fragment-existence claim is made.
4. Keep exactly those leaves and the ancestors needed to reach them, with their source IDs and order. Rebuild resource declarations in source order; preserve original file bytes. The manifest receives a deterministic new identifier and minimal fresh LOM metadata, not the source's authoring metadata. Item/organization titles are retained with normalized whitespace. No empty sibling branch or unrelated ZIP member is copied. Discovered links are reported separately from manifest dependencies; they are not passed off as source declarations.

The receipt lists **selected** edges from item to resource, **dependency** edges between resources and **reference** edges with both resource IDs and paths. This is dependency evidence, not an answer-key detector. If a lesson declares or references staff material, it travels; inventory and review the files. File bytes, including embedded metadata or private text in an *included* file, are not redacted. The tool does not determine distribution rights.

## Supported input profile (v1)

This is a small offline static publishing format, not a validator or full LMS importer. Its conventions derive from the [1EdTech CC 1.1 implementation profile](https://www.imsglobal.org/cc/ccv1p1/imscc_profilev1p1-Implementation.html). It does not establish CC certification, learning outcomes, accessibility compliance, or behavior in any particular LMS.

- Root **imsmanifest.xml**, UTF-8, CC 1.1 imscp namespace, **IMS Common Cartridge** (also accepts the 1EdTech spelling), version **1.1.0**, LOM manifest element and a single rooted organization. Manifest, organization, items and resources need portable, unique ASCII identifiers. No DTD/entities, processing directives other than the XML declaration, scoped **xml:base**, authorization markup, extension-driven organization or multi-organization interpretation. Source LOM is not schema-validated at runtime.
- Only **webcontent** resource closures. Files, entry point and dependencies must use the supported manifest shape. An unsupported unrelated resource (e.g. assessment or LTI) can stay behind; a selection reaching it cannot be packed. Malformed structure, unsafe ZIP metadata or global limits reject the source entirely. Do not use this as a round-trip editor for a full CC.
- **.html/.htm**: UTF-8, nested/balanced static text, sections, lists, figures, tables and ordinary formatting. Direct references: **a[href]**, **img[src]**, stylesheet **link[href]**, **style** elements and inline **style**. Attribute allowlist for ordinary titles/classes/IDs, semantics, accessibility attributes and elementary layout. Simple HTML doctype/charset accepted. No scripts, event attributes, frames, forms, SVG, objects, base URLs, srcset, embedded media, external URL schemes, HTTP directives or HTML/XML include mechanisms. Unsupported markup is rejected rather than partially interpreted.
- **.css**: UTF-8, flat selector/declaration blocks, optional leading local **@import** (quoted string or url()), local **url()** and simple numeric color/size functions. No nested rules, media queries, CSS escapes, arbitrary functions, custom properties, dynamic variables or URL alternatives. A stylesheet which uses broader valid CSS can be outside this profile.
- **.txt**: UTF-8 data without embedded control characters. **.png, .gif, .jpg/.jpeg**: checked for expected starting signatures and copied as opaque bytes, not decoded or proved harmless. Other binary formats, XHTML/XML course pages, JavaScript, fonts and PDF are out of profile in version 1.
- Literal relative archive paths, slash-separated, portable ASCII name components; spaces allowed inside names. Links can use **.**, **..** (within archive root) and simple fragments. Absolute/remote addresses, percent encodings, backslashes, query strings, device names, case collisions and ambiguous paths are refused. An unreachable local target can't be “fixed” by fetching from the web.

Limits are enforced **before or during reading**, not as an extract-then-clean-up step: 40 MiB source ZIP, 32 MiB total expanded bytes, 8 MiB/member, 1 MiB/text member, 1,024 ZIP entries; stored/deflate classic single-disk ZIP only, no encryption or links. Manifest: 8,192 XML elements, depth 48, 512 organization items and 512 resources; up to 1,024 static links/file, 8,192 discovered reference edges and a 4 MiB review model. HTML nesting ≤128. The selection file limit is 128 KiB. No member is extracted to an input-supplied path.

## Failure, verification and recovery

A successful command exits **0**; rejected inputs, stale selections, existing output and I/O failures exit **2**. Correct the source in its authoring tool or choose an unaffected lesson, regenerate the selection if source bytes changed, then run into a **new directory with an existing parent**. Files are staged, the destination is reserved exclusively and normal write errors roll back only the newly created outputs. If the process or machine is abruptly killed, leave any partial directory aside and choose a new one; **verify** will not accept a missing or extra file. Source inputs are read-only.

**verify SOURCE SEALED_DIR** replays the source-bound selection and compares all four files, including the generated review page, byte for byte. Retain the same Fieldpack version for exact reproduction. The entire verifier runs locally. A passing result means *internally consistent, reproducible from these supplied bytes*. It is not a signature and does not prove who approved a selection. If provenance matters, retain the source digest, receipt digest and reviewer approval separately.

**Review before sharing:** the portable cartridge contains the selected original material. The seal is evidence, not a sanitizer. Review the manifest paths and all included resources according to your publication policy; only open courses you trust in other software.
