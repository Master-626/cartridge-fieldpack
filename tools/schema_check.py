"""Optional specimen-only XSD QA. The runtime never downloads an input-specified URL."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile
from lxml import etree
LOCK = json.loads(Path(__file__).with_name("cc11-schemas.json").read_bytes())
MAIN = "https://www.imsglobal.org/profile/cc/ccv1p1/ccv1p1_imscp_v1p2_v1p0.xsd"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true", help="download missing pinned official QA schemas")
    parser.add_argument("cartridges", type=Path, nargs="+", help="original project specimens only")
    a = parser.parse_args()
    a.cache.mkdir(exist_ok=True, parents=True)
    schemas = {}
    for url, digest in LOCK.items():
        file = a.cache / (digest + ".xsd")
        if not file.exists() and a.fetch:
            assert url.startswith("https://www.imsglobal.org/")
            with urlopen(url, timeout=30) as r:
                data = r.read(1_500_001)
            if len(data)>1_500_000 or sha256(data).hexdigest()!=digest:
                raise ValueError("Official schema changed; review the pin before continuing")
            file.write_bytes(data)
        schemas[url] = file.read_bytes()
        if sha256(schemas[url]).hexdigest()!=digest:
            raise ValueError("Schema cache mismatch")
    class Locked(etree.Resolver):
        def resolve(self,url,pubid,context):
            if url not in schemas:
                raise ValueError("Unlisted schema")
            return self.resolve_string(schemas[url],context,base_url=url)
    xml = etree.XMLParser(no_network=True,load_dtd=False,resolve_entities=False)
    xml.resolvers.add(Locked())
    schema = etree.XMLSchema(etree.fromstring(schemas[MAIN],xml,base_url=MAIN))
    for path in a.cartridges:
        with ZipFile(path) as z:
            if z.getinfo("imsmanifest.xml").file_size>1024*1024:
                raise ValueError("Oversize manifest")
            manifest = z.read("imsmanifest.xml")
        schema.assertValid(etree.fromstring(manifest,xml))
        print("PASS: CC 1.1 manifest XSD:",path.name,sha256(manifest).hexdigest())
if __name__=="__main__":
    main()
