"""Rebuild the offline edition without git, network, pip or a platform-specific compressor."""
from __future__ import annotations
import argparse
import hashlib
import os
from pathlib import Path
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.0.0"
ZIP = f"cartridge-fieldpack-{VERSION}-offline.zip"
PYZ = "cartridge-fieldpack.pyz"
MAIN = b'import runpy\nrunpy.run_module("fieldpack", run_name="__main__", alter_sys=True)\n'


def members():
    manifest = ROOT / "RELEASE-FILES.txt"
    names = manifest.read_text(encoding="utf-8").splitlines()
    if not names or names != sorted(set(names)) or manifest.name not in names:
        raise ValueError("release manifest must be complete, sorted and unique")
    for name in names:
        path = Path(name)
        if (path.is_absolute() or not path.parts or any(s.startswith(".") for s in path.parts if s not in {".github", ".gitattributes", ".gitignore", ".nojekyll"})
                or ".." in path.parts or "\\" in name or ":" in name or not (ROOT / path).resolve().is_relative_to(ROOT)
                or (ROOT / path).is_symlink() or not (ROOT / path).is_file()):
            raise ValueError("unexpected release member: " + name)
    return names


def archive(path, files):
    with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_STORED) as z:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data)
    with zipfile.ZipFile(path) as z:
        if z.testzip() or set(z.namelist()) != set(files):
            raise ValueError("archive verification failed")


def build(out):
    names = members()
    if out.exists():
        raise FileExistsError("choose a new destination")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "edition"
        stage.mkdir()
        files = {n: (ROOT / n).read_bytes() for n in names}
        archive(stage / PYZ, {**{n:v for n,v in files.items() if n.startswith("fieldpack/")}, "__main__.py":MAIN, "LICENSE":files["LICENSE"]})
        archive(stage / ZIP, {**files, PYZ:(stage / PYZ).read_bytes()})
        (stage / "SHA256SUMS").write_bytes("".join(
            f"{hashlib.sha256((stage / n).read_bytes()).hexdigest()}  {n}\n" for n in sorted((PYZ, ZIP))
        ).encode("ascii"))
        os.rename(stage, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    build(parser.parse_args().new_directory.resolve())
