"""Extract, rebuild and exercise the exact edition a second reviewer would receive."""
import hashlib
import subprocess
import tempfile
import sys
import zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def run(argv,cwd):subprocess.run([sys.executable,"-B",*map(str,argv)],cwd=cwd,check=True)
def files(folder):return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
def main():
    with tempfile.TemporaryDirectory() as tmp:
        w=Path(tmp)
        run(["tools/build_release.py",w/"a"],ROOT)
        edition=next((w/"a").glob("*.zip"))
        with zipfile.ZipFile(edition) as z:
            assert z.testzip() is None
            z.extractall(w/"unpacked")
        run(["tools/build_release.py",w/"b"],w/"unpacked")
        assert files(w/"a")==files(w/"b"),"nonreproducible build"
        guard=w/"guard.py"
        guard.write_text("import runpy,sys\ndef guard(name,args):\n    if name.startswith('socket.') or name in ('subprocess.Popen','os.system','os.exec','os.posix_spawn'): raise RuntimeError('offline boundary: '+name)\nsys.addaudithook(guard)\nsys.argv=sys.argv[1:]\nrunpy.run_path(sys.argv[0],run_name='__main__')\n",encoding="utf-8")
        digests=[]
        for who in ["review-a","review-b"]:
            dest=w/who
            run(["-I",guard,ROOT_PYZ]+[str(dest) if x=="my-review" else x for x in CMD],w/"unpacked")
            digests.append({p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob("*") if p.is_file()})
        assert digests[0]==digests[1] and digests[0],"replay differs"
        for n,h in sorted(files(w/"a").items()):
            print(h,n)
        print("Clean unpack/rebuild and two isolated offline CLI replays: PASS")

ROOT_PYZ='cartridge-fieldpack.pyz'
CMD=['pack', 'examples/course.imscc', 'examples/selection.json', '--out', 'my-review']
if __name__=="__main__":
    main()
