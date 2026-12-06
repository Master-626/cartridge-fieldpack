"""The renderer takes only named inventory fields, not payloads or internal paths."""
import json
import re
import unittest

from fieldpack.web import render


class StaticDeskPrivacy(unittest.TestCase):
    def test_allowlist_and_script_termination(self):
        sentinel="NEVER_COPY_TEST_FIXTURE_BODY"
        hostile="Literal </script> & {{SCRIPT}}"
        model={"schema":1,"view":"review","source_sha256":"1"*64,"course":hostile,
               "selected":["a"],"source_html":sentinel,
               "lessons":[{"id":"a","title":hostile,"path":[],"resource":"r","closure":["r"],
                           "files":["a.txt"],"issues":[],"staff_notes":sentinel}],
               "resources":[{"id":"r","type":"webcontent","href":"a.txt","files":["a.txt"],
                             "dependencies":[],"contents":sentinel,"references":[
                                 {"from":"a.txt","to":"a.txt","resource":"r","context":sentinel}]}]}
        doc=render(model)
        self.assertNotIn(sentinel,doc)
        self.assertNotIn(hostile,doc)
        m=re.search(r'<script type="application/json" id="inventory">(.*?)</script>',doc,re.S)
        self.assertEqual(json.loads(m[1])["course"],hostile)
        self.assertEqual(doc.count('id="inventory"'),1)
        self.assertIn("connect-src 'none'",doc)

