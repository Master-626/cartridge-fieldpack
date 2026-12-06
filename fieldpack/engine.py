"""Fieldpack's bounded static cartridge profile; no execution, extraction or network."""
from __future__ import annotations

import hashlib
import io
import json
import os
import posixpath
import re
import stat
import struct
import tempfile
import unicodedata
import zipfile
import zlib
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
import xml.etree.ElementTree as ET

NS = "http://www.imsglobal.org/xsd/imsccv1p1/imscp_v1p1"
Q = "{"+NS+"}"
ET.register_namespace("", NS)
MANIFEST = "imsmanifest.xml"
MIB = 1024 * 1024
ARCHIVE_LIMIT = 40 * MIB
MEMBER_LIMIT = 8 * MIB
TOTAL_LIMIT = 32 * MIB
TEXT_LIMIT = 1 * MIB
MEMBER_COUNT = 1024
RESOURCE_COUNT = 512
ITEM_COUNT = 512
EDGE_LIMIT = 8192
MODEL_BUDGET = 4 * MIB
FORMAT = "fieldpack-selection/1"


class FieldError(ValueError):
    """A source or request is outside the supported profile."""


def need(ok, message):
    if not ok:
        raise FieldError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=True, sort_keys=True, indent=2,
                       allow_nan=False) + "\n").encode("ascii")


def read_bounded(path, cap):
    path = Path(path)
    need(path.is_file(), "expected a regular file")
    with path.open("rb") as stream:
        data = stream.read(cap + 1)
    need(len(data) <= cap, "input exceeds size limit")
    return data


def clean_label(label):
    need(isinstance(label, str) and len(label) <= 512 and all(
        not unicodedata.category(c).startswith("C") for c in label),
        "unsupported title length or control character")
    return label


def parse_json(data):
    def pairs(obj):
        result = {}
        for k, v in obj:
            need(k not in result, "duplicate JSON key")
            result[k] = v
        return result
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=pairs)
    except (UnicodeError, ValueError, RecursionError) as e:
        raise FieldError("invalid selection JSON") from e


# Portable literal archive paths. References use this same ASCII subset;
# URL encodings and query strings are intentionally out of profile.
def part_ok(s):
    return (1 <= len(s) <= 120 and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]*", s)
            and not s.endswith((".", " ")) and s.split(".")[0].rstrip(" ").lower() not in
            {"con", "prn", "aux", "nul", *("com%d" % i for i in range(1, 10)),
             *("lpt%d" % i for i in range(1, 10))})


def safe_path(p):
    need(isinstance(p, str) and 0 < len(p) <= 240
         and all(part_ok(s) for s in p.split("/")), "unsafe or unsupported archive path")
    return p


def target(origin, url):
    need(isinstance(url, str) and 0 < len(url) <= 512 and url == url.strip()
         and not re.search(r"[\x00-\x1f\x7f%?\\]", url)
         and not url.startswith("/"), "remote, dynamic or unsupported reference")
    path, sep, anchor = url.partition("#")
    # Colons are allowed in fragment IDs, never in reference paths or schemes.
    need(":" not in path, "remote, dynamic or unsupported reference")
    need(not sep or re.fullmatch(r"[A-Za-z0-9_.:-]*", anchor), "unsupported fragment")
    if not path:
        return origin
    need(all(x in (".", "..") or part_ok(x) for x in path.split("/")),
         "unsupported reference path")
    return safe_path(posixpath.normpath(posixpath.join(posixpath.dirname(origin), path)))


def check_directory(data):
    # ZipFile builds an object for every central record before exposing infolist.
    # Count the raw fixed headers first so the entry cap also bounds that work.
    end = data.rfind(b"PK\x05\x06", max(0,len(data)-65557))
    need(end >= 0 and end+22 <= len(data), "missing ZIP directory")
    disk, cd_disk, n_disk, n, size, start, comment = struct.unpack_from("<4H2IH",data,end+4)
    need(disk == cd_disk == 0 and n_disk == n and 0 < n <= MEMBER_COUNT
         and start+size == end and end+22+comment == len(data)
         and data.startswith(b"PK\x03\x04"), "unsupported ZIP directory layout")
    pos = start
    for _ in range(n):
        need(pos+46 <= end and data[pos:pos+4] == b"PK\x01\x02","invalid ZIP directory records")
        lengths = struct.unpack_from("<3H", data, pos+28)
        pos += 46+sum(lengths)
    need(pos == end,"inconsistent ZIP entry count")


def open_members(data):
    need(len(data) <= ARCHIVE_LIMIT, "archive exceeds size limit")
    check_directory(data)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            need(0 < len(infos) <= MEMBER_COUNT, "ZIP entry count outside limit")
            total, seen, cases, dirs, files = 0, set(), {}, set(), set()
            for inf in infos:
                directory = inf.is_dir()
                p = safe_path(inf.filename[:-1] if directory else inf.filename)
                need(inf.orig_filename == inf.filename and p not in seen, "duplicate or unsafe ZIP name")
                seen.add(p)
                bits = inf.external_attr >> 16
                kind = stat.S_IFMT(bits)
                need(kind in (0, stat.S_IFDIR if directory else stat.S_IFREG)
                     and not inf.external_attr & 0x400, "non-regular ZIP member")
                need(inf.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                     and not (inf.flag_bits & 1), "unsupported ZIP compression or encryption")
                need(inf.file_size <= MEMBER_LIMIT and (not directory or inf.file_size == 0),
                     "ZIP member exceeds size limit")
                total += inf.file_size
                need(total <= TOTAL_LIMIT, "expanded ZIP exceeds size limit")
                chunks = p.split("/")
                for i in range(1, len(chunks)+1):
                    prefix = "/".join(chunks[:i])
                    fold = prefix.casefold()
                    need(cases.setdefault(fold, prefix) == prefix, "case-colliding ZIP path")
                    if i < len(chunks) or directory:
                        dirs.add(prefix)
                if not directory:
                    files.add(p)
            need(not dirs.intersection(files), "file and directory collide")
            need(MANIFEST in files, "missing root imsmanifest.xml")
            members = {}
            # Stream bounded members; CRC and local header are checked on read.
            for inf in infos:
                if inf.is_dir():
                    continue
                with z.open(inf) as stream:
                    content = stream.read(inf.file_size + 1)
                need(len(content) == inf.file_size, "ZIP member length mismatch")
                members[inf.filename] = content
            return members
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError,
            EOFError, ValueError, zlib.error) as e:
        if isinstance(e, FieldError):
            raise
        raise FieldError("invalid or unreadable ZIP") from e


def utf8(data):
    need(len(data) <= TEXT_LIMIT, "text file exceeds size limit")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError as e:
        raise FieldError("text must be UTF-8") from e
    need(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", text),
         "unsupported control in text")
    return text


def css_refs(source, inline=False):
    """Parse deliberately limited flat CSS rules and leading static imports."""
    need(len(source) <= TEXT_LIMIT, "CSS exceeds size limit")
    need(not re.search(r"\\|<!--|-->", source), "unsupported CSS syntax")
    parts, pos = [], 0
    while (start := source.find("/*",pos)) >= 0:
        end = source.find("*/", start+2)
        need(end >= 0, "unclosed CSS comment")
        parts.extend((source[pos:start]," "))
        pos = end+2
    parts.append(source[pos:])
    css = "".join(parts)
    refs = []
    url_arg = r"""(?:"([^"()\r\n]*)"|'([^'()\r\n]*)'|([A-Za-z0-9_./#%-]+))"""
    url_fn = re.compile(r"\burl\(\s*" + url_arg + r"\s*\)", re.I)
    def url_replace(m):
        refs.append(next(x for x in m.groups() if x is not None))
        return "URL"
    while not inline and (m := re.match(r"""\s*@import\s+(?:url\(\s*(""" + url_arg
             + r""")\s*\)|"([^"\r\n]*)"|'([^'\r\n]*)')\s*;""", css, re.I)):
        refs.append(next(x for x in m.groups()[1:] if x is not None))
        need(len(refs) <= 1024, "too many CSS imports")
        css = css[m.end():]
    need(not any(x in css for x in ("@", "/*", "*/", "<")),
         "unsupported CSS rule or comment")
    rules = []
    if inline:
        rules.append(css)
    else:
        pos = 0
        rule = re.compile(r"([^{}]+)\{([^{}]*)\}")
        while m := rule.match(css,pos):
            need(re.fullmatch(r"[\sA-Za-z0-9_.,#>*:+~-]+", m[1]) is not None,
                 "unsupported CSS selector")
            rules.append(m[2])
            pos = m.end()
        need(not css[pos:].strip(), "unsupported CSS rule")
    for block in rules:
        for item in block.split(";"):
            if not item.strip():
                continue
            prop, colon, val = item.partition(":")
            prop = prop.strip().lower()
            need(colon and re.fullmatch(r"[a-z][a-z0-9-]*",prop) and prop not in
                 {"behavior","filter","content","src","cursor"}, "unsupported CSS property")
            val = url_fn.sub(url_replace, val)
            # Only numeric color functions. No CSS escapes, variables, custom
            # functions, strings or protocols survive into this grammar.
            val = re.sub(r"\b(?:rgba?|hsla?)\([\d.%\s,+/-]+\)", "COLOR", val, flags=re.I)
            val = re.sub(r"\b(?:clamp|min|max)\(\s*-?(?:\d+(?:\.\d+)?|\.\d+)[a-z%]*"
                         r"(?:\s*,\s*-?(?:\d+(?:\.\d+)?|\.\d+)[a-z%]*){1,3}\s*\)",
                         "SIZE", val, flags=re.I)
            need(re.fullmatch(r"[\w\s#.%/,!+-]+", val, flags=re.ASCII)
                 and not re.search(r"\b(?:javascript|expression)\b",val, re.I),
                 "unsupported or dynamic CSS value")
    return refs


_TAGS = set(("html head title meta link style body main article aside header footer nav section "
             "h1 h2 h3 h4 h5 h6 p ol ul li dl dt dd div span em i b u s strong small sup sub "
             "figure figcaption a img br hr pre code blockquote table caption thead tbody tfoot "
             "tr th td time address abbr kbd mark q samp var").split())
_VOID = {"meta", "link", "img", "br", "hr"}
_ATTRS = {"html":{"lang","dir"}, "meta":{"charset","name","content"}, "link":{"href","rel","type"},
          "style":{"type"}, "img":{"src","alt","width","height","loading"}, "a":{"href","title"},
          "time":{"datetime"}, "ol":{"start","reversed"}, "li":{"value"},
          "td":{"colspan","rowspan","headers"},"th":{"colspan","rowspan","scope","headers"}}


class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.refs, self.stack = [], []

    def handle_starttag(self, tag, attrs):
        need(tag in _TAGS, "unsupported HTML element: "+tag[:40])
        need(len(self.stack) < 128, "HTML nesting limit exceeded")
        keys = [k for k,v in attrs]
        need(len(set(keys)) == len(keys) and len(keys) <= 24,
             "duplicate or excess HTML attributes")
        for k, v in attrs:
            need(k in {"id","class","title","lang","dir","role","style"} or
                 k.startswith("aria-") or k in _ATTRS.get(tag, ()),
                 "unsupported HTML attribute: "+k[:40])
            if k in ("src", "href"):
                need(v is not None, "empty HTML reference")
                self.refs.append(v)
            if k == "style":
                need(v is not None, "missing inline CSS")
                self.refs.extend(css_refs(v, inline=True))
        values = dict(attrs)
        if tag == "meta":
            need(set(keys) == {"charset"} and (values["charset"] or "").lower() in {"utf-8","utf8"}
                 or set(keys) == {"name","content"} and values["name"] in {"viewport","description","author"},
                 "unsupported meta directive or encoding")
        if tag == "link":
            need((values.get("rel") or "").lower() == "stylesheet" and values.get("href"),
                 "only local stylesheet links are supported")
        if tag == "style":
            need((values.get("type") or "text/css").lower() == "text/css", "unsupported stylesheet type")
        if tag not in _VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        need(tag in _VOID, "only void HTML elements may self-close")
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        need(self.stack and self.stack.pop() == tag, "unbalanced or unsupported HTML markup")

    def handle_data(self, data):
        if self.stack and self.stack[-1] == "style":
            self.refs.extend(css_refs(data))
        else:
            need("<" not in data, "ambiguous HTML markup; encode literal less-than in text")

    def handle_decl(self, decl):
        need(decl.lower() == "doctype html", "unsupported HTML declaration")

    def handle_comment(self, data):
        need("--" not in data and "<" not in data and ">" not in data, "ambiguous HTML comment")

    def unknown_decl(self, data):
        raise FieldError("unsupported HTML declaration")

    def handle_pi(self, data):
        raise FieldError("HTML processing instructions are unsupported")


def references(path, data):
    ext = posixpath.splitext(path)[1].lower()
    if ext in (".html", ".htm"):
        p = Links()
        try:
            p.feed(utf8(data))
            p.close()
        except (AssertionError, RecursionError) as e:
            raise FieldError("invalid HTML") from e
        need(not p.stack, "unclosed HTML markup")
        result = p.refs
    elif ext == ".css":
        result = css_refs(utf8(data))
    elif ext == ".txt":
        utf8(data)
        result = []
    else:
        accepted = ((ext == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n")) or
                    (ext in (".jpg",".jpeg") and data.startswith(b"\xff\xd8\xff")) or
                    (ext == ".gif" and data.startswith((b"GIF87a",b"GIF89a"))))
        need(accepted, "unsupported file type or image signature")
        result = []
    need(len(result) <= 1024, "too many references in file")
    return sorted({target(path, val) for val in result} - {path})


LOM = "{http://ltsc.ieee.org/xsd/imsccv1p1/LOM/manifest}"
ET.register_namespace("lom", LOM[1:-1])
XSI_SCHEMA = "{http://www.w3.org/2001/XMLSchema-instance}schemaLocation"


def xml_shape(node, attrs=(), children=()):
    need(set(node.attrib) <= set(attrs), "unsupported manifest attribute")
    need(all(c.tag in {Q+n for n in children} for c in node), "unsupported manifest element")


def one(node, name, required=True):
    matches = node.findall(Q+name)
    need(len(matches) in ((1,) if required else (0, 1)), "expected "+name+" in manifest")
    return matches[0] if matches else None


def title(node):
    t = one(node, "title", False)
    if t is None:
        return ""
    need(not list(t) and not t.attrib, "unsupported title markup")
    return clean_label(" ".join((t.text or "").split()))


def xml_root(data):
    src = utf8(data)
    need(not re.search(r"<!(?!--)|<\?(?!xml\s)", src, re.I),
         "DTD, entities and processing directives are unsupported")
    if src.startswith("<?xml"):
        decl = src.split("?>",1)[0]
        need(not re.search(r"""encoding\s*=\s*["'](?!utf-?8["'])""", decl, re.I),
             "manifest must declare UTF-8")
    try:
        root = ET.fromstring(src)
    except ET.ParseError as e:
        raise FieldError("invalid manifest XML") from e
    need(root.tag == Q+"manifest", "expected the Common Cartridge 1.1 namespace")
    depth, count = [(root, 1)], 0
    while depth:
        el, level = depth.pop()
        count += 1
        need(level <= 48 and count <= 8192, "manifest size or depth limit")
        need("{http://www.w3.org/XML/1998/namespace}base" not in el.attrib, "xml:base unsupported")
        need("authorization" not in el.tag.lower(), "authorization-controlled cartridges unsupported")
        depth.extend((c,level+1) for c in el)
    return root


def manifest_path(value):
    p = safe_path(value)
    need(p != MANIFEST, "manifest cannot be a teaching asset")
    return p


class Cartridge:
    def __init__(self, data):
        self.source_sha256 = digest(data)
        self.members = open_members(data)
        root = xml_root(self.members[MANIFEST])
        xml_shape(root, ["identifier", XSI_SCHEMA], ["metadata","organizations","resources"])
        self.ids = set()
        self._new_id(root)
        meta = one(root,"metadata")
        need(meta.findtext(Q+"schema") in {"IMS Common Cartridge", "1EdTech Common Cartridge"}
             and meta.findtext(Q+"schemaversion") == "1.1.0" and meta.find(LOM+"lom") is not None,
             "expected CC 1.1.0 metadata and LOM")
        orgs = one(root, "organizations")
        xml_shape(orgs, [], ["organization"])
        org = one(orgs, "organization")
        xml_shape(org, ["identifier","structure"], ["title","item"])
        need(org.get("structure") == "rooted-hierarchy", "expected rooted-hierarchy organization")
        self.org_id = self._new_id(org)
        self.org_title = title(org)
        self.course = self.org_title or "Selected course"
        self.tree = one(org, "item")
        self.lessons = []
        self.nodes = {}
        self._visit(self.tree, [], True)
        need(self.lessons, "cartridge has no selectable lessons")
        container = one(root, "resources")
        xml_shape(container, [], ["resource"])
        need(len(container) <= RESOURCE_COUNT, "resource limit exceeded")
        self.resources, self.faults = {}, {}
        self.owners = defaultdict(list)
        for element in container:
            rid = self._new_id(element)
            r = self.resources[rid] = {"id":rid, "type":clean_label(element.get("type","")), "href":"",
                                        "files":[], "dependencies":[], "references":[]}
            faults = self.faults[rid] = []
            # Gather safe file declarations even on out-of-profile resources:
            # ambiguous ownership must never silently carry another resource.
            for f in element.findall(Q+"file"):
                try:
                    p = manifest_path(f.get("href"))
                except FieldError as e:
                    faults.append(str(e))
                    continue
                if p in r["files"]:
                    faults.append("duplicate declared file")
                else:
                    r["files"].append(p)
                    self.owners[p].append(rid)
            try:
                xml_shape(element, ["identifier","type","href"], ["file","dependency"])
                need(r["type"] == "webcontent", "unsupported resource type")
                if element.get("href") is not None:
                    r["href"] = manifest_path(element.get("href"))
                    need(r["href"] in r["files"], "entry point not declared as file")
                for child in element:
                    if child.tag == Q+"dependency":
                        xml_shape(child, ["identifierref"])
                        d = child.get("identifierref", "")
                        need(d not in r["dependencies"] and self._valid_id(d), "invalid or duplicate dependency")
                        r["dependencies"].append(d)
                    else:
                        xml_shape(child, ["href"])
            except FieldError as e:
                faults.append(str(e))
        self._scan_files()
        self._plan()

    @staticmethod
    def _valid_id(s):
        return isinstance(s,str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,119}", s)

    def _new_id(self, element):
        ident = element.get("identifier","")
        need(self._valid_id(ident) and ident not in self.ids, "invalid or duplicate manifest identifier")
        self.ids.add(ident)
        return ident

    def _visit(self, node, ancestors, root=False):
        xml_shape(node, ["identifier","identifierref"], ["title","item"])
        ident = self._new_id(node)
        name, ref = title(node), node.get("identifierref","")
        children = node.findall(Q+"item")
        need(len(self.nodes) < ITEM_COUNT and (not ref or self._valid_id(ref)),
             "item limit or invalid resource reference")
        need(not root or (not name and not ref and children), "expected a titleless root container")
        need(root or name, "lesson or folder title is required")
        self.nodes[ident] = (name, ref)
        if children or not ref:
            need(not ref, "mixed folder/resource item unsupported")
            for child in children:
                self._visit(child, ancestors+([name] if name else []))
        else:
            self.lessons.append({"id":ident, "title":name, "path":ancestors[:], "resource":ref})

    def _scan_files(self):
        refs_by_file, total_edges = {}, 0
        for rid,r in self.resources.items():
            faults = self.faults[rid]
            if not faults:
                for dep in r["dependencies"]:
                    if dep not in self.resources:
                        faults.append("missing dependency: "+dep)
                for p in r["files"]:
                    try:
                        need(p in self.members, "declared file missing")
                        if p not in refs_by_file:
                            refs_by_file[p] = references(p, self.members[p])
                        for dest in refs_by_file[p]:
                            need(dest in self.members, "local target missing: "+dest)
                            owners = self.owners.get(dest,[])
                            need(owners, "local target has no declared owner: "+dest)
                            # Self-owned targets do not require pulling any other owner.
                            need(rid in owners or len(owners) == 1,
                                 "local target has ambiguous owners: "+dest)
                            owner = rid if rid in owners else owners[0]
                            r["references"].append({"from":p,"to":dest,"resource":owner})
                            total_edges += 1
                            need(total_edges <= EDGE_LIMIT, "reference budget exceeded")
                    except FieldError as e:
                        faults.append(p+": "+str(e))
                        break
            need(total_edges <= EDGE_LIMIT, "reference budget exceeded")

    def _plan(self):
        cache, budget = {}, 0
        for lesson in self.lessons:
            start = lesson["resource"]
            if start not in cache:
                seen, allfiles, issues, queue = set(), set(), set(), [start]
                if start in self.resources and not self.resources[start]["href"]:
                    issues.add(start+": no declared lesson entry point")
                while queue:
                    r = queue.pop()
                    if r in seen:
                        continue
                    seen.add(r)
                    if r not in self.resources:
                        issues.add("missing resource: "+r)
                        continue
                    res = self.resources[r]
                    issues.update(r+": "+x for x in self.faults[r])
                    allfiles.update(res["files"])
                    queue.extend(res["dependencies"])
                    queue.extend(e["resource"] for e in res["references"])
                cache[start] = (sorted(seen.intersection(self.resources)), sorted(allfiles), sorted(issues))
            lesson["closure"], lesson["files"], lesson["issues"] = cache[start]
            budget += sum(len(x)+8 for k in ("closure","files","issues") for x in lesson[k])
            need(budget <= MODEL_BUDGET, "combined lesson preview exceeds size limit")
        need(len(encoded(self.model())) <= MODEL_BUDGET, "review model exceeds size limit")

    def selection(self, obj):
        need(isinstance(obj,dict) and set(obj) == {"format","source_sha256","items"}
             and obj["format"] == FORMAT, "invalid selection format")
        need(obj["source_sha256"] == self.source_sha256, "selection belongs to different source bytes")
        ids = obj["items"]
        need(isinstance(ids,list) and 0 < len(ids) <= ITEM_COUNT and all(self._valid_id(i) for i in ids)
             and len(set(ids)) == len(ids), "selection must contain distinct lesson identifiers")
        requested = set(ids)
        chosen = [lesson for lesson in self.lessons if lesson["id"] in requested]
        need(len(chosen) == len(ids), "selection contains an unknown or non-leaf identifier")
        for lesson in chosen:
            need(not lesson["issues"], "blocked "+lesson["id"]+": "+"; ".join(lesson["issues"][:4]))
        return {"format":FORMAT, "source_sha256":self.source_sha256,
                "items":[lesson["id"] for lesson in chosen]}

    def model(self, selection=None, *, sealed=False):
        selected = list(selection["items"]) if selection else []
        lessons = [lesson for lesson in self.lessons if not sealed or lesson["id"] in selected]
        keep = {r for lesson in lessons for r in lesson["closure"]}
        resources = [r for r in self.resources.values() if not sealed or r["id"] in keep]
        return {"schema":1, "view":"pack" if sealed else "review", "source_sha256":self.source_sha256,
                "course":self.course,"lessons":lessons,"resources":resources,"selected":selected}

    def manifest(self, model, selection):
        # Projection, not an XML subtree copy: unrelated metadata, namespace
        # attributes, comments and private authoring notes never ride along.
        ident = "fieldpack_"+digest(encoded(selection))[:24]
        while ident in self.ids:
            ident += "_"
        root = ET.Element(Q+"manifest", {"identifier":ident})
        sub = ET.SubElement
        metadata = sub(root, Q+"metadata")
        sub(metadata, Q+"schema").text = "IMS Common Cartridge"
        sub(metadata, Q+"schemaversion").text = "1.1.0"
        title_node = sub(sub(sub(metadata, LOM+"lom"), LOM+"general"),LOM+"title")
        sub(title_node, LOM+"string", {"language":"en"}).text = "Selected lessons"
        org = sub(sub(root,Q+"organizations"), Q+"organization",
                  {"identifier":self.org_id,"structure":"rooted-hierarchy"})
        if self.org_title:
            sub(org, Q+"title").text = self.org_title
        selected = set(selection["items"])

        def project(node):
            ident = node.attrib["identifier"]
            name, ref = self.nodes[ident]
            kids = [n for c in node.findall(Q+"item") if (n := project(c)) is not None]
            if not kids and ident not in selected:
                return None
            el = ET.Element(Q+"item", {"identifier":ident})
            if ref:
                el.set("identifierref",ref)
            if name:
                sub(el, Q+"title").text = name
            el.extend(kids)
            return el
        org.append(project(self.tree))
        resnode = sub(root, Q+"resources")
        for res in model["resources"]:
            attr = {"identifier":res["id"], "type":"webcontent"}
            if res["href"]:
                attr["href"] = res["href"]
            el = sub(resnode, Q+"resource", attr)
            for p in res["files"]:
                sub(el, Q+"file", {"href":p})
            for dep in res["dependencies"]:
                sub(el, Q+"dependency", {"identifierref":dep})
        return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"

    def pack(self, obj):
        from .web import render
        selection = self.selection(obj)
        model = self.model(selection, sealed=True)
        files = sorted({p for lesson in model["lessons"] for p in lesson["files"]})
        manifest = self.manifest(model,selection)
        need(len(manifest) <= TEXT_LIMIT and len(manifest)+sum(len(self.members[p]) for p in files)
             <= TOTAL_LIMIT, "projected cartridge exceeds profile limits")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_STORED) as z:
            for p in sorted([MANIFEST]+files):
                i = zipfile.ZipInfo(p,(2020,1,1,0,0,0))
                i.create_system = 3
                i.external_attr = 0o100644 << 16
                z.writestr(i, manifest if p == MANIFEST else self.members[p])
        subset = buf.getvalue()
        reasons = [{"kind":"selected","from":lesson["id"],"to":lesson["resource"]}
                   for lesson in model["lessons"]]
        for r in model["resources"]:
            reasons += [{"kind":"dependency","from":r["id"],"to":d} for d in r["dependencies"]]
            reasons += [{"kind":"reference","from":r["id"],"to":e["resource"],
                         "from_file":e["from"],"to_file":e["to"]} for e in r["references"]]
        selection_bytes = encoded(selection)
        receipt = {"format":"fieldpack-receipt/1","source_sha256":self.source_sha256,
                   "subset_sha256":digest(subset),"selection_sha256":digest(selection_bytes),
                   "items":selection["items"],"resources":[r["id"] for r in model["resources"]],
                   "files":[{"path":p,"sha256":digest(self.members[p]), "bytes":len(self.members[p])}
                            for p in files], "reasons":reasons}
        return {"subset.imscc":subset, "selection.json":selection_bytes,
                "receipt.json":encoded(receipt), "index.html":render(model).encode("utf-8")}

    def review(self, selection=None):
        from .web import render
        return {"index.html":render(self.model(self.selection(selection) if selection is not None
                                                else None)).encode("utf-8")}


def load(source):
    return Cartridge(read_bounded(source, ARCHIVE_LIMIT))


def request(source):
    return parse_json(read_bounded(source, 128*1024))


def publish_new(out, artifacts):
    """Stage before exclusive reservation. Roll back only files created here."""
    out = Path(out)
    need(not out.exists() and not out.is_symlink(), "output exists; choose a new directory")
    need(out.parent.is_dir(), "output parent directory must exist")
    with tempfile.TemporaryDirectory(prefix=".fieldpack-", dir=out.parent) as scratch:
        stage = Path(scratch)
        for name, content in artifacts.items():
            (stage/name).write_bytes(content)
        out.mkdir()  # atomic reservation; never merge into an existing destination
        created = []
        try:
            for name in artifacts:
                dst = out/name
                os.rename(stage/name, dst)
                created.append(dst)
        except BaseException:
            for dst in created:
                dst.unlink()
            out.rmdir()
            raise


def verify(source, directory):
    directory = Path(directory)
    need(directory.is_dir() and not directory.is_symlink(), "expected a sealed output directory")
    expected = {"index.html","selection.json","receipt.json","subset.imscc"}
    need({p.name for p in directory.iterdir()} == expected, "sealed directory inventory mismatch")
    need(all(not (directory/k).is_symlink() and (directory/k).is_file() for k in expected),
         "sealed output contains a non-regular member")
    cart = load(source)
    result = cart.pack(request(directory/"selection.json"))
    for name, data in result.items():
        need(read_bounded(directory/name, len(data)) == data, "replay differs: "+name)
    return digest(result["subset.imscc"])

