import sys, unittest, copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sync
class TestMirror(unittest.TestCase):
    def setUp(self):
        self.source={"name":"Test","packages":[{"id":"com.x","name":"Gán cử chỉ\nGesture · 手势","description":"Gesture for iOS. / Твик","version":"1.0","author":"A","section":"Status Bar","file":"packages/x.json","sha256":"f"*64,"icon":"icons/x.png","prefs":[{"key":"action","kind":"choice","title":"Choose","options":["Open","Close"],"default":"Open"}]},{"id":"com.y","name":"MyTweak","version":"1.0","script":"return 'Open';","section":"Dock","description":"Example"}]}
    def test_build(self):
        out=sync.build(self.source,lambda s:"DE:"+s)
        p=out["packages"][0]
        self.assertEqual(p["name"],"Gesture – DE:Gán cử chỉ")
        self.assertEqual(p["description"],"DE:Gesture for iOS.")
        self.assertEqual(p["section"],"Statusleiste")
        self.assertEqual(p["file"],"https://raze-ux.github.io/jinsb_repo/packages/x.json")
        self.assertEqual(p["sha256"],"f"*64)
        self.assertEqual(p["prefs"][0]["title"],"DE:Choose")
        self.assertEqual(p["prefs"][0]["options"],["Open","Close"])
        self.assertEqual(p["prefs"][0]["default"],"Open")
        self.assertEqual(out["packages"][1]["script"],"return 'Open';")
        self.assertEqual(self.source["packages"][0]["file"],"packages/x.json")
    def test_duplicate(self):
        src=copy.deepcopy(self.source);src["packages"].append(src["packages"][0])
        with self.assertRaises(ValueError):sync.validate(src)
    def test_drop(self):
        with self.assertRaises(ValueError):sync.validate(self.source,old_count=10)
    def test_bad_checksum(self):
        src=copy.deepcopy(self.source);src["packages"][0]["sha256"]="bad"
        with self.assertRaises(ValueError):sync.validate(src)
    def test_bad_url(self):
        src=copy.deepcopy(self.source);src["packages"][0]["file"]="javascript:alert(1)"
        with self.assertRaises(ValueError):sync.validate(src)
if __name__=="__main__":unittest.main()
