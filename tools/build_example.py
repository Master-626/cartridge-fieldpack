"""Rebuild the original Pocket Transects classroom cartridge without network access."""

import argparse
import binascii
import hashlib
import io
import json
import struct
import sys
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
CC = "http://www.imsglobal.org/xsd/imsccv1p1/imscp_v1p1"
LOM = "http://ltsc.ieee.org/xsd/imsccv1p1/LOM/manifest"
LESSONS = (
    ("MARK", "Mark a starting point", "lessons/mark.html"),
    ("COUNT", "Count a short transect", "lessons/count.html"),
    ("INDEX", "Index the notebook", "lessons/index.html"),
)
ASSETS = (("R-STYLE", "shared/notebook.css"), ("R-CARD", "shared/transect.png"), ("R-KEY", "staff/key.html"))


def plate():
    """Draw three observation stations, in RGB; use literal DEFLATE blocks for reproducibility."""
    w, h = 720, 230
    p = bytearray(bytes.fromhex("f2ecdc") * (w * h))
    ink, rust, light, white = "25484d", "ab5739", "b8b6a5", "faf6eb"

    def rect(x, y, a, b, color):
        line = bytes.fromhex(color) * (a - x)
        for j in range(y, b):
            p[3 * (j * w + x):3 * (j * w + a)] = line

    def disc(x, y, radius):
        for j in range(-radius, radius + 1):
            for i in range(-radius, radius + 1):
                if i * i + j * j <= radius * radius:
                    at = 3 * ((y + j) * w + x + i)
                    p[at:at + 3] = bytes.fromhex(rust)

    rect(28, 35, 692, 186, ink)
    rect(31, 38, 689, 183, white)
    for x in (250, 470):
        for y in range(40, 175, 11):
            rect(x, y, x + 2, y + 6, light)
    for x, y in ((157, 118), (300, 105), (394, 141), (513, 125)):
        rect(x - 9, y - 9, x + 9, y + 9, ink)
        rect(x - 6, y - 6, x + 6, y + 6, white)
    for x, y in ((94, 79), (202, 80), (548, 81), (597, 127), (645, 82)):
        disc(x, y, 12)
    rect(45, 202, 673, 205, ink)
    for i in range(15):
        rect(37, 196 + i, 39 + min(i, 14 - i), 197 + i, rust)
        rect(668, 196 + i, 670 + min(i, 14 - i), 197 + i, ink)
    raw = b"".join(b"\0" + p[y * 3 * w:(y + 1) * 3 * w] for y in range(h))
    parts = [raw[i:i + 65535] for i in range(0, len(raw), 65535)]
    payload = b"\x78\x01" + b"".join(
        bytes([i == len(parts) - 1]) + struct.pack("<HH", len(c), 65535 - len(c)) + c
        for i, c in enumerate(parts)
    ) + struct.pack(">I", zlib.adler32(raw))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", binascii.crc32(kind + data))

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", payload) + chunk(b"IEND", b"")


def manifest():
    ET.register_namespace("", CC)
    ET.register_namespace("lom", LOM)
    root = ET.Element(f"{{{CC}}}manifest", identifier="Pocket-Transects")

    def add(parent, tag, text=None, ns=CC, **attrs):
        e = ET.SubElement(parent, f"{{{ns}}}{tag}", attrs)
        e.text = text
        return e

    metadata = add(root, "metadata")
    add(metadata, "schema", "IMS Common Cartridge")
    add(metadata, "schemaversion", "1.1.0")
    general = add(add(metadata, "lom", ns=LOM), "general", ns=LOM)
    add(add(general, "title", ns=LOM), "string", "Pocket Transects", ns=LOM, language="en")
    add(general, "language", "en", ns=LOM)
    org = add(add(root, "organizations"), "organization", identifier="NOTEBOOK", structure="rooted-hierarchy")
    add(org, "title", "Pocket Transects")
    folder = add(add(org, "item", identifier="ROOT"), "item", identifier="TRAIL")
    add(folder, "title", "Walk the transect")
    resources = add(root, "resources")
    for code, title, path in LESSONS:
        add(add(folder, "item", identifier=f"I-{code}", identifierref=f"R-{code}"), "title", title)
        res = add(resources, "resource", identifier=f"R-{code}", type="webcontent", href=path)
        add(res, "file", href=path)
        add(res, "dependency", identifierref="R-STYLE")
    for code, path in ASSETS:
        res = add(resources, "resource", identifier=code, type="webcontent", href=path)
        add(res, "file", href=path)
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def products():
    authored = EXAMPLES / "notebook"
    files = {p.relative_to(authored).as_posix(): p.read_bytes().replace(b"\r\n", b"\n")
             for p in sorted(authored.rglob("*")) if p.is_file() and p.suffix in (".css", ".html")}
    expected = {p for _, _, p in LESSONS} | {p for _, p in ASSETS if not p.endswith(".png")}
    if set(files) != expected:
        raise ValueError("Expanded lesson inventory differs from the authored specimen")
    files.update({"imsmanifest.xml": manifest(), "shared/transect.png": plate()})
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as z:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data)
    course = stream.getvalue()
    selection = {"format": "fieldpack-selection/1", "source_sha256": hashlib.sha256(course).hexdigest(),
                 "items": ["I-MARK", "I-COUNT"]}
    return {"course.imscc": course, "selection.json": (json.dumps(selection, indent=2) + "\n").encode()}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=EXAMPLES, help="directory to write or check")
    cli.add_argument("--check", action="store_true", help="compare bytes, do not write")
    args = cli.parse_args(argv)
    for name, data in products().items():
        path = args.out / name
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                cli.exit(1, f"Different or missing: {name}\n")
        else:
            args.out.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)
        print(f"{hashlib.sha256(data).hexdigest()}  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
