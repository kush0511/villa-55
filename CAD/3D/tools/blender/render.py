"""
Render views from interior.blend (architecture linked + your interior design).

    blender -b interior.blend -P tools/blender/render.py -- <what> [draft|final] [HH:MM]

<what>: exterior | interiors | tour | all | tourpoints | "<camera name>" | "<camera name> (dusk)"
        tourpoints only places the 360 viewpoints and writes tour.json (fast, no rendering);
        "tour:<id>" renders one panorama (ids as in tour.json)
quality: draft | final | preview (640x360, few samples: for quick checks)
Output: renders/exterior/, renders/interiors/, renders/views/, tour/panos/ (+ tour/tour.json).
Nothing is saved back to interior.blend.

How it is lit and shot (see scene_setup.py for the sky and sun):
- Interiors are lit by daylight through the windows, like a photograph. Each interior shot (and
  each 360 panorama) is metered first: a tiny, quick render measures the brightness and the exposure
  is set from it, so dim and bright rooms both come out right. Furniture lamps and the coves and
  downlights from "Interior details" stay on as warm accents. If the house has no light fittings
  at all, a faint warm ceiling fill stands in for them.
- Cameras are levelled with lens shift (vertical lines stay vertical), like a tilt-shift lens.
- "exterior" also renders "Exterior - street view (dusk)": sun below the horizon, lights on.
Environment: VILLA_RENDER_OUT=<dir> sends output there; VILLA_HDRI=<poly haven sky>;
VILLA_PANO_WIDTH=6144 for bigger final panoramas (default 4096).
"""
import bpy
import json
import math
import os
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scene_setup as S  # noqa: E402
from shapely.geometry import LineString, MultiPoint, Point, Polygon  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WHAT = argv[0] if argv else "exterior"
QUALITY = argv[1] if len(argv) > 1 else "draft"
TIME = argv[2] if len(argv) > 2 else None
# VILLA_RENDER_OUT=/some/dir sends stills and tour panos there instead of renders/ and tour/ (for test renders)
OUT = pathlib.Path(os.environ["VILLA_RENDER_OUT"]) if os.environ.get("VILLA_RENDER_OUT") else S.ROOT3D / "renders"
TOUR = OUT / "tour" if os.environ.get("VILLA_RENDER_OUT") else S.ROOT3D / "tour"
PANO_W = int(os.environ.get("VILLA_PANO_WIDTH", "4096"))
scene = bpy.context.scene
SKIP_STILL = ("Lift", "Planter", "Bay Window", "Wardrobe", "Pooja", "Entry Porch", "Walk In Closet", "Toilet",
              "Powder", "Parking", "Entry")
SKIP_TOUR = ("Lift", "Planter", "Bay Window", "Wardrobe", "Pooja")
FURNITURE_COLLS = ("Furnishing (furniture.json)", "Furniture", "Decor", "Curtains and soft furnishing")
# architectural features a 360 viewpoint must not stand in, even when they are flush with the floor
FEATURE_COLLS = ("Pebble court", "Double-height cut-out", "Lift")  # (showers and stair are one mesh per house)

DUSK_TIME = "18:50"          # blue hour for the dusk street view (design.json date)
INTERIOR_MIN_LENS = 18.0     # mm on a 36 mm sensor: wider than this distorts furniture at the edges
PRACTICALS_DAY = 0.4         # furniture lamps in daylight (x their furniture.json power): accents only
DAY_FILL = 0.0               # W/m2 of faint warm ceiling fill by day when the house has no fittings
TOUR_EYE = 1.6               # m above the floor
# metering: target "key" (log-average scene brightness, windows and lamps ignored) per category.
# Higher = brighter, airier picture. Exposure is clamped to the EV range.
METER = {"interior": (0.48, -4.0, 6.0), "pano": (0.40, -4.0, 6.0)}


# =============================================================== rooms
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


def regions(ms):
    """markers grouped by the floor region they stand in (open-plan rooms share one region)"""
    out = {}
    for m in ms:
        key = (m["level"], round(m["poly"].area, 2), tuple(round(v, 1) for v in m["poly"].bounds))
        out.setdefault(key, []).append(m)
    return list(out.values())


# =============================================================== lights
def has_fittings():
    """True if the house already has light fittings: lamps in Lighting / Interior details, or
    emissive objects (cove LED strips, downlight lenses) in Interior details"""
    for name in ("Lighting", "Interior details"):
        c = bpy.data.collections.get(name)
        if c is None:
            continue
        for ob in c.all_objects:
            if ob.type == "LIGHT":
                return True
            for slot in getattr(ob, "material_slots", []):
                if slot.material and _emissive(slot.material):
                    return True
    return False


def _emissive(mat):
    if not mat.use_nodes or not mat.node_tree:
        return False
    for n in mat.node_tree.nodes:
        if n.type == "EMISSION":
            return True
        if n.type == "BSDF_PRINCIPLED":
            s = n.inputs.get("Emission Strength")
            if s is not None and (s.is_linked or s.default_value > 0):
                c = n.inputs.get("Emission Color")
                if c is not None and (c.is_linked or max(c.default_value[:3]) > 0):
                    return True
    return False


def practicals(scale):
    """scale the lamps placed with the furniture (table/floor lamps, pendants) and in Lighting:
    in daylight a real lamp is a small warm accent, at dusk it is on full"""
    for cn in FURNITURE_COLLS + ("Lighting",):
        c = bpy.data.collections.get(cn)
        for ob in (c.all_objects if c else ()):
            if ob.type == "LIGHT":
                ld = ob.data
                if "base_energy" not in ld:
                    ld["base_energy"] = ld.energy
                ld.energy = ld["base_energy"] * scale


def clear_auto_lights():
    col = bpy.data.collections.get("Auto lights (render only)")
    if col:
        for ob in list(col.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.collections.remove(col)


def auto_lights(ms, mode="day"):
    """render-only lights.
    day:  a faint warm ceiling fill per indoor region, only if the house has no fittings of its own
          (downlights/coves from Interior details, or lamps in Lighting): daylight does the work.
    dusk: warm ceiling light in every room (2700 K, like downlights + coves on), so the glass glows,
          plus a light under the porch roof."""
    clear_auto_lights()
    fittings = has_fittings()
    practicals({"day": PRACTICALS_DAY, "dusk": 0.6 if fittings else 0.3}[mode])
    # with coves and downlights in Interior details, they light the rooms; else a ceiling fill
    w_m2 = 0.0 if fittings else {"day": DAY_FILL, "dusk": 0.15}[mode]
    if w_m2 <= 0 and mode == "day":
        return
    col = bpy.data.collections.new("Auto lights (render only)")
    scene.collection.children.link(col)
    for reg in regions(ms):
        m = reg[0]
        if m["poly"].area < 1.0:
            continue
        if m["outdoor"]:
            if mode == "dusk" and m["level"] == "ground" and "Porch" in m["room"]:
                _area_light(col, "porch " + m["room"], m["poly"], m["ceil"] - 0.08, 0.6 * m["poly"].area, 3000)
            continue
        if w_m2 > 0:  # below any false ceiling (its underside_z), so the light is not hidden above it
            z = min([m["ceil"]] + [u for u, fp in false_ceilings(m["level"]) if fp.intersects(m["poly"])]) - 0.04
            _area_light(col, f"ceiling {m['level']} {m['room']}", m["poly"], z, w_m2 * m["poly"].area,
                        2700 if mode == "dusk" else 3000)


_FC = {}


def false_ceilings(level):
    """(underside_z, footprint) of the false ceilings (Interior details: kind = false_ceiling)"""
    if not _FC:
        from mathutils import Vector
        for ob in bpy.data.objects:
            if ob.get("kind") == "false_ceiling" and "underside_z" in ob:
                pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
                fp = MultiPoint([(p.x, p.y) for p in pts]).convex_hull
                _FC.setdefault(ob.get("level", ""), []).append((float(ob["underside_z"]), fp))
        _FC.setdefault("", [])
    return _FC.get(level, [])


def _area_light(col, name, poly, z, watts, kelvin):
    c = poly.centroid if poly.contains(poly.centroid) else poly.representative_point()
    x0, y0, x1, y1 = poly.bounds
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = max(0.4, (x1 - x0) * 0.6), max(0.4, (y1 - y0) * 0.6)
    ld.energy = watts
    if hasattr(ld, "use_temperature"):
        ld.use_temperature, ld.temperature = True, kelvin
    else:
        ld.color = (1.0, 0.78, 0.55)
    ld.cycles.max_bounces = 8
    lo = bpy.data.objects.new(name, ld)
    lo.location = (c.x, c.y, z)
    col.objects.link(lo)


# =============================================================== exposure
def meter(category, pano=False):
    """photographer's light meter: a tiny quick render; sets the exposure so the scene's log-average
    brightness (ignoring the brightest 4% - windows, sky, lamps - and the darkest 1%) hits the target"""
    import numpy as np
    target, lo, hi = METER[category]
    r, c, vs = scene.render, scene.cycles, scene.view_settings
    keep = dict(spp=c.samples, ad=c.use_adaptive_sampling, dn=c.use_denoising, x=r.resolution_x,
                y=r.resolution_y, pc=r.resolution_percentage, fp=r.filepath, ff=r.image_settings.file_format,
                ev=vs.exposure, cd=r.image_settings.color_depth)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="villa_meter_")) / "meter.exr"
    try:
        c.samples, c.use_adaptive_sampling, c.use_denoising = 32, False, True
        (r.resolution_x, r.resolution_y), r.resolution_percentage = ((256, 128) if pano else (192, 108)), 100
        r.image_settings.file_format = "OPEN_EXR"
        r.image_settings.color_depth = "32"
        vs.exposure = 0.0
        r.filepath = str(tmp)
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(str(tmp), check_existing=False)
        a = np.empty(img.size[0] * img.size[1] * 4, np.float32)
        img.pixels.foreach_get(a)
        bpy.data.images.remove(img)
        h, w = r.resolution_y, r.resolution_x
        lum = (a.reshape(h, w, 4)[:, :, :3] @ np.array([0.2126, 0.7152, 0.0722], np.float32))
        lum = lum[:h - h % 4, :w - w % 4].reshape(h // 4, 4, w // 4, 4).mean(axis=(1, 3))  # tame the noise
        lum = np.sort(lum.ravel())
        n = lum.size
        lum = lum[int(n * 0.01):int(n * 0.96)]
        key = float(np.exp(np.mean(np.log(np.maximum(lum, 1e-5)))))
    finally:
        c.samples, c.use_adaptive_sampling, c.use_denoising = keep["spp"], keep["ad"], keep["dn"]
        r.resolution_x, r.resolution_y, r.resolution_percentage = keep["x"], keep["y"], keep["pc"]
        r.image_settings.file_format, r.image_settings.color_depth = keep["ff"], keep["cd"]
        r.filepath = keep["fp"]
        vs.exposure = keep["ev"]
        try:
            tmp.unlink()
            tmp.parent.rmdir()
        except OSError:
            pass
    ev = max(lo, min(hi, math.log2(target / max(key, 1e-6))))
    print(f"meter: key {key:.4f} -> exposure {ev:+.2f} EV")
    return ev


def bloom(on=True):
    """a gentle bloom around the sun on glass, lamps and LED strips (compositor). Its threshold
    follows the exposure, so it only catches what is really bright in the final picture."""
    try:
        ng = bpy.data.node_groups.get("Villa bloom")
        if ng is None:
            ng = bpy.data.node_groups.new("Villa bloom", "CompositorNodeTree")
            ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            rl = ng.nodes.new("CompositorNodeRLayers")
            gl = ng.nodes.new("CompositorNodeGlare")
            go = ng.nodes.new("NodeGroupOutput")
            gl.name = "Bloom"
            gl.inputs["Type"].default_value = "Bloom"
            gl.inputs["Quality"].default_value = "High"
            gl.inputs["Smoothness"].default_value = 0.6
            gl.inputs["Strength"].default_value = 0.12
            gl.inputs["Size"].default_value = 0.6
            ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
            ng.links.new(gl.outputs["Image"], go.inputs[0])
        gl = ng.nodes["Bloom"]
        gl.mute = not on
        # only what is far brighter than white after exposure (sun glints, bulbs, LED strips)
        gl.inputs["Threshold"].default_value = 12.0 * 2 ** (-scene.view_settings.exposure)
        scene.compositing_node_group = ng
        scene.render.use_compositing = True
    except Exception as e:  # older/newer compositor API: render without bloom
        print("bloom skipped:", e)
        try:
            scene.render.use_compositing = False
        except Exception:
            pass


# =============================================================== cameras
def photo_camera(cam, interior):
    """level the camera (lens shift), and for interiors no wider than INTERIOR_MIN_LENS"""
    if cam.data.type == "PERSP":
        S.level_camera(cam)
        if interior and cam.data.lens < INTERIOR_MIN_LENS:
            cam.data.shift_y *= INTERIOR_MIN_LENS / cam.data.lens
            cam.data.lens = INTERIOR_MIN_LENS
    return cam


def interior_camera(m):
    """stand near the far side of the room (seen from its label) and look back across it"""
    name = f"Interior - {m['level']} - {m['room']}"
    user = bpy.data.objects.get(f"Camera - {m['level']} - {m['room']}") or bpy.data.objects.get("Camera - " + m["room"])
    if user:
        return user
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
    tgt = (cx - math.cos(a), cy - math.sin(a), z - 0.15)
    return S.camera(scene, name, (cx, cy, z), tgt, 18)


def render(cam, path, res, category=None):
    if QUALITY == "preview":  # quick look: a third of the pixels, few samples
        res = (res[0] // 2, res[1] // 2) if res[0] > 1000 else (640, 360)
    if os.environ.get("VILLA_RES"):  # e.g. VILLA_RES=640x360 (test renders at any quality)
        res = tuple(int(v) for v in os.environ["VILLA_RES"].lower().split("x"))
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    if category in METER:
        scene.view_settings.exposure = meter(category, pano=cam.data.type == "PANO")
    bloom(True)
    scene.render.filepath = str(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as e:  # e.g. the GPU ran out of memory: finish the picture on the CPU
        if scene.cycles.device != "GPU":
            raise
        print("GPU render failed, retrying on the CPU:", str(e).splitlines()[0])
        scene.cycles.device = "CPU"
        bpy.ops.render.render(write_still=True)
    print("RENDERED", path)


# =============================================================== tour points
def furniture_footprints():
    """(polygon, zmin, zmax) for every furniture mesh, instanced assets included. Architectural
    features (pebble court, walk-on glass over the void, lift) report zmin - 1 m so flush ones count."""
    from mathutils import Vector
    names, feature = set(), set()
    for cn in FEATURE_COLLS:
        c = bpy.data.collections.get(cn)
        feature |= {o.name for o in (c.all_objects if c else ())}
    names |= feature
    for cn in FURNITURE_COLLS:
        c = bpy.data.collections.get(cn)
        if c is None:
            continue
        stack = list(c.all_objects)
        while stack:
            ob = stack.pop()
            if ob.name in names:
                continue
            names.add(ob.name)
            if ob.instance_type == "COLLECTION" and ob.instance_collection:
                stack += list(ob.instance_collection.all_objects)
    out = []
    dg = bpy.context.evaluated_depsgraph_get()
    for inst in dg.object_instances:
        ob = inst.object
        owner = inst.parent if inst.is_instance else ob
        if ob.type != "MESH" or not ({ob.original.name, owner.original.name if owner else ""} & names):
            continue
        mw = inst.matrix_world
        pts = [mw @ Vector(c) for c in ob.bound_box]
        zs = [p.z for p in pts]
        hull = MultiPoint([(p.x, p.y) for p in pts]).convex_hull
        if hull.area < 1e-4:
            hull = hull.buffer(0.02)
        lift = 1.0 if (ob.original.name in feature or (owner and owner.original.name in feature)) else 0.0
        out.append((hull, min(zs) - lift, max(zs) + lift))
    return out


def _grid(poly, step):
    x0, y0, x1, y1 = poly.bounds
    pts = []
    y = y0 + step / 2
    while y < y1:
        x = x0 + step / 2
        while x < x1:
            p = Point(x, y)
            if poly.contains(p):
                pts.append(p)
            x += step
        y += step
    return pts


def _heading(p, region, blockers):
    """compass yaw (deg, clockwise from +y = north, like make_tour) the viewer starts with: towards the
    furniture grouping of the room (sofa set, bed, island) if there is one, else the deepest view"""
    near = [(b.area, b.centroid) for b in blockers if b.distance(p) < 4.5 and b.area > 0.15]
    wsum = sum(a for a, _ in near)
    if wsum > 0:
        cx = sum(a * c.x for a, c in near) / wsum
        cy = sum(a * c.y for a, c in near) / wsum
        if math.hypot(cx - p.x, cy - p.y) > 0.6:
            return round(math.degrees(math.atan2(cx - p.x, cy - p.y)) % 360, 1)
    edges = unary_union([region.boundary] + [b.boundary for b in blockers])
    depth = []
    for k in range(72):
        a = math.radians(k * 5)
        ray = LineString([(p.x, p.y), (p.x + 15 * math.sin(a), p.y + 15 * math.cos(a))])
        hit = ray.intersection(edges)
        d = 15.0 if hit.is_empty else min(p.distance(g) for g in getattr(hit, "geoms", [hit]))
        depth.append(d)
    smooth = [sum(depth[(k + j) % 72] for j in range(-4, 5)) for k in range(72)]
    return float(max(range(72), key=lambda k: smooth[k]) * 5)


def tour_points(ms):
    """viewpoints: one near each room label, plus more in big or open-plan regions until every
    spot is within ~2.3 m of a viewpoint. Never inside or next to furniture (0.35 m clear)."""
    foot = furniture_footprints()
    pts, used = [], {}
    for reg in regions(ms):
        labels = [m for m in reg if not any(k in m["room"] for k in SKIP_TOUR)]
        if not labels:
            continue
        m0 = labels[0]
        region, z = m0["poly"], m0["z"]
        raw = [f for f, zmin, zmax in foot if zmax > z + 0.06 and zmin < z + 1.95 and f.intersects(region)]
        block = unary_union(raw).buffer(0.35) if raw else Polygon()
        cand = []
        for wall_gap, step in ((0.45, 0.15), (0.35, 0.1), (0.25, 0.08)):
            inner = region.buffer(-wall_gap, join_style=2)
            cand = [p for p in _grid(inner, step) if not block.contains(p)] if not inner.is_empty else []
            if cand:
                break
        if not cand:  # crowded or tiny: best spot by clearance
            inner = region.buffer(-0.2, join_style=2)
            cand = [inner.representative_point() if not inner.is_empty else region.representative_point()]
        targets = _grid(region.buffer(-0.2, join_style=2), 0.3) or cand
        clear = {id(p): min(region.boundary.distance(p), min((f.distance(p) for f in raw), default=9)) for p in cand}
        chosen = []

        def pick(near, avoid=1.3):
            ok = [p for p in cand if all(p.distance(q) >= avoid for q, _ in chosen)] or cand
            return min(ok, key=lambda p: p.distance(near) - 0.6 * min(clear[id(p)], 1.0))

        for m in labels:
            p = pick(Point(m["at"]))
            if chosen and min(p.distance(q) for q, _ in chosen) < 1.0:
                continue
            chosen.append((p, m))
        n_max = max(len(chosen), math.ceil(region.area / 14.0)) if not m0["outdoor"] else max(len(chosen), math.ceil(region.area / 13.0))
        while len(chosen) < n_max:
            far = max(targets, key=lambda t: min(t.distance(q) for q, _ in chosen))
            if min(far.distance(q) for q, _ in chosen) < 2.3:
                break
            p = pick(far)
            if min(p.distance(q) for q, _ in chosen) < 1.3:
                break
            near_label = min(labels, key=lambda m: p.distance(Point(m["at"])))
            chosen.append((p, near_label))
        for p, m in chosen:
            pid = f"{m['level']}-{m['room']}".lower().replace(" ", "-").replace("/", "")
            used[pid] = used.get(pid, 0) + 1
            if used[pid] > 1:
                pid += f"-{used[pid]}"
            pts.append({"id": pid, "room": m["room"], "level": m["level"], "x": round(p.x, 3), "y": round(p.y, 3),
                        "z": round(z + TOUR_EYE, 3), "heading": _heading(p, region, raw)})
    return pts


# =============================================================== main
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
        auto_lights(ms, "day")
        for cam in sorted(bpy.data.collections["Cameras"].objects, key=lambda o: o.name):
            if cam.type == "CAMERA" and cam.name.startswith("Exterior"):
                S.look(scene, "exterior")
                render(photo_camera(cam, False), OUT / "exterior" / f"{cam.name}.jpg", (2560, 1440) if big else (1280, 720))
        street = bpy.data.objects.get("Exterior - street view")
        if street is not None and TIME is None:  # the dusk version, like the brochure cover
            S.daylight(scene, DUSK_TIME, sky="dusk")
            auto_lights(ms, "dusk")
            S.look(scene, "dusk")
            render(photo_camera(street, False), OUT / "exterior" / "Exterior - street view (dusk).jpg",
                   (2560, 1440) if big else (1280, 720))
            S.daylight(scene, TIME)
    if WHAT in ("interiors", "all"):
        S.render_settings(scene, QUALITY)
        S.look(scene, "interior")
        auto_lights(ms, "day")
        done = set()
        for m in ms:
            if m["outdoor"] or any(k in m["room"] for k in SKIP_STILL) or (m["level"], m["room"]) in done:
                continue
            done.add((m["level"], m["room"]))
            cam = interior_camera(m)
            if cam:
                render(photo_camera(cam, True), OUT / "interiors" / f"{m['level']} - {m['room'].replace('/', '-')}.jpg",
                       (1920, 1080) if big else (960, 540), "interior")
    if WHAT == "tourpoints":  # only place the viewpoints and write tour.json (no rendering)
        points = tour_points(ms)
        (TOUR / "tour.json").parent.mkdir(parents=True, exist_ok=True)
        (TOUR / "tour.json").write_text(json.dumps(points, indent=1))
        print(f"tour: {len(points)} viewpoints -> {TOUR / 'tour.json'}")
        if os.environ.get("VILLA_RENDER_OUT"):  # debug: furniture footprints per level
            lv = {m["level"]: m["z"] for m in ms}
            dbg = {k: [list(f.exterior.coords) for f, zmin, zmax in furniture_footprints()
                       if zmax > z + 0.06 and zmin < z + 1.95 and f.geom_type == "Polygon"] for k, z in lv.items()}
            (TOUR / "footprints.json").write_text(json.dumps(dbg))
    if WHAT in ("tour", "all") or WHAT.startswith("tour:"):
        S.render_settings(scene, "pano" if big else QUALITY if QUALITY == "preview" else "draft")
        S.look(scene, "pano")
        auto_lights(ms, "day")
        points = tour_points(ms)
        print(f"tour: {len(points)} viewpoints")
        only = WHAT[5:] if WHAT.startswith("tour:") else None  # "tour:<id>": just that panorama
        for p in points:
            if only and p["id"] != only:
                continue
            cam = S.camera(scene, "Tour - " + p["id"], (p["x"], p["y"], p["z"]), (p["x"], p["y"] + 1, p["z"]), 10,
                           pano=True)
            render(cam, TOUR / "panos" / f"{p['id']}.jpg", (PANO_W, PANO_W // 2) if big else (2048, 1024), "pano")
        if not only:
            (TOUR / "tour.json").parent.mkdir(parents=True, exist_ok=True)
            (TOUR / "tour.json").write_text(json.dumps(points, indent=1))
            keep = {p["id"] + ".jpg" for p in points}
            for old in (TOUR / "panos").glob("*.jpg"):  # panoramas of viewpoints that no longer exist
                if old.name not in keep:
                    old.unlink()
    dusk = WHAT.endswith(" (dusk)")   # e.g. "Exterior - street view (dusk)": any camera, at dusk
    cam = bpy.data.objects.get(WHAT[:-len(" (dusk)")] if dusk else WHAT)
    if cam and cam.type == "CAMERA":
        S.render_settings(scene, QUALITY)
        interior = cam.name.startswith(("Camera - ", "Interior - "))
        if dusk:
            S.daylight(scene, DUSK_TIME, sky="dusk")
        auto_lights(ms, "dusk" if dusk else "day")
        S.look(scene, "interior" if interior else "dusk" if dusk else "exterior")
        render(photo_camera(cam, interior), OUT / "views" / f"{WHAT.replace('/', '-')}.jpg",
               (1920, 1080) if big else (1280, 720), "interior" if interior else None)


main()
