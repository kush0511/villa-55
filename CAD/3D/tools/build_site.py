#!/usr/bin/env python3
"""
Build the Villa 55 website (a static site: hero, 360-degree walkthrough, gallery, plans, specs),
plus the architecture review page (review.html) and the redesign page (redesign.html).

    python3 CAD/3D/tools/build_site.py                 # -> site/dist
    python3 CAD/3D/tools/build_site.py --out ../villa55-site
    python3 -m http.server 8000 --bind 127.0.0.1 --directory site/dist   # look at it

Inputs (all read, nothing here is edited):
  site/                      page sources (index.html, assets/, robots.txt)
  CAD/3D/tour/tour.json      viewpoints; CAD/3D/tour/panos/<id>.jpg equirectangular panoramas
  CAD/3D/tour/lib/           the viewer (pannellum + villa-tour.js/css), shared with the local tour
  CAD/3D/source/house.json   walls/rooms for hotspots and the minimap; source/plans/*.png
  CAD/3D/renders/{exterior,interiors,views}/*.jpg   stills for the hero and gallery
  site/review/page.html + CAD/3D/source/review/*      the review page; drawings by tools/review_drawings.py
  site/review/redesign.html + source/review/redesign/  the redesign page (tools/redesign_page.py)

Output: a self-contained folder that works from any URL path (all links are relative), e.g. GitHub
Pages under https://<user>.github.io/<repo>/, or pushed as-is to a separate public repository.

Standard library only. Images are resized with Pillow if installed, else macOS `sips`, else
ImageMagick; with none of them the originals are copied (the site still works, just heavier).
"""
import argparse
import datetime
import hashlib
import html
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT3D = HERE.parent
REPO = ROOT3D.parent.parent
SITE = REPO / "site"
sys.path.insert(0, str(HERE))
import make_tour  # noqa: E402

MARKER = ".villa-site"
KEEP = {".git", "CNAME", MARKER, "README.md", "LICENSE"}

LEVEL_ORDER = ["ground", "first", "second", "terrace", "roof"]


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def room_key(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ------------------------------------------------------------------------------------- images

def image_size(path):
    """(width, height) of a JPEG or PNG, read from the header (no dependencies)."""
    with open(path, "rb") as f:
        head = f.read(26)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", head[16:24])
        if head[:2] != b"\xff\xd8":
            return None
        f.seek(2)
        while True:
            b = f.read(1)
            while b and b != b"\xff":
                b = f.read(1)
            while b == b"\xff":
                b = f.read(1)
            if not b:
                return None
            marker = b[0]
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                continue
            seg = struct.unpack(">H", f.read(2))[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">xHH", f.read(5))
                return w, h
            f.seek(seg - 2, 1)


class Imaging:
    """Resize / crop / re-encode with whatever is available."""

    def __init__(self, force=None):
        self.kind = None
        if force in (None, "pillow"):
            try:
                from PIL import Image  # noqa: F401
                self.kind = "pillow"
            except ImportError:
                pass
        if not self.kind and force in (None, "sips") and shutil.which("sips"):
            self.kind = "sips"
        if not self.kind and force in (None, "magick"):
            for exe in ("magick", "convert"):
                if shutil.which(exe):
                    self.kind, self.exe = "magick", exe
                    break
        self.kind = self.kind or "copy"

    def make(self, src, dst, width, quality=82, crop=None):
        """Write src resized to `width` px wide as JPEG at dst. crop=(w, h): then cut the centre
        w x h (in output pixels). Returns False if it could only copy the original."""
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            return self._make(src, dst, width, quality, crop)
        except Exception as e:  # never fail the build over one image: ship the original instead
            print(f"warning: {self.kind} could not convert {src.name} ({e}); copying it as is")
            shutil.copyfile(src, dst.with_suffix(src.suffix))
            return False

    def _make(self, src, dst, width, quality, crop):
        if self.kind == "pillow":
            from PIL import Image
            with Image.open(src) as im:
                im = im.convert("RGB")
                h = round(im.height * width / im.width)
                if width != im.width:
                    im = im.resize((width, h), getattr(Image, "Resampling", Image).LANCZOS)
                if crop:
                    cw, ch = crop
                    x0, y0 = (im.width - cw) // 2, (im.height - ch) // 2
                    im = im.crop((x0, y0, x0 + cw, y0 + ch))
                im.save(dst, "JPEG", quality=quality, optimize=True, progressive=True)
            return True
        if self.kind == "sips":
            cmd = ["sips", "-s", "format", "jpeg", "-s", "formatOptions", str(quality),
                   "--resampleWidth", str(width)]
            if crop:
                cmd += ["-c", str(crop[1]), str(crop[0])]
            subprocess.run(cmd + [str(src), "--out", str(dst)], check=True, capture_output=True)
            return True
        if self.kind == "magick":
            cmd = [self.exe, str(src), "-strip", "-resize", f"{width}x", "-quality", str(quality),
                   "-interlace", "Plane"]
            if crop:
                cmd += ["-gravity", "center", "-crop", f"{crop[0]}x{crop[1]}+0+0", "+repage"]
            subprocess.run(cmd + [str(dst)], check=True, capture_output=True)
            return True
        shutil.copyfile(src, dst.with_suffix(src.suffix))
        return False


class Builder:
    def __init__(self, out, imaging, quiet=False):
        self.out = out
        self.img = imaging
        self.quiet = quiet
        self.notes = []
        # what earlier builds made from what (so unchanged images are not re-encoded)
        try:
            self.cache = {k: tuple(v) for k, v in json.loads((out / MARKER).read_text()).get("derived", {}).items()}
        except (OSError, ValueError, AttributeError):
            self.cache = {}
        self.new_cache = {}

    def log(self, *a):
        if not self.quiet:
            print(*a)

    def url(self, path):
        """Relative URL with a content hash, so browsers pick up re-rendered images."""
        p = self.out / path
        h = hashlib.md5(p.read_bytes()).hexdigest()[:8]
        return f"{path}?v={h}"

    def derive(self, src, rel, width, quality=82, crop=None):
        """Make out/rel from src (skips work if it is already newer than src). Returns the
        relative path actually written (a copy keeps the source's extension)."""
        st = src.stat()
        key = f"{src.relative_to(REPO).as_posix()}|{st.st_mtime_ns}|{st.st_size}|{width}|{quality}|{crop}|{self.img.kind}"
        done = self.cache.get(rel)
        if done and done[0] == key and (self.out / done[1]).exists():
            self.new_cache[rel] = done
            return done[1]
        out = rel
        if not self.img.make(src, self.out / rel, width, quality, crop):
            out = str(pathlib.PurePosixPath(rel).with_suffix(src.suffix))
        self.new_cache[rel] = (key, out)
        return out

    def copy(self, src, rel):
        dst = self.out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not (dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime
                and dst.stat().st_size == src.stat().st_size):
            shutil.copy2(src, dst)
        return rel

    def responsive(self, src, base, widths, quality=82):
        """Several widths of one still: returns {"w", "h", "srcset": [(url, w)], "src": url}."""
        size = image_size(src) or (1920, 1080)
        W, H = size
        outs = []
        for w in widths:
            if w >= W:
                continue
            rel = self.derive(src, f"{base}-{w}.jpg", w, quality)
            outs.append((self.url(rel), w if rel.endswith(".jpg") else W))
        # largest: the original (re-encoded if it is huge)
        if W > 2560:
            rel = self.derive(src, f"{base}-2560.jpg", 2560, 84)
            outs.append((self.url(rel), 2560))
            W, H = 2560, round(H * 2560 / size[0])
        else:
            rel = self.copy(src, f"{base}{src.suffix.lower()}")
            outs.append((self.url(rel), W))
        uniq = {}
        for u, w in outs:
            uniq.setdefault(w, u)
        srcset = sorted(((u, w) for w, u in uniq.items()), key=lambda t: t[1])
        return {"w": W, "h": H, "srcset": srcset, "src": srcset[-1][0],
                "thumb": next((u for u, w in srcset if w >= 640), srcset[-1][0])}


# ------------------------------------------------------------------------------------- pieces

def build_panos(b, tour_pts):
    """panos/<id>.jpg (<= 4096 wide), panos/2k/ (2048, for slow connections), panos/preview/
    (1024, shown at once), panos/thumb/ (cropped front view for cards)."""
    urls, missing = {}, []
    for p in tour_pts:
        pid = p["id"]
        src = ROOT3D / "tour" / "panos" / f"{pid}.jpg"
        if not src.exists():
            missing.append(pid)
            continue
        W, _ = image_size(src) or (2048, 1024)
        full = b.derive(src, f"panos/{pid}.jpg", 4096, 86) if W > 4096 else b.copy(src, f"panos/{pid}.jpg")
        u = {"pano": b.url(full)}
        if W > 2048:
            u["mid"] = b.url(b.derive(src, f"panos/2k/{pid}.jpg", 2048, 80))
        if W > 1024 and b.img.kind != "copy":
            u["preview"] = b.url(b.derive(src, f"panos/preview/{pid}.jpg", 1024, 68))
            u["thumb"] = b.url(b.derive(src, f"panos/thumb/{pid}.jpg", 1280, 74, crop=(480, 270)))
        else:
            u["thumb"] = u.get("preview", u["pano"])
        urls[pid] = u
    if missing:
        b.notes.append(f"missing panoramas (left out of the tour): {', '.join(missing)}")
    return urls


def build_tour(b):
    pts = json.loads((ROOT3D / "tour" / "tour.json").read_text(encoding="utf-8"))
    urls = build_panos(b, pts)
    data = make_tour.tour_data(ROOT3D, pano_url=lambda pid: urls.get(pid, {}))
    # drop viewpoints whose panorama is missing, and links to them
    keep = {p["id"] for p in data["points"] if p.get("pano")}
    data["points"] = [p for p in data["points"] if p["id"] in keep]
    for p in data["points"]:
        p["links"] = [l for l in p["links"] if l["to"] in keep]
    if data["first"] not in keep and data["points"]:
        data["first"] = data["points"][0]["id"]
    for lost in make_tour.check(data) if data["points"] else []:
        b.notes.append(f"viewpoint not reachable by walking (still in the room list): {lost}")
    return data


def build_gallery(b, tour):
    """Stills grouped as Exterior / <floor> / Views, linked to a 360 view of the same room."""
    house = json.loads((ROOT3D / "source" / "house.json").read_text(encoding="utf-8"))
    by_room = {}
    for p in tour["points"]:  # group = "<level>|<room>[|n]"
        by_room.setdefault((p["level"], p["group"].split("|")[1]), p["id"])
    names = {l["key"]: l["name"] for l in tour["levels"]}
    items = []
    for folder in ("exterior", "interiors", "views"):
        d = ROOT3D / "renders" / folder
        if not d.is_dir():
            continue
        for src in sorted(d.glob("*.jpg")) + sorted(d.glob("*.jpeg")) + sorted(d.glob("*.png")):
            stem = src.stem
            level, title = None, stem
            if " - " in stem:
                head, title = stem.split(" - ", 1)
                if head.lower() in LEVEL_ORDER:
                    level = head.lower()
            if folder == "interiors":  # render.py writes "/" as "-": find the real room name
                names = {room_key(g[2]["name"]): g[2]["name"] for g in make_tour.house_rooms(house, level)} if level else {}
                title = make_tour.pretty(names.get(room_key(title), re.sub(r"\s+-\s*", " / ", title)))
            title = title[:1].upper() + title[1:]
            if folder == "exterior":
                group, gkey = "Exterior", "exterior"
            elif level:
                group, gkey = names.get(level, make_tour.LEVEL_NAMES.get(level, level.title())), level
            else:
                group, gkey = "Views", "views"
            img = b.responsive(src, f"img/gallery/{slug(folder + '-' + stem)}", (640, 1280, 1920))
            it = {"title": title, "group": group, "gkey": gkey, **img}
            if level:
                tid = by_room.get((level, room_key(stem.split(" - ", 1)[1])))
                if tid:
                    it["tour"] = tid
            items.append(it)
    order = ["exterior"] + LEVEL_ORDER + ["views"]
    items.sort(key=lambda i: order.index(i["gkey"]) if i["gkey"] in order else 99)
    return items


def build_plans(b, tour):
    house = json.loads((ROOT3D / "source" / "house.json").read_text(encoding="utf-8"))
    first_pt = {}
    for p in tour["points"]:
        first_pt.setdefault(p["group"], p["id"])
    plans = []
    for key, lv in sorted(house["levels"].items(), key=lambda kv: kv[1]["floor_z"]):
        src = ROOT3D / "source" / (lv.get("plan_image") or f"plans/{key}.png")
        if not src.exists():
            continue
        W, H = image_size(src)
        rel = b.derive(src, f"img/plans/{key}.jpg", min(W, 1600), 78)
        rel2 = b.derive(src, f"img/plans/{key}-800.jpg", min(W, 800), 78)
        ext = lv.get("plan_image_extent") or [0, 0, house["plot"]["width"], house["plot"]["depth"]]
        rooms = [{"name": label, "x": r["at"][0], "y": r["at"][1], "tour": first_pt.get(group)}
                 for group, label, r in make_tour.house_rooms(house, key)]
        plans.append({"key": key, "name": make_tour.LEVEL_NAMES.get(key, lv.get("name", key)),
                      "src": b.url(rel), "src800": b.url(rel2), "w": W, "h": H, "extent": ext,
                      "rooms": rooms})
    return plans


def facts(house, tour):
    rooms = [r["name"] for lv in house["levels"].values() for r in lv["rooms"]]
    beds = sum(1 for r in rooms if re.search(r"bed ?room|suite", r, re.I))
    baths = sum(1 for r in rooms if re.search(r"toilet|powder|bath", r, re.I))
    w_ft, d_ft = round(house["plot"]["width"] / 0.3048), round(house["plot"]["depth"] / 0.3048)
    return [
        {"k": "Plot", "v": f"{w_ft}′ × {d_ft}′", "s": f"{w_ft * d_ft:,} sq ft · West villa"},
        {"k": "Floors", "v": "G + 2", "s": "with a roof terrace"},
        {"k": "Bedrooms", "v": str(beds), "s": "incl. two suites and a guest room"},
        {"k": "Bathrooms", "v": str(baths), "s": "incl. a powder room"},
        {"k": "Private lift", "v": "Yes", "s": "serving every floor"},
        {"k": "360° views", "v": str(len(tour["points"])), "s": "walk the whole house"},
    ]


# ------------------------------------------------------------------------------------- review

REVIEW_TEMPLATE = "review/page.html"   # site/review/page.html -> review.html (not copied as is)
REDESIGN_TEMPLATE = "review/redesign.html"   # site/review/redesign.html -> redesign.html (not copied as is)
TEMPLATES = ("index.html", REVIEW_TEMPLATE, REDESIGN_TEMPLATE)


def build_review(b, built):
    """The architecture review page: drawings from tools/review_drawings.py, page from site/review/."""
    sys.path.insert(0, str(HERE))
    import review_drawings as rd
    house, revised, review = rd.load()
    svgs = rd.drawings(house, revised, review)
    for name, svg in svgs.items():
        p = b.out / "img" / "review" / f"{name}.svg"
        data = '<?xml version="1.0" encoding="UTF-8"?>\n' + svg + "\n"
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists() or p.read_text(encoding="utf-8") != data:
            p.write_text(data, encoding="utf-8")
    page = (SITE / REVIEW_TEMPLATE).read_text(encoding="utf-8")
    page = rd.render_page(page, lambda n: b.url(f"img/review/{n}.svg"), house, revised, review)
    page = page.replace("{{V:site.css}}", b.url("assets/site.css").split("?v=")[1])
    for k in ("review.css", "review.js"):
        page = page.replace("{{V:" + k + "}}", b.url(f"review/{k}").split("?v=")[1])
    page = page.replace("{{BUILT}}", built)
    (b.out / "review.html").write_text(page, encoding="utf-8")
    b.log(f"review page: {len(svgs)} drawings")
    return page


def build_redesign(b, built):
    """The redesign page: the team's drawings (CAD/3D/source/review/redesign/*.svg) and RATIONALE.md."""
    import redesign_page as rp
    for src in rp.svg_files():
        b.copy(src, f"img/redesign/{src.name}")
    page = (SITE / REDESIGN_TEMPLATE).read_text(encoding="utf-8")
    page = rp.render_page(page, lambda n: b.url(f"img/redesign/{n}.svg"))
    page = page.replace("{{V:site.css}}", b.url("assets/site.css").split("?v=")[1])
    page = page.replace("{{V:review.css}}", b.url("review/review.css").split("?v=")[1])
    page = page.replace("{{BUILT}}", built)
    (b.out / "redesign.html").write_text(page, encoding="utf-8")
    b.log(f"redesign page: {len(rp.svg_files())} drawings")
    return page


# ------------------------------------------------------------------------------------- main

def prepare_out(out, force):
    if out.exists() and any(out.iterdir()):
        mine = (out / MARKER).exists()
        others = [p.name for p in out.iterdir() if p.name not in KEEP]
        if not mine and others and not force:
            sys.exit(f"{out} is not empty and was not made by build_site.py; "
                     f"pass --force to replace its contents (.git and CNAME are kept)")
    out.mkdir(parents=True, exist_ok=True)
    if not (out / MARKER).exists():
        (out / MARKER).write_text("{}")


def prune(out, written):
    """Delete files from earlier builds that this build did not produce."""
    for p in sorted(out.rglob("*"), reverse=True):
        rel = p.relative_to(out)
        if rel.parts[0] in KEEP:
            continue
        if p.is_file() and str(rel.as_posix()) not in written:
            p.unlink()
        elif p.is_dir() and not any(p.iterdir()):
            p.rmdir()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(SITE / "dist"), help="output folder (default site/dist)")
    ap.add_argument("--force", action="store_true", help="allow replacing a folder not made by this script")
    ap.add_argument("--imaging", choices=["pillow", "sips", "magick", "copy"], help="force an image tool")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out).resolve()
    if out in (REPO, ROOT3D, SITE) or out in REPO.parents:
        sys.exit(f"refusing to build into {out}")
    prepare_out(out, a.force)
    b = Builder(out, Imaging(a.imaging), a.quiet)
    b.log(f"building {out}  (images: {b.img.kind})")

    house = json.loads((ROOT3D / "source" / "house.json").read_text(encoding="utf-8"))
    tour = build_tour(b)
    gallery = build_gallery(b, tour)
    plans = build_plans(b, tour)

    ext = [g for g in gallery if g["gkey"] == "exterior"]
    hero = (next((g for g in ext if g["title"].lower().endswith("street view")), None)
            or next((g for g in ext if "street" in g["title"].lower()), None) or (ext or gallery or [None])[0])
    if hero in gallery:  # lead the gallery with the hero picture
        gallery.remove(hero)
        gallery.insert(0, hero)

    # static files: site sources + the viewer
    for src in SITE.rglob("*"):
        rel = src.relative_to(SITE)
        if src.is_dir() or rel.parts[0] in ("dist",) or src.name.startswith(".") and src.name != ".nojekyll":
            continue
        if rel.as_posix() in TEMPLATES:
            continue
        b.copy(src, rel.as_posix())
    for src in (ROOT3D / "tour" / "lib").iterdir():
        if src.is_file():
            b.copy(src, f"lib/{src.name}")
    (out / ".nojekyll").write_text("")

    built = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    data = {"tour": tour, "gallery": gallery, "plans": plans, "facts": facts(house, tour),
            "built": built, "hero": hero}
    js = "window.VILLA=" + json.dumps(data, separators=(",", ":"), ensure_ascii=False) + ";\n"
    (out / "assets").mkdir(exist_ok=True)
    (out / "assets" / "data.js").write_text(js, encoding="utf-8")

    page = (SITE / "index.html").read_text(encoding="utf-8")
    if hero:
        srcset = ", ".join(f"{u} {w}w" for u, w in hero["srcset"])
        page = page.replace("{{HERO_SRCSET}}", html.escape(srcset)).replace("{{HERO_SRC}}", html.escape(hero["src"]))
        page = page.replace("{{HERO_W}}", str(hero["w"])).replace("{{HERO_H}}", str(hero["h"]))
        page = page.replace("{{HERO_PRELOAD}}", f'<link rel="preload" as="image" imagesrcset="{html.escape(srcset)}" imagesizes="100vw">')
    else:
        page = page.replace("{{HERO_PRELOAD}}", "")
    facts_html = "".join(f'<div class="fact"><dt>{html.escape(f["k"])}</dt><dd>{html.escape(f["v"])}'
                         f'<small>{html.escape(f["s"])}</small></dd></div>' for f in data["facts"])
    for k in ("site.css", "site.js", "data.js"):
        page = page.replace("{{V:" + k + "}}", b.url(f"assets/{k}").split("?v=")[1])
    for k in ("villa-tour.css", "villa-tour.js", "pannellum.css", "pannellum.js"):
        page = page.replace("{{V:" + k + "}}", b.url(f"lib/{k}").split("?v=")[1])
    page = page.replace("{{FACTS}}", facts_html).replace("{{BUILT}}", built)
    page = page.replace("{{FIRST}}", html.escape(tour["first"]))
    (out / "index.html").write_text(page, encoding="utf-8")
    review_page = build_review(b, built)
    redesign_page = build_redesign(b, built)

    written = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    referenced = set()
    for u in re.findall(r'"((?:panos|img|lib|assets|review)/[^"?]+)', js + page + review_page + redesign_page):
        referenced.add(u)
    for f in ("index.html", "review.html", "redesign.html", "robots.txt", ".nojekyll", MARKER, "assets/data.js"):
        referenced.add(f)
    referenced |= {f"lib/{p.name}" for p in (ROOT3D / "tour" / "lib").iterdir() if p.is_file()}
    referenced |= {r.relative_to(SITE).as_posix() for r in SITE.rglob("*")
                   if r.is_file() and "dist" not in r.relative_to(SITE).parts and not r.name.startswith(".")
                   and r.relative_to(SITE).as_posix() not in TEMPLATES[1:]}
    missing = [u for u in referenced if u not in written]
    if missing:
        sys.exit(f"build error, referenced but not written: {missing[:10]}")
    prune(out, referenced)
    (out / MARKER).write_text(json.dumps({
        "about": "Built by CAD/3D/tools/build_site.py; everything in this folder is regenerated.",
        "derived": b.new_cache}, indent=0))

    total = sum(p.stat().st_size for p in out.rglob("*") if p.is_file() and ".git" not in p.parts)
    n = sum(1 for p in out.rglob("*") if p.is_file() and ".git" not in p.parts)
    b.log(f"{len(tour['points'])} viewpoints, {sum(len(p['links']) for p in tour['points'])} links, "
          f"{len(gallery)} stills, {len(plans)} plans -> {n} files, {total / 1e6:.1f} MB")
    for note in b.notes:
        b.log("note:", note)
    return 0


if __name__ == "__main__":
    sys.exit(main())
