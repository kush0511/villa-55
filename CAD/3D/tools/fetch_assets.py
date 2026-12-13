"""
Download the CC0 assets listed in assets_manifest.json from Poly Haven (polyhaven.com) into assets/.
Re-running skips files that are already there with the right checksum.

    python tools/fetch_assets.py                 # everything
    python tools/fetch_assets.py models hdri     # only some kinds (textures, models, hdri)
"""
import hashlib
import json
import pathlib
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEST = ROOT / "assets"
MAN = json.loads((ROOT / "tools" / "assets_manifest.json").read_text())
# extra manifests (tools/assets_manifest_<topic>.json) add textures, models and hdris to the main one
for extra in sorted((ROOT / "tools").glob("assets_manifest_*.json")):
    X = json.loads(extra.read_text())
    MAN["textures"].update(X.get("textures", {}))
    for group, names in X.get("models", {}).items():
        MAN["models"].setdefault(group, [])
        MAN["models"][group] += [n for n in names if n not in MAN["models"][group]]
    MAN["hdris"] += [h for h in X.get("hdris", []) if h not in MAN["hdris"]]
UA = {"User-Agent": "villa-viz-asset-fetch"}
RES = MAN["resolution"]
KINDS = set(sys.argv[1:]) or {"textures", "models", "hdri"}


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch(url, path, md5=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and (md5 is None or hashlib.md5(path.read_bytes()).hexdigest() == md5):
        return 0
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r:
        data = r.read()
    if md5 and hashlib.md5(data).hexdigest() != md5:
        raise RuntimeError(f"checksum mismatch for {url}")
    path.write_bytes(data)
    return len(data)


total = 0
# textures: colour, roughness and normal maps per material
for mat, asset in (MAN["textures"].items() if "textures" in KINDS else []):
    f = get_json(f"https://api.polyhaven.com/files/{asset}")
    for kind, suffix in (("Diffuse", "diff"), ("Rough", "rough"), ("nor_gl", "nor_gl")):
        if kind in f:
            e = f[kind][RES]["jpg"]
            total += fetch(e["url"], DEST / "textures" / asset / f"{asset}_{suffix}_{RES}.jpg", e["md5"])
    print("texture", mat, "<-", asset)
# models (plants, furniture): .blend with its textures
for group, names in (MAN["models"].items() if "models" in KINDS else []):
    for asset in names:
        f = get_json(f"https://api.polyhaven.com/files/{asset}")
        e = f["blend"][RES]["blend"]
        base = DEST / "models" / group / asset
        total += fetch(e["url"], base / f"{asset}_{RES}.blend", e["md5"])
        for rel, inc in e.get("include", {}).items():
            total += fetch(inc["url"], base / rel, inc["md5"])
        print("model", group, asset)
# sky
for asset in (MAN["hdris"] if "hdri" in KINDS else []):
    f = get_json(f"https://api.polyhaven.com/files/{asset}")
    e = f["hdri"][MAN["hdri_resolution"]]["hdr"]
    total += fetch(e["url"], DEST / "hdri" / f"{asset}_{MAN['hdri_resolution']}.hdr", e["md5"])
    print("hdri", asset)
print(f"done, downloaded {total / 1e6:.0f} MB")
