"""
Interior architectural details added to architecture.blend after the shell is built, following the
developer's brochure renders (cove false ceilings, recessed downlights, track lights, marble skirting,
flush veneer doors with lever handles, a teak main door, brushed-steel lift doors, glass shower
cubicles, a pebble court) and the specification sheet (8 ft doors, Gyproc ceilings in washrooms,
glass shower partitions, rain showers, private lift).

Called from build_architecture.main() as  arch_details.build(coll, g)  where g is
build_architecture's globals() (HOUSE, DESIGN, LV, FLOOR_Z, NEXT_Z, MB, LevelData, MAT, ...).

Everything below is driven by house.json plus the small tables in CONFIG (plan metres, same frame
as house.json). To move a coffer or a shower, edit the table and rebuild.

A few build_architecture outputs are corrected here (see fix_shell): the per-level door-leaf meshes
are rebuilt (same open positions, now with handles; the lift opening gets steel lift doors instead
of a timber leaf), the ground-floor ceiling is opened over the stairwell and the dining cut-out,
and the second-floor slab is opened under the walk-on glass so the double-height void reads.
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

# =============================================================== configuration
DROP = 0.20          # false-ceiling underside below the slab soffit (2.69 m above the floor)
BATH_DROP = 0.34     # flat Gyproc ceiling in toilets (2.55 m above the floor)
TROUGH = 0.14        # cove trough width (lip to return wall)
LIP = 0.07           # height of the upturned lip that hides the LED strip
COVE_W_PER_M = 3.0   # cove fill light (area light in each trough side), watts per metre
SPOT_W = 7.0         # the few real downlights (spots) per room, watts each
BATH_SPOT_W = 12.0
SKIRT_H, SKIRT_T = 0.09, 0.012

# coffers (raised centre with a lit cove all round), by level: (label, [x0, y0, x1, y1])
COFFERS = {
    "ground": [("Living Area", [1.55, 9.45, 5.95, 12.3]),
               ("Foyer", [2.2, 7.75, 2.8, 8.6]),
               ("Dining", [6.7, 5.55, 8.6, 8.05]),
               ("Kitchen", [7.3, 8.95, 8.55, 10.35]),
               ("Guest Bedroom", [7.05, 1.95, 9.3, 4.3])],
    "first": [("Suite-01", [1.6, 9.5, 5.65, 12.5]),
              ("Indoor Party Area /Lounge", [1.4, 1.9, 5.7, 4.5]),
              ("Bedroom-02", [6.85, 2.95, 9.3, 5.6])],
    "second": [("Suite 2", [1.6, 9.5, 5.65, 12.5]),
               ("Indoor Party Area /Lounge", [5.3, 5.6, 8.25, 8.4])],
}
# areas that keep the slab soffit (no false ceiling): bay-window recesses
NO_CEILING = {"first": [[1.75, 12.96, 5.76, 13.4]], "second": [[1.75, 12.96, 5.76, 13.4]]}
# rooms whose ceiling is a flat Gyproc drop; extra rects patch areas the region split misses
BATH_ROOMS = ["Toilet"]
BATH_EXTRA = {"second": [[8.87, 10.57, 9.77, 12.967]]}  # east half of the second-floor toilet
SKIP_ROOMS = ["Lift", "Powder Room"]  # powder room sits under the stair soffit
# curtain pockets: same rule as furnish.auto_curtains (exterior window/glass >= 1 m, living rooms/bedrooms)
CURTAIN_SKIP_ROOMS = ["Toilet", "Powder", "Kitchen", "Utility", "Lift", "Walk In Closet", "Wardrobe", "Pooja"]
CURTAIN_SKIP_IDS = ["G-W03", "F-W07"]
POCKET = 0.30
# rooms that get a few real (light-emitting) downlights; the rest are fittings only
SPOT_ROOMS = {"Living Area": 4, "Kitchen": 2, "Foyer": 1, "Dining": 2, "Guest Bedroom": 2, "Suite-01": 2,
              "Suite 2": 2, "Bedroom-02": 2, "Indoor Party Area /Lounge": 3, "Study": 1, "Study /Home Office": 1}
# shower cubicles from the plans ("SHOWER CUBICLE"): rect, glass line, door span, fittings wall
SHOWERS = [
    {"level": "ground", "rect": [4.97, 4.215, 6.47, 4.951], "glass": ("x", 4.215), "door": [5.55, 6.25],
     "wall": "W", "at": 4.6, "niche_wall": "E", "niche_at": 4.6},
    {"level": "first", "rect": [7.67, 12.2, 9.77, 12.966], "glass": ("x", 12.2), "door": [8.45, 9.15],
     "wall": "E", "at": 12.6, "niche_wall": "W", "niche_at": 12.6},
    {"level": "first", "rect": [6.321, 8.616, 7.21, 10.415], "glass": ("y", 7.21), "door": [9.0, 9.75],
     "wall": "N", "at": 6.75, "niche_wall": "S", "niche_at": 6.75},
    {"level": "second", "rect": [7.97, 12.09, 9.77, 12.966], "glass": ("x", 12.09), "door": [8.6, 9.3],
     "wall": "E", "at": 12.55, "niche_wall": "W", "niche_at": 12.55},
]
# pebble court with glowing spheres (brochure p.32/33): beside the living-room rug, clear of the pooja unit
PEBBLE_COURT = {"level": "ground", "rect": [4.72, 9.5, 5.52, 11.3]}
# track lights (brochure p.32): on the false ceiling band, aimed at the walls
TRACKS = [
    {"level": "ground", "from": [6.15, 9.9], "to": [6.15, 12.6], "heads": 4, "aim_x": 6.43},   # walnut pooja wall
    {"level": "ground", "from": [1.3, 9.75], "to": [1.3, 12.3], "heads": 3, "aim_x": 1.07},    # west wall (art)
]


# =============================================================== small helpers
class Ctx:
    pass


C = Ctx()


def V(*a):
    return Vector(a)


def cyl(mb, p0, p1, r, mat, seg=16, caps=True):
    """cylinder between two 3-D points"""
    p0, p1 = Vector(p0), Vector(p1)
    ax = p1 - p0
    if ax.length < 1e-6:
        return
    ax.normalize()
    ref = Vector((0, 0, 1)) if abs(ax.z) < 0.9 else Vector((1, 0, 0))
    u = ax.cross(ref).normalized()
    v = ax.cross(u).normalized()
    r0 = [p0 + (u * math.cos(2 * math.pi * k / seg) + v * math.sin(2 * math.pi * k / seg)) * r for k in range(seg)]
    r1 = [p1 + (u * math.cos(2 * math.pi * k / seg) + v * math.sin(2 * math.pi * k / seg)) * r for k in range(seg)]
    for k in range(seg):
        k2 = (k + 1) % seg
        mb.face([r0[k][:], r0[k2][:], r1[k2][:], r1[k][:]], mat)
    if caps:
        mb.face([p[:] for p in reversed(r0)], mat)
        mb.face([p[:] for p in r1], mat)


def tube(mb, pts, r, mat, seg=12):
    """round tube along a 3-D polyline (handrails)"""
    pts = [Vector(p) for p in pts]
    rings = []
    for i, p in enumerate(pts):
        if i == 0:
            t = pts[1] - p
        elif i == len(pts) - 1:
            t = p - pts[-2]
        else:
            t = (pts[i + 1] - p).normalized() + (p - pts[i - 1]).normalized()
        t.normalize()
        ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
        u = t.cross(ref).normalized()
        v = t.cross(u).normalized()
        rings.append([p + (u * math.cos(2 * math.pi * k / seg) + v * math.sin(2 * math.pi * k / seg)) * r
                      for k in range(seg)])
    for a, b in zip(rings, rings[1:]):
        for k in range(seg):
            k2 = (k + 1) % seg
            mb.face([a[k][:], a[k2][:], b[k2][:], b[k][:]], mat)
    mb.face([p[:] for p in reversed(rings[0])], mat)
    mb.face([p[:] for p in rings[-1]], mat)


def disc(mb, c, r, z, mat, seg=20, down=True):
    pts = [(c[0] + r * math.cos(2 * math.pi * k / seg), c[1] + r * math.sin(2 * math.pi * k / seg), z)
           for k in range(seg)]
    mb.face(pts[::-1] if down else pts, mat)


def swap_uv(ob):
    """rotate the metre UVs 90 degrees (vertical grain on door leaves)"""
    if ob is None:
        return
    uvl = ob.data.uv_layers[0]
    for d in uvl.data:
        u, v = d.uv
        d.uv = (v, u)


def light(coll, name, kind, loc, watts, rot=None, size=0.05, size_y=None, color=(1.0, 0.78, 0.55),
          spot=None, blend=0.6, spread=None):
    ld = bpy.data.lights.new(name, kind)
    ld.energy, ld.color = watts, color
    if kind == "AREA":
        ld.shape = "RECTANGLE"
        ld.size, ld.size_y = size, size_y or size
        if spread is not None:
            ld.spread = spread
    elif kind in ("POINT", "SPOT"):
        ld.shadow_soft_size = size
        if kind == "SPOT":
            ld.spot_size, ld.spot_blend = spot or math.radians(60), blend
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    if rot is not None:
        ob.rotation_mode = "QUATERNION"
        ob.rotation_quaternion = rot
    coll.objects.link(ob)
    return ob


def aim(direction, x_axis=None):
    """quaternion turning a light's -Z to `direction` (and its X to x_axis if given)"""
    d = Vector(direction).normalized()
    if x_axis is None:
        return d.to_track_quat("-Z", "Y")
    z = -d
    x = Vector(x_axis)
    x = (x - z * x.dot(z)).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed()
    return m.to_quaternion()


def opening_sides(o):
    x0, y0, x1, y1 = o["rect"]
    ax = o["axis"]
    a0, a1 = (x0, x1) if ax == "x" else (y0, y1)
    t0, t1 = (y0, y1) if ax == "x" else (x0, x1)
    return ax, a0, a1, t0, t1


def P2(ax, a, t):
    """plan point from (along, across) coordinates of an opening"""
    return (a, t) if ax == "x" else (t, a)


def B(mb, ax, a_lo, a_hi, t_lo, t_hi, z_lo, z_hi, mat):
    if ax == "x":
        mb.box(min(a_lo, a_hi), min(t_lo, t_hi), z_lo, max(a_lo, a_hi), max(t_lo, t_hi), z_hi, mat)
    else:
        mb.box(min(t_lo, t_hi), min(a_lo, a_hi), z_lo, max(t_lo, t_hi), max(a_lo, a_hi), z_hi, mat)


def indoor_at(L, x, y):
    Point = C.Point
    p = Point(x, y)
    if not L.plate.contains(p) or L.outdoor.contains(p):
        return None
    r = L.region_at(x, y)
    return r


# =============================================================== materials (fallbacks)
def register_materials(MAT):
    def reg(name, fn):
        if not hasattr(MAT, "m_" + name):
            MAT.register(name, fn)

    def emission(color, strength):
        def f(b):
            e = b.n("ShaderNodeEmission", Strength=strength)
            b.set(e, "Color", (*color, 1))
            return e.outputs[0]
        return f

    def glassy(tint, rough):
        def f(b):
            g = b.n("ShaderNodeBsdfPrincipled", Roughness=rough, IOR=1.5)
            b.set(g, "Base Color", (*tint, 1))
            b.set(g, "Transmission Weight", 1.0)
            t = b.n("ShaderNodeBsdfTransparent")
            lp = b.n("ShaderNodeLightPath")
            mx = b.n("ShaderNodeMixShader")
            b.link(lp.outputs["Is Shadow Ray"], mx.inputs[0])
            b.link(g.outputs["BSDF"], mx.inputs[1])
            b.link(t.outputs["BSDF"], mx.inputs[2])
            return mx.outputs["Shader"]
        return f

    reg("led_warm", emission((1.0, 0.70, 0.40), 14.0))
    reg("glass_shower", glassy((0.93, 0.97, 0.95), 0.0))
    reg("glass_frosted", glassy((0.92, 0.94, 0.93), 0.35))
    reg("black_metal", MAT.plain((0.012, 0.012, 0.012), 0.38, metal=0.7))
    reg("steel_brushed", MAT.plain((0.55, 0.55, 0.54), 0.28, 300, 0.05, metal=1.0))

    def stone_dark(b):
        co = MAT.uv(b)
        col, fac = MAT.bricks(b, co, 0.6, 1.2, 0.0015, c1=(0.055, 0.055, 0.055), c2=(0.065, 0.064, 0.062),
                              mc=(0.03, 0.03, 0.03), offset=0.0)
        vein = MAT.noise(b, MAT.mapping(b, co, scale=(1, 3, 1)), 4.0, 8, 0.65)
        col2 = MAT.ramp(b, vein, [(0.45, (0.05, 0.05, 0.05)), (0.62, (0.12, 0.118, 0.11))])
        mx = b.n("ShaderNodeMix", _data_type="RGBA", Factor=0.5)
        b.link(col, mx.inputs[6]); b.link(col2, mx.inputs[7])
        return MAT.principled(b, mx.outputs[2], 0.32, normal=MAT.bump(b, fac, 0.3, 0.002))
    reg("stone_dark_tile", stone_dark)

    def pebbles(b):
        geo = b.n("ShaderNodeNewGeometry")
        col = MAT.ramp(b, geo.outputs["Random Per Island"],
                       [(0.0, (0.42, 0.41, 0.40)), (0.5, (0.62, 0.61, 0.59)), (1.0, (0.78, 0.77, 0.75))])
        co = b.n("ShaderNodeTexCoord").outputs["Object"]
        return MAT.principled(b, col, 0.45, normal=MAT.bump(b, MAT.noise(b, co, 300, 3), 0.15, 0.002))
    reg("pebbles_white", pebbles)
    reg("wood_slat_walnut", getattr(MAT, "m_walnut"))
    # module-private materials
    reg("det_downlight_lens", emission((1.0, 0.86, 0.7), 6.0))

    def flush_veneer(b):
        """seamless vertical-grain veneer for flush door shutters (UV u = height after swap_uv)"""
        co = MAT.uv(b)
        g = b.n("ShaderNodeTexWave", Scale=10.0, Distortion=5.0, Detail=5.0)
        g.bands_direction = "Y"
        b.link(MAT.mapping(b, co, scale=(0.4, 14, 1)), g.inputs["Vector"])
        fig = MAT.noise(b, MAT.mapping(b, co, scale=(0.3, 6, 1)), 3.0, 4)
        col = MAT.ramp(b, g.outputs["Fac"], [(0.0, (0.25, 0.13, 0.06)), (1.0, (0.36, 0.2, 0.1))])
        col2 = MAT.ramp(b, fig, [(0.3, (0.8, 0.8, 0.8)), (0.7, (1, 1, 1))])
        m = b.n("ShaderNodeMix", _data_type="RGBA", _blend_type="MULTIPLY", Factor=0.5)
        b.link(col, m.inputs[6]); b.link(col2, m.inputs[7])
        return MAT.principled(b, m.outputs[2], 0.42, coat=0.1)
    reg("det_flush_veneer", flush_veneer)
    reg("det_trim_white", MAT.plain((0.85, 0.85, 0.84), 0.35))

    def sphere_glow(b):
        e = b.n("ShaderNodeEmission", Strength=2.2)
        b.set(e, "Color", (1.0, 0.86, 0.68, 1))
        tr = b.n("ShaderNodeBsdfTranslucent")
        b.set(tr, "Color", (1.0, 0.95, 0.88, 1))
        ad = b.n("ShaderNodeAddShader")
        b.link(e.outputs[0], ad.inputs[0]); b.link(tr.outputs[0], ad.inputs[1])
        return ad.outputs[0]
    reg("det_sphere_glow", sphere_glow)
    reg("det_display", emission((1.0, 0.35, 0.12), 4.0))


# =============================================================== shell corrections
def rebuild_mesh(ob, mb):
    """replace ob's mesh with the one collected in mb (keeps the object, its name and props)"""
    tmp = mb.finish("__tmp__", C.coll)
    if tmp is None or ob is None:
        return
    old = ob.data
    ob.data = tmp.data
    bpy.data.objects.remove(tmp, do_unlink=True)
    if old.users == 0:
        bpy.data.meshes.remove(old)


def fix_shell():
    g = C.g
    HOUSE, MB, sbox, unary_union, Polygon = g["HOUSE"], g["MB"], g["sbox"], g["unary_union"], g["Polygon"]
    stair_hole = Polygon(HOUSE["stair"]["slab_hole"])
    voids = unary_union([sbox(*v["rect"]) for v in HOUSE["voids"]])
    # 1) ground-floor ceiling: open over the stairwell and the double-height cut-out
    L = C.levels["ground"]
    for ob in [o for o in bpy.data.objects if o.get("kind") == "ceiling" and o.get("level") == "ground"]:
        for r in L.regions:
            name = " + ".join(r["names"]) if r["names"] else None
            if name and ob.get("room") == name and r["poly"].intersects(stair_hole.union(voids)):
                mb = MB()
                mb.flat(r["poly"].difference(stair_hole).difference(voids), L.ceil - 0.002,
                        g["DESIGN"]["ceiling_default"], down=True)
                rebuild_mesh(ob, mb)
    # 2) second floor: the slab and deck stop at the cut-out; the walk-on glass spans it
    S = C.levels["second"]
    z = S.z
    ob = bpy.data.objects.get(f"{S.d['name']} - slab")
    if ob is not None:
        mb = MB()
        mb.prism(S.plate.difference(stair_hole).difference(voids), z - g["SLAB"], z - g["FIN"], "concrete",
                 bottom="ceiling_white", side=g["DESIGN"]["exterior_default"])
        rebuild_mesh(ob, mb)
    for r in S.regions:
        if not r["poly"].intersects(voids) or r["poly"].intersection(voids).area < 0.05:
            continue
        name = " + ".join(r["names"]) if r["names"] else None
        fl = [o for o in bpy.data.objects if o.get("kind") == "floor" and o.get("level") == "second"
              and o.get("room") == name]
        for o in fl:
            mb = MB()
            mb.prism(r["poly"].difference(stair_hole).difference(voids), z - g["FIN"], z,
                     g["floor_material"](r["names"]), bottom="none")
            rebuild_mesh(o, mb)


# =============================================================== false ceilings, coves, downlights
def curtain_pockets(L):
    g = C.g
    sbox, unary_union = g["sbox"], g["unary_union"]
    out = []
    for o in L.d["openings"]:
        if not o.get("exterior") or o["kind"] not in ("window", "glass") or o["width_m"] < 1.0:
            continue
        if o["id"] in CURTAIN_SKIP_IDS:
            continue
        ax, a0, a1, t0, t1 = opening_sides(o)
        tc, half = (t0 + t1) / 2, (t1 - t0) / 2
        for sgn in (1, -1):
            x, y = P2(ax, (a0 + a1) / 2, tc + sgn * (half + 0.3))
            r = indoor_at(L, x, y)
            if r is None or not r["names"] or \
                    all(any(k in n for k in CURTAIN_SKIP_ROOMS) for n in r["names"]):
                continue
            tf = tc + sgn * half
            p0 = P2(ax, a0 - 0.3, tf)
            p1 = P2(ax, a1 + 0.3, tf + sgn * POCKET)
            out.append(sbox(min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])))
    return unary_union(out) if out else None


def ring_points(rect_poly, spacing, inset_corner=0.35):
    """points spaced along a rectangle's outline, starting near each corner"""
    x0, y0, x1, y1 = rect_poly.bounds
    pts = []
    for (ax, ay), (bx, by) in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        ln = math.hypot(bx - ax, by - ay)
        if ln < 2 * inset_corner:
            continue
        n = max(1, round((ln - 2 * inset_corner) / spacing))
        for k in range(n + 1):
            f = (inset_corner + k * (ln - 2 * inset_corner) / n) / ln
            pts.append((ax + (bx - ax) * f, ay + (by - ay) * f))
    return pts


def false_ceilings(L, colls):
    g = C.g
    HOUSE, MB, sbox, unary_union, Polygon, Point = (g["HOUSE"], g["MB"], g["sbox"], g["unary_union"],
                                                    g["Polygon"], g["Point"])
    matches = g["matches"]
    key, z, ceil = L.key, L.z, L.ceil
    zfc = ceil - DROP
    holes = unary_union([Polygon(HOUSE["stair"]["slab_hole"])] + [sbox(*v["rect"]) for v in HOUSE["voids"]])
    excl = [sbox(*r) for r in NO_CEILING.get(key, [])]
    pk = curtain_pockets(L)
    if pk is not None:
        excl.append(pk)
    excl = unary_union(excl) if excl else Polygon()
    coffers = [(n, sbox(*r)) for n, r in COFFERS.get(key, [])]
    led, dl_trim, dl_lens = MB(), MB(), MB()
    spots = []
    lv = L.d["name"]
    # ---------- toilets: flat Gyproc drop
    baths = []
    for r in L.regions:
        if r["names"] and any(matches(n, BATH_ROOMS) for n in r["names"]):
            baths.append(r["poly"])
    baths += [sbox(*b) for b in BATH_EXTRA.get(key, [])]
    bu = unary_union(baths) if baths else Polygon()
    baths = [p for p in getattr(bu, "geoms", [bu]) if not p.is_empty]
    zb = ceil - BATH_DROP
    for i, bp in enumerate(baths):
        mb = MB()
        poly = bp.buffer(-0.002, join_style=2)
        mb.prism(poly, zb, ceil - 0.004, "ceiling_white")
        mb.finish(f"Gyproc ceiling - {lv} - toilet {i + 1}", colls["ceil"],
                  {"level": key, "kind": "false_ceiling", "underside_z": zb})
    for bp in baths:
        inner = bp.buffer(-0.45)
        x0, y0, x1, y1 = (inner if not inner.is_empty else bp).bounds
        nx = max(1, round((x1 - x0) / 0.9) + 1)
        ny = max(1, round((y1 - y0) / 0.9) + 1)
        pts = [(x0 + (x1 - x0) * (i / (nx - 1) if nx > 1 else 0.5), y0 + (y1 - y0) * (j / (ny - 1) if ny > 1 else 0.5))
               for i in range(nx) for j in range(ny)]
        for k, (px, py) in enumerate(pts):
            downlight(dl_trim, dl_lens, px, py, zb)
            if k < 2:
                light(colls["lights"], f"Toilet downlight - {lv} - {px:.1f},{py:.1f}", "SPOT",
                      (px, py, zb - 0.02), BATH_SPOT_W, aim((0, 0, -1)), size=0.03, spot=math.radians(80))
    # ---------- living rooms and bedrooms: band + coves
    for i, r in enumerate(L.regions):
        names = r["names"]
        if not names or all(matches(n, DESIGN_OUT(g)) for n in names):
            continue
        if any(matches(n, BATH_ROOMS + SKIP_ROOMS) for n in names):
            continue
        if r["poly"].intersection(L.outdoor).area > 0.5 * r["poly"].area:
            continue
        P = r["poly"].difference(holes).difference(excl).buffer(-0.002, join_style=2)
        if P.is_empty or P.area < 0.5:
            continue
        cs = [(n, c) for n, c in coffers if r["poly"].buffer(0.02).contains(c)]
        outer = unary_union([c.buffer(TROUGH, join_style=2) for _, c in cs]) if cs else Polygon()
        mb = MB()
        mb.prism(P.difference(outer), zfc, ceil - 0.004, "ceiling_white")
        for n, c in cs:
            mb.prism(c.buffer(TROUGH, join_style=2).difference(c), zfc, zfc + 0.015, "ceiling_white")
            mb.prism(c.buffer(0.015, join_style=2).difference(c), zfc + 0.015, zfc + LIP, "ceiling_white")
            strip = c.buffer(TROUGH - 0.025, join_style=2).difference(c.buffer(TROUGH - 0.04, join_style=2))
            led.prism(strip, zfc + 0.015, zfc + 0.024, "led_warm")
            cove_lights(colls["lights"], f"{lv} - {n}", c, zfc)
        label = " + ".join(names)
        for n, c in cs:
            ac_diffuser(dl_trim, P.difference(outer), c, zfc, Point)
        mb.finish(f"False ceiling - {lv} - {label}", colls["ceil"],
                  {"level": key, "room": label, "kind": "false_ceiling", "underside_z": zfc})
        # downlights: a ring around each coffer, then a grid over the rest of the band
        band_ok = P.difference(outer.buffer(0.05)).buffer(-0.05)
        band_ok = band_ok.difference(C.tracks.get(key, Polygon()))
        placed = []
        for n, c in cs:
            ring = c.buffer(TROUGH + 0.11, join_style=2)
            ring_pts = [p for p in ring_points(ring, 1.05) if band_ok.contains(Point(p))]
            # the real spots: the ring points nearest to a wall
            want = SPOT_ROOMS.get(n, 0)
            wall_d = sorted(ring_pts, key=lambda p: L.walls.distance(Point(p)))
            for p in ring_pts:
                downlight(dl_trim, dl_lens, p[0], p[1], zfc)
                placed.append(p)
            for p in wall_d[:want]:
                spots.append((p, n))
        x0, y0, x1, y1 = band_ok.bounds if not band_ok.is_empty else (0, 0, 0, 0)
        gx = x0
        while gx <= x1 + 1e-6:
            gy = y0
            while gy <= y1 + 1e-6:
                pt = Point(gx, gy)
                if band_ok.contains(pt) and all(math.hypot(gx - a, gy - b) > 0.9 for a, b in placed):
                    downlight(dl_trim, dl_lens, gx, gy, zfc)
                    placed.append((gx, gy))
                    rn = next((nm for nm in names if nm in SPOT_ROOMS and not any(nm == cn for cn, _ in cs)), None)
                    if rn and sum(1 for _, s in spots if s == rn) < SPOT_ROOMS[rn]:
                        spots.append(((gx, gy), rn))
                gy += 1.15
            gx += 1.15
    for (px, py), n in spots:
        light(colls["lights"], f"Downlight - {lv} - {n} - {px:.1f},{py:.1f}", "SPOT", (px, py, zfc - 0.02), SPOT_W,
              aim((0, 0, -1)), size=0.03, spot=math.radians(70), blend=0.7)
    led.finish(f"Cove LED strips - {lv}", colls["ceil"], {"level": key})
    dl_trim.finish(f"Downlight trims - {lv}", colls["fittings"], {"level": key})
    dl_lens.finish(f"Downlight lenses - {lv}", colls["fittings"], {"level": key})


def ac_diffuser(mb, band, c, zfc, Point):
    """linear slot diffuser (ducted AC) in the widest band beside a coffer"""
    x0, y0, x1, y1 = c.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    best = None
    for (px, py), (nx, ny), ln in (((cx, y0), (0, -1), x1 - x0), ((cx, y1), (0, 1), x1 - x0),
                                   ((x0, cy), (-1, 0), y1 - y0), ((x1, cy), (1, 0), y1 - y0)):
        d = TROUGH + 0.02
        while band.contains(Point(px + nx * d, py + ny * d)) and d < 2.0:
            d += 0.02
        w = d - TROUGH
        if best is None or w > best[0]:
            best = (w, (px, py), (nx, ny), ln)
    w, (px, py), (nx, ny), ln = best
    if w < 0.45:
        return
    mx, my = px + nx * (TROUGH + w * 0.6), py + ny * (TROUGH + w * 0.6)
    L_ = min(1.2, ln - 0.4)
    hx, hy = (L_ / 2, 0.045) if ny else (0.045, L_ / 2)
    zb = zfc - 0.004
    mb.box(mx - hx, my - hy, zb, mx + hx, my + hy, zfc + 0.001, "det_trim_white")
    for k in (-1, 1):
        ox, oy = (0, k * 0.017) if ny else (k * 0.017, 0)
        sx, sy = (hx - 0.02, 0.007) if ny else (0.007, hy - 0.02)
        mb.box(mx + ox - sx, my + oy - sy, zb - 0.0006, mx + ox + sx, my + oy + sy, zb, "matte_black")


def DESIGN_OUT(g):
    return g["DESIGN"]["outdoor_rooms"]


def downlight(trim, lens, x, y, zc, r=0.045):
    C.n_downlights = getattr(C, "n_downlights", 0) + 1
    seg = 20
    z0 = zc - 0.004
    outer = [(x + r * math.cos(2 * math.pi * k / seg), y + r * math.sin(2 * math.pi * k / seg)) for k in range(seg)]
    inner = [(x + (r - 0.012) * math.cos(2 * math.pi * k / seg), y + (r - 0.012) * math.sin(2 * math.pi * k / seg))
             for k in range(seg)]
    for k in range(seg):
        k2 = (k + 1) % seg
        trim.face([(*outer[k], z0), (*outer[k2], z0), (*inner[k2], z0), (*inner[k], z0)][::-1], "det_trim_white")
        trim.face([(*outer[k], zc), (*outer[k2], zc), (*outer[k2], z0), (*outer[k], z0)], "det_trim_white")
        trim.face([(*inner[k], z0), (*inner[k2], z0), (*inner[k2], zc - 0.001), (*inner[k], zc - 0.001)],
                  "black_metal")
    lens.face([(*p, zc + 0.002) for p in inner][::-1], "det_downlight_lens")


def cove_lights(coll, label, c, zfc):
    x0, y0, x1, y1 = c.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    d = TROUGH - 0.03
    sides = [((cx, y0 - d), (1, 0, 0), (0, 1), x1 - x0), ((cx, y1 + d), (1, 0, 0), (0, -1), x1 - x0),
             ((x0 - d, cy), (0, 1, 0), (1, 0), y1 - y0), ((x1 + d, cy), (0, 1, 0), (-1, 0), y1 - y0)]
    for (px, py), xa, (ix, iy), ln in sides:
        if ln < 0.3:
            continue
        direction = (ix * 0.55, iy * 0.55, 0.83)
        light(coll, f"Cove - {label}", "AREA", (px, py, zfc + 0.035), COVE_W_PER_M * ln,
              aim(direction, xa), size=ln - 0.05, size_y=0.02, color=(1.0, 0.72, 0.45))


# =============================================================== skirting and window sills
def skirting(L, coll):
    g = C.g
    HOUSE, MB, sbox, unary_union, Polygon = g["HOUSE"], g["MB"], g["sbox"], g["unary_union"], g["Polygon"]
    matches = g["matches"]
    z = L.z
    cuts = unary_union([sbox(*o["rect"]).buffer(0.03, join_style=2) for o in L.d["openings"] if o["sill"] < 0.1])
    stair = unary_union([Polygon(c) for c in HOUSE["stair"]["treads"]]) if L.key in HOUSE["stair"]["from_levels"] \
        else Polygon()
    holes = Polygon(HOUSE["stair"]["slab_hole"]) if L.key != "ground" else Polygon()
    mb = MB()
    for r in L.regions:
        names = r["names"]
        if not names or r["poly"].intersection(L.outdoor).area > 0.5 * r["poly"].area:
            continue
        if any(matches(n, BATH_ROOMS + ["Powder", "Lift"]) for n in names):
            continue
        mat = g["floor_material"](names)
        mat = {"marble_floor": "marble_floor", "wood_laminate": "wood_laminate"}.get(mat)
        if mat is None:
            continue
        P = r["poly"]
        strip = P.difference(P.buffer(-SKIRT_T, join_style=2)).difference(cuts).difference(stair.buffer(0.03))
        strip = strip.difference(holes)
        mb.prism(strip, z, z + SKIRT_H, mat)
    mb.finish(f"Skirting - {L.d['name']}", coll, {"level": L.key})
    # window sills (engineered stone) on the room side of every window with a sill
    mb = MB()
    for o in L.d["openings"]:
        if o["kind"] != "window" or o["sill"] < 0.3:
            continue
        ax, a0, a1, t0, t1 = opening_sides(o)
        tc, half = (t0 + t1) / 2, (t1 - t0) / 2
        zs = z + o["sill"]
        for sgn in (1, -1):
            x, y = P2(ax, (a0 + a1) / 2, tc + sgn * (half + 0.15))
            if indoor_at(L, x, y) is None:
                continue
            B(mb, ax, a0 - 0.03, a1 + 0.03, tc + sgn * 0.045, tc + sgn * (half + 0.025), zs - 0.02, zs + 0.004,
              "quartz_white")
    mb.finish(f"Window sills - {L.d['name']}", coll, {"level": L.key})


# =============================================================== doors
def is_lift_door(o):
    sbox = C.g["sbox"]
    lift = sbox(3.32, 7.349, 4.82, 8.851)
    return o["kind"] == "door" and sbox(*o["rect"]).buffer(0.02).intersects(lift) and \
        o["axis"] == "y" and abs(o["rect"][0] - 4.82) < 0.05


def doors(L, colls):
    g = C.g
    MB, sbox = g["MB"], g["sbox"]
    old = bpy.data.objects.get(f"{L.d['name']} - door leaves")
    if old is not None:
        me = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        if me.users == 0:
            bpy.data.meshes.remove(me)
    z, ceil = L.z, L.ceil
    leaves, hw, arch, plates = MB(), MB(), MB(), MB()
    for o in L.d["openings"]:
        if o["kind"] not in ("door", "main_door"):
            continue
        if is_lift_door(o):
            lift_door(L, o, colls["lift"])
            continue
        main = o["kind"] == "main_door"
        wood = "teak" if main else "det_flush_veneer"
        ax, a0, a1, t0, t1 = opening_sides(o)
        zs = z + o["sill"]
        zh = ceil if o["head"] is None else z + o["head"]
        jw, th = 0.04, 0.045
        leaf_w = a1 - a0 - 2 * jw
        # same open position as build_architecture.build_openings (90 degrees, hinged at a0)
        for s, tf in ((1, t1), (-1, t0)):
            fp = (sbox(a0 + jw, min(tf, tf + s * leaf_w), a0 + jw + th, max(tf, tf + s * leaf_w)) if ax == "x"
                  else sbox(min(tf, tf + s * leaf_w), a0 + jw, max(tf, tf + s * leaf_w), a0 + jw + th))
            inside = L.plate.contains(fp.centroid) and not L.outdoor.contains(fp.centroid)
            if not fp.buffer(-0.005).intersects(L.walls) and (inside or not main):
                break
        ha, hb = a0 + jw, a0 + jw + th       # leaf faces (along-axis coordinates)
        tl, tr = sorted((tf, tf + s * leaf_w))
        zl0, zl1 = zs + 0.008, zh - jw - 0.003
        B(leaves, ax, ha, hb, tl, tr, zl0, zl1, wood)
        for lo, hi in ((a0 - 0.001, a0 + jw + 0.001), (a1 - jw - 0.001, a1 + 0.001)):
            B(leaves, ax, lo, hi, t0 - 0.001, t1 + 0.001, zs, zh + 0.001, wood)
        B(leaves, ax, a0, a1, t0 - 0.001, t1 + 0.001, zh - jw - 0.001, zh + 0.001, wood)
        # lipping: thin darker edge band on the two long edges
        for te in (tl, tr - 0.006):
            B(hw, ax, ha - 0.0005, hb + 0.0005, te, te + 0.006, zl0, zl1, "walnut")
        tfree = tf + s * (leaf_w - 0.07)
        hz = zs + 1.02
        if main:
            # teak main door: vertical grooves, tall pull handle outside, digital lock both sides
            k = tl + 0.10
            while k < tr - 0.08:
                for af, sg in ((ha, -1), (hb, 1)):
                    B(hw, ax, af - sg * 0.002, af + sg * 0.0008, k, k + 0.008, zl0 + 0.12, zl1 - 0.12, "matte_black")
                k += 0.12
            # pull handle on the a+ face (the outside face when the door is shut), lock on both faces
            pa = hb + 0.06
            p0, p1 = P2(ax, pa, tfree), P2(ax, pa, tfree)
            cyl(hw, (*p0, zs + 0.55), (*p1, zs + 1.85), 0.016, "brushed_brass")
            for zz in (zs + 0.7, zs + 1.7):
                q0, q1 = P2(ax, hb, tfree), P2(ax, pa, tfree)
                cyl(hw, (*q0, zz), (*q1, zz), 0.009, "brushed_brass", 10)
            for af, sg in ((ha, -1), (hb, 1)):
                tl_ = tf + s * (leaf_w - 0.2)
                B(hw, ax, af, af + sg * 0.022, tl_ - 0.035, tl_ + 0.035, zs + 0.95, zs + 1.3, "black_glass")
                c0 = P2(ax, af + sg * 0.022, tl_)
                cyl(hw, (*c0, zs + 1.2), (*P2(ax, af + sg * 0.024, tl_), zs + 1.2), 0.012, "det_display", 10)
        else:
            # lever handles on both faces + three hinges
            for af, sg in ((ha, -1), (hb, 1)):
                c0, c1 = P2(ax, af, tfree), P2(ax, af + sg * 0.012, tfree)
                cyl(hw, (*c0, hz), (*c1, hz), 0.026, "matte_black", 20)
                c2 = P2(ax, af + sg * 0.055, tfree)
                cyl(hw, (*c1, hz), (*c2, hz), 0.009, "matte_black", 10)
                e1 = P2(ax, af + sg * 0.055, tfree - s * 0.13)
                cyl(hw, (*c2, hz), (*e1, hz), 0.009, "matte_black", 10)
                k0, k1 = P2(ax, af, tfree), P2(ax, af + sg * 0.008, tfree)
                cyl(hw, (*k0, hz - 0.09), (*k1, hz - 0.09), 0.018, "matte_black", 16)
        for hz2 in (zl0 + 0.2, (zl0 + zl1) / 2, zl1 - 0.2):
            B(hw, ax, ha - 0.003, hb + 0.003, tf - s * 0.006, tf + s * 0.006, hz2 - 0.05, hz2 + 0.05, "matte_black")
        # architraves on both wall faces (flush timber casing, 60 mm)
        aw, at = 0.06, 0.012
        for tface, sg in ((t0, -1), (t1, 1)):
            tt = tface + sg * at
            for lo, hi in ((a0 - aw, a0), (a1, a1 + aw)):
                pt = P2(ax, (lo + hi) / 2, tface + sg * 0.03)
                if L.walls.distance(C.Point(*pt)) > 0.01 and _clear(L, ax, lo, hi, tface, tt, o):
                    B(arch, ax, lo, hi, tface, tt, zs, zh + aw, wood)
            B(arch, ax, a0 - aw, a1 + aw, tface, tt, zh, zh + aw, wood)
        # switch plate beside the latch side, in the room the leaf swings into
        if not main:
            tface = t1 if s > 0 else t0
            pa0, pa1 = a1 + aw + 0.07, a1 + aw + 0.16
            mid = P2(ax, (pa0 + pa1) / 2, (t0 + t1) / 2)
            if L.walls.contains(C.Point(*mid)) and _clear(L, ax, pa0, pa1, tface, tface + s * 0.01):
                B(plates, ax, pa0, pa1, tface, tface + s * 0.008, zs + 1.12, zs + 1.26, "det_trim_white")
                for k in range(2):
                    sa = pa0 + 0.02 + k * 0.03
                    B(plates, ax, sa, sa + 0.02, tface + s * 0.008, tface + s * 0.011, zs + 1.17, zs + 1.21,
                      "matte_black")
    ob = leaves.finish(f"{L.d['name']} - door leaves", colls["doors"], {"level": L.key})
    swap_uv(ob)
    hw.finish(f"Door hardware - {L.d['name']}", colls["doors"], {"level": L.key})
    arch.finish(f"Door architraves - {L.d['name']}", colls["doors"], {"level": L.key})
    plates.finish(f"Switch plates - {L.d['name']}", colls["doors"], {"level": L.key})


def _clear(L, ax, lo, hi, t_a, t_b, own=None):
    """True if a thin piece on a wall face doesn't run into a crossing wall or another opening"""
    sbox = C.g["sbox"]
    p0, p1 = P2(ax, lo, min(t_a, t_b)), P2(ax, hi, max(t_a, t_b))
    piece = sbox(min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1]))
    if piece.buffer(-0.002).intersects(L.walls):
        return False
    for o in L.d["openings"]:
        if o is not own and sbox(*o["rect"]).buffer(0.02).intersects(piece):
            return False
    return True


# =============================================================== lift
def lift_door(L, o, coll):
    g = C.g
    MB = g["MB"]
    ax, a0, a1, t0, t1 = opening_sides(o)
    z = L.z
    # lobby side: the side that isn't the shaft
    lob = 1 if indoor_at(L, *P2(ax, (a0 + a1) / 2, t1 + 0.3)) is not None and \
        not g["sbox"](3.32, 7.349, 4.82, 8.851).contains(C.Point(*P2(ax, (a0 + a1) / 2, t1 + 0.3))) else -1
    tl, ts = (t1, t0) if lob > 0 else (t0, t1)  # lobby face, shaft face
    steel, mb = MB(), MB()
    zh = z + o["head"]
    # reveal lining (encloses build_architecture's timber jambs)
    B(steel, ax, a0 - 0.001, a0 + 0.05, ts - lob * 0.001, tl + lob * 0.001, z, zh + 0.001, "steel_brushed")
    B(steel, ax, a1 - 0.05, a1 + 0.001, ts - lob * 0.001, tl + lob * 0.001, z, zh + 0.001, "steel_brushed")
    B(steel, ax, a0, a1, ts - lob * 0.001, tl + lob * 0.001, zh - 0.05, zh + 0.001, "steel_brushed")
    # centre-opening landing doors (2.1 m) and a transom panel above
    mid = (a0 + a1) / 2
    td0, td1 = tl - lob * 0.065, tl - lob * 0.04
    B(steel, ax, a0 + 0.05, mid - 0.002, td0, td1, z + 0.006, z + 2.1, "steel_brushed")
    B(steel, ax, mid + 0.002, a1 - 0.05, td0, td1, z + 0.006, z + 2.1, "steel_brushed")
    B(steel, ax, a0 + 0.05, a1 - 0.05, tl - lob * 0.05, tl - lob * 0.03, z + 2.1, zh - 0.05, "steel_brushed")
    B(mb, ax, a0 + 0.05, a1 - 0.05, td0 - lob * 0.04, tl + lob * 0.02, z, z + 0.006, "steel_brushed")  # sill
    # walnut cladding around the lift on the lobby face (brochure dining view), with a steel architrave
    cw = 0.32
    ctop = z + (L.ceil - DROP - L.z) - 0.002
    for lo, hi in ((a0 - cw, a0), (a1, a1 + cw)):
        B(mb, ax, lo, hi, tl, tl + lob * 0.02, z, ctop, "walnut")
    B(mb, ax, a0, a1, tl, tl + lob * 0.02, zh, ctop, "walnut")
    for lo, hi in ((a0 - 0.05, a0), (a1, a1 + 0.05)):
        B(steel, ax, lo, hi, tl + lob * 0.02, tl + lob * 0.03, z, zh + 0.05, "steel_brushed")
    B(steel, ax, a0 - 0.05, a1 + 0.05, tl + lob * 0.02, tl + lob * 0.03, zh, zh + 0.05, "steel_brushed")
    # call-button panel and floor display on the cladding (beside the door)
    pa = a1 + 0.16
    tp = tl + lob * 0.02
    B(steel, ax, pa - 0.045, pa + 0.045, tp, tp + lob * 0.008, z + 0.95, z + 1.25, "steel_brushed")
    for zz in (z + 1.04, z + 1.12):
        c0, c1 = P2(ax, pa, tp + lob * 0.008), P2(ax, pa, tp + lob * 0.014)
        cyl(steel, (*c0, zz), (*c1, zz), 0.016, "chrome", 16)
        cyl(steel, (*P2(ax, pa, tp + lob * 0.014), zz), (*P2(ax, pa, tp + lob * 0.0145), zz), 0.009, "led_warm", 12)
    B(steel, ax, pa - 0.03, pa + 0.03, tp + lob * 0.008, tp + lob * 0.012, z + 1.17, z + 1.22, "black_glass")
    B(steel, ax, pa - 0.012, pa + 0.012, tp + lob * 0.012, tp + lob * 0.013, z + 1.18, z + 1.21, "det_display")
    B(steel, ax, mid - 0.06, mid + 0.06, tl + lob * 0.03, tl + lob * 0.036, zh + 0.07, zh + 0.11, "black_glass")
    B(steel, ax, mid - 0.012, mid + 0.012, tl + lob * 0.036, tl + lob * 0.037, zh + 0.08, zh + 0.10, "det_display")
    steel.finish(f"Lift - {L.d['name']} - landing doors", coll, {"level": L.key})
    mb.finish(f"Lift - {L.d['name']} - cladding", coll, {"level": L.key})


# =============================================================== stair
def stair_details(colls):
    g = C.g
    HOUSE, MB, Polygon, sbox, unary_union, LineString = (g["HOUSE"], g["MB"], g["Polygon"], g["sbox"],
                                                         g["unary_union"], g["LineString"])
    st = HOUSE["stair"]
    cells = [Polygon(c) for c in st["treads"]]
    nose, skirt, rail, lamps = MB(), MB(), MB(), MB()
    for key in st["from_levels"]:
        z0 = C.g["FLOOR_Z"][key]
        rise = (C.g["NEXT_Z"][key] - z0) / st["risers"]
        L = C.levels[key]
        walls = unary_union([L.walls, sbox(*st["spine"])])
        for n, cell in enumerate(cells, start=1):
            top = z0 + n * rise
            bx0, by0, bx1, by1 = cell.bounds
            # anti-slip grooves near the nosing (straight flights only)
            if len(cell.exterior.coords) == 5:
                if n <= 7:
                    for d in (0.03, 0.05):
                        nose.box(bx1 - d - 0.006, by0 + 0.06, top, bx1 - d, by1 - 0.06, top + 0.0015, "matte_black")
                elif n >= 12:
                    for d in (0.03, 0.05):
                        nose.box(bx0 + d, by0 + 0.06, top, bx0 + d + 0.006, by1 - 0.06, top + 0.0015, "matte_black")
            # stepped marble skirting where the tread meets a wall
            edge = cell.exterior.intersection(walls.buffer(0.012))
            for ln in getattr(edge, "geoms", [edge]):
                if ln.is_empty or ln.length < 0.05 or ln.geom_type not in ("LineString", "MultiLineString"):
                    continue
                strip = ln.buffer(SKIRT_T, cap_style=2).intersection(cell).difference(walls)
                skirt.prism(strip, top, top + SKIRT_H, "marble_floor")
            # LED step lights in the outer wall, every third tread
            if n % 3 == 1 and len(cell.exterior.coords) == 5 and n != 19:
                cx = (bx0 + bx1) / 2
                yw, sg = (by0, 1) if n <= 7 else (by1, -1)
                lamps.box(cx - 0.06, min(yw, yw + sg * 0.006), top + 0.25, cx + 0.06, max(yw, yw + sg * 0.006),
                          top + 0.30, "black_metal")
                lamps.box(cx - 0.05, min(yw + sg * 0.006, yw + sg * 0.007), top + 0.255, cx + 0.05,
                          max(yw + sg * 0.006, yw + sg * 0.007), top + 0.27, "led_warm")
                light(colls["lights"], f"Step light - {key} - {n}", "AREA", (cx, yw + sg * 0.02, top + 0.26), 1.2,
                      aim((0, sg * 0.5, -0.85), (1, 0, 0)), size=0.1, size_y=0.02)
        # wall handrail: black steel tube on brackets, 0.9 m above the pitch line, round the landing
        yS, yN, xW = 5.0951 + 0.065, 7.1866 - 0.065, 1.8186 + 0.065
        ctrl = [((5.05, yS), 1.0), ((4.8208, yS), 1.0), ((3.0198, yS), 7.0), ((xW, yS), 8.6),
                ((xW, yN), 10.6), ((2.6712, yN), 12.0), ((4.5193, yN), 18.0), ((4.80, yN), 19.0)]
        pts = []
        for ((ax_, ay_), na), ((bx_, by_), nb) in zip(ctrl, ctrl[1:]):
            ln = math.hypot(bx_ - ax_, by_ - ay_)
            k = max(1, int(ln / 0.1))
            for i in range(k):
                f = i / k
                pts.append((ax_ + (bx_ - ax_) * f, ay_ + (by_ - ay_) * f, z0 + (na + (nb - na) * f) * rise + 0.9))
        (lx, ly), ln_ = ctrl[-1]
        pts.append((lx, ly, z0 + ln_ * rise + 0.9))
        tube(rail, pts, 0.021, "black_metal")
        for i in range(0, len(pts), 9):
            x, y, zz = pts[i]
            wx, wy = (x, 5.0951) if abs(y - yS) < 1e-6 else ((x, 7.1866) if abs(y - yN) < 1e-6 else (1.8186, y))
            cyl(rail, (x, y, zz - 0.06), (x, y, zz - 0.02), 0.007, "black_metal", 8)
            cyl(rail, (x, y, zz - 0.06), (wx, wy, zz - 0.06), 0.007, "black_metal", 8)
            ddx, ddy = wx - x, wy - y
            cyl(rail, (wx - ddx * 0.12, wy - ddy * 0.12, zz - 0.06), (wx, wy, zz - 0.06), 0.022, "black_metal", 16)
        # cap rail on the spine wall (follows the upper flight)
        sx0, sy0, sx1, sy1 = st["spine"]
        sc = (sy0 + sy1) / 2
        cap = [(2.6712, sc, z0 + 12 * rise + 0.9 + 0.03), (4.8208, sc, z0 + 19 * rise + 0.9 + 0.03)]
        tube(rail, cap, 0.025, "walnut", 16)
    nose.finish("Stair - nosing grooves", colls["stair"])
    skirt.finish("Stair - skirting", colls["stair"])
    rail.finish("Stair - handrails", colls["stair"])
    lamps.finish("Stair - step lights", colls["stair"])
    # second floor: handrail cap on the glass balustrade round the stair well
    hole = Polygon(st["slab_hole"])
    sf = C.levels["second"]
    edge = hole.exterior.difference(sf.walls.buffer(0.03))
    arrival = cells[-1]
    edge = edge.difference(sbox(arrival.bounds[2] - 0.02, arrival.bounds[1] - 0.02,
                                arrival.bounds[2] + 0.4, arrival.bounds[3] + 0.6))
    edge = edge.difference(sbox(*st["spine"]).buffer(0.03))
    mb = MB()
    zt = C.g["FLOOR_Z"]["second"] + 1.0
    for ln in getattr(edge, "geoms", [edge]):
        if ln.is_empty or ln.length < 0.2:
            continue
        cs = list(ln.coords)
        for (ax_, ay_), (bx_, by_) in zip(cs, cs[1:]):
            seg = LineString([(ax_, ay_), (bx_, by_)])
            if seg.length < 0.05:
                continue
            mb.prism(seg.buffer(0.016, cap_style=2), zt - 0.025, zt + 0.012, "black_metal")
            tube(mb, [(ax_, ay_, zt + 0.04), (bx_, by_, zt + 0.04)], 0.022, "walnut", 14)
            for f in (0.15, 0.5, 0.85):
                px, py = ax_ + (bx_ - ax_) * f, ay_ + (by_ - ay_) * f
                cyl(mb, (px, py, zt + 0.01), (px, py, zt + 0.025), 0.006, "black_metal", 8)
    mb.finish("Stair - second floor glass rail handrail", colls["stair"])


# =============================================================== bathrooms
def showers(colls):
    g = C.g
    MB = g["MB"]
    glass, prof, fit, tile, niche_led = MB(), MB(), MB(), MB(), MB()
    for sh in SHOWERS:
        key = sh["level"]
        L = C.levels[key]
        z = L.z
        x0, y0, x1, y1 = sh["rect"]
        zg = z + 2.0
        gax, gc = sh["glass"]
        a0, a1 = (x0, x1) if gax == "x" else (y0, y1)
        d0, d1 = sh["door"]
        # dark stone shower floor + linear drain along the back wall
        tile.box(x0 + 0.002, y0 + 0.002, z, x1 - 0.002, y1 - 0.002, z + 0.004, "stone_dark_tile")
        far = {"x": (y1 if abs(gc - y0) < abs(gc - y1) else y0), "y": (x1 if abs(gc - x0) < abs(gc - x1) else x0)}[gax]
        sg = 1 if far > gc else -1
        dr = far - sg * 0.09
        if gax == "x":
            fit.box(x0 + 0.1, min(dr, dr + sg * 0.05), z + 0.004, x1 - 0.1, max(dr, dr + sg * 0.05), z + 0.0055,
                    "steel_brushed")
        else:
            fit.box(min(dr, dr + sg * 0.05), y0 + 0.1, z + 0.004, max(dr, dr + sg * 0.05), y1 - 0.1, z + 0.0055,
                    "steel_brushed")
        # glass: fixed panels + hinged door (closed), 10 mm, black U-channels, hinges, pull handle
        spans = [(a0 + 0.005, d0 - 0.003, False), (d0 + 0.003, d1 - 0.003, True), (d1 + 0.003, a1 - 0.005, False)]
        for lo, hi, door in spans:
            if hi - lo < 0.05:
                continue
            B(glass, gax, lo, hi, gc - 0.005, gc + 0.005, z + (0.012 if door else 0.004), zg, "glass_shower")
            if not door:
                B(prof, gax, lo - 0.002, hi + 0.002, gc - 0.012, gc + 0.012, z + 0.004, z + 0.03, "black_metal")
        for a in (a0, a1):
            sgn = 1 if a == a0 else -1
            B(prof, gax, a, a + sgn * 0.025, gc - 0.012, gc + 0.012, z + 0.004, zg, "black_metal")
        for hz in (z + 0.3, zg - 0.3):
            B(prof, gax, d0 - 0.035, d0 + 0.045, gc - 0.014, gc + 0.014, hz - 0.045, hz + 0.045, "black_metal")
        hx = d1 - 0.08
        for sgn in (-1, 1):
            p0 = P2(gax, hx, gc + sgn * 0.005)
            p1 = P2(gax, hx, gc + sgn * 0.05)
            for zz in (z + 0.85, z + 1.25):
                cyl(prof, (*p0, zz), (*p1, zz), 0.007, "black_metal", 8)
            cyl(prof, (*p1, z + 0.8), (*p1, z + 1.3), 0.011, "black_metal", 12)
        # top stabiliser bar to the back wall
        mid = P2(gax, (a0 + d0) / 2 if d0 - a0 > 0.3 else (d1 + a1) / 2, gc)
        far_pt = (mid[0], far) if gax == "x" else (far, mid[1])
        cyl(prof, (*mid, zg - 0.02), (*far_pt, zg - 0.02), 0.009, "black_metal", 10)
        # fittings on the wall: rain shower on a wall arm, concealed mixer + diverter, hand shower
        wall = sh["wall"]
        at = sh["at"]
        wpt, nrm = {"W": ((x0, at), (1, 0)), "E": ((x1, at), (-1, 0)),
                    "S": ((at, y0), (0, 1)), "N": ((at, y1), (0, -1))}[wall]
        wx, wy = wpt
        nx, ny = nrm
        arm = 0.42
        cyl(fit, (wx, wy, z + 2.22), (wx + nx * arm, wy + ny * arm, z + 2.22), 0.011, "chrome", 12)
        cyl(fit, (wx, wy, z + 2.22), (wx + nx * 0.01, wy + ny * 0.01, z + 2.22), 0.03, "chrome", 16)
        hx_, hy_ = wx + nx * arm, wy + ny * arm
        cyl(fit, (hx_, hy_, z + 2.2), (hx_, hy_, z + 2.23), 0.012, "chrome", 12)
        cyl(fit, (hx_, hy_, z + 2.185), (hx_, hy_, z + 2.2), 0.13, "chrome", 32)
        disc(fit, (hx_, hy_), 0.115, z + 2.1845, "black_metal", 32)
        for zz, rr in ((z + 1.05, 0.075), (z + 1.25, 0.035)):
            cyl(fit, (wx, wy, zz), (wx + nx * 0.008, wy + ny * 0.008, zz), rr, "chrome", 24)
            cyl(fit, (wx + nx * 0.008, wy + ny * 0.008, zz), (wx + nx * 0.05, wy + ny * 0.05, zz), 0.012, "chrome", 12)
        lv = (-ny, nx)
        cyl(fit, (wx + nx * 0.05, wy + ny * 0.05, z + 1.05),
            (wx + nx * 0.05 + lv[0] * 0.09, wy + ny * 0.05 + lv[1] * 0.09, z + 1.05), 0.008, "chrome", 10)
        hs = (wx + lv[0] * 0.22, wy + lv[1] * 0.22)
        cyl(fit, (hs[0], hs[1], z + 1.35), (hs[0] + nx * 0.05, hs[1] + ny * 0.05, z + 1.35), 0.015, "chrome", 12)
        cyl(fit, (hs[0] + nx * 0.05, hs[1] + ny * 0.05, z + 1.22), (hs[0] + nx * 0.05, hs[1] + ny * 0.05, z + 1.45),
            0.014, "chrome", 12)
        cyl(fit, (hs[0] + nx * 0.05, hs[1] + ny * 0.05, z + 1.45), (hs[0] + nx * 0.07, hs[1] + ny * 0.07, z + 1.5),
            0.032, "chrome", 16)
        # niche: tiled box-out on a side wall with a recessed, LED-lit shelf
        nw, na = sh["niche_wall"], sh["niche_at"]
        dep, half = 0.10, 0.3
        zt = z + (L.ceil - BATH_DROP - L.z) - 0.003
        zn0, zn1 = z + 1.0, z + 1.38
        if nw in ("W", "E"):
            xw = x0 if nw == "W" else x1
            s = 1 if nw == "W" else -1
            xi = xw + s * dep
            lo, hi = na - half, na + half
            for zlo, zhi in ((z + 0.004, zn0), (zn1, zt)):
                tile.box(min(xw, xi), lo, zlo, max(xw, xi), hi, zhi, "tile_bath_wall")
            tile.box(min(xw, xi), lo, zn0, max(xw, xi), lo + 0.06, zn1, "tile_bath_wall")
            tile.box(min(xw, xi), hi - 0.06, zn0, max(xw, xi), hi, zn1, "tile_bath_wall")
            tile.box(min(xw, xi), lo + 0.06, zn0, max(xw, xi), hi - 0.06, zn0 + 0.02, "stone_dark_tile")
            tile.box(min(xw, xw + s * 0.004), lo + 0.06, zn0, max(xw, xw + s * 0.004), hi - 0.06, zn1, "stone_dark_tile")
            niche_led.box(min(xw, xi - s * 0.02), lo + 0.06, zn1 - 0.008, max(xw, xi - s * 0.02), hi - 0.06, zn1,
                          "led_warm")
            lp = (xw + s * 0.05, na, zn1 - 0.02)
        else:
            yw = y0 if nw == "S" else y1
            s = 1 if nw == "S" else -1
            yi = yw + s * dep
            lo, hi = na - half, na + half
            for zlo, zhi in ((z + 0.004, zn0), (zn1, zt)):
                tile.box(lo, min(yw, yi), zlo, hi, max(yw, yi), zhi, "tile_bath_wall")
            tile.box(lo, min(yw, yi), zn0, lo + 0.06, max(yw, yi), zn1, "tile_bath_wall")
            tile.box(hi - 0.06, min(yw, yi), zn0, hi, max(yw, yi), zn1, "tile_bath_wall")
            tile.box(lo + 0.06, min(yw, yi), zn0, hi - 0.06, max(yw, yi), zn0 + 0.02, "stone_dark_tile")
            tile.box(lo + 0.06, min(yw, yw + s * 0.004), zn0, hi - 0.06, max(yw, yw + s * 0.004), zn1, "stone_dark_tile")
            niche_led.box(lo + 0.06, min(yw, yi - s * 0.02), zn1 - 0.008, hi - 0.06, max(yw, yi - s * 0.02), zn1,
                          "led_warm")
            lp = (na, yw + s * 0.05, zn1 - 0.02)
        light(colls["lights"], f"Shower niche - {key} - {na:.1f}", "AREA", lp, 1.5, aim((0, 0, -1)), size=0.4,
              size_y=0.05)
    glass.finish("Shower glass", colls["bath"])
    prof.finish("Shower glass profiles and handles", colls["bath"])
    fit.finish("Shower fittings (rain shower, mixer, hand shower, drain)", colls["bath"])
    tile.finish("Shower floors and niches", colls["bath"])
    niche_led.finish("Shower niche LED", colls["bath"])


# =============================================================== feature: pebble court, track lights
def pebble_court(colls):
    g = C.g
    MB, sbox = g["MB"], g["sbox"]
    key = PEBBLE_COURT["level"]
    z = C.levels[key].z
    x0, y0, x1, y1 = PEBBLE_COURT["rect"]
    outer = sbox(x0, y0, x1, y1)
    kerb_in = outer.buffer(-0.04, join_style=2)
    mb, led = MB(), MB()
    mb.prism(outer.difference(kerb_in), z, z + 0.022, "marble_floor")
    led.prism(kerb_in.difference(kerb_in.buffer(-0.012, join_style=2)), z, z + 0.014, "led_warm")
    mb.prism(kerb_in, z, z + 0.002, "stone_dark_tile")
    mb.finish("Pebble court - kerb", colls["feature"])
    led.finish("Pebble court - LED edge", colls["feature"])
    # pebbles: one mesh of flattened icospheres
    rnd = random.Random(55)
    bm = bmesh.new()
    bx0, by0, bx1, by1 = kerb_in.buffer(-0.02).bounds
    step = 0.034
    y = by0
    row = 0
    while y <= by1:
        x = bx0 + (step / 2 if row % 2 else 0)
        while x <= bx1:
            r = rnd.uniform(0.016, 0.026)
            m = (Matrix.Translation((x + rnd.uniform(-0.008, 0.008), y + rnd.uniform(-0.008, 0.008),
                                     z + 0.006 + r * 0.45 + rnd.uniform(0, 0.006)))
                 @ Matrix.Rotation(rnd.uniform(0, 6.28), 4, "Z") @ Matrix.Rotation(rnd.uniform(-0.3, 0.3), 4, "X")
                 @ Matrix.Diagonal((r * rnd.uniform(1.0, 1.4), r, r * 0.6, 1)))
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0, matrix=m)
            x += step * rnd.uniform(0.9, 1.1)
        y += step * 0.87
        row += 1
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new("Pebble court - pebbles")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(g["MAT"].get("pebbles_white"))
    ob = bpy.data.objects.new("Pebble court - pebbles", me)
    colls["feature"].objects.link(ob)
    # glowing spheres (brochure p.32/33) with a warm lamp inside each
    for (cx, cy, r) in ((x0 + 0.42, y0 + 0.42, 0.2), (x0 + 0.3, y0 + 0.82, 0.14)):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=r,
                                  matrix=Matrix.Translation((cx, cy, z + 0.02 + r * 0.92)))
        for f in bm.faces:
            f.smooth = True
        me = bpy.data.meshes.new("Pebble court - glow sphere")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(g["MAT"].get("det_sphere_glow"))
        ob = bpy.data.objects.new("Pebble court - glow sphere", me)
        ob.visible_shadow = False
        colls["feature"].objects.link(ob)
        light(colls["lights"], "Pebble court - sphere lamp", "POINT", (cx, cy, z + 0.02 + r * 0.92), 12 * r / 0.2,
              size=r * 0.6, color=(1.0, 0.8, 0.6))


def track_lights(colls):
    MB = C.g["MB"]
    mb = MB()
    for t in TRACKS:
        L = C.levels[t["level"]]
        zc = L.ceil - DROP
        (ax_, ay_), (bx_, by_) = t["from"], t["to"]
        mb.box(min(ax_, bx_) - 0.017, min(ay_, by_) - 0.017, zc - 0.035, max(ax_, bx_) + 0.017,
               max(ay_, by_) + 0.017, zc, "black_metal")
        for k in range(t["heads"]):
            f = (k + 0.5) / t["heads"]
            px, py = ax_ + (bx_ - ax_) * f, ay_ + (by_ - ay_) * f
            tgt = Vector((t["aim_x"], py, L.z + 1.3))
            p = Vector((px, py, zc - 0.07))
            d = (tgt - p).normalized()
            cyl(mb, (px, py, zc - 0.035), (px, py, zc - 0.06), 0.008, "black_metal", 8)
            cyl(mb, p - d * 0.05, p + d * 0.07, 0.032, "black_metal", 20)
            disc_c = p + d * 0.0705
            cyl(mb, disc_c, disc_c + d * 0.001, 0.024, "det_downlight_lens", 16)
            light(colls["lights"], "Track spot - living", "SPOT", (p + d * 0.08)[:], 9.0, aim(d), size=0.02,
                  spot=math.radians(32), blend=0.5)
    mb.finish("Track lights - living", colls["fittings"])


# =============================================================== double-height cut-out
def void_details(colls):
    g = C.g
    MB = g["MB"]
    z = C.g["FLOOR_Z"]["second"]
    mb = MB()
    for v in g["HOUSE"]["voids"]:
        x0, y0, x1, y1 = v["rect"]
        # steel angle frame round the walk-on glass + cross bearers every ~0.8 m
        w = 0.05
        for bx in ((x0, y0, x1, y0 + w), (x0, y1 - w, x1, y1), (x0, y0, x0 + w, y1), (x1 - w, y0, x1, y1)):
            mb.box(bx[0], bx[1], z - 0.16, bx[2], bx[3], z - 0.05, "black_metal")
        n = max(1, round((y1 - y0) / 0.8))
        for k in range(1, n):
            yy = y0 + (y1 - y0) * k / n
            mb.box(x0, yy - 0.02, z - 0.16, x1, yy + 0.02, z - 0.05, "black_metal")
    mb.finish("Cut-out - walk-on glass steel frame", colls["void"])


# =============================================================== entry point
def build(coll, g):
    C.g, C.coll = g, coll
    C.Point = g["Point"]
    C.levels = {k: g["LevelData"](k) for k in g["LEVEL_KEYS"]}
    C.tracks = {}
    for t in TRACKS:  # keep downlights clear of the track runs
        ln = g["LineString"]([tuple(t["from"]), tuple(t["to"])]).buffer(0.3)
        C.tracks[t["level"]] = ln.union(C.tracks[t["level"]]) if t["level"] in C.tracks else ln
    register_materials(g["MAT"])
    new = g["new_coll"]
    colls = {k: new(n, coll) for k, n in (("ceil", "False ceilings and coves"), ("fittings", "Light fittings"),
                                          ("lights", "Architectural lights"), ("skirt", "Skirting and sills"),
                                          ("doors", "Doors"), ("lift", "Lift"), ("stair", "Stair details"),
                                          ("bath", "Shower cubicles"), ("feature", "Pebble court"),
                                          ("void", "Double-height cut-out"))}
    fix_shell()
    for key in g["LEVEL_KEYS"]:
        L = C.levels[key]
        false_ceilings(L, colls)
        skirting(L, colls["skirt"])
        doors(L, colls)
    stair_details(colls)
    showers(colls)
    pebble_court(colls)
    track_lights(colls)
    void_details(colls)
    n_lights = len(colls["lights"].objects)
    watts = sum(o.data.energy for o in colls["lights"].objects)
    print(f"ARCH DETAILS: {sum(len(c.objects) for c in colls.values())} objects, {n_lights} lights, {watts:.0f} W, "
          f"{getattr(C, 'n_downlights', 0)} downlight fittings")
