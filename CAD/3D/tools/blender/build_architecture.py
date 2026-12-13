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
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT3D = HERE.parent.parent
sys.path.append(str(HERE / "_pylib"))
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
                               sbox(s2["roofed_until_x"], s2["roofed_until_y"], 99, 99)])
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
    cover = sbox(-1, s2["roofed_until_y"], s2["roofed_until_x"], 99)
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
    planter(inner.difference(free), z, H["planter"], DESIGN["terrace"]["planter_plant"], coll, "Terrace planters")
    # walk-on glass over the double-height cut-out
    mb = MB()
    for v in HOUSE["voids"]:
        mb.prism(sbox(*v["rect"]), z - 0.05, z, "glass")
    mb.finish("Second floor - walk-on glass skylight", coll)


def planter(poly, z, h, plant, coll, name, trailing=False):
    mb = MB()
    shell = poly.difference(poly.buffer(-0.08, join_style=2))
    mb.prism(shell, z, z + h, DESIGN["exterior_default"])
    mb.prism(poly.buffer(-0.08, join_style=2), z, z + h - 0.06, "soil", bottom="none")
    mb.finish(name, coll)
    if plant in ("hedge", "shrub"):
        top = poly.buffer(-0.1, join_style=2)
        if top.is_empty:
            return
        mbp = MB()
        mbp.prism(top, z + h - 0.06, z + h + (0.35 if plant == "hedge" else 0.5), "hedge")
        ob = mbp.finish(name + " - plants", coll)
        if ob:
            leafy(ob, 0.06)
        if trailing:
            hang = poly.exterior.difference(poly.buffer(-0.001).exterior.buffer(0))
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
        planter(sbox(*p["rect"]), z, p["height"], p["plant"], coll, p["name"], p.get("trailing", False))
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


def build_site(coll):
    s = DESIGN["site"]
    W, D = HOUSE["plot"]["width"], HOUSE["plot"]["depth"]
    gl = LevelData("ground")
    mb = MB()
    plot = sbox(0, 0, W, D)
    mb.flat(plot.difference(gl.plate), 0.0, s["plot_ground"])
    mb.flat(sbox(-30, -s["road_depth"] - 30, W + 30, D + 30).difference(sbox(-30, -s["road_depth"], W + 30, 0))
            .difference(plot), -0.01, "lawn")
    mb.finish("Site - ground", coll)
    mb = MB()
    mb.box(-30, -s["road_depth"], -0.1, W + 30, -2.0, -0.02, "asphalt")
    mb.box(-30, -2.0, -0.1, W + 30, 0.0, 0.05, "paver_stone")
    mb.finish("Site - road and footpath", coll)
    # entry steps
    mb = MB()
    for st in HOUSE["porch_steps"]:
        mb.box(*st["rect"][:2], 0.0, *st["rect"][2:], st["top_z"], "paver_stone")
    mb.finish("Site - entry steps", coll)
    for i, (x, y, h) in enumerate(s.get("trees", [])):
        tree(x, y, h, coll, f"Site - tree {i + 1}")
    for i, (x, y, r) in enumerate(s.get("shrubs", [])):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=r, location=(x, y, r * 0.9))
        ob = bpy.context.active_object
        ob.name = f"Site - shrub {i + 1}"
        for c in ob.users_collection:
            c.objects.unlink(ob)
        coll.objects.link(ob)
        ob.data.materials.append(MAT.get("hedge"))
        leafy(ob, 0.05)


def tree(x, y, h, coll, name):
    bpy.ops.mesh.primitive_cylinder_add(radius=0.12, depth=h * 0.6, location=(x, y, h * 0.3))
    trunk = bpy.context.active_object
    trunk.data.materials.append(MAT.get("bark"))
    parts = [trunk]
    import random
    rnd = random.Random(int(x * 100 + y))
    for _ in range(7):
        r = h * rnd.uniform(0.16, 0.24)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=r,
                                              location=(x + rnd.uniform(-1, 1) * h * 0.18, y + rnd.uniform(-1, 1) * h * 0.18,
                                                        h * rnd.uniform(0.6, 0.9)))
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
