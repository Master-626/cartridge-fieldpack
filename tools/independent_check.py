"""Read the Pocket Transects specimen and its default subset as data. No Fieldpack imports."""

import argparse
import binascii
import hashlib
import json
import posixpath
import struct
import sys
import zipfile
import zlib
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree as ET

CC = "{http://www.imsglobal.org/xsd/imsccv1p1/imscp_v1p1}"
LOM = "{http://ltsc.ieee.org/xsd/imsccv1p1/LOM/manifest}"
MEMBERS = {
    "R-MARK": "lessons/mark.html", "R-COUNT": "lessons/count.html",
    "R-INDEX": "lessons/index.html", "R-STYLE": "shared/notebook.css",
    "R-CARD": "shared/transect.png", "R-KEY": "staff/key.html",
}
SELECTED = {"R-MARK", "R-COUNT", "R-STYLE", "R-CARD"}
TITLES = {"I-MARK": "Mark a starting point", "I-COUNT": "Count a short transect", "I-INDEX": "Index the notebook"}
PRIVATE = b"FIELDNOTE_PRIVATE_KEY_CORAL_47"


def need(value, reason):
    if not value:
        raise ValueError(reason)


class LessonReader(HTMLParser):
    """Index rather than display: get the visible heading, text, and local file references."""
    def __init__(self):
        super().__init__()
        self.links, self.head, self.words = [], [], []
        self.in_head = False

    def handle_starttag(self, tag, attrs):
        need(tag not in {"script", "object", "iframe", "embed", "base", "form", "style"}, "active or non-specimen HTML")
        if tag == "h1":
            self.in_head = True
        for key, value in attrs:
            need(not key.lower().startswith("on"), "active HTML attribute")
            if key in ("href", "src"):
                self.links.append(value)
        if tag == "img":
            need(bool(dict(attrs).get("alt")), "missing plate alternative text")

    def handle_endtag(self, tag):
        if tag == "h1":
            self.in_head = False

    def handle_data(self, data):
        self.words.extend(data.split())
        if self.in_head:
            self.head.append(data)


def check_png(data):
    need(data.startswith(b"\x89PNG\r\n\x1a\n"), "plate signature")
    off, chunks = 8, []
    while off < len(data):
        size, = struct.unpack_from(">I", data, off)
        tag = data[off + 4:off + 8]
        payload = data[off + 8:off + 8 + size]
        crc, = struct.unpack_from(">I", data, off + 8 + size)
        need(binascii.crc32(tag + payload) == crc, "plate CRC")
        chunks.append((tag, payload))
        off += size + 12
    need([tag for tag, _ in chunks] == [b"IHDR", b"IDAT", b"IEND"], "unexpected plate structure")
    need(struct.unpack(">IIBBBBB", chunks[0][1]) == (720, 230, 8, 2, 0, 0, 0), "plate geometry")
    decoder = zlib.decompressobj()
    pixels = decoder.decompress(chunks[1][1], (1 + 3 * 720) * 230 + 1)
    need(len(pixels) == (1 + 3 * 720) * 230 and decoder.eof and not decoder.unused_data, "plate pixels")
    # Confirm all five filled-disc centres and the empty centre of one outlined square.
    for x, y in [(94, 79), (202, 80), (548, 81), (597, 127), (645, 82), (300, 105)]:
        k = (1 + 3 * 720) * y + 1 + 3 * x
        color = "faf6eb" if x == 300 else "ab5739"
        need(pixels[k:k + 3] == bytes.fromhex(color), "plate observation marks")


def read(path, subset=False):
    expected = {k: v for k, v in MEMBERS.items() if not subset or k in SELECTED}
    expected_names = set(expected.values()) | {"imsmanifest.xml"}
    need(path.stat().st_size <= 2_000_000, "not the classroom-sized specimen")
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        need(len(names) == len(expected_names) and set(names) == expected_names, "cartridge member inventory")
        need(all(i.file_size <= 750_000 for i in z.infolist()), "oversized member")
        data = {name: z.read(name) for name in names}
    if subset:
        for contents in data.values():
            need(not any(s in contents for s in (PRIVATE, b"staff/key.html", b"R-KEY", b"I-INDEX", b"lessons/index.html")), "non-selected information in subset")
    else:
        need(PRIVATE in data["staff/key.html"] and all(PRIVATE not in v for k,v in data.items() if k != "staff/key.html"), "source privacy control")
    xml = data["imsmanifest.xml"].decode("utf-8")
    need("<!DOCTYPE" not in xml.upper() and "<!ENTITY" not in xml.upper(), "external XML declarations not supported")
    root = ET.fromstring(xml)
    need(root.tag == CC + "manifest", "not CC 1.1 packaging")
    need(root.findtext(CC+"metadata/"+CC+"schema") == "IMS Common Cartridge" and
         root.findtext(CC+"metadata/"+CC+"schemaversion") == "1.1.0" and
         root.find(CC+"metadata/"+LOM+"lom") is not None, "missing cartridge-level CC metadata")
    ids = [el.get("identifier") for el in root.iter() if el.get("identifier") is not None]
    need(len(ids) == len(set(ids)), "duplicate identifiers")
    orgs = root.findall(CC+"organizations/"+CC+"organization")
    need(len(orgs) == 1 and orgs[0].get("structure") == "rooted-hierarchy", "organization shape")
    roots = orgs[0].findall(CC+"item")
    need(len(roots) == 1 and roots[0].get("identifier") == "ROOT" and roots[0].find(CC+"title") is None, "untitled root")
    branches = roots[0].findall(CC+"item")
    need(len(branches) == 1 and branches[0].get("identifier") == "TRAIL" and branches[0].findtext(CC+"title") == "Walk the transect", "module ancestry")
    leaves = branches[0].findall(CC+"item")
    items = list(TITLES)[:2] if subset else list(TITLES)
    need([e.get("identifier") for e in leaves] == items, "lesson order")
    for e, k in zip(leaves, items):
        need(e.get("identifierref") == "R-" + k[2:] and e.findtext(CC+"title") == TITLES[k] and not e.findall(CC+"item"), "lesson title/launch ID")
    rs = root.findall(CC+"resources/"+CC+"resource")
    need({r.get("identifier") for r in rs} == set(expected), "resource IDs")
    for r in rs:
        key = r.attrib["identifier"]
        need(r.get("type") == "webcontent" and r.get("href") == expected[key], "not a static launch file")
        need([f.get("href") for f in r.findall(CC+"file")] == [expected[key]], "resource owner")
        deps = [d.get("identifierref") for d in r.findall(CC+"dependency")]
        need(deps == (["R-STYLE"] if key in ("R-MARK","R-COUNT","R-INDEX") else []), "explicit shared dependency")
    links = {}
    for key in items:
        name = expected["R-" + key[2:]]
        doc = LessonReader()
        doc.feed(data[name].decode("utf-8"))
        doc.close()
        need("".join(doc.head) == TITLES[key] and len(doc.words) >= 65, "lesson text not readable")
        local = []
        for target in doc.links:
            ref = urlparse(target)
            need(not ref.scheme and not ref.netloc and ref.path and not ref.path.startswith("/"), "nonlocal link")
            to = posixpath.normpath(posixpath.join(posixpath.dirname(name), ref.path))
            need(to in expected.values(), "unresolved authored link")
            local.append(to)
        need(local == (["shared/notebook.css"] if key == "I-INDEX" else ["shared/notebook.css", "shared/transect.png"]), "actual link inventory")
        links[name] = local
    need(b".folio" in data["shared/notebook.css"] and b"url(" not in data["shared/notebook.css"].lower(), "notebook stylesheet")
    check_png(data["shared/transect.png"])
    return data, {"items": items, "resources": sorted(expected), "links": links,
                  "payload_files": len(expected), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def verify(source, subset=None):
    original, src = read(source)
    report = {"source": src, "check": "specimen semantics, local links, member bytes and decoded observation plate"}
    if subset is not None:
        issued, summary = read(subset, subset=True)
        for name, contents in issued.items():
            if name != "imsmanifest.xml":
                need(contents == original[name], "retained bytes differ: " + name)
        report["subset"] = summary
        report["source_bytes_preserved"] = summary["payload_files"]
        report["private_marker_in_subset"] = False
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--subset", type=Path, help="default selection's subset.imscc")
    args = p.parse_args()
    try:
        report = verify(args.source, args.subset)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, ET.ParseError, struct.error, zlib.error) as e:
        p.exit(1, f"Specimen check failed: {e}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
