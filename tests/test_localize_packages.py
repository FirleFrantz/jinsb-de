import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import localize_packages as m

PACKAGE = {"id":"example","version":"1.0","author":"A","name":"Original","description":"D",
           "section":"UI","prefs":[{"key":"level","kind":"slider","title":"Amount","default":4,"min":0,"max":10,"step":1},
           {"key":"style","kind":"choice","title":"Style","options":["Dark","Light"],"default":"Dark"}],
           "script":"const x = prefs.style === 'Dark';"}
RAW = json.dumps(PACKAGE).encode()
LISTING = {"id":"example","version":"1.0","author":"A","name":"Beispiel","description":"Beschreibung","section":"Design",
           "file":"https://example.com/p.json","sha256":hashlib.sha256(RAW).hexdigest()}
class FakeTranslator:
    def __init__(self, cache): self.cache=cache
    def fill(self, texts): self.cache.update({s:"DE "+s for s in texts})
    def __call__(self,s): return self.cache[s]
class FakeResponse:
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def geturl(self): return LISTING["file"]
    def read(self, n): return RAW
class TestLocalize(unittest.TestCase):
    def test_download(self):
        with patch.object(m,"urlopen",return_value=FakeResponse()):
            self.assertEqual(m.download(LISTING),PACKAGE)
            with self.assertRaisesRegex(ValueError,"checksum"):
                m.download(dict(LISTING,sha256="0"*64))
    def test_fields(self):
        p=m.localized_package(PACKAGE,LISTING,lambda s:"DE "+s)
        self.assertEqual(p["script"],PACKAGE["script"])
        self.assertEqual(p["prefs"][0]["title"],"DE Amount")
        self.assertEqual(p["prefs"][0]["default"],4)
        self.assertEqual(p["prefs"][1]["options"],["Dark","Light"])
        self.assertEqual(p["prefs"][1]["default"],"Dark")
        self.assertEqual(p["name"],"Beispiel")
        self.assertEqual(PACKAGE["prefs"][0]["title"],"Amount")
    def test_cache_and_hash(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); idx={"packages":[LISTING]}
            cache={}
            result, manifest, failed=m.build(idx,cache,{},root,lambda p:copy.deepcopy(PACKAGE),FakeTranslator)
            self.assertFalse(failed)
            p=result["packages"][0]
            self.assertTrue(p["file"].startswith(m.BASE))
            file=root / p["file"].split("/")[-1]
            self.assertEqual(p["sha256"],hashlib.sha256(file.read_bytes()).hexdigest())
            self.assertEqual(json.loads(file.read_text())["script"],PACKAGE["script"])
            def unavailable(p): self.fail("cached package downloaded again")
            again, manifest2, failed2=m.build(idx,cache,manifest,root,unavailable,FakeTranslator)
            self.assertEqual(again,result)
            self.assertFalse(failed2)
    def test_failure_retains_original(self):
        def bad(p): raise ValueError("checksum mismatch")
        with tempfile.TemporaryDirectory() as d:
            out, cache, failures=m.build({"packages":[LISTING]}, {}, {}, Path(d),bad,FakeTranslator)
            self.assertEqual(out["packages"][0],LISTING)
            self.assertFalse(cache)
            self.assertEqual(len(failures),1)
if __name__ == "__main__": unittest.main()
