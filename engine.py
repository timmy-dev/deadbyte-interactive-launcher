"""Deadbyte distribution engine. No UI or external dependencies."""
import hashlib, json, os, re, shutil, tempfile, urllib.request, urllib.parse
from pathlib import Path, PurePosixPath
from dataclasses import dataclass
from threading import Event

OWNER = "timmy-dev"
HUB = OWNER + "/deadbyte-interactive-launcher"
CATALOG_URL = f"https://raw.githubusercontent.com/{HUB}/main/catalog.json"
VERSION = "0.1.0"
SETUP_ASSET = "DeadbyteInteractiveLauncher-Setup.exe"
UA = "DeadbyteInteractiveLauncher/" + VERSION
ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
REPO = re.compile(r"^timmy-dev/[A-Za-z0-9_.-]{1,100}$", re.I)
DIGEST = re.compile(r"^[a-fA-F0-9]{64}$")
VERSION_RE = re.compile(r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
MAX_FILE = 2 * 1024 ** 3
MAX_JSON = 4 * 1024 ** 2
RESERVED = {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10)), "CONIN$", "CONOUT$"}

def version_tuple(s):
    m = VERSION_RE.fullmatch(str(s))
    if not m: raise ValueError("Unsupported stable version: " + str(s))
    return tuple(int(x) for x in m.groups())

def version_gt(a,b): return version_tuple(a) > version_tuple(b)

def safe_path(s):
    if not isinstance(s,str) or not s or len(s)>200 or "\\" in s or s.startswith("/") or ":" in s or any(ord(c)<32 for c in s):
        raise ValueError("Unsafe file path")
    parts = s.split("/")
    if any(not p or p in (".","..") or p.endswith((" ",".")) or any(c in p for c in '<>"|?*') or p.split(".")[0].upper() in RESERVED for p in parts):
        raise ValueError("Unsafe file path: "+s)
    return PurePosixPath(s)

def inside(root, rel):
    p = root.joinpath(*safe_path(rel).parts)
    if not p.resolve().is_relative_to(root.resolve()):
        raise ValueError("File escapes install directory")
    return p

def hash_file(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for block in iter(lambda:f.read(1024*1024), b""): h.update(block)
    return h.hexdigest()

def atomic_json(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".tmp-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(obj,f,indent=2); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def load_json(path):
    with open(path,encoding="utf-8") as f: return json.load(f)

def get_json(url):
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=20) as r:
        if urllib.parse.urlsplit(r.geturl()).scheme != "https": raise ValueError("Insecure redirect")
        buf=r.read(MAX_JSON+1)
    if len(buf)>MAX_JSON: raise ValueError("JSON exceeds size limit")
    return json.loads(buf)

def catalog_validate(c):
    if not isinstance(c,dict) or c.get("schema")!=1 or not isinstance(c.get("games"),list) or len(c["games"])>100: raise ValueError("Unsupported catalog")
    seen=set()
    for g in c["games"]:
        if not isinstance(g,dict) or not ID.fullmatch(g.get("id","")) or g["id"] in seen or not REPO.fullmatch(g.get("repo","")):
            raise ValueError("Invalid catalog entry")
        seen.add(g["id"])
        if not isinstance(g.get("title"),str) or not 1<=len(g["title"])<=90: raise ValueError("Invalid game title")
        if not safe_path(g["entrypoint"]).suffix.lower()==".exe": raise ValueError("Entrypoint must be .exe")
        if "legacy_asset" in g and not re.fullmatch(r"[A-Za-z0-9_.-]+",g["legacy_asset"]): raise ValueError("Invalid asset name")
    return c

def fetch_catalog(cache,builtin):
    try:
        c=catalog_validate(get_json(CATALOG_URL)); atomic_json(cache,c); return c, True
    except Exception:
        for p in [cache,builtin]:
            try: return catalog_validate(load_json(p)),False
            except Exception: pass
        raise RuntimeError("No valid catalog")

def latest(repo):
    if not REPO.fullmatch(repo): raise ValueError("Untrusted publisher")
    r=get_json(f"https://api.github.com/repos/{repo}/releases/latest")
    if r.get("draft") or r.get("prerelease"): raise ValueError("No stable release")
    version_tuple(r["tag_name"])
    return r

@dataclass(frozen=True)
class Asset:
    name: str
    url: str
    sha256: str
    size: int

def get_asset(repo, release, name):
    for a in release["assets"]:
        if a.get("name")!=name: continue
        sha=str(a.get("digest",""))
        if not sha.startswith("sha256:") or not DIGEST.fullmatch(sha[7:]): raise ValueError("Missing GitHub SHA-256 for "+name)
        size=a.get("size")
        if not isinstance(size,int) or not 0<size<=MAX_FILE: raise ValueError("Invalid file size")
        expected=f"https://github.com/{repo}/releases/download/{urllib.parse.quote(release['tag_name'],safe='')}/{urllib.parse.quote(name,safe='')}"
        if a.get("browser_download_url")!=expected: raise ValueError("Unexpected asset URL")
        return Asset(name,expected,sha[7:].lower(),size)
    raise ValueError("Release missing "+name)

def download(asset,dest,progress=lambda *x:None,cancel=None):
    dest.parent.mkdir(parents=True,exist_ok=True)
    part=dest.with_name(dest.name+".part")
    try:
        req=urllib.request.Request(asset.url,headers={"User-Agent":UA,"Accept":"application/octet-stream"})
        h=hashlib.sha256(); done=0
        with urllib.request.urlopen(req,timeout=30) as src, open(part,"wb") as out:
            u=urllib.parse.urlsplit(src.geturl())
            if u.scheme!="https" or not (u.hostname=="github.com" or u.hostname=="release-assets.githubusercontent.com" or u.hostname=="objects.githubusercontent.com" or u.hostname=="github-releases.githubusercontent.com"): raise ValueError("Unexpected download host")
            while True:
                if cancel and cancel.is_set(): raise InterruptedError("Download cancelled")
                block=src.read(1024*512)
                if not block: break
                done+=len(block)
                if done>asset.size: raise ValueError("Download exceeds expected size")
                h.update(block);out.write(block);progress(done,asset.size)
            out.flush();os.fsync(out.fileno())
        if done!=asset.size or h.hexdigest()!=asset.sha256: raise ValueError("Download checksum or size mismatch")
        os.replace(part,dest)
    finally:
        if part.exists(): part.unlink()

def release_plan(game,release,fetch=download):
    repo=game["repo"]; version=release["tag_name"]
    names={x["name"] for x in release["assets"]}
    if "deadbyte-manifest.json" in names:
        masset=get_asset(repo,release,"deadbyte-manifest.json")
        if masset.size>MAX_JSON: raise ValueError("Manifest exceeds size limit")
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"manifest.json";fetch(masset,path);m=load_json(path)
        if m.get("schema")!=1 or m.get("version")!=version.lstrip("v") or m.get("game_id")!=game["id"]: raise ValueError("Wrong release manifest")
        exe=m.get("entrypoint"); paths=m.get("files")
        if not isinstance(paths,list) or not 0<len(paths)<=10000: raise ValueError("Invalid manifest")
        plan=[]; seen=set()
        for p in paths:
            rel=str(safe_path(p["path"])); key=rel.casefold()
            if key in seen or key==".deadbyte-install.json": raise ValueError("Duplicate/reserved path")
            seen.add(key)
            a=get_asset(repo,release,p["asset"])
            if a.sha256!=str(p["sha256"]).lower() or a.size!=p["size"]: raise ValueError("Manifest and GitHub digest disagree")
            plan.append((rel,a))
        if str(safe_path(exe)).casefold() not in seen or not safe_path(exe).suffix.lower()==".exe": raise ValueError("Invalid manifest executable")
        if exe not in [p for p,a in plan]: raise ValueError("Entrypoint must match exact case")
    else:
        if not game.get("legacy_asset"): raise ValueError("This game has no supported package")
        exe=str(safe_path(game["entrypoint"]));plan=[(exe,get_asset(repo,release,game["legacy_asset"]))]
    if sum(a.size for _,a in plan)>50*1024**3: raise ValueError("Game exceeds install limit")
    return version.lstrip("v"),exe,plan

def game_dir(root,game_id):
    if not ID.fullmatch(game_id): raise ValueError("Invalid game id")
    return inside(root,game_id)

def installed(root,game_id):
    d=game_dir(root,game_id)/"current"; state=d/".deadbyte-install.json"
    try:
        m=load_json(state)
        version_tuple(m["version"])
        if m["game_id"]!=game_id or not inside(d,m["entrypoint"]).is_file(): return None
        return m
    except (OSError,ValueError,KeyError,TypeError): return None

def recover(root,game_id):
    g=game_dir(root,game_id); live=g/"current"; old=g/"previous"
    if old.exists() and not live.exists(): os.replace(old,live)

def install(root,game,release,progress=lambda *x:None,cancel=None,fetch=download):
    version,exe,plan=release_plan(game,release,fetch)
    g=game_dir(root,game["id"]);g.mkdir(parents=True,exist_ok=True);recover(root,game["id"])
    live=g/"current";old=g/"previous"
    existing=installed(root,game["id"])
    if existing and version_gt(existing["version"],version): raise ValueError("Release downgrade rejected")
    total=sum(a.size for _,a in plan); done=0; downloaded=0
    if shutil.disk_usage(g).free<total+32*1024**2: raise OSError("Not enough free disk space for a safe staged update")
    stage=Path(tempfile.mkdtemp(prefix=".staging-",dir=g))
    try:
        for rel,asset in plan:
            if cancel and cancel.is_set(): raise InterruptedError("Cancelled")
            src=inside(live,rel);dst=inside(stage,rel)
            progress("Checking "+rel,done,total)
            if src.is_file() and not src.is_symlink() and src.stat().st_size==asset.size and hash_file(src)==asset.sha256:
                dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
            else:
                fetch(asset,dst,lambda n,t:progress("Downloading "+rel,done+n,total),cancel);downloaded+=asset.size
            if dst.stat().st_size!=asset.size or hash_file(dst)!=asset.sha256: raise ValueError("Staged file verification failed")
            done+=asset.size;progress("Verified "+rel,done,total)
        if cancel and cancel.is_set(): raise InterruptedError("Cancelled")
        m={"game_id":game["id"],"version":version,"entrypoint":exe,"files":[{"path":p,"size":a.size,"sha256":a.sha256} for p,a in plan]}
        atomic_json(stage/".deadbyte-install.json",m)
        if old.exists(): shutil.rmtree(old)
        if live.exists(): os.replace(live,old)
        try: os.replace(stage,live)
        except BaseException:
            if old.exists() and not live.exists(): os.replace(old,live)
            raise
        if old.exists(): shutil.rmtree(old,ignore_errors=True)
        return m,downloaded
    finally:
        if stage.exists(): shutil.rmtree(stage,ignore_errors=True)

def verify(root,game_id):
    m=installed(root,game_id)
    if not m: return ["No valid installation"]
    base=game_dir(root,game_id)/"current"; bad=[]
    for p in m["files"]:
        try:
            f=inside(base,p["path"])
            if not f.is_file() or f.stat().st_size!=p["size"] or hash_file(f)!=p["sha256"]: bad.append(p["path"])
        except (OSError,ValueError): bad.append(p["path"])
    return bad
