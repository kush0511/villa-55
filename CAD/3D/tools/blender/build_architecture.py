"""
Build architecture.blend from source/house.json + source/design.json.

    blender -b -P tools/blender/build_architecture.py

architecture.blend is fully regenerated on every run: do not edit it by hand.
Interior design lives in interior.blend, which links this file, so it survives rebuilds.
"""
import bpy
import bmesh
import json
import math
import os
import pathlib
import random
import sys
from mathutils import Vector, Quaternion

HERE = pathlib.Path(__file__).resolve().parent
ROOT3D = HERE.parent.parent
sys.path.insert(0, str(HERE / ("_pylib" if sys.platform == "win32" else "_pylib_" + sys.platform)))
sys.path.insert(0, str(HERE))
import materials as MAT  # noqa: E402
from shapely.geometry import Point, Polygon, LineString, box as sbox  # noqa: E402
from shapely.geometry.polygon import orient  # noqa: E402
from shapely.ops import unary_union  # noqa: E402
import shapely  # noqa: E402

HOUSE = json.loads((ROOT3D / "source" / "house.json").read_text())
DESIGN = json.loads((ROOT3D / "source" / "design.json").read_text())
OUT = ROOT3D / "architecture.blend"
H = HOUSE["heights"]
LEVEL_KEYS = ["ground", "first", "second"]
LV = HOUSE["levels"]
FLOOR_Z = {k: LV[k]["floor_z"] for k in LEVEL_KEYS}
ROOF_Z = 9.51
NEXT_Z = {"ground": FLOOR_Z["first"], "first": FLOOR_Z["second"], "second": ROOF_Z}
SLAB = H["slab"]
FIN = 0.02  # floor finish thickness on top of the structural slab


# =============================================================== mesh building
class MB:
    """collects faces with per-face materials; UVs are world metres"""

    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.mats = []

    def mat_index(self, name):
        if name not in self.mats:
            self.mats.append(name)
        return self.mats.index(name)

    def face(self, pts, mat):
        vs = [self.bm.verts.new(p) for p in pts]
        try:
            f = self.bm.faces.new(vs)
        except ValueError:
            return None
        f.material_index = self.mat_index(mat)
        f.normal_update()
        n = f.normal
        for loop in f.loops:
            x, y, z = loop.vert.co
            if abs(n.z) > 0.7:
                loop[self.uv].uv = (x, y)
            elif abs(n.x) > abs(n.y):
                loop[self.uv].uv = (y, z)
            else:
                loop[self.uv].uv = (x, z)
        return f

    def box(self, x0, y0, z0, x1, y1, z1, mat, side_mat=None):
        """axis-aligned box; side_mat(center, normal) -> material for vertical faces"""
        if x1 - x0 < 1e-4 or y1 - y0 < 1e-4 or z1 - z0 < 1e-4:
            return
        sm = side_mat or (lambda c, n: mat)
        X = (x0, x1); Y = (y0, y1); Z = (z0, z1)
        cz = (z0 + z1) / 2
        self.face([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], mat)
        self.face([(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)], mat)
        self.face([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], sm(((x0 + x1) / 2, y0, cz), (0, -1)))
        self.face([(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], sm(((x0 + x1) / 2, y1, cz), (0, 1)))
        self.face([(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], sm((x0, (y0 + y1) / 2, cz), (-1, 0)))
        self.face([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], sm((x1, (y0 + y1) / 2, cz), (1, 0)))

    def prism(self, poly, z0, z1, top, bottom=None, side=None, caps=True):
        """extrude a shapely polygon (holes allowed)"""
        bottom = bottom or top
        side_fn = side if callable(side) else (lambda c, n: side or top)
        for g in getattr(poly, "geoms", [poly]):
            if g.is_empty or g.area < 1e-5 or g.geom_type != "Polygon":
                continue
            g = orient(g, 1.0)
            if caps:
                tris = shapely.constrained_delaunay_triangles(g)
                for t in tris.geoms:
                    c = list(t.exterior.coords)[:3]
                    area = (c[1][0] - c[0][0]) * (c[2][1] - c[0][1]) - (c[2][0] - c[0][0]) * (c[1][1] - c[0][1])
                    if abs(area) < 1e-10:
                        continue
                    if area < 0:
                        c = c[::-1]
                    if z1 is not None:
                        self.face([(x, y, z1) for x, y in c], top)
                    if z0 is not None and bottom != "none":
                        self.face([(x, y, z0) for x, y in c[::-1]], bottom)
            if z0 is None or z1 is None or z1 - z0 < 1e-5:
                continue
            for ring in [g.exterior, *g.interiors]:
                cs = list(ring.coords)
                for (ax, ay), (bx, by) in zip(cs, cs[1:]):
                    dx, dy = bx - ax, by - ay
                    ln = math.hypot(dx, dy)
                    if ln < 1e-5:
                        continue
                    n = (dy / ln, -dx / ln)
                    m = side_fn(((ax + bx) / 2, (ay + by) / 2, (z0 + z1) / 2), n)
                    self.face([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)], m)

    def flat(self, poly, z, mat, down=False):
        for g in getattr(poly, "geoms", [poly]):
            if g.is_empty or g.area < 1e-5 or g.geom_type != "Polygon":
                continue
            for t in shapely.constrained_delaunay_triangles(orient(g, 1.0)).geoms:
                c = list(t.exterior.coords)[:3]
                area = (c[1][0] - c[0][0]) * (c[2][1] - c[0][1]) - (c[2][0] - c[0][0]) * (c[1][1] - c[0][1])
                if abs(area) < 1e-10:
                    continue
                if (area < 0) != down:
                    c = c[::-1]
                self.face([(x, y, z) for x, y in c], mat)

    def finish(self, name, coll, props=None):
        if not self.bm.faces:
            self.bm.free()
            return None
        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=1e-5)
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(MAT.get(m))
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        for k, v in (props or {}).items():
            ob[k] = v
        return ob


def box_minus(b, cuts):
    """axis-aligned box minus boxes -> list of boxes (grid split + greedy merge)"""
    x0, y0, z0, x1, y1, z1 = b
    cuts = [c for c in cuts if c[0] < x1 and c[3] > x0 and c[1] < y1 and c[4] > y0 and c[2] < z1 and c[5] > z0]
    if not cuts:
        return [b]
    def coords(i, lo, hi):
        s = {lo, hi}
        for c in cuts:
            for v in (c[i], c[i + 3]):
                if lo < v < hi:
                    s.add(v)
        return sorted(s)
    xs, ys, zs = coords(0, x0, x1), coords(1, y0, y1), coords(2, z0, z1)
    keep = {}
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            for k in range(len(zs) - 1):
                cx, cy, cz = (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2, (zs[k] + zs[k + 1]) / 2
                if not any(c[0] < cx < c[3] and c[1] < cy < c[4] and c[2] < cz < c[5] for c in cuts):
                    keep[(i, j, k)] = True
    out = []
    used = set()
    for (i, j, k) in sorted(keep):
        if (i, j, k) in used:
            continue
        i2 = i
        while (i2 + 1, j, k) in keep and (i2 + 1, j, k) not in used:
            i2 += 1
        j2 = j
        while all((a, j2 + 1, k) in keep and (a, j2 + 1, k) not in used for a in range(i, i2 + 1)):
            j2 += 1
        k2 = k
        while all((a, bb, k2 + 1) in keep and (a, bb, k2 + 1) not in used
                  for a in range(i, i2 + 1) for bb in range(j, j2 + 1)):
            k2 += 1
        for a in range(i, i2 + 1):
            for bb in range(j, j2 + 1):
                for cc in range(k, k2 + 1):
                    used.add((a, bb, cc))
        out.append((xs[i], ys[j], zs[k], xs[i2 + 1], ys[j2 + 1], zs[k2 + 1]))
    return out


# =============================================================== collections
def new_coll(name, parent=None):
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


def matches(name, keys):
    return any(k == "*" or k.lower() in name.lower() for k in keys)


def facing(n):
    nx, ny = n
    if abs(nx) > abs(ny):
        return "E" if nx > 0 else "W"
    return "N" if ny > 0 else "S"


# =============================================================== per level analysis
class LevelData:
    def __init__(self, key):
        d = LV[key]
        self.key, self.d = key, d
        self.z = FLOOR_Z[key]
        self.ceil = NEXT_Z[key] - SLAB
        self.plate = unary_union([Polygon(p) for p in d["floor_outline"]]).buffer(0)
        rects = [tuple(r) for r in d["walls"]]
        wall_u = unary_union([sbox(*r) for r in rects])
        if key == "ground":  # compound walls: rectangles away from the house
            near = self.plate.buffer(0.05)
            self.compound = [r for r in rects if not sbox(*r).intersects(near)]
            rects = [r for r in rects if sbox(*r).intersects(near)]
        else:
            self.compound = []
        self.rects = rects
        self.walls = unary_union([sbox(*r) for r in rects])
        self.rooms = d["rooms"]
        regions = self.plate.difference(self.walls)
        self.regions = []
        for g in getattr(regions, "geoms", [regions]):
            if g.area < 0.05:
                continue
            names = [r["name"] for r in self.rooms if g.contains(Point(r["at"]))]
            self.regions.append({"poly": g, "names": names})
        out_keys = DESIGN["outdoor_rooms"]
        if key == "second":
            # the open terrace shares one floor area with the lounge: split it off at the roof line
            s2 = HOUSE["second_floor"]
            ter = unary_union([sbox(*s2["terrace"]["outer"]),  # open terrace and the unroofed side passage
                               sbox(s2["roofed_until_x"], s2["roofed_until_y"], 99, s2.get("open_side_until_y", 99))])
            split = []
            for r in self.regions:
                for part, outdoor in ((r["poly"].intersection(ter), True), (r["poly"].difference(ter), False)):
                    for g in getattr(part, "geoms", [part]):
                        if g.geom_type != "Polygon" or g.area < 0.05:
                            continue
                        names = [n for n in r["names"] if matches(n, out_keys) == outdoor and g.buffer(0.01).contains(
                            Point(next(x["at"] for x in self.rooms if x["name"] == n)))]
                        if outdoor and not names:
                            names = [n for n in r["names"] if matches(n, out_keys)]
                        split.append({"poly": g, "names": names})
            self.regions = split
            self.open_air = ter
        self.outdoor = unary_union([r["poly"] for r in self.regions if r["names"] and
                                    all(matches(n, out_keys) for n in r["names"])] or [Polygon()])
        if key == "second":
            self.outdoor = self.outdoor.union(self.open_air.intersection(self.plate))
        if key == "ground":
            for z in HOUSE["site_level_zones"]:
                self.outdoor = self.outdoor.union(sbox(*z["rect"]).intersection(self.plate))

    def region_at(self, x, y):
        p = Point(x, y)
        for r in self.regions:
            if r["poly"].buffer(0.02).contains(p):
                return r
        return None

    def wall_side_material(self, c, n):
        qx, qy = c[0] + n[0] * 0.06, c[1] + n[1] * 0.06
        q = Point(qx, qy)
        inside = self.plate.contains(q) and not self.outdoor.contains(q)
        if inside:
            r = self.region_at(qx, qy)
            for rule in DESIGN["wall_finish_rules"]:
                if rule.get("side") == "interior" and rule["level"] in ("any", self.key) and r \
                        and any(matches(nm, rule.get("rooms", [])) for nm in r["names"]):
                    return rule["material"]
            return DESIGN["interior_default"]
        f = facing(n)
        for rule in DESIGN["wall_finish_rules"]:
            if rule.get("side") != "exterior" or rule["level"] not in ("any", self.key):
                continue
            x0, y0, x1, y1 = rule["region"]
            if x0 <= c[0] <= x1 and y0 <= c[1] <= y1 and f in rule.get("facing", ["N", "S", "E", "W"]):
                return rule["material"]
        return DESIGN["exterior_default"]


def floor_material(names):
    for rule in DESIGN["floor_finishes"]:
        if any(matches(n, rule["rooms"]) for n in names) or (not names and "*" in rule["rooms"]):
            return rule["material"]
    return "marble_floor"


# =============================================================== builders
def stair_cells():
    return [Polygon(c) for c in HOUSE["stair"]["treads"]]


def holes_for(key):
    """openings in the slab under level `key`"""
    hs = []
    if key in ("first", "second"):
        hs.append(Polygon(HOUSE["stair"]["slab_hole"]))
        for v in HOUSE["voids"]:
            if key in v["through_levels"]:
                hs.append(sbox(*v["rect"]))
    return unary_union(hs) if hs else Polygon()


def build_level(L, coll):
    key, z, ceil = L.key, L.z, L.ceil
    base = 0.0 if key == "ground" else z - FIN
    holes = holes_for(key)
    if key == "second":  # walk-on glass covers the void at this level
        holes = Polygon(HOUSE["stair"]["slab_hole"])

    # ---------------- walls with openings cut out
    cuts = []
    for o in L.d["openings"]:
        x0, y0, x1, y1 = o["rect"]
        zs = z + o["sill"]
        zh = ceil + 0.01 if o["head"] is None else z + o["head"]
        if o["axis"] == "x":
            cuts.append((x0, y0 - 0.02, zs, x1, y1 + 0.02, zh))
        else:
            cuts.append((x0 - 0.02, y0, zs, x1 + 0.02, y1, zh))
    stair_here = key in HOUSE["stair"]["from_levels"]
    soffits = []
    if stair_here:
        rise = (NEXT_Z[key] - z) / HOUSE["stair"]["risers"]
        for n, cell in enumerate(stair_cells(), start=1):
            soffits.append((cell, z + n * rise - HOUSE["stair"]["tread_thickness"]))
        foot = unary_union([c for c, _ in soffits])
    mb = MB()
    for r in L.rects:
        rb = sbox(*r)
        if stair_here and rb.intersects(foot) and rb.intersection(foot).area > 1e-4:
            # walls under the stair stop at the stair soffit (powder room / store under the stair)
            for cell, zc in soffits:
                part = rb.intersection(cell)
                if part.area > 1e-5:
                    mb.prism(part, base, zc, "paint_warm_white", side=L.wall_side_material)
            rest = rb.difference(foot)
            for g in getattr(rest, "geoms", [rest]):
                if g.area > 1e-5:
                    for bx in box_minus((*g.bounds[:2], base, *g.bounds[2:], ceil), cuts):
                        mb.box(*bx, "paint_warm_white", L.wall_side_material)
            continue
        for bx in box_minus((r[0], r[1], base, r[2], r[3], ceil), cuts):
            mb.box(*bx, "paint_warm_white", L.wall_side_material)
    mb.finish(f"{L.d['name']} - walls", coll, {"level": key})

    if L.compound:
        mb = MB()
        for r in L.compound:
            mb.box(r[0], r[1], 0, r[2], r[3], H["compound_wall"], "render_white")
        mb.finish("Site - compound walls", coll)

    # ---------------- structural slab / plinth
    mb = MB()
    if key == "ground":
        plinth = L.plate.difference(L.outdoor.intersection(sbox(*HOUSE["site_level_zones"][0]["rect"])))
        mb.prism(plinth, 0.0, z - FIN, "concrete", side="render_white")
    else:
        mb.prism(L.plate.difference(holes), z - SLAB, z - FIN, "concrete", bottom="ceiling_white",
                 side=DESIGN["exterior_default"])
    mb.finish(f"{L.d['name']} - slab", coll, {"level": key})

    # ---------------- floor finishes and ceilings, one object per room (for interior design)
    for i, r in enumerate(L.regions):
        name = " + ".join(r["names"]) if r["names"] else f"area {i + 1}"
        poly = r["poly"].difference(holes)
        low = key == "ground" and r["poly"].intersection(L.outdoor).area > 0.5 * r["poly"].area \
            and r["poly"].intersects(sbox(*HOUSE["site_level_zones"][0]["rect"]))
        fz = 0.0 if low else z
        mb = MB()
        mb.prism(poly, fz - FIN, fz, floor_material(r["names"]), bottom="none")
        mb.finish(f"Floor - {L.d['name']} - {name}", coll, {"level": key, "room": name, "kind": "floor"})
        outdoor = r["poly"].intersection(L.outdoor).area > 0.5 * r["poly"].area
        roofed = not (key == "second" and outdoor)
        if not outdoor or (key == "ground"):
            mb = MB()
            mb.flat(poly if key != "ground" else r["poly"], ceil - 0.002, DESIGN["ceiling_default"], down=True)
            if roofed:
                mb.finish(f"Ceiling - {L.d['name']} - {name}", coll, {"level": key, "room": name, "kind": "ceiling"})
            else:
                mb.bm.free()

    # ---------------- doors and windows
    build_openings(L, coll)


def build_openings(L, coll):
    z, ceil = L.z, L.ceil
    frames, glass, doors = MB(), MB(), MB()
    for o in L.d["openings"]:
        x0, y0, x1, y1 = o["rect"]
        zs = z + o["sill"]
        zh = ceil if o["head"] is None else z + o["head"]
        ax = o["axis"]
        a0, a1 = (x0, x1) if ax == "x" else (y0, y1)
        t0, t1 = (y0, y1) if ax == "x" else (x0, x1)
        tc = (t0 + t1) / 2

        def B(a_lo, a_hi, t_lo, t_hi, z_lo, z_hi, mb, mat):
            if ax == "x":
                mb.box(a_lo, t_lo, z_lo, a_hi, t_hi, z_hi, mat)
            else:
                mb.box(t_lo, a_lo, z_lo, t_hi, a_hi, z_hi, mat)

        kind = o["kind"]
        if kind in ("window", "glass"):
            fw, fd = 0.05, 0.09
            al = "aluminium_dark"
            B(a0, a1, tc - fd / 2, tc + fd / 2, zs, zs + fw, frames, al)
            B(a0, a1, tc - fd / 2, tc + fd / 2, zh - fw, zh, frames, al)
            B(a0, a0 + fw, tc - fd / 2, tc + fd / 2, zs, zh, frames, al)
            B(a1 - fw, a1, tc - fd / 2, tc + fd / 2, zs, zh, frames, al)
            span = a1 - a0 - 2 * fw
            n = max(2, round(span / (1.3 if kind == "glass" else 0.9)))
            pw = span / n
            for i in range(n):
                lo = a0 + fw + i * pw - (0.02 if i else 0)
                hi = a0 + fw + (i + 1) * pw + (0.02 if i < n - 1 else 0)
                off = 0.022 if i % 2 else -0.022
                sw = 0.035
                B(lo, lo + sw, tc + off - 0.015, tc + off + 0.015, zs + fw, zh - fw, frames, al)
                B(hi - sw, hi, tc + off - 0.015, tc + off + 0.015, zs + fw, zh - fw, frames, al)
                B(lo, hi, tc + off - 0.015, tc + off + 0.015, zs + fw, zs + fw + sw, frames, al)
                B(lo, hi, tc + off - 0.015, tc + off + 0.015, zh - fw - sw, zh - fw, frames, al)
                B(lo + sw, hi - sw, tc + off - 0.004, tc + off + 0.004, zs + fw + sw, zh - fw - sw, glass, "glass")
        elif kind in ("door", "main_door"):
            wood = "teak" if kind == "main_door" else "door_veneer"
            jw = 0.04
            B(a0, a0 + jw, t0, t1, zs, zh, frames, wood)
            B(a1 - jw, a1, t0, t1, zs, zh, frames, wood)
            B(a0, a1, t0, t1, zh - jw, zh, frames, wood)
            leaf_w = a1 - a0 - 2 * jw
            # open 90 degrees, hinged at a0, into whichever side is free
            for side in ((1, t1), (-1, t0)):
                s, tf = side
                fp = (sbox(a0 + jw, min(tf, tf + s * leaf_w), a0 + jw + 0.045, max(tf, tf + s * leaf_w)) if ax == "x"
                      else sbox(min(tf, tf + s * leaf_w), a0 + jw, max(tf, tf + s * leaf_w), a0 + jw + 0.045))
                inside = L.plate.contains(fp.centroid) and not L.outdoor.contains(fp.centroid)
                if not fp.buffer(-0.005).intersects(L.walls) and (inside or kind != "main_door"):
                    break
            lo_t, hi_t = sorted((tf, tf + s * leaf_w))
            B(a0 + jw, a0 + jw + 0.045, lo_t, hi_t, zs + 0.01, zh - jw - 0.003, doors, wood)
    frames.finish(f"{L.d['name']} - window and door frames", coll, {"level": L.key})
    glass.finish(f"{L.d['name']} - glass", coll, {"level": L.key})
    doors.finish(f"{L.d['name']} - door leaves", coll, {"level": L.key})


def build_stair(coll):
    st = HOUSE["stair"]
    cells = stair_cells()
    for key in st["from_levels"]:
        z0 = FLOOR_Z[key]
        rise = (NEXT_Z[key] - z0) / st["risers"]
        mb = MB()
        for n, cell in enumerate(cells, start=1):
            top = z0 + n * rise
            mb.prism(cell, top - st["tread_thickness"], top, "marble_floor", bottom="ceiling_white",
                     side="marble_floor")
        # spine wall between the flights, stepping up with the upper flight + rail height
        sx0, sy0, sx1, sy1 = st["spine"]
        for n, cell in enumerate(cells, start=1):
            bx0, by0, bx1, by1 = cell.bounds
            if n >= 12 and by0 < sy1 + 0.05 and bx1 > sx0:
                top = z0 + n * rise + st["rail_height"]
                mb.box(max(bx0, sx0), sy0, z0 - FIN, min(bx1, sx1), sy1, top, "paint_warm_white")
        mb.finish(f"Stair - {LV[key]['name']} up", coll, {"level": key})
    # glass rail on the second floor where the floor meets the stair well
    hole = Polygon(st["slab_hole"])
    sf = LevelData("second")
    edge = hole.exterior.difference(sf.walls.buffer(0.03))
    arrival = cells[-1]
    edge = edge.difference(sbox(arrival.bounds[2] - 0.02, arrival.bounds[1] - 0.02,
                                arrival.bounds[2] + 0.4, arrival.bounds[3] + 0.6))
    edge = edge.difference(sbox(*st["spine"]).buffer(0.03))
    glass_rail(edge, FLOOR_Z["second"], 1.0, coll, "Stair - second floor glass rail")


def glass_rail(lines, z, h, coll, name):
    mb, fr = MB(), MB()
    for ln in getattr(lines, "geoms", [lines]):
        if ln.is_empty or ln.length < 0.2:
            continue
        cs = list(ln.coords)
        for (ax, ay), (bx, by) in zip(cs, cs[1:]):
            seg = LineString([(ax, ay), (bx, by)])
            if seg.length < 0.05:
                continue
            g = seg.buffer(0.006, cap_style=2)
            mb.prism(g, z, z + h, "glass")
            fr.prism(seg.buffer(0.025, cap_style=2), z, z + 0.08, "aluminium_dark")
    mb.finish(name, coll)
    fr.finish(name + " shoe", coll)


def build_roof(coll):
    sf = LevelData("second")
    s2 = HOUSE["second_floor"]
    cover = unary_union([sbox(-1, s2["roofed_until_y"], s2["roofed_until_x"], 99),
                         sbox(s2["roofed_until_x"] - 0.2, s2.get("open_side_until_y", 99), 99, 99)])
    roof = unary_union([sf.plate.intersection(cover), sf.walls.intersection(sbox(-1, s2["roofed_until_y"] - 0.3, 99, 99))])
    roof = unary_union([Polygon(g.exterior) for g in getattr(roof, "geoms", [roof]) if g.area > 1])
    mb = MB()
    mb.prism(roof, ROOF_Z - SLAB, ROOF_Z, "concrete", bottom="ceiling_white", side=DESIGN["exterior_default"])
    ring = roof.difference(roof.buffer(-0.115, join_style=2))
    mb.prism(ring, ROOF_Z, ROOF_Z + H["roof_parapet"], DESIGN["exterior_default"])
    mb.finish("Roof - slab and parapet", coll)
    # second floor terrace
    t = s2["terrace"]
    outer, inner, free = sbox(*t["outer"]), sbox(*t["inner"]), sbox(*t["planting_free"])
    z = FLOOR_Z["second"]
    mb = MB()
    mb.prism(outer.difference(inner), z, z + H["terrace_parapet"], DESIGN["terrace"]["parapet_material"])
    mb.finish("Second floor - terrace parapet", coll)
    planter(inner.difference(free), z, H["planter"], DESIGN["terrace"]["planter_plant"], coll, "Terrace planters",
            opts=DESIGN["terrace"].get("planting"))
    # walk-on glass over the double-height cut-out
    mb = MB()
    for v in HOUSE["voids"]:
        mb.prism(sbox(*v["rect"]), z - 0.05, z, "glass")
    mb.finish("Second floor - walk-on glass skylight", coll)


# =============================================================== landscape: real plants, instanced
# Poly Haven CC0 plant models (assets/models/plants, downloaded by tools/fetch_assets.py) are LINKED, never
# copied, and placed with one geometry-nodes instancer per planting: a cloud of points carrying the position,
# rotation, scale and which piece of the model to use. Clipped hedges and topiary are thousands of small leaf
# sprays laid over a dark core; creepers are strands of leaves hanging over planter lips. If the models have not
# been downloaded, the old noise-displaced blobs are used instead, so the build never fails.
LAND = DESIGN.get("landscape", {})
CLIP = {"spacing": 0.04, "size": [0.32, 0.5], **LAND.get("clipped_leaves", {})}  # leaf-spray spacing (m), scale


def _mat_hedge_core(b):
    """the shaded inside of a clipped hedge, seen through the gaps between leaf sprays"""
    return MAT.principled(b, (0.008, 0.022, 0.006), 0.9)


def _mat_glass_neighbour(b):
    """neighbours' windows: reflective glass in front of drawn sheers (their rooms are empty shells)"""
    return MAT.principled(b, (0.42, 0.41, 0.38), 0.55, coat=1.0)


def _mat_road_paint(b):
    co = MAT.uv(b)
    col = MAT.ramp(b, MAT.noise(b, co, 8.0, 4), [(0.3, (0.48, 0.48, 0.46)), (0.7, (0.62, 0.62, 0.6))])
    return MAT.principled(b, col, 0.75)


def _mat_bollard_glow(b):
    e = b.n("ShaderNodeEmission", Strength=3.0)
    b.set(e, "Color", (1.0, 0.78, 0.5, 1))
    return e.outputs[0]


def _mat_villa_numerals(b):
    return MAT.principled(b, (0.75, 0.74, 0.72), 0.3, metal=0.9)


for _n, _f in (("hedge_core", _mat_hedge_core), ("glass_neighbour", _mat_glass_neighbour),
               ("road_paint", _mat_road_paint), ("bollard_glow", _mat_bollard_glow),
               ("villa_numerals", _mat_villa_numerals)):
    MAT.register(_n, _f)


_LINKED = {}


def link_coll(asset, cname):
    """a collection from a Poly Haven model .blend in assets/models/*/<asset>/, linked; None if missing"""
    key = asset + "/" + cname
    if key in _LINKED:
        return _LINKED[key]
    hits = sorted((ROOT3D / "assets" / "models").glob(f"*/{asset}/*.blend"))
    c = None
    if hits:
        if not bpy.data.filepath:  # save once first, so library paths are stored relative to architecture.blend
            bpy.ops.wm.save_as_mainfile(filepath=str(OUT))
        with bpy.data.libraries.load(str(hits[0]), link=True, relative=True) as (src, dst):
            dst.collections = [n for n in src.collections if n == cname]
        c = dst.collections[0] if dst.collections else None
    if c is None:
        print(f"  ! model {key} not found: run  python tools/fetch_assets.py models")
    _LINKED[key] = c
    return c


def plant_coll(role):
    """(collection, scale) for a planting role in design.json landscape.assets"""
    spec = LAND.get("assets", {}).get(role)
    if not spec:
        return None, 1.0
    return link_coll(spec[0], spec[1]), (spec[2] if len(spec) > 2 else 1.0)


def scatter_group(src):
    """geometry nodes: put one piece of collection `src` on every point (point attributes pick, rot, scl)"""
    gname = "Plant scatter - " + src.name
    ng = bpy.data.node_groups.get(gname)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(gname, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, Lk = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    ci = N.new("GeometryNodeCollectionInfo")
    ci.transform_space = "ORIGINAL"
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    io = N.new("GeometryNodeInstanceOnPoints")
    io.inputs["Pick Instance"].default_value = True

    def attr(name, kind):
        a = N.new("GeometryNodeInputNamedAttribute")
        a.data_type = kind
        a.inputs["Name"].default_value = name
        return a.outputs["Attribute"]
    e2r = N.new("FunctionNodeEulerToRotation")
    Lk.new(gi.outputs[0], io.inputs["Points"])
    ci.inputs["Collection"].default_value = src
    Lk.new(ci.outputs[0], io.inputs["Instance"])
    Lk.new(attr("pick", "INT"), io.inputs["Instance Index"])
    Lk.new(attr("rot", "FLOAT_VECTOR"), e2r.inputs[0])
    Lk.new(e2r.outputs[0], io.inputs["Rotation"])
    Lk.new(attr("scl", "FLOAT_VECTOR"), io.inputs["Scale"])
    Lk.new(io.outputs[0], go.inputs[0])
    return ng


def neighbour_coll():
    """the collection the neighbouring villas are instances of (filled by build_neighbours)"""
    return bpy.data.collections.get("Neighbour villa (instanced)") or \
        bpy.data.collections.new("Neighbour villa (instanced)")


def scatter(name, coll, role, pts, lod=True):
    """pts: (x, y, z, rx, ry, rz, sx, sy, sz, pick) -> one instancer object (or None).
    Also makes a light twin (a fifth of the points, bigger pieces) that the neighbouring villas use."""
    if not pts:
        return None
    src, k = plant_coll(role)
    if src is None:
        return None
    pts = [p[:6] + (p[6] * k, p[7] * k, p[8] * k, p[9]) for p in pts]
    ob = _instancer(name, coll, src, pts)
    n, f = LAND.get("neighbour_thinning", [5, 2.0])
    if lod and len(pts) > 50 and n > 1:
        far = [p[:6] + (p[6] * f, p[7] * f, p[8] * f, p[9]) for p in pts[::n]]
        ob["far_twin"] = _instancer(name + " (neighbours)", neighbour_coll(), src, far).name
    return ob


def _instancer(name, coll, src, pts):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(pts))
    me.vertices.foreach_set("co", [v for p in pts for v in p[0:3]])
    for an, sl in (("rot", slice(3, 6)), ("scl", slice(6, 9))):
        a = me.attributes.new(an, "FLOAT_VECTOR", "POINT")
        a.data.foreach_set("vector", [v for p in pts for v in p[sl]])
    a = me.attributes.new("pick", "INT", "POINT")
    a.data.foreach_set("value", [int(p[9]) for p in pts])
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    md = ob.modifiers.new("plants", "NODES")
    md.node_group = scatter_group(src)
    ob["instances"] = len(pts)
    return ob


def leaf(p, n, rnd, s, tilt=0.35, squash=1.0):
    """a leaf spray at p whose up-axis follows the surface normal n, spun randomly about it"""
    q = Vector(n).normalized().to_track_quat("Z", "Y")
    q = q @ Quaternion((0, 0, 1), rnd.uniform(0, math.tau)) @ Quaternion((1, 0, 0), rnd.uniform(-tilt, tilt))
    e = q.to_euler()
    return (p[0], p[1], p[2], e.x, e.y, e.z, s, s, s * squash, rnd.randrange(64))


def upright(x, y, z, rnd, s, lean=0.08, squash=1.0):
    """a whole plant standing on the ground, random heading and a slight lean"""
    return (x, y, z, rnd.uniform(-lean, lean), rnd.uniform(-lean, lean), rnd.uniform(0, math.tau),
            s, s, s * squash, rnd.randrange(64))


def polys_of(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty and p.area > 1e-4]


def points_in(poly, n, rnd):
    """n random points inside a shapely polygon"""
    from shapely.prepared import prep
    if poly.is_empty or n <= 0:
        return []
    pp = prep(poly)
    x0, y0, x1, y1 = poly.bounds
    out, tries = [], 0
    while len(out) < n and tries < n * 20:
        tries += 1
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        if pp.contains(Point(x, y)):
            out.append((x, y))
    return out


def clipped_hedge(poly, z0, z1, rnd, spacing=None, size=None):
    """leaf sprays covering the top and sides of a clipped hedge (a prism z0..z1), slightly rounded edges"""
    spacing, size = spacing or CLIP["spacing"], size or CLIP["size"]
    pts = []
    for g in polys_of(poly):
        g = orient(g, 1.0)
        r = min(0.07, (z1 - z0) * 0.3)
        for x, y in points_in(g, int(g.area / spacing ** 2), rnd):
            d = g.exterior.distance(Point(x, y))
            n, z = (0, 0, 1), z1 + rnd.uniform(-0.012, 0.012)
            if d < r:  # round over the top edge
                q = g.exterior.interpolate(g.exterior.project(Point(x, y)))
                ox, oy = x - q.x, y - q.y
                ln = math.hypot(ox, oy) or 1
                a = (1 - d / r) * 0.9
                n = (-ox / ln * math.sin(a), -oy / ln * math.sin(a), math.cos(a))
                z -= r * (1 - math.cos(a)) * 0.8
            pts.append(leaf((x, y, z), n, rnd, rnd.uniform(*size), 0.45))
        cs = list(g.exterior.coords)
        for (ax, ay), (bx, by) in zip(cs, cs[1:]):
            ln = math.hypot(bx - ax, by - ay)
            if ln < 0.02:
                continue
            nx, ny = (by - ay) / ln, -(bx - ax) / ln
            for _ in range(int(ln * (z1 - z0 - r * 0.5) / spacing ** 2) + 1):
                t = rnd.random()
                z = rnd.uniform(z0, z1 - r * 0.6)
                bulge = rnd.uniform(-0.01, 0.02)
                pts.append(leaf((ax + (bx - ax) * t + nx * bulge, ay + (by - ay) * t + ny * bulge, z),
                                (nx, ny, rnd.uniform(-0.15, 0.3)), rnd, rnd.uniform(*size), 0.5))
    return pts


def topiary_ball(c, r, rnd, spacing=None, size=None, zmin=None, squash=0.92):
    """leaf sprays over a sphere (golden-angle spiral, so evenly spaced)"""
    spacing, size = spacing or CLIP["spacing"], size or CLIP["size"]
    pts = []
    n = int(4 * math.pi * r * r / spacing ** 2)
    ga = math.pi * (3 - math.sqrt(5))
    for i in range(n):
        u = 1 - 2 * (i + 0.5) / n
        rr = math.sqrt(1 - u * u)
        th = ga * i
        nx, ny, nz = math.cos(th) * rr, math.sin(th) * rr, u
        rj = r * rnd.uniform(0.97, 1.04)
        p = (c[0] + nx * rj, c[1] + ny * rj, c[2] + nz * rj * squash)
        if zmin is not None and p[2] < zmin:
            continue
        pts.append(leaf(p, (nx, ny, nz), rnd, rnd.uniform(*size), 0.5))
    return pts


def strands_over(a, b, z, out, rnd, length, per_m=22.0, step=0.032, size=(0.5, 1.0), min_len=0.1):
    """creeper strands hanging over a lip from a to b (plan points) at height z, `out` = outward normal.
    Many short strands and a few long tendrils, like the cascading creepers in the brochure."""
    pts = []
    ax, ay = a
    bx, by = b
    L = math.hypot(bx - ax, by - ay)
    if L < 0.05:
        return pts
    ux, uy = (bx - ax) / L, (by - ay) / L
    for _ in range(int(L * per_m)):
        t = rnd.random()
        x, y = ax + ux * t * L, ay + uy * t * L
        hang = min_len + (length - min_len) * rnd.random() ** 2.2
        ph, amp, drift = rnd.uniform(0, math.tau), rnd.uniform(0.01, 0.04), rnd.uniform(-0.15, 0.15)
        d = -0.05  # start just behind the lip, on top of the planting
        while d < hang:
            dd = max(d, 0.0)
            off = 0.025 + 0.06 * min(1.0, dd / 0.25) + 0.03 * math.sin(dd * 2.5 + ph) * min(1.0, dd)
            sw = amp * math.sin(dd * 5 + ph) + drift * dd
            zz = z - dd + (0.03 if d < 0 else 0)
            p = (x + out[0] * (off if d >= 0 else d) + ux * sw, y + out[1] * (off if d >= 0 else d) + uy * sw, zz)
            k = dd / max(hang, 1e-3)
            s = size[1] - (size[1] - size[0]) * k
            pts.append(leaf(p, (out[0], out[1], rnd.uniform(-0.2, 0.8)), rnd, s * rnd.uniform(0.8, 1.15), 0.7))
            d += step * rnd.uniform(0.7, 1.3)
    return pts


def edges_facing(poly, sides):
    """exterior edges of a rectangle-ish polygon whose outward normal faces one of N/S/E/W"""
    out = []
    for g in polys_of(poly):
        g = orient(g, 1.0)
        cs = list(g.exterior.coords)
        for (ax, ay), (bx, by) in zip(cs, cs[1:]):
            ln = math.hypot(bx - ax, by - ay)
            if ln < 0.05:
                continue
            n = ((by - ay) / ln, -(bx - ax) / ln)
            if facing(n) in sides:
                out.append(((ax, ay), (bx, by), n))
    return out


def core_prism(mb, poly, z0, z1):
    for g in polys_of(poly):
        mb.prism(g, z0, z1, "hedge_core")


def core_ball(mb, c, r, squash=0.92):
    from mathutils import Matrix
    m = Matrix.Translation(c) @ Matrix.Diagonal((r, r, r * squash, 1))
    res = bmesh.ops.create_uvsphere(mb.bm, u_segments=14, v_segments=8, radius=1.0, matrix=m)
    idx = mb.mat_index("hedge_core")
    for f in {f for v in res["verts"] for f in v.link_faces}:
        f.material_index = idx


def plant_bed(poly, z, plant, coll, name, opts, seed):
    """the planting in a bed whose soil is at z"""
    rnd = random.Random(seed)
    o = dict(LAND.get("plants", {}).get(plant, {}))
    o.update(opts or {})
    core = MB()
    leaves, trees = [], []
    bed = poly
    if plant in ("hedge", "mixed"):
        hh = o.get("hedge_height", 0.35)
        hedge_poly = bed.buffer(o.get("overhang", 0.02), join_style=2)
        leaves += clipped_hedge(hedge_poly, z, z + hh, rnd)
        core_prism(core, bed.buffer(-0.05, join_style=2), z - 0.02, z + hh - 0.04)
    if plant in ("mixed", "topiary"):
        # topiary balls rising out of the hedge, and an accent tree or two (brochure terrace)
        step = o.get("ball_every", 2.4)
        rb = o.get("ball_radius", 0.36)
        base = z + (o.get("hedge_height", 0.35) if plant == "mixed" else 0.0)
        balls = [tuple(b) for b in o.get("balls", [])]
        if not balls:  # spread them out: greedy pick from random spots in the bed, at least `step` apart
            inner = bed.buffer(-0.12, join_style=2)
            for x, y in points_in(inner if not inner.is_empty else bed, int(bed.area * 40) + 10, rnd):
                if all(math.hypot(x - bx, y - by) > step for bx, by, _ in balls):
                    balls.append((x, y, rb * rnd.uniform(0.8, 1.15)))
        for ball in balls:  # [x, y, radius(, centre height above the soil)]
            bx, by, r = ball[:3]
            c = (bx, by, z + ball[3] if len(ball) > 3 else base + r * 0.55)
            leaves += topiary_ball(c, r, rnd, zmin=base - 0.02)
            core_ball(core, c, r - 0.05)
        for tx, ty, th in o.get("trees", []):
            trees.append((tx, ty, th))
    if plant == "shrub":
        # a loose, unclipped mound overflowing the bed (balcony planter): overlapping irregular leafy domes
        mh = o.get("mound_height", 0.45)
        inner = bed.buffer(-0.1, join_style=2)
        for x, y in points_in(bed if inner.is_empty else inner, max(4, int(bed.area * 6)), rnd):
            r = rnd.uniform(0.25, 0.4)
            c = (x, y, z + mh - r * 0.9)
            leaves += topiary_ball(c, r, rnd, spacing=CLIP["spacing"] * 1.3, size=[k * 1.5 for k in CLIP["size"]],
                                   zmin=z, squash=rnd.uniform(0.8, 1.1))
            core_ball(core, c, r - 0.1)
    obs = [scatter(f"{name} - foliage", coll, "clipped", leaves)]
    if any(obs) or not leaves:
        core.finish(f"{name} - hedge core", coll)
    else:  # no models downloaded: old-style displaced block
        core.bm.free()
        mbp = MB()
        mbp.prism(bed, z, z + o.get("hedge_height", 0.35), "hedge")
        ob = mbp.finish(name + " - plants", coll)
        if ob:
            leafy(ob, 0.06)
    for i, (tx, ty, th) in enumerate(trees):
        tree(tx, ty, th, coll, f"{name} - tree {i + 1}", z=z, role=o.get("tree_role", "accent_tree"))


def planter(poly, z, h, plant, coll, name, trailing=False, opts=None):
    opts = opts or {}
    mb = MB()
    shell = poly.difference(poly.buffer(-0.08, join_style=2))
    mb.prism(shell, z, z + h, opts.get("material", DESIGN["exterior_default"]))
    mb.prism(poly.buffer(-0.08, join_style=2), z, z + h - 0.06, "soil", bottom="none")
    mb.finish(name, coll)
    seed = int(abs(poly.centroid.x * 1000 + poly.centroid.y * 37 + z * 11))
    if plant and plant != "none":
        plant_bed(poly.buffer(-0.08, join_style=2), z + h - 0.06, plant, coll, name, opts, seed)
    if trailing:
        rnd = random.Random(seed + 1)
        top = z + h + opts.get("hedge_height", LAND.get("plants", {}).get(plant, {}).get("hedge_height", 0.3)) * 0.6
        hang = opts.get("trail_length", 1.2)
        pts = []
        for a, b, n in edges_facing(poly, opts.get("trail_sides", ["S"])):
            pts += strands_over(a, b, top, n, rnd, hang + h, per_m=opts.get("trail_density", 26),
                                min_len=opts.get("trail_min", 0.3))
        if not scatter(f"{name} - trailing creepers", coll, "creeper", pts):
            mbt = MB()
            x0, y0, x1, y1 = poly.bounds
            mbt.box(x0, y0 - 0.05, z - 0.45, x1, y0 - 0.01, z + h - 0.05, "hedge")
            ob = mbt.finish(name + " - trailing plants", coll)
            if ob:
                leafy(ob, 0.05)


def leafy(ob, amount):
    """subdivide + noise displace so hedges read as foliage"""
    m = ob.modifiers.new("subdiv", "SUBSURF")
    m.subdivision_type = "SIMPLE"
    m.levels = m.render_levels = 4
    tex = bpy.data.textures.get("foliage_noise") or bpy.data.textures.new("foliage_noise", "CLOUDS")
    tex.noise_scale = 0.12
    d = ob.modifiers.new("foliage", "DISPLACE")
    d.texture, d.strength, d.mid_level = tex, amount, 0.5


def build_facade(coll):
    for f in DESIGN.get("box_frames", []):
        L = LevelData(f["level"])
        z0, z1 = L.z - SLAB - 0.1, NEXT_Z[f["level"]] + 0.1
        pts = f["path"]
        cx, cy = L.plate.centroid.x, L.plate.centroid.y
        mb = MB()
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            dx, dy = bx - ax, by - ay
            ln = math.hypot(dx, dy)
            nx, ny = dy / ln, -dx / ln
            mx, my = (ax + bx) / 2, (ay + by) / 2
            if (cx - mx) * nx + (cy - my) * ny > 0:
                nx, ny = -nx, -ny
            o = f["outward"]
            band = Polygon([(ax, ay), (bx, by), (bx + nx * o, by + ny * o), (ax + nx * o, ay + ny * o)])
            band = band.buffer(f["thickness"] / 2, join_style=2)
            mb.prism(band, z1 - f["thickness"], z1, f["material"])
            mb.prism(band, z0, z0 + f["thickness"] + SLAB, f["material"])
        # fins at the free ends
        for (px, py), (qx, qy) in ((pts[0], pts[1]), (pts[-1], pts[-2])):
            dx, dy = px - qx, py - qy
            ln = math.hypot(dx, dy)
            ux, uy = dx / ln, dy / ln
            nx, ny = -uy, ux
            if (cx - px) * nx + (cy - py) * ny > 0:
                nx, ny = -nx, -ny
            o = f["outward"]
            fin = Polygon([(px, py), (px + nx * o, py + ny * o),
                           (px + nx * o + ux * f["thickness"], py + ny * o + uy * f["thickness"]),
                           (px + ux * f["thickness"], py + uy * f["thickness"])])
            mb.prism(fin, z0, z1, f["material"])
        mb.finish(f["name"], coll)
    for p in DESIGN.get("planters", []):
        z = 0.0 if p["level"] == "site" else (ROOF_Z if p["level"] == "roof" else FLOOR_Z[p["level"]])
        planter(sbox(*p["rect"]), z, p["height"], p["plant"], coll, p["name"], p.get("trailing", False), p)
    for g in DESIGN.get("glass_balustrades", []):
        glass_rail(LineString(g["path"]), FLOOR_Z[g["level"]], g["height"], coll, g["name"])
    for pg in DESIGN.get("pergolas", []):
        x0, y0, x1, y1 = pg["rect"]
        z = FLOOR_Z[pg["level"]]
        h = pg["height"]
        mat = pg["material"]
        mb = MB()
        for px, py in ((x0, y0), (x1 - 0.1, y0), (x0, y1 - 0.1), (x1 - 0.1, y1 - 0.1)):
            mb.box(px, py, z, px + 0.1, py + 0.1, z + h, mat)
        mb.box(x0, y0, z + h, x1, y0 + 0.1, z + h + 0.2, mat)
        mb.box(x0, y1 - 0.1, z + h, x1, y1, z + h + 0.2, mat)
        mb.box(x0, y0, z + h, x0 + 0.1, y1, z + h + 0.2, mat)
        mb.box(x1 - 0.1, y0, z + h, x1, y1, z + h + 0.2, mat)
        x = x0 + 0.1
        while x < x1 - 0.1:
            mb.box(x, y0 + 0.1, z + h + 0.05, x + 0.04, y1 - 0.1, z + h + 0.18, mat)
            x += pg["slat_spacing"]
        mb.finish(pg["name"], coll)
        if pg.get("vines"):
            pergola_vines(pg, z, coll)


def pergola_vines(pg, z, coll):
    """climbers on the terrace pergola (brochure p.34): runners over the slats, drapes off the beams,
    tendrils between the slats and stems twining up a couple of posts"""
    v = pg["vines"] if isinstance(pg["vines"], dict) else {}
    x0, y0, x1, y1 = pg["rect"]
    top = z + pg["height"] + 0.19
    rnd = random.Random(int(x0 * 100 + y0 * 10 + z))
    pts = []
    for _ in range(v.get("runners", 16)):
        # a runner starts on a beam and wanders inwards
        side = rnd.randrange(4)
        x = rnd.uniform(x0, x1) if side < 2 else (x0 + 0.05 if side == 2 else x1 - 0.05)
        y = (y0 + 0.05 if side == 0 else y1 - 0.05) if side < 2 else rnd.uniform(y0, y1)
        hd = math.atan2((y0 + y1) / 2 - y, (x0 + x1) / 2 - x) + rnd.uniform(-0.8, 0.8)
        for _k in range(int(v.get("runner_length", 2.4) / 0.04 * rnd.uniform(0.4, 1.0))):
            hd += rnd.uniform(-0.35, 0.35)
            x, y = x + math.cos(hd) * 0.04, y + math.sin(hd) * 0.04
            if not (x0 < x < x1 and y0 < y < y1):
                hd += math.pi
                x, y = min(max(x, x0 + 0.02), x1 - 0.02), min(max(y, y0 + 0.02), y1 - 0.02)
            pts.append(leaf((x, y, top + rnd.uniform(-0.03, 0.04)), (rnd.uniform(-0.6, 0.6), rnd.uniform(-0.6, 0.6), 1),
                            rnd, rnd.uniform(0.6, 1.0), 0.8))
            if rnd.random() < v.get("tendrils", 0.035):  # a tendril dropping between the slats
                hang = rnd.uniform(0.15, 0.7)
                d = 0.0
                while d < hang:
                    pts.append(leaf((x + rnd.uniform(-0.02, 0.02), y + rnd.uniform(-0.02, 0.02), top - 0.12 - d),
                                    (rnd.uniform(-1, 1), rnd.uniform(-1, 1), 0.2), rnd, rnd.uniform(0.5, 0.85), 0.8))
                    d += 0.035
    for a, b, n, ln in (((x0, y0), (x1, y0), (0, -1), 0.8), ((x0, y1), (x0, y0), (-1, 0), 0.6),
                        ((x1, y0), (x1, y1), (1, 0), 0.6)):
        pts += strands_over(a, b, top - 0.02, n, rnd, ln, per_m=v.get("drape_per_m", 9), min_len=0.05, size=(0.5, 0.95))
    for i in v.get("climb_posts", [0, 1]):
        px, py = ((x0, y0), (x1 - 0.1, y0), (x0, y1 - 0.1), (x1 - 0.1, y1 - 0.1))[i]
        px, py = px + 0.05, py + 0.05
        zz, ph = z + 0.1, rnd.uniform(0, math.tau)
        while zz < top:
            a_ = ph + (zz - z) / 0.6 * math.tau
            for _ in range(2):
                pts.append(leaf((px + math.cos(a_) * 0.08, py + math.sin(a_) * 0.08, zz + rnd.uniform(-0.02, 0.02)),
                                (math.cos(a_), math.sin(a_), 0.4), rnd, rnd.uniform(0.5, 0.9), 0.8))
            zz += 0.03
    scatter(pg["name"] + " - climbers", coll, "vine", pts)


def street_section():
    """the street in front of the plot, from the plot edge (y = 0) outwards: the plot's planted frontage (hedge,
    topiary, a tree; paved across the driveway), footpath, kerb, carriageway, and the same mirrored on the far side
    (whose frontage comes with the villas across the street). Returns [(kind, y_lo, y_hi)], total width"""
    st = DESIGN["site"]["street"]
    fr, fp, kb, cw = st["frontage"], st["footpath"], st["kerb"], st["carriageway"]
    parts, y = [], 0.0
    for kind, w in (("frontage", fr), ("footpath", fp), ("kerb", kb), ("road", cw), ("kerb", kb), ("footpath", fp),
                    ("frontage", fr)):
        parts.append((kind, y - w, y))
        y -= w
    return parts, -y


JUNCTIONS = []  # carriageway crossings (no centre-line dashes there), filled by road_network


def road_network(W, D, RD, parts, R):
    """paved area and carriageway (shapely) of: the street in front of the plot (parts), the side road along a
    corner plot (site.corner, on the x < 0 side) and the street on the far side of the back-to-back row
    (site.rear_street). Returns (paved, carriageway, centre lines [((x0, y0), (x1, y1))])"""
    s = DESIGN["site"]
    st = s["street"]
    xl, xh = -R, W + R
    ya, yb = next((a, b) for k, a, b in parts if k == "road")
    paved, carr, marks = [], [], []
    JUNCTIONS.clear()
    cn = s.get("corner")
    x_lo, x_cl = xl, xl
    if cn:  # the side road: footpath, kerb, carriageway, kerb, footpath from the plot's x = 0 edge outwards
        SS = 2 * cn["footpath"] + 2 * cn["kerb"] + cn["carriageway"]
        x_lo, x_cl = -SS, -SS + cn["footpath"] + cn["kerb"]
        x_cr = -cn["footpath"] - cn["kerb"]
        paved.append(sbox(-SS, cn["y_from"], 0, cn["y_to"]))
        carr.append(sbox(x_cl, cn["y_from"], x_cr, cn["y_to"]))
        marks.append((((x_cl + x_cr) / 2, cn["y_from"]), ((x_cl + x_cr) / 2, cn["y_to"])))
        JUNCTIONS.append(sbox(x_cl, ya, x_cr, yb))
    paved.append(sbox(x_lo, -RD, xh, 0))
    carr.append(sbox(x_cl, ya, xh, yb))
    marks.append(((x_cl, (ya + yb) / 2), (xh, (ya + yb) / 2)))
    if s.get("rear_street"):  # same section as the front street, beyond the back-to-back row
        y0 = 2 * D + DESIGN["site"]["neighbours"].get("rear_gap", 0.0)
        paved.append(sbox(xl, y0, xh, y0 + RD))  # runs on past the side road (the row across it fronts onto it)
        carr.append(sbox(xl, y0 + RD - yb, xh, y0 + RD - ya))
        marks.append(((xl, y0 + RD / 2), (xh, y0 + RD / 2)))
        if cn:
            JUNCTIONS.append(sbox(x_cl, y0 + RD - yb, -cn["footpath"] - cn["kerb"], y0 + RD - ya))
    return unary_union(paved), unary_union(carr), marks


def _mat_pool_water(b):
    """a pool seen from afar: clear water over pale blue tiles"""
    return MAT.principled(b, (0.10, 0.36, 0.44), 0.03, coat=1.0)


def build_context(coll, W, D, RD, paved):
    """what lies around the plot beyond the neighbouring villas (design.json site.context, from the brochure's
    master plan): the planted verge of the side road, the service yard, the open STRR land, the park and the
    clubhouse. Returns a shapely area to keep the far ring of trees out of"""
    cx = DESIGN["site"].get("context") or {}
    sub = new_coll("Neighbourhood context (master plan)", coll)
    keep = [paved]
    rnd = random.Random(77)
    # trees along the side road's planted verge
    for vt in cx.get("verge_trees", []):
        y = vt["y_from"]
        k = 0
        while y <= vt["y_to"]:
            k += 1
            tree(vt["x"] + rnd.uniform(-0.4, 0.4), y + rnd.uniform(-1, 1), rnd.uniform(*vt.get("h", [6.5, 9.0])), sub,
                 f"Verge tree {vt.get('name', '')} {k}", role="street_tree")
            y += vt.get("step", 8.0)
    # the service yard: low utility blocks in a walled enclosure, screened by a tall clipped hedge
    sy = cx.get("service_yard")
    if sy:
        mb = MB()
        for b in sy["blocks"]:
            x0, y0, x1, y1, h = b
            g = sbox(x0, y0, x1, y1)
            mb.prism(g, 0.0, h, "concrete", side="render_white")
            ring = g.difference(g.buffer(-0.2, join_style=2))
            mb.prism(ring, h, h + 0.6, "render_white")
            for yy in range(int(y0) + 1, int(y1) - 1, 4):  # louvred doors on the long side facing the road
                mb.box(x1, yy, 0.0, x1 + 0.03, yy + 2.0, 2.4, "aluminium_dark")
        e = sbox(*sy["enclosure"])
        wall = e.difference(e.buffer(-0.2, join_style=2))
        for gx0, gy0, gx1, gy1 in sy.get("gates", []):
            wall = wall.difference(sbox(gx0, gy0, gx1, gy1))
        mb.prism(wall, 0.0, sy.get("wall_height", 2.1), "render_white")
        mb.finish("Service yard - buildings and wall", sub)
        hx0, hy0, hx1, hy1 = sy["hedge"]
        hp = sbox(hx0, hy0, hx1, hy1)
        hh = sy.get("hedge_height", 2.0)
        leaves = clipped_hedge(hp, 0.0, hh, rnd, spacing=CLIP["spacing"] * 2.2, size=[k * 2.0 for k in CLIP["size"]])
        core = MB()
        core_prism(core, hp.buffer(-0.05, join_style=2), 0.0, hh - 0.04)
        core.finish("Service yard - hedge core", sub)
        if not scatter("Service yard - screening hedge", sub, "hedge", leaves, lod=False):
            mb = MB()
            mb.prism(hp, 0.0, hh, "hedge")
            leafy(mb.finish("Service yard - screening hedge", sub), 0.1)
        for t in sy.get("trees", []):
            tree(t[0], t[1], t[2], sub, f"Service yard tree {t[0]:.0f},{t[1]:.0f}", role="street_tree")
        keep.append(e)
    # the open land (STRR reserve): rough grass, a few trees
    ol = cx.get("open_land")
    if ol:
        g = sbox(*ol["rect"]).difference(paved)
        pts = []
        for x, y in points_in(g, int(g.area * ol.get("grass_density", 14)), rnd):
            pts.append(upright(x, y, -0.01, rnd, rnd.uniform(0.9, 1.6), 0.2))
        scatter("Open land - rough grass", sub, "lawn", pts, lod=False)
        for i, (x, y) in enumerate(points_in(g.buffer(-3), ol.get("trees", 8), rnd)):
            tree(x, y, rnd.uniform(5, 9), sub, f"Open land tree {i + 1}", role="street_tree")
    # the park around the clubhouse: lawn (the ground already is) and trees
    pk = cx.get("park")
    if pk:
        g = sbox(*pk["rect"]).difference(paved)
        for i, (x, y) in enumerate(points_in(g.buffer(-2), pk.get("trees", 20), rnd)):
            tree(x, y, rnd.uniform(6, 11), sub, f"Park tree {i + 1}", role="street_tree")
    # the clubhouse (brochure p.15: a glazed ground floor, a dark cantilevered body with vertical fins, a tall
    # maroon tower) and its pool
    cl = cx.get("clubhouse")
    if cl:
        x0, y0, x1, y1 = cl["rect"]
        fl = cl.get("floor_height", 4.0)
        n = cl.get("floors", 4)
        mb = MB()
        gl_ = MB()
        core = sbox(x0 + 1.0, y0 + 1.0, x1 - 1.0, y1 - 1.0)
        mb.prism(core, 0.0, 0.2, "concrete")
        gl_.prism(core, 0.2, fl - 0.3, "glass_neighbour")
        cant = cl.get("cantilever", 2.5)  # the upper body reaches out towards the villas (+x)
        body = sbox(x0, y0, x1 + cant, y1)
        for f in range(1, n):
            z0 = f * fl
            mb.prism(body, z0 - 0.3, z0 + 0.25, "stone_charcoal")
            gl_.prism(body.buffer(-0.3, join_style=2), z0 + 0.25, z0 + fl - 0.3, "glass_neighbour")
            xx = x0
            while xx < x1 + cant:  # vertical fins
                mb.box(xx, y0 - 0.25, z0 + 0.25, xx + 0.08, y0, z0 + fl - 0.3, "stone_charcoal")
                mb.box(xx, y1, z0 + 0.25, xx + 0.08, y1 + 0.25, z0 + fl - 0.3, "stone_charcoal")
                xx += 0.9
        mb.prism(body, n * fl - 0.3, n * fl + 0.6, "stone_charcoal")
        tx0, ty0, tx1, ty1, th = cl["tower"]
        mb.prism(sbox(tx0, ty0, tx1, ty1), 0.0, th, "terracotta_smooth")
        mb.finish("Clubhouse - structure", sub)
        gl_.finish("Clubhouse - glazing", sub)
        pool = cl.get("pool")
        if pool:
            if not hasattr(MAT, "m_pool_water"):
                MAT.register("pool_water", _mat_pool_water)
            mb = MB()
            pg = sbox(*pool)
            mb.prism(pg.buffer(1.2, join_style=2).difference(pg), 0.0, 0.05, "paver_stone")
            mb.flat(pg, -0.08, "pool_water")
            mb.finish("Clubhouse - pool", sub)
        keep.append(sbox(x0 - 2, y0 - 2, x1 + cant + 2, y1 + 2))
    for r in cx.get("keep_clear", []):  # villa rows etc.: no stray far trees on them
        keep.append(sbox(*r))
    return unary_union(keep)


def instance(coll, name, src, loc, rot_z=0.0, scale=1.0):
    e = bpy.data.objects.new(name, None)
    e.instance_type = "COLLECTION"
    e.instance_collection = src
    e.location = loc
    e.rotation_euler = (0, 0, rot_z)
    e.scale = (scale, scale, scale)
    coll.objects.link(e)
    return e


def build_site(coll):
    s = DESIGN["site"]
    W, D = HOUSE["plot"]["width"], HOUSE["plot"]["depth"]
    gl = LevelData("ground")
    parts, RD = street_section()
    R = s.get("ground_extent", 150.0)
    xl, xh = -R, W + R
    nb = s.get("neighbours") or {}
    gap = nb.get("rear_gap", 14.0)
    plot_objs = []  # things every villa plot has: copied (instanced) onto the neighbours
    plot = sbox(0, 0, W, D)
    # ---------------- ground
    mb = MB()
    paved = unary_union([sbox(*z["rect"]) for z in HOUSE["site_level_zones"]])  # parking and entry walk
    plot_lawn = plot.difference(gl.plate).difference(paved)
    for pl in DESIGN.get("planters", []):
        if pl["level"] == "site":
            plot_lawn = plot_lawn.difference(sbox(*pl["rect"]))
    mb.flat(plot_lawn, 0.0, s["plot_ground"])
    mb.flat(paved.difference(gl.plate), 0.004, "paver_stone")
    plot_objs.append(mb.finish("Site - plot ground and driveway", coll))
    paved, carr, marks = road_network(W, D, RD, parts, R)
    mb = MB()
    mb.flat(sbox(xl, -RD - R, xh, 2 * D + R).difference(paved).difference(plot), -0.01, "lawn")
    mb.finish("Site - surrounding ground", coll)
    # ---------------- streets: footpaths (and the paving under the frontage strips), kerbs, asphalt, centre lines
    kb = s["street"]["kerb"]
    kerbs = carr.buffer(kb, join_style=2).intersection(paved).difference(carr)
    mb = MB()
    mb.prism(paved.difference(carr).difference(kerbs), -0.15, 0.04, "paver_stone")
    mb.prism(kerbs, -0.15, 0.08, "concrete")
    mb.prism(carr, -0.25, -0.1, "asphalt")
    mb.finish("Site - street, kerbs and footpaths", coll)
    mb = MB()
    for (ax, ay), (bx, by) in marks:  # dashed centre lines, 3 m dash every 7.5 m, skipping the junctions
        L_ = math.hypot(bx - ax, by - ay)
        t = 0.0
        while t + 3.0 < L_:
            x0_, y0_ = ax + (bx - ax) * t / L_, ay + (by - ay) * t / L_
            x1_, y1_ = ax + (bx - ax) * (t + 3) / L_, ay + (by - ay) * (t + 3) / L_
            dash = LineString([(x0_, y0_), (x1_, y1_)]).buffer(0.05, cap_style=2)
            if not any(dash.intersects(j) for j in JUNCTIONS):
                mb.prism(dash, -0.1, -0.098, "road_paint")
            t += 7.5
    mb.finish("Site - road marking", coll)
    # ---------------- entry steps, boundary walls
    mb = MB()
    for st in HOUSE["porch_steps"]:
        mb.box(*st["rect"][:2], 0.0, *st["rect"][2:], st["top_z"], "paver_stone")
    plot_objs.append(mb.finish("Site - entry steps", coll))
    mb = MB()
    for r in s.get("boundary_walls", []):
        mb.box(r[0], r[1], 0.0, r[2], r[3], r[4] if len(r) > 4 else H["compound_wall"], "render_white")
    plot_objs.append(mb.finish("Site - boundary walls", coll))
    if s.get("corner_walls"):
        mb = MB()
        for r in s["corner_walls"]:
            mb.box(r[0], r[1], 0.0, r[2], r[3], r[4] if len(r) > 4 else H["compound_wall"], "render_white")
        mb.finish("Site - corner boundary wall", coll)
    # ---------------- planting on the plot and its street frontage (brochure: low clipped hedge, topiary balls,
    # a tree with a light canopy, a concrete bench and bollards)
    rnd = random.Random(55)
    lawn = []
    for x, y in points_in(plot_lawn, int(plot_lawn.area * LAND.get("lawn_density", 60)), rnd):
        lawn.append(upright(x, y, 0.0, rnd, rnd.uniform(0.6, 1.0), 0.15))
    plot_objs.append(scatter("Site - plot lawn grass", coll, "lawn", lawn))
    sub = new_coll("Plot frontage (also on the neighbours)", coll)
    for fb in s.get("frontage_beds", []):
        planter(sbox(*fb["rect"]), 0.04, fb.get("height", 0.12), fb.get("plant", "mixed"), sub, fb["name"], opts=fb)
    plot_objs.append(sub)
    for i, t in enumerate(s.get("trees", [])):
        plot_objs.append(tree(t[0], t[1], t[2], coll, f"Site - tree {i + 1}",
                              role=t[3] if len(t) > 3 else "garden_tree"))
    mb = MB()
    for bx0, by0, bx1, by1 in s.get("benches", []):
        mb.box(bx0, by0, 0.04, bx0 + 0.22, by1, 0.40, "concrete")
        mb.box(bx1 - 0.22, by0, 0.04, bx1, by1, 0.40, "concrete")
        mb.box(bx0 - 0.05, by0 - 0.02, 0.40, bx1 + 0.05, by1 + 0.02, 0.46, "concrete")
    for bx, by in s.get("bollards", []):
        mb.box(bx - 0.07, by - 0.07, 0.04, bx + 0.07, by + 0.07, 0.62, "aluminium_dark")
        mb.box(bx - 0.065, by - 0.075, 0.5, bx + 0.065, by - 0.07, 0.58, "bollard_glow")
    plot_objs.append(mb.finish("Site - bench and bollards", coll))
    sign = s.get("villa_sign")
    if sign:
        x0, y0, z0, x1, z1 = sign["plate"]
        mb = MB()
        mb.box(x0, y0 - 0.025, z0, x1, y0, z1, sign.get("plate_material", "terracotta_smooth"))
        mb.box(x0 + 0.05, y0 - 0.03, z0 + 0.06, x1 - 0.05, y0 - 0.025, z0 + 0.09, "aluminium_dark")  # letter slot
        plot_objs.append(mb.finish("Site - villa name plate", coll))
        cu = bpy.data.curves.new("Villa number", "FONT")
        cu.body = sign["text"]
        cu.size, cu.extrude, cu.align_x = sign.get("size", 0.2), 0.004, "CENTER"
        ob = bpy.data.objects.new("Site - villa number", cu)
        ob.location = ((x0 + x1) / 2, y0 - 0.03, (z0 + z1) / 2 - sign.get("size", 0.2) * 0.25)
        ob.rotation_euler = (math.pi / 2, 0, 0)
        cu.materials.append(MAT.get("villa_numerals"))
        coll.objects.link(ob)
    # ---------------- lamp posts on the footpaths, grass on the shared green behind the plots
    paths = [(ya, yb) for kind, ya, yb in parts if kind == "footpath"]
    sl = s.get("street_lights", {})
    mb = MB()
    for side, (ya, yb) in enumerate(paths):
        for x in [v for v in sl.get("x", [[], []])[side] if paved.contains(Point(v, (ya + yb) / 2))]:
            y = ya + 0.3 if side == 0 else yb - 0.3  # at the kerb
            sgn = 1 if side == 0 else -1  # arm reaches over the road
            hgt = sl.get("height", 5.5)
            mb.box(x - 0.06, y - 0.06, 0.0, x + 0.06, y + 0.06, hgt, "aluminium_dark")
            mb.box(x - 0.03, y - sgn * 0.9 - 0.03, hgt - 0.08, x + 0.03, y, hgt - 0.02, "aluminium_dark")
            ya2, yb2 = sorted((y - sgn * 0.9, y - sgn * 1.45))
            mb.box(x - 0.11, ya2, hgt - 0.13, x + 0.11, yb2, hgt - 0.03, "aluminium_dark")
            mb.box(x - 0.09, ya2 + 0.02, hgt - 0.135, x + 0.09, yb2 - 0.02, hgt - 0.13, "bollard_glow")
    for x, y in sl.get("side_road", []):  # lamp posts on the corner side road (arm over the road, towards +x)
        hgt = sl.get("height", 5.5)
        mb.box(x - 0.06, y - 0.06, 0.0, x + 0.06, y + 0.06, hgt, "aluminium_dark")
        mb.box(x, y - 0.03, hgt - 0.08, x + 0.9, y + 0.03, hgt - 0.02, "aluminium_dark")
        mb.box(x + 0.9, y - 0.11, hgt - 0.13, x + 1.45, y + 0.11, hgt - 0.03, "aluminium_dark")
        mb.box(x + 0.92, y - 0.09, hgt - 0.135, x + 1.43, y + 0.09, hgt - 0.13, "bollard_glow")
    mb.finish("Site - street lights", coll)
    grass = []
    gx0, gx1 = LAND.get("grass_x", [-2 * W, 3 * W])
    if gap > 1.0:  # a shared green between the backs of two rows (not when the rows are back to back)
        green = sbox(gx0, D + 0.1, gx1, D + gap - 0.1)
        for x, y in points_in(green, int(green.area * LAND.get("lawn_density", 60) * 0.5), rnd):
            grass.append(upright(x, y, -0.01, rnd, rnd.uniform(0.6, 1.1), 0.15))
        scatter("Site - green grass", coll, "lawn", grass)
    # ---------------- the neighbourhood
    if nb:
        build_neighbours(coll, [o for o in plot_objs if o is not None], RD, nb)
    ctx = s.get("context_trees", {})
    rnd = random.Random(11)
    k = 0
    x_from = 0 if s.get("corner") else int(-3 * W)  # nothing but the side road east of a corner plot
    if gap > 4.0:
        for x in range(x_from, int(4 * W), int(ctx.get("green_spacing", 7))):  # trees on the green behind
            k += 1
            tree(x + rnd.uniform(-1.5, 1.5), D + gap / 2 + rnd.uniform(-3, 3), rnd.uniform(6, 9.5), coll,
                 f"Green tree {k}", role="street_tree")
    k = 0
    for x in range(max(x_from, int(-2 * W)) + 2, int(3 * W), int(ctx.get("rear_spacing", 5))):  # back gardens
        k += 1
        tree(x + rnd.uniform(-1, 1), D + rnd.uniform(1.6, 2.6), rnd.uniform(4.0, 6.0), coll, f"Rear tree {k}",
             role="garden_tree")
    keepout = build_context(coll, W, D, RD, paved)
    for i in range(ctx.get("far", 90)):  # a ring of trees further out, so the horizon is not empty
        a = rnd.uniform(0, math.tau)
        d = rnd.uniform(ctx.get("far_from", 48), ctx.get("far_to", 120))
        x, y = W / 2 + math.cos(a) * d, D / 2 + math.sin(a) * d
        if keepout.buffer(3).contains(Point(x, y)):
            continue
        tree(x, y, rnd.uniform(7, 12), coll, f"Far tree {i}", role="street_tree")


def build_neighbours(coll, plot_objs, RD, nb):
    """the row villas around this one: instances of this villa's own outside (no interiors), so they always
    match the design. Same row either side, the row across the street, and the row backing onto this one."""
    W, D = HOUSE["plot"]["width"], HOUSE["plot"]["depth"]
    src = neighbour_coll()
    glass = MAT.get("glass_neighbour")
    for cn in [LV[k]["name"] for k in LEVEL_KEYS] + ["Roof and terrace", "Facade"]:
        for ob in bpy.data.collections[cn].all_objects:
            if ob.name.endswith(" - glass"):  # no interiors next door: glass with drawn sheers behind it
                g = bpy.data.objects.new(ob.name + " (neighbour)", ob.data)
                src.objects.link(g)
                for slot in g.material_slots:
                    slot.link = "OBJECT"
                    slot.material = glass
            elif "far_twin" not in ob:  # plantings: the twin with fewer, bigger leaf sprays is already in src
                src.objects.link(ob)
    for ob in plot_objs:
        if isinstance(ob, bpy.types.Collection):
            for o in ob.all_objects:
                if "far_twin" not in o:
                    src.objects.link(o)
        elif "far_twin" not in ob:
            src.objects.link(ob)
    gap = nb.get("rear_gap", 14.0)
    for k in nb.get("same_row", []):
        instance(coll, f"Neighbour - same row {k:+d}", src, (k * W, 0, 0))
    for k in nb.get("opposite_row", []):
        instance(coll, f"Neighbour - across the street {k:+d}", src, ((k + 1) * W, -RD, 0), math.pi)
    for k in nb.get("rear_row", []):
        instance(coll, f"Neighbour - rear row {k:+d}", src, ((k + 1) * W, 2 * D + gap, 0), math.pi)
    for k in nb.get("behind_opposite_row", []):  # backing onto the row across the street, facing the next street
        instance(coll, f"Neighbour - behind the row across the street {k:+d}", src, (k * W, -RD - 2 * D, 0))
    for row in nb.get("rows", []):  # any other row: x of its first plot's street-side corner, a step per plot
        for j in range(row["count"]):
            x0 = row["x"] + j * row.get("step", W)
            instance(coll, f"Neighbour - {row['name']} {j + 1}", src, (x0, row["y"], 0), math.radians(row.get("rot", 0)))


def tree(x, y, h, coll, name, z=0.0, role="street_tree"):
    """a Poly Haven tree (linked, instanced) about h metres tall; falls back to a blob tree if not downloaded"""
    models = LAND.get("tree_models", {}).get(role) or LAND.get("tree_models", {}).get("street_tree", [])
    rnd = random.Random(int(x * 1000 + y * 7 + h * 13))
    if models:
        asset, cname, native = models[rnd.randrange(len(models))]
        c = link_coll(asset, cname)
        if c is not None:
            e = instance(coll, name, c, (x, y, z), rnd.uniform(0, math.tau), h / native)
            e["plant"] = asset
            return e
    bpy.ops.mesh.primitive_cylinder_add(radius=0.12, depth=h * 0.6, location=(x, y, z + h * 0.3))
    trunk = bpy.context.active_object
    trunk.data.materials.append(MAT.get("bark"))
    parts = [trunk]
    for _ in range(7):
        r = h * rnd.uniform(0.16, 0.24)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=r,
                                              location=(x + rnd.uniform(-1, 1) * h * 0.18, y + rnd.uniform(-1, 1) * h * 0.18,
                                                        z + h * rnd.uniform(0.6, 0.9)))
        ob = bpy.context.active_object
        ob.data.materials.append(MAT.get("leaves"))
        parts.append(ob)
    with bpy.context.temp_override(active_object=trunk, selected_editable_objects=parts):
        bpy.ops.object.join()
    trunk.name = name
    for c in trunk.users_collection:
        c.objects.unlink(trunk)
    coll.objects.link(trunk)
    leafy(trunk, 0.25)
    trunk.modifiers["subdiv"].levels = 1
    trunk.modifiers["subdiv"].render_levels = 2
    return trunk


def plan_underlays(coll):
    for key in LEVEL_KEYS:
        d = LV[key]
        img = bpy.data.images.load(str(ROOT3D / "source" / d["plan_image"]))
        img.filepath = bpy.path.relpath(str(ROOT3D / "source" / d["plan_image"]), start=str(ROOT3D))
        mat = bpy.data.materials.new(f"plan_{key}")
        nt = mat.node_tree
        nt.nodes.clear()
        tx = nt.nodes.new("ShaderNodeTexImage")
        tx.image = img
        em = nt.nodes.new("ShaderNodeEmission")
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(tx.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        x0, y0, x1, y1 = d["plan_image_extent"]
        mb = MB()
        z = FLOOR_Z[key] + 0.004
        mb.face([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], "concrete")
        ob = mb.finish(f"Plan underlay - {d['name']}", coll)
        ob.data.materials[0] = mat
        uvl = ob.data.uv_layers[0]
        for loop in ob.data.loops:
            v = ob.data.vertices[loop.vertex_index].co
            uvl.data[loop.index].uv = ((v.x - x0) / (x1 - x0), (v.y - y0) / (y1 - y0))
        ob.hide_render = True


def room_markers(coll):
    """an empty per room label: interior.blend uses these for cameras and the 360 tour"""
    for key in LEVEL_KEYS:
        L = LevelData(key)
        for r in L.rooms:
            ob = bpy.data.objects.new(f"Room - {LV[key]['name']} - {r['name']}", None)
            x, y = r["at"]
            reg = L.region_at(x, y)
            low = key == "ground" and L.outdoor.contains(Point(x, y)) and \
                sbox(*HOUSE["site_level_zones"][0]["rect"]).contains(Point(x, y))
            ob.location = (x, y, 0.0 if low else L.z)
            ob.empty_display_type, ob.empty_display_size = "SINGLE_ARROW", 0.4
            ob["room"], ob["level"] = r["name"], key
            ob["outdoor"] = bool(L.outdoor.contains(Point(x, y)))
            if reg:
                c = reg["poly"].representative_point() if not reg["poly"].contains(reg["poly"].centroid) else reg["poly"].centroid
                ob["centre"] = (c.x, c.y)
                ob["area_m2"] = round(reg["poly"].area, 2)
                ob["bounds"] = list(reg["poly"].bounds)
                ob["outline"] = [v for xy in reg["poly"].exterior.coords for v in xy]
                ob["ceiling_z"] = L.ceil
            coll.objects.link(ob)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.unit_settings.system = "METRIC"
    arch = new_coll("Architecture")
    for key in LEVEL_KEYS:
        build_level(LevelData(key), new_coll(LV[key]["name"], arch))
    build_stair(new_coll("Stair", arch))
    build_roof(new_coll("Roof and terrace", arch))
    build_facade(new_coll("Facade", arch))
    build_site(new_coll("Site", arch))
    import arch_details  # interior architectural details (coves, skirting, downlights, shower glass, ...)
    arch_details.build(new_coll("Interior details", arch), globals())
    pu = new_coll("Plan underlays", arch)
    plan_underlays(pu)
    rm = new_coll("Room markers", arch)
    room_markers(rm)
    rm.hide_render = True
    pu.hide_render = True
    # a quick look-around camera and light so the file is viewable on its own
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = 4
    so = bpy.data.objects.new("Sun", sun)
    so.rotation_euler = (math.radians(45), 0, math.radians(-35))
    scn.collection.objects.link(so)
    scn["generated_from"] = "source/house.json + source/design.json"
    bpy.context.preferences.filepaths.save_version = 0  # no architecture.blend1 backups
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT), compress=True)
    print("SAVED", OUT)


main()
