"""
Render views from interior.blend (architecture linked + your interior design).

    blender -b interior.blend -P tools/blender/render.py -- <what> [draft|final] [HH:MM]

<what>: exterior | interiors | tour | all | "<camera name>"
quality: draft | final | preview (640x360, few samples: for quick checks)
Output: renders/exterior/, renders/interiors/, tour/panos/ (+ tour/tour.json).
Nothing is saved back to interior.blend.
"""
import bpy
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scene_setup as S  # noqa: E402
from shapely.geometry import Polygon, Point  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WHAT = argv[0] if argv else "exterior"
QUALITY = argv[1] if len(argv) > 1 else "draft"
TIME = argv[2] if len(argv) > 2 else None
import os  # noqa: E402
# VILLA_RENDER_OUT=/some/dir sends stills and tour panos there instead of renders/ and tour/ (for test renders)
OUT = pathlib.Path(os.environ["VILLA_RENDER_OUT"]) if os.environ.get("VILLA_RENDER_OUT") else S.ROOT3D / "renders"
TOUR = OUT / "tour" if os.environ.get("VILLA_RENDER_OUT") else S.ROOT3D / "tour"
scene = bpy.context.scene
SKIP_STILL = ("Lift", "Planter", "Bay Window", "Wardrobe", "Pooja", "Entry Porch", "Walk In Closet", "Toilet",
              "Powder", "Parking", "Entry")
SKIP_TOUR = ("Lift", "Planter", "Bay Window", "Wardrobe", "Pooja")


def markers():
    out = []
    for ob in bpy.data.collections["Room markers"].all_objects:
        if "outline" not in ob:
            continue
        c = list(ob["outline"])
        out.append({"ob": ob, "room": ob["room"], "level": ob["level"], "z": ob.location.z,
                    "poly": Polygon(list(zip(c[0::2], c[1::2]))), "outdoor": bool(ob["outdoor"]),
                    "ceil": float(ob.get("ceiling_z", ob.location.z + 2.9)),
                    "at": (ob.location.x, ob.location.y)})
    return out


def auto_lights(ms):
    """soft ceiling lights per indoor room, only for this render (unless you added your own)"""
    user = [o for o in bpy.data.collections["Lighting"].all_objects if o.type == "LIGHT"]
    if user:
        return
    col = bpy.data.collections.new("Auto ceiling lights (render only)")
    scene.collection.children.link(col)
    seen = set()
    for m in ms:
        key = (m["level"], round(m["poly"].area, 2))
        if m["outdoor"] or key in seen or m["poly"].area < 1.0:
            continue
        seen.add(key)
        c = m["poly"].representative_point() if not m["poly"].contains(m["poly"].centroid) else m["poly"].centroid
        x0, y0, x1, y1 = m["poly"].bounds
        ld = bpy.data.lights.new("ceiling " + m["room"], "AREA")
        ld.shape = "RECTANGLE"
        ld.size, ld.size_y = max(0.4, (x1 - x0) * 0.5), max(0.4, (y1 - y0) * 0.5)
        ld.energy = 14 * m["poly"].area
        ld.color = (1.0, 0.88, 0.74)
        lo = bpy.data.objects.new("ceiling " + m["room"], ld)
        lo.location = (c.x, c.y, m["ceil"] - 0.05)
        col.objects.link(lo)


def interior_camera(m):
    """stand near the far side of the room (seen from its label) and look back across it"""
    name = f"Interior - {m['level']} - {m['room']}"
    user = bpy.data.objects.get(f"Camera - {m['level']} - {m['room']}") or bpy.data.objects.get("Camera - " + m["room"])
    if user:
        return user
    from shapely.geometry import LineString
    inner = m["poly"].buffer(-0.3, join_style=2)
    if inner.is_empty:
        return None
    inner = max(getattr(inner, "geoms", [inner]), key=lambda g: g.area)
    L = Point(m["at"])
    if not inner.contains(L):
        L = inner.exterior.interpolate(inner.exterior.project(L))
    best = None
    for k in range(24):
        a = math.radians(k * 15)
        far = LineString([(L.x, L.y), (L.x + 25 * math.cos(a), L.y + 25 * math.sin(a))])
        hit = far.intersection(inner.exterior)
        pts = [hit] if hit.geom_type == "Point" else [g for g in getattr(hit, "geoms", []) if g.geom_type == "Point"]
        if not pts:
            continue
        d = min(L.distance(p) for p in pts)
        if best is None or d > best[0]:
            best = (d, a)
    if best is None:
        return None
    d, a = best
    d = min(d * 0.9, max(d - 0.2, 0.5))
    cx, cy = L.x + d * math.cos(a), L.y + d * math.sin(a)
    z = m["z"] + 1.3
    tgt = (cx - math.cos(a), cy - math.sin(a), z - 0.12)
    return S.camera(scene, name, (cx, cy, z), tgt, 15)


def render(cam, path, res):
    if QUALITY == "preview":  # quick look: a third of the pixels, few samples
        res = (res[0] // 2, res[1] // 2) if res[0] > 1000 else (640, 360)
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.filepath = str(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.render.render(write_still=True)
    print("RENDERED", path)


def main():
    S.link_architecture(scene)
    az, el = S.daylight(scene, TIME)
    print(f"sun azimuth {az:.0f} deg, elevation {el:.0f} deg")
    big = QUALITY == "final"
    ms = markers()
    for n in ("Plan underlays", "Room markers"):
        if n in bpy.data.collections:
            bpy.data.collections[n].hide_render = True
    if WHAT in ("exterior", "all"):
        S.render_settings(scene, QUALITY)
        for cam in sorted(bpy.data.collections["Cameras"].objects, key=lambda o: o.name):
            if cam.type == "CAMERA" and cam.name.startswith("Exterior"):
                render(cam, OUT / "exterior" / f"{cam.name}.jpg", (2560, 1440) if big else (1280, 720))
    if WHAT in ("interiors", "all"):
        S.render_settings(scene, QUALITY)
        scene.view_settings.exposure = -1.0
        auto_lights(ms)
        done = set()
        for m in ms:
            if m["outdoor"] or any(k in m["room"] for k in SKIP_STILL) or (m["level"], m["room"]) in done:
                continue
            done.add((m["level"], m["room"]))
            cam = interior_camera(m)
            if cam:
                render(cam, OUT / "interiors" / f"{m['level']} - {m['room'].replace('/', '-')}.jpg",
                       (1920, 1080) if big else (960, 540))
    if WHAT in ("tour", "all"):
        S.render_settings(scene, "pano" if big else "draft")
        scene.view_settings.exposure = -1.0
        auto_lights(ms)
        points, used = [], {}
        for m in ms:
            if any(k in m["room"] for k in SKIP_TOUR):
                continue
            pid = f"{m['level']}-{m['room']}".lower().replace(" ", "-").replace("/", "")
            used[pid] = used.get(pid, 0) + 1
            if used[pid] > 1:
                pid += f"-{used[pid]}"
            inner = m["poly"].buffer(-0.5)
            p = Point(m["at"])
            if inner.is_empty or not inner.contains(p):
                p = (inner if not inner.is_empty else m["poly"]).representative_point()
            z = m["z"] + 1.55
            cam = S.camera(scene, "Tour - " + pid, (p.x, p.y, z), (p.x, p.y + 1, z), 10, pano=True)
            render(cam, TOUR / "panos" / f"{pid}.jpg", (4096, 2048) if big else (2048, 1024))
            points.append({"id": pid, "room": m["room"], "level": m["level"], "x": p.x, "y": p.y, "z": z})
        (TOUR / "tour.json").write_text(json.dumps(points, indent=1))
    cam = bpy.data.objects.get(WHAT)
    if cam and cam.type == "CAMERA":
        S.render_settings(scene, QUALITY)
        if cam.name.startswith(("Camera - ", "Interior - ")):  # an interior: same lighting as "interiors"
            scene.view_settings.exposure = -1.0
            auto_lights(ms)
        render(cam, OUT / "views" / f"{cam.name.replace('/', '-')}.jpg", (1920, 1080) if big else (1280, 720))


main()
