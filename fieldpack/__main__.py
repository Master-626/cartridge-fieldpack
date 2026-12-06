"""Select and verify an offline teaching pack without running course content."""
import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .engine import FieldError, digest, load, publish_new, request, verify


def main(argv=None):
    parser = argparse.ArgumentParser(prog="fieldpack", description=__doc__)
    parser.add_argument("--version", action="version", version="%(prog)s "+__version__)
    cmds = parser.add_subparsers(dest="cmd", required=True)
    p = cmds.add_parser("review", help="build a local lesson-selection desk (index.html)")
    p.add_argument("source", type=Path)
    p.add_argument("--selection", type=Path, help="open the desk with these lessons checked")
    p.add_argument("--out", required=True, type=Path, help="new directory (parent must exist)")
    pack_p = cmds.add_parser("pack", help="seal selected lessons and replay evidence")
    pack_p.add_argument("source", type=Path)
    pack_p.add_argument("selection", type=Path)
    pack_p.add_argument(
        "--out", type=Path,
        help="new directory (parent must exist; required unless --dry-run)",
    )
    pack_p.add_argument(
        "--dry-run", action="store_true",
        help="validate and summarize the pack without writing files; ignores --out",
    )
    p = cmds.add_parser("verify", help="rebuild and compare every sealed output byte")
    p.add_argument("source", type=Path)
    p.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    if args.cmd == "pack" and not args.dry_run and args.out is None:
        pack_p.error("pack requires --out unless --dry-run is used")
    try:
        if args.cmd == "verify":
            print("Verified four artifacts. subset SHA-256:", verify(args.source,args.directory))
        else:
            cart = load(args.source)
            if args.cmd == "review":
                outputs = cart.review(request(args.selection) if args.selection else None)
            else:
                outputs = cart.pack(request(args.selection))
                if args.dry_run:
                    receipt = json.loads(outputs["receipt.json"])
                    content_bytes = sum(item["bytes"] for item in receipt["files"])
                    print("Dry run passed. No files written.")
                    print("Lessons:", len(receipt["items"]))
                    print("Resources:", len(receipt["resources"]))
                    print(f"Content files: {len(receipt['files'])} ({content_bytes} bytes)")
                    print("Subset size:", len(outputs["subset.imscc"]), "bytes")
                    print("Subset SHA-256:", receipt["subset_sha256"])
                    return 0
            publish_new(args.out, outputs)
            if args.cmd == "pack":
                print("Sealed four artifacts. subset SHA-256:",digest(outputs["subset.imscc"]))
            else:
                print("Selection desk ready: index.html")
    except (FieldError, OSError) as e:
        print("fieldpack:", e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
