import hashlib, json, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
import engine,publisher

GAME={"id":"blackout-protocol","title":"Blackout Protocol","repo":"timmy-dev/blackout-protocol-releases","entrypoint":"Game.exe","legacy_asset":"Game.exe"}
def sha(b):return hashlib.sha256(b).hexdigest()
def fixture(tag,files):
    assets=[];payload={}
    for name,body in files.items():
        assets.append({"name":name,"digest":"sha256:"+sha(body),"size":len(body),"browser_download_url":f"https://github.com/{GAME['repo']}/releases/download/{tag}/{name}"})
        payload[name]=body
    return {"tag_name":tag,"assets":assets},payload
def fetcher(payload,seen,fail=None):
    def f(a,p,progress=lambda *x:None,cancel=None):
        if a.name==fail:raise OSError("simulated network drop")
        seen.append(a.name);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(payload[a.name]);progress(a.size,a.size)
    return f
def multi(tag,files):
    m={"schema":1,"game_id":GAME["id"],"version":tag[1:],"entrypoint":"Game.exe","files":[]}
    blob={}
    for i,(path,body) in enumerate(files.items()):
        asset="file"+str(i)+".bin";blob[asset]=body
        m["files"].append({"path":path,"asset":asset,"size":len(body),"sha256":sha(body)})
    blob["deadbyte-manifest.json"]=json.dumps(m).encode()
    return fixture(tag,blob)
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name)/"Games";self.root.mkdir()
    def tearDown(self):self.t.cleanup()
    def test_paths(self):
        for p in ["../foo","/absolute","C:/foo","foo\\bar","abc/../x","NUL.txt","a/COM1","x:ads","abc.","foo//bar",".","a?/b"]:
            with self.assertRaises(ValueError):engine.safe_path(p)
        self.assertEqual(str(engine.safe_path("assets/maps/a.pck")),"assets/maps/a.pck")
    def test_version(self):
        self.assertTrue(engine.version_gt("v0.10.1","0.9.0"))
        with self.assertRaises(ValueError):engine.version_tuple("v1.0.0-beta")
    def test_install_legacy(self):
        r,p=fixture("v0.10.1",{"Game.exe":b"game"});seen=[]
        m,n=engine.install(self.root,GAME,r,fetch=fetcher(p,seen));self.assertEqual(n,4);self.assertEqual(m["version"],"0.10.1");self.assertEqual(engine.verify(self.root,GAME["id"]),[])
    def test_changed_files_only(self):
        r,p=multi("v1.0.0",{"Game.exe":b"exe","data.pck":b"a","obsolete.bin":b"old"})
        engine.install(self.root,GAME,r,fetch=fetcher(p,[]))
        r,p=multi("v1.1.0",{"Game.exe":b"exe","data.pck":b"new"});seen=[]
        m,n=engine.install(self.root,GAME,r,fetch=fetcher(p,seen))
        self.assertEqual(n,3);self.assertNotIn("file0.bin",seen);self.assertFalse((engine.game_dir(self.root,GAME["id"])/"current"/"obsolete.bin").exists())
        self.assertEqual(m["version"],"1.1.0");self.assertEqual(engine.verify(self.root,GAME["id"]),[])
    def test_failure_preserves_old(self):
        r,p=fixture("v1.0.0",{"Game.exe":b"old"});engine.install(self.root,GAME,r,fetch=fetcher(p,[]))
        r,p=fixture("v1.0.1",{"Game.exe":b"new"})
        with self.assertRaises(OSError):engine.install(self.root,GAME,r,fetch=fetcher(p,[],"Game.exe"))
        self.assertEqual(engine.installed(self.root,GAME["id"])["version"],"1.0.0")
        self.assertEqual(engine.verify(self.root,GAME["id"]),[])
    def test_corruption_and_repair(self):
        r,p=fixture("v1.0.0",{"Game.exe":b"valid"});engine.install(self.root,GAME,r,fetch=fetcher(p,[]))
        file=engine.game_dir(self.root,GAME["id"])/"current"/"Game.exe";file.write_bytes(b"trash")
        self.assertEqual(engine.verify(self.root,GAME["id"]),["Game.exe"])
        engine.install(self.root,GAME,r,fetch=fetcher(p,[]));self.assertEqual(file.read_bytes(),b"valid")
    def test_cancel(self):
        r,p=fixture("v1.0.0",{"Game.exe":b"old"});cancel=threading.Event();cancel.set()
        with self.assertRaises(InterruptedError):engine.install(self.root,GAME,r,cancel=cancel,fetch=fetcher(p,[]))
        self.assertIsNone(engine.installed(self.root,GAME["id"]))
    def test_missing_digest(self):
        r,p=fixture("v1.0.0",{"Game.exe":b"abc"});r["assets"][0].pop("digest")
        with self.assertRaises(ValueError):engine.release_plan(GAME,r)
    def test_untrusted_url(self):
        r,p=fixture("v1.0.0",{"Game.exe":b"abc"});r["assets"][0]["browser_download_url"]="https://evil.example/game"
        with self.assertRaises(ValueError):engine.release_plan(GAME,r)
    def test_downgrade(self):
        r,p=fixture("v2.0.0",{"Game.exe":b"yes"});engine.install(self.root,GAME,r,fetch=fetcher(p,[]))
        r,p=fixture("v1.0.0",{"Game.exe":b"old"})
        with self.assertRaises(ValueError):engine.install(self.root,GAME,r,fetch=fetcher(p,[]))
    def test_catalog(self):
        c={"schema":1,"games":[GAME]};self.assertEqual(engine.catalog_validate(c),c)
        with self.assertRaises(ValueError):engine.catalog_validate({"schema":1,"games":[{**GAME,"repo":"evil/repo"}]})
    def test_publisher(self):
        base=Path(self.t.name);src=base/"export";src.mkdir();(src/"Game.exe").write_bytes(b"hello");(src/"game.pck").write_bytes(b"data")
        m=publisher.package(src,base/"release",GAME["id"],"1.0.0","Game.exe")
        self.assertEqual(len(m["files"]),2);self.assertTrue((base/"release"/"deadbyte-manifest.json").exists())
    def test_recovery(self):
        d=engine.game_dir(self.root,GAME["id"]);d.mkdir();(d/"previous").mkdir()
        engine.recover(self.root,GAME["id"]);self.assertTrue((d/"current").is_dir())
if __name__=="__main__":unittest.main()
