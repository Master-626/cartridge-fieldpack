"""Rebuild the project homepage's interactive example using its public CLI and original fixtures."""
from pathlib import Path
import argparse
import subprocess
import sys
import tempfile
import zipfile
ROOT=Path(__file__).resolve().parents[1]
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as scratch:
        dest=Path(scratch)/"review"
        subprocess.run([sys.executable,"-B","-m","fieldpack",*['pack','examples/course.imscc','examples/selection.json'],"--out",str(dest)],cwd=ROOT,check=True)
        desk=Path(scratch)/"desk"
        subprocess.run([sys.executable,"-B","-m","fieldpack","review","examples/course.imscc","--selection","examples/selection.json","--out",str(desk)],cwd=ROOT,check=True)
        data=(desk/"index.html").read_bytes()
        samples=ROOT/"docs"/"field-kit"
        if not args.check:
            samples.mkdir(exist_ok=True)
        with zipfile.ZipFile(dest/"subset.imscc") as z:
            plate=z.read("shared/transect.png")
        if args.check:
            assert (samples/"transect.png").read_bytes()==plate
        else:
            (samples/"transect.png").write_bytes(plate)
        for name in ("subset.imscc","selection.json","receipt.json"):
            if args.check:
                assert (samples/name).read_bytes()==(dest/name).read_bytes(),name
            else:
                (samples/name).write_bytes((dest/name).read_bytes())
    site=ROOT/"docs/demo.html"
    if args.check:
        if site.read_bytes()!=data:
            raise SystemExit("Stale example. Rebuild with tools/build_demo.py")
    else:
        site.write_bytes(data)
    print("Offline homepage example checked:",len(data),"bytes")
