"""Generate immutable per-file assets + manifest for a game release, or edit the hub catalog.
Run python publisher.py --help. Does not upload or require credentials."""
import argparse,json,shutil
from pathlib import Path
import engine

def package(source,out,game_id,version,entrypoint):
    source=source.resolve();out=out.resolve()
    if out.is_relative_to(source) or source.is_relative_to(out):raise ValueError("Output directory must be separate from game build directory")
    if not engine.ID.fullmatch(game_id):raise ValueError("Invalid game ID")
    engine.version_tuple(version)
    entrypoint=str(engine.safe_path(entrypoint))
    if not entrypoint.lower().endswith(".exe") or not engine.inside(source,entrypoint).is_file():raise ValueError("Entrypoint must exist")
    if out.exists() and any(out.iterdir()):raise ValueError("Output folder must be empty")
    out.mkdir(parents=True,exist_ok=True)
    files=[];seen=set(); blobs={}
    for p in sorted(source.rglob("*")):
        if p.is_symlink():raise ValueError("Symlinks not supported")
        if not p.is_file():continue
        rel=str(engine.safe_path(p.relative_to(source).as_posix()))
        if rel.casefold() in seen or rel.casefold()==".deadbyte-install.json":raise ValueError("Duplicate/reserved path")
        seen.add(rel.casefold())
        size=p.stat().st_size
        if not 0<size<=engine.MAX_FILE:raise ValueError(f"Invalid size for {rel}; empty and >2GB files are not supported")
        sha=engine.hash_file(p);name="payload-"+sha+".bin"
        if sha not in blobs:shutil.copy2(p,out/name);blobs[sha]=name
        files.append({"path":rel,"asset":name,"sha256":sha,"size":size})
    if not files:raise ValueError("Empty game package")
    if len(files)>10000 or sum(p["size"] for p in files)>50*1024**3:raise ValueError("Package exceeds launcher limits")
    manifest={"schema":1,"game_id":game_id,"version":version.lstrip("v"),"entrypoint":entrypoint,"files":files}
    engine.atomic_json(out/"deadbyte-manifest.json",manifest)
    return manifest

def add_catalog(path,game):
    c=engine.load_json(path);c["games"]=[g for g in c["games"] if g["id"]!=game["id"]]+[game]
    engine.catalog_validate(c);engine.atomic_json(path,c)

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("package",help="Build release files from exported Windows game directory")
    for n in ("source","output","game_id","version","entrypoint"):a.add_argument(n)
    a=sub.add_parser("catalog",help="Add or update game entry in catalog.json")
    for n in ("game_id","title","repo","entrypoint"):a.add_argument(n)
    a.add_argument("--catalog",default="catalog.json");a.add_argument("--description",default="");a.add_argument("--genre",default="INDIE GAME");a.add_argument("--status",default="Available");a.add_argument("--legacy-asset")
    args=p.parse_args()
    if args.cmd=="package":
        m=package(Path(args.source),Path(args.output),args.game_id,args.version,args.entrypoint)
        print(f"Prepared {len(m['files'])} managed files. Upload all files in {args.output} to stable GitHub release v{m['version']}.")
    else:
        game={"id":args.game_id,"title":args.title,"repo":args.repo,"entrypoint":args.entrypoint,"genre":args.genre,"description":args.description,"status":args.status}
        if args.legacy_asset:game["legacy_asset"]=args.legacy_asset
        add_catalog(Path(args.catalog),game);print("Catalog validated. Commit catalog.json to hub main branch after publishing game release.")
if __name__=="__main__":main()
