"""
Build tour/index.html (a 360-degree walkthrough) from tour/tour.json + tour/panos/*.jpg.

    python tools/make_tour.py

Hotspots link each viewpoint to the others you can see from it on the same floor (walls block the
view, doors and glass do not), and the stair connects the floors.
"""
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "blender" / ("_pylib" if sys.platform == "win32" else "_pylib_" + sys.platform)))
try:
    from shapely.geometry import LineString, box
    from shapely.ops import unary_union
except ImportError:  # make_tour also runs under any python that has shapely
    sys.exit("needs shapely: pip install shapely")

house = json.loads((ROOT / "source" / "house.json").read_text())
pts = json.loads((ROOT / "tour" / "tour.json").read_text())
NAMES = {"ground": "Ground floor", "first": "First floor", "second": "Second floor"}
ORDER = ["ground", "first", "second"]

walls = {}
for key in ORDER:
    lv = house["levels"][key]
    w = unary_union([box(*r) for r in lv["walls"]])
    gaps = unary_union([box(*o["rect"]).buffer(0.03, join_style=2) for o in lv["openings"]
                        if o["kind"] in ("door", "main_door", "glass") or o["sill"] == 0])
    walls[key] = w.difference(gaps)


def visible(a, b):
    seg = LineString([(a["x"], a["y"]), (b["x"], b["y"])])
    return not seg.intersects(walls[a["level"]].buffer(-0.02))


def bearing(a, b):
    dx, dy, dz = b["x"] - a["x"], b["y"] - a["y"], b["z"] - a["z"]
    yaw = math.degrees(math.atan2(dx, dy))
    pitch = math.degrees(math.atan2(dz - 1.4, math.hypot(dx, dy)))  # aim at the floor spot
    return yaw, max(-40, pitch)


stair = box(*unary_union([box(*c) for c in [
    (min(p[0] for p in t), min(p[1] for p in t), max(p[0] for p in t), max(p[1] for p in t))
    for t in house["stair"]["treads"]]]).bounds)
scenes = {}
for a in pts:
    hs = []
    for b in pts:
        if b is a or b["level"] != a["level"]:
            continue
        d = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
        if d < 0.6 or d > 12 or not visible(a, b):
            continue
        yaw, pitch = bearing(a, b)
        hs.append({"pitch": pitch, "yaw": yaw, "type": "scene", "text": f"{b['room']}  ({d:.1f} m)",
                   "sceneId": b["id"], "targetYaw": "sameAzimuth", "cssClass": "hs-walk"})
    # stair links: from the viewpoint closest to the stair on each floor
    i = ORDER.index(a["level"])
    here = [p for p in pts if p["level"] == a["level"]]
    closest = min(here, key=lambda p: stair.centroid.distance(LineString([(p["x"], p["y"]), (p["x"] + 1e-6, p["y"])])))
    if closest is a:
        for j, label in ((i + 1, "Upstairs"), (i - 1, "Downstairs")):
            if 0 <= j < len(ORDER):
                there = [p for p in pts if p["level"] == ORDER[j]]
                if not there:
                    continue
                t = min(there, key=lambda p: stair.centroid.distance(LineString([(p["x"], p["y"]), (p["x"] + 1e-6, p["y"])])))
                yaw, _ = bearing(a, {"x": stair.centroid.x, "y": stair.centroid.y, "z": a["z"]})
                hs.append({"pitch": 18 if j > i else -28, "yaw": yaw, "type": "scene",
                           "text": f"{label}: {NAMES[ORDER[j]]} - {t['room']}", "sceneId": t["id"],
                           "cssClass": "hs-stair"})
    scenes[a["id"]] = {"title": f"{NAMES[a['level']]} - {a['room']}", "type": "equirectangular",
                       "panorama": f"panos/{a['id']}.jpg", "hfov": 100, "yaw": 0, "hotSpots": hs,
                       "level": a["level"]}

first = next((p["id"] for p in pts if "foyer" in p["id"]), pts[0]["id"])
menu = {k: [(p["id"], p["room"]) for p in pts if p["level"] == k] for k in ORDER}
html = (ROOT / "tools" / "tour_template.html").read_text(encoding="utf-8")
html = html.replace("/*SCENES*/", json.dumps(scenes)).replace("/*FIRST*/", json.dumps(first)) \
           .replace("/*MENU*/", json.dumps(menu)).replace("/*NAMES*/", json.dumps(NAMES))
(ROOT / "tour" / "index.html").write_text(html, encoding="utf-8")
print(f"tour/index.html: {len(scenes)} viewpoints, {sum(len(s['hotSpots']) for s in scenes.values())} links")
