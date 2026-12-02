"""Render metadata, never cartridge payloads, into a single offline document."""
from __future__ import annotations

import base64
import hashlib
import json
import re
from importlib.resources import files


def render(model: dict) -> str:
    assets = files("fieldpack").joinpath("assets")
    js = assets.joinpath("desk.js").read_text(encoding="utf-8").replace("\r\n", "\n")
    # Do not serialize arbitrary future engine fields (e.g. source bytes, diagnostics
    # or local machine paths) just because they were passed in a larger dictionary.
    def take(obj, keys):
        return {k: obj[k] for k in keys if k in obj}
    catalog = take(model, ["schema", "course", "view", "source_sha256", "selected"])
    catalog["lessons"] = [take(x, ["id", "title", "path", "resource", "closure", "files", "issues"])
                          for x in model["lessons"]]
    catalog["resources"] = []
    for r in model["resources"]:
        item = take(r, ["id", "type", "href", "files", "dependencies"])
        item["references"] = [take(ref, ["from", "to", "resource"]) for ref in r.get("references", [])]
        catalog["resources"].append(item)
    # The desk never derives previews from an input archive. This is our own
    # fixed illustration, shipped with the app, only for the byte-identical
    # published course and when the plate is present in this model.
    if (catalog.get("source_sha256") == "bf56944b71bfec853282c8a803ad3bfcb4464cdddf51c319aa25c7089ba83b92"
            and any("shared/transect.png" in r["files"] for r in catalog["resources"])):
        catalog["sample_plate"] = "data:image/png;base64," + base64.b64encode(
            assets.joinpath("pocket-plate.png").read_bytes()).decode()
    data = json.dumps(catalog, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    # Script-data escaping, including </script>, independent of the DOM renderer.
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    parts = {"DATA": data, "SCRIPT": js,
             "SCRIPT_HASH": base64.b64encode(hashlib.sha256(js.encode()).digest()).decode(),
             "STYLE": assets.joinpath("desk.css").read_text(encoding="utf-8")}
    return re.sub(r"\{\{(DATA|SCRIPT|SCRIPT_HASH|STYLE)\}\}",
                  lambda match: parts[match[1]], assets.joinpath("desk.html").read_text(encoding="utf-8"))

