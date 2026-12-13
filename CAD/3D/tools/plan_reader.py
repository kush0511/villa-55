"""
Build a true-scale 3D model of the West Villa (Ground, First, Second floor Option 1) from the
architect's PDF plans, and an offline walk-through viewer.

Plan geometry (walls, openings, slab edges, cut-outs, stairs) is taken from the drawings at
their calibrated real scale.  Heights are NOT on the plans: they are the assumptions in
HEIGHTS below (change them and re-run).

Usage:  python build_3d.py
Writes: WestVilla_3D.glb, WestVilla_3D.html, debug/plan_<level>.png
"""
import base64
import io
import json
import math
import pathlib
import sys

import numpy as np
import pymupdf
import shapely
import trimesh
from PIL import Image, ImageDraw
from scipy import ndimage
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
PDF = ROOT / "35X45_WEST VILLA_UPDATED PLANS_11.02.2026.pdf"
sys.path.insert(0, str(HERE.parent.parent / "tools"))
from pdf_to_dxf import calibrate  # noqa: E402

IN = 0.0254  # inch -> metre (glTF units are metres)

# ---------------------------------------------------------------------------------------
# HEIGHTS (inches) - assumptions, not on the plans (stairs: 19 risers per floor;
# entry porch: 3 risers).
# ---------------------------------------------------------------------------------------
HEIGHTS = {
    "plinth": 18,            # GF finished floor above the parking/ground level (3 porch steps)
    "floor_to_floor": 120,   # 10'-0" = 19 risers x 6.32" (both stairs have 19 risers)
    "slab": 6,               # RCC slab thickness
    "door_head": 84,         # 7'-0"
    "window_sill": 36,       # 3'-0"
    "window_head": 84,       # 7'-0"
    "vent_sill": 60,         # small (<= 2'-6") toilet ventilators
    "roof_parapet": 36,      # 3'-0" around the main roof
    "terrace_parapet": 42,   # 3'-6" around the second-floor terrace
    "planter": 18,           # terrace planter boxes
    "compound_wall": 60,     # 5'-0" boundary wall
}

LEVELS = [  # name, page, second-floor option 1 only
    ("Ground floor", 0),
    ("First floor", 1),
    ("Second floor (Option 1)", 2),
]

# Features read off the drawings (page coordinates, pt).  See the notes beside each.
CUTOUT = {  # double-height void -> hole in the slab above (from P-SLABLINEH / walls)
    0: (655.20, 293.30, 712.60, 502.50),   # GF "CUTOUT / SKYLIGHT ABOVE" (dashed slab lines)
    1: (651.48, 273.99, 708.84, 503.19),   # FF "CUT OUT / SKYLIGHT ABOVE"
}
# Corrections after checking every detected opening against the sheets (page pt, kind).
# "glass" = full-height glazing / sliding door.
OPENING_FIXES = {
    0: [((675.4, 937.5), "opening"),   # gate gap in the compound wall
        ((502.3, 821.9), "opening"),   # wardrobe niche, open to the guest bedroom
        ((547.3, 616.85), "door")],    # guest bedroom door
    1: [((442.2, 368.2), "door"),      # Suite-01 door
        ((232.8, 617.6), "window"),    # stair windows into the lounge
        ((310.9, 617.6), "window"),
        ((398.5, 422.6), "door"),      # lift door
        ((484.1, 550.7), "door"),      # Bedroom-02 door
        ((598.5, 597.6), "opening"),
        ((567.2, 798.8), "glass"),     # balcony sliding door
        ((646.0, 353.8), "window")],   # toilet window onto the cut-out
    2: [((435.85, 370.6), "door"),     # Suite 2 door
        ((185.85, 370.6), "opening"),  # study alcove, open to the suite
        ((646.5, 355.6), "window"),    # study / home office window onto the passageway
        ((646.5, 553.7), "glass")],    # lounge to passageway
}
# Glazing drawn without wall lines (page pt polyline), full height to the door head
GLASS_RUNS = {
    1: [[(138.1, 755.0), (138.1, 854.7), (329.0, 854.7)]],   # first-floor lounge, west + south
}
# Thin wall-outline bars under the second-floor south glazing (stair + lounge): sills, not walls
SILL_BAND = {2: {"y": (612.0, 640.0), "x": (180.0, 720.0), "height": 6}}
SF_SKYLIGHT_GLASS = (669.36, 305.07, 708.12, 506.19)  # p2: walk-on glass skylight in passageway
SF_TERRACE = {  # p2, outdoor party area
    "outer": (136.44, 637.59, 717.72, 809.67),
    "inner": (142.92, 637.59, 711.24, 803.19),
    "planting_free": (178.44, 637.59, 675.72, 767.67),
}
SF_ENCLOSED_LIMIT = {"max_y": 637.59, "max_x": 649.92}  # roof covers SF rooms (not terrace/passage)


# ---------------------------------------------------------------------------------------
def to_in(cal):
    k, L, B = cal["k"], cal["left"], cal["bottom"]
    return lambda x, y: ((x - L) / k, (B - y) / k)


def rect_in(T, r):
    (x0, y0), (x1, y1) = T(r[0], r[3]), T(r[2], r[1])
    return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def subpaths(items):
    subs, cur, pts = [], None, []
    for it in items:
        if it[0] == "re":
            r = it[1]
            subs.append([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)])
            continue
        if it[0] == "qu":
            q = it[1]
            subs.append([tuple(q.ul), tuple(q.ur), tuple(q.lr), tuple(q.ll)])
            continue
        a, b = tuple(it[1]), tuple(it[-1])
        if cur is None or abs(a[0] - cur[0]) > 1e-3 or abs(a[1] - cur[1]) > 1e-3:
            if len(pts) > 2:
                subs.append(pts)
            pts = [a]
        if it[0] == "c":
            p0, c1, c2, p3 = (np.array(tuple(p)) for p in it[1:])
            for t in np.linspace(0, 1, 9)[1:]:
                pts.append(tuple((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * c1 +
                                 3 * (1 - t) * t ** 2 * c2 + t ** 3 * p3))
        else:
            pts.append(b)
        cur = b
    if len(pts) > 2:
        subs.append(pts)
    return subs


class Level:
    RES = 0.5  # raster resolution for opening detection, inches

    def __init__(self, pdf, name, page_no):
        self.name, self.pn = name, page_no
        self.page = pdf[page_no]
        self.cal = calibrate(self.page)
        self.T = to_in(self.cal)
        self.drawings = self.page.get_drawings()
        self.walls = self.read_walls()
        self.doorwin = self.read_layer_segments(("P-DOORWIN", "P-DOORWIN PARTITION", "P-WALLO-EL3"))
        self.arcs = self.read_arcs()
        self.openings = self.find_openings()
        self.plate = self.floor_plate()
        self.classify_openings()

    # ---- inputs ------------------------------------------------------------------------
    def read_walls(self):
        polys = []
        for d in self.drawings:
            if d["type"] != "s" or d.get("color") != (0, 0, 0):
                continue
            if abs((d.get("width") or 0) - 0.72) > 0.02 or d["rect"].y0 > 1080:
                continue
            for sp in subpaths(d["items"]):
                p = Polygon([self.T(*q) for q in sp]).buffer(0)
                if p.area > 4:
                    polys.append(p)
        return unary_union(polys)

    def read_layer_segments(self, layers):
        segs = []
        for d in self.drawings:
            lay = (d.get("layer") or "0").split("$0$")[-1]
            if lay not in layers or d["type"] == "f":
                continue
            for it in d["items"]:
                if it[0] == "l":
                    segs.append((self.T(*it[1]), self.T(*it[2])))
                elif it[0] in ("re", "qu"):
                    q = it[1].quad if it[0] == "re" else it[1]
                    c = [self.T(*tuple(v)) for v in (q.ul, q.ur, q.lr, q.ll)]
                    segs += [(c[j], c[(j + 1) % 4]) for j in range(4)]
        return segs

    def read_arcs(self):
        """door swings: thin curves, drawn either as Beziers or as chains of short lines"""
        arcs = []
        skip = ("PEOPLE", "TREE", "LANDSCAPE", "FURN", "PLUMB", "HATCH", "TXT", "CAR", "STAIR")
        for d in self.drawings:
            if d["type"] != "s" or (d.get("width") or 0) > 0.3:
                continue
            lay = (d.get("layer") or "0").split("$0$")[-1]
            if any(k in lay for k in skip):
                continue
            chain = []
            for it in d["items"] + [("end",)]:
                short = it[0] == "l" and math.dist(it[1], it[2]) < 6 * self.cal["k"]
                if it[0] == "c" or short:
                    chain += [self.T(*tuple(it[1])), self.T(*tuple(it[-1]))]
                    continue
                if len(chain) >= 8 or (chain and any(i[0] == "c" for i in d["items"])):
                    xs, ys = zip(*chain)
                    w, h = max(xs) - min(xs), max(ys) - min(ys)
                    if 15 <= max(w, h) <= 60 and min(w, h) >= 0.3 * max(w, h):
                        arcs.append(box(min(xs), min(ys), max(xs), max(ys)))
                chain = []
        return arcs

    # ---- openings: pair each wall end face (jamb) with the face it looks at ----------------
    def find_openings(self):
        from shapely.geometry.polygon import orient
        edges = []  # (axis_of_normal, sign, pos, lo, hi, length)
        for g in getattr(self.walls, "geoms", [self.walls]):
            g = orient(g, 1)
            for ring in [g.exterior, *g.interiors]:
                c = list(ring.coords)
                for (x0, y0), (x1, y1) in zip(c, c[1:]):
                    dx, dy = x1 - x0, y1 - y0
                    ln = math.hypot(dx, dy)
                    if ln < 1.0:
                        continue
                    nx, ny = dy / ln, -dx / ln          # outward normal (out of the wall)
                    if abs(nx) > 0.999:                  # vertical face, looks east/west
                        edges.append(("x", 1 if nx > 0 else -1, (x0 + x1) / 2,
                                      min(y0, y1), max(y0, y1), ln))
                    elif abs(ny) > 0.999:                # horizontal face, looks north/south
                        edges.append(("y", 1 if ny > 0 else -1, (y0 + y1) / 2,
                                      min(x0, x1), max(x0, x1), ln))
        found = {}
        for ax, sg, pos, lo, hi, ln in edges:
            if not (2.5 <= ln <= 12.5):
                continue                                 # only wall ends start a search
            best = None
            for ax2, sg2, pos2, lo2, hi2, ln2 in edges:
                if ax2 != ax or sg2 != -sg:
                    continue
                d = (pos2 - pos) * sg
                if not (17 <= d <= 200):
                    continue
                ov = min(hi, hi2) - max(lo, lo2)
                if ov < 0.6 * ln:
                    continue
                if best is None or d < best[0]:
                    best = (d, pos2, lo2, hi2, ln2)
            if best is None:
                continue
            d, pos2, lo2, hi2, ln2 = best
            if ln2 <= 12.5:  # jamb to jamb: span the thicker wall
                a0, a1 = min(lo, lo2), max(hi, hi2)
            else:
                a0, a1 = lo, hi
            p0, p1 = sorted((pos, pos2))
            poly = box(p0, a0, p1, a1) if ax == "x" else box(a0, p0, a1, p1)
            if poly.buffer(-0.6).intersection(self.walls).area > 1.0:
                continue                                 # something is in the way
            # a real opening has air on both long sides; a strip running along a wall face
            # (jamb paired across a room) does not
            if ax == "x":
                sides = (box(p0 + 1, a0 - 1.5, p1 - 1, a0 - 0.2), box(p0 + 1, a1 + 0.2, p1 - 1, a1 + 1.5))
            else:
                sides = (box(a0 - 1.5, p0 + 1, a0 - 0.2, p1 - 1), box(a1 + 0.2, p0 + 1, a1 + 1.5, p1 - 1))
            if any(sd.intersection(self.walls).area > 0.3 * sd.area for sd in sides):
                continue
            key = (ax, round(p0), round(p1), round(a0), round(a1))
            found[key] = {"poly": poly, "axis": "x" if ax == "x" else "y",
                          "length": p1 - p0, "thick": a1 - a0}
        out = list(found.values())
        return out

    def classify_openings(self):
        outside = box(-50, -50, 470, 590).difference(self.plate)
        keep = []
        for o in self.openings:
            x0, y0, x1, y1 = o["poly"].bounds
            if o["axis"] == "x":
                sides = (box(x0, y0 - 14, x1, y0 - 1), box(x0, y1 + 1, x1, y1 + 14))
            else:
                sides = (box(x0 - 14, y0, x0 - 1, y1), box(x1 + 1, y0, x1 + 14, y1))
            out_ = [sd.intersection(outside).area > 0.5 * sd.area for sd in sides]
            o["exterior"] = out_[0] != out_[1]
            o["kind"] = self.classify(o)
            keep.append(o)
        for pt, kind in OPENING_FIXES.get(self.pn, []):
            q = shapely.geometry.Point(self.T(*pt))
            hits = [o for o in keep if o["poly"].buffer(3).contains(q)]
            if not hits:
                print(f"  warning: no opening at {pt} on page {self.pn}")
            for o in hits:
                o["kind"] = kind
        self.openings = keep

    def classify(self, o):
        """door: a door swing touches the gap, or door linework in an interior gap of door
        width; window: any other gap in the outer wall (the architect's window linework sits
        there); opening: interior gap with nothing drawn in it (no geometry is made)."""
        band = o["poly"].buffer(1.0)
        total = 0.0
        for a, b in self.doorwin:
            seg = shapely.geometry.LineString([a, b])
            if band.intersects(seg):
                total += band.intersection(seg).length
        swing = any(a.intersects(o["poly"].buffer(2)) for a in self.arcs)
        if 20 <= o["length"] <= 60 and swing:
            return "door"
        if o["exterior"]:
            return "window"
        if 20 <= o["length"] <= 60 and total >= 1.0 * o["length"]:
            return "door"
        return "opening"

    # ---- floor plate -----------------------------------------------------------------------
    def floor_plate(self):
        tone = []
        for d in self.drawings:
            if "f" not in d["type"] or d.get("fill") is None:
                continue
            if tuple(round(v * 255) for v in d["fill"]) != (240, 240, 240):
                continue
            for sp in subpaths(d["items"]):
                p = Polygon([self.T(*q) for q in sp]).buffer(0)
                if p.area > 50:
                    tone.append(p)
        u = unary_union(tone + [self.walls] + [o["poly"] for o in self.openings])
        u = u.buffer(2, join_style=2).buffer(-2, join_style=2)
        geoms = getattr(u, "geoms", [u])
        plate = unary_union([Polygon(g.exterior) for g in geoms if g.area > 400])
        return plate.intersection(box(0, 0, 420, 540))


# ---------------------------------------------------------------------------------------
# mesh helpers  (plan x,y in inches; z up in inches) -> glTF metres, Y up
# ---------------------------------------------------------------------------------------
def to_gltf(mesh):
    v = mesh.vertices.copy()
    mesh.vertices = np.column_stack([v[:, 0], v[:, 2], -v[:, 1]]) * IN
    return mesh


def extrude(poly, z0, z1):
    out = []
    for g in getattr(poly, "geoms", [poly]):
        if g.is_empty or g.area < 0.5:
            continue
        m = trimesh.creation.extrude_polygon(g, z1 - z0)
        m.apply_translation((0, 0, z0))
        out.append(m)
    return trimesh.util.concatenate(out) if out else None


def flat(poly, z, uv_box=None):
    """flat top surface with plan UVs mapped onto the 420" x 540" plot"""
    out = []
    for g in getattr(poly, "geoms", [poly]):
        if g.is_empty or g.area < 0.5:
            continue
        v2, f = trimesh.creation.triangulate_polygon(g)
        v3 = np.column_stack([v2, np.full(len(v2), z)])
        m = trimesh.Trimesh(v3, f, process=False)
        if uv_box:
            m.metadata["uv"] = np.column_stack([v2[:, 0] / 420.0, v2[:, 1] / 540.0])
        out.append(m)
    if not out:
        return None
    uv = np.vstack([m.metadata["uv"] for m in out]) if uv_box else None
    m = trimesh.util.concatenate(out)
    if uv is not None:
        m.metadata["uv"] = uv
    return m


def material(rgba, rough=0.85, metal=0.0, double=False):
    return trimesh.visual.material.PBRMaterial(
        baseColorFactor=rgba, roughnessFactor=rough, metallicFactor=metal,
        doubleSided=double, alphaMode="BLEND" if rgba[3] < 255 else "OPAQUE")


def plan_texture(page, cal, dpi=170):
    clip = pymupdf.Rect(cal["left"], cal["top"], cal["right"], cal["bottom"])
    pix = page.get_pixmap(dpi=dpi, clip=clip)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


# ---------------------------------------------------------------------------------------
# Stair, read off the first-floor sheet (page 1, pt), where both flights are drawn in full.
# GF->FF and FF->SF are identical stacked U-stairs: 19 risers each (treads 01-18 + landing 19).
STAIR_C = (256.7, 545.7)                       # winder centre
STAIR_LOWER = ([393.6, 374.4, 355.3, 336.2, 317.2, 298.1, 278.9, 256.7], (552.0, 612.8))
STAIR_UPPER = ([256.7, 278.9, 298.1, 317.2, 336.2, 355.3, 374.4, 393.6], (479.6, 539.3))
STAIR_WINDERS = [[(256.7, 545.7), (256.7, 612.8), (202.4, 612.8)],
                 [(256.7, 545.7), (202.4, 612.8), (202.4, 545.7)],
                 [(256.7, 545.7), (202.4, 545.7), (202.4, 479.6)],
                 [(256.7, 545.7), (202.4, 479.6), (256.7, 479.6)]]
STAIR_SPINE = (256.7, 539.3, 393.6, 552.0)     # wall between the two flights
STAIR_RISERS = 19


def stair_cells(T):
    """[(polygon_in_inches, tread_number)] in walking order 1..18"""
    cells = []
    xs, (y0, y1) = STAIR_LOWER
    for i in range(7):
        cells.append(rect_in(T, (min(xs[i], xs[i + 1]), y0, max(xs[i], xs[i + 1]), y1)))
    for w in STAIR_WINDERS:
        cells.append(Polygon([T(*q) for q in w]))
    xs, (y0, y1) = STAIR_UPPER
    for i in range(7):
        cells.append(rect_in(T, (xs[i], y0, xs[i + 1], y1)))
    return [(c, n) for n, c in enumerate(cells, start=1)]


def stair_hole(T):
    """slab opening needed above a stair: winder zone + upper flight + spine"""
    return unary_union([rect_in(T, (202.4, 479.6, 393.6, 552.0)),
                        rect_in(T, (202.4, 479.6, 256.7, 612.8))])


def stair_mesh(T, z_bottom, rise_total, waist=7.0, rail=36.0):
    r = rise_total / STAIR_RISERS
    meshes, ceil = [], []
    for poly, n in stair_cells(T):
        top = z_bottom + n * r
        meshes.append(extrude(poly, top - waist, top))
        ceil.append((poly, top - waist))
    # spine wall: under each upper tread, up to rail height above it
    xs, _ = STAIR_UPPER
    for i in range(7):
        top = z_bottom + (12 + i) * r
        meshes.append(extrude(rect_in(T, (xs[i], STAIR_SPINE[1], xs[i + 1], STAIR_SPINE[3])),
                              z_bottom, top + rail))
    return trimesh.util.concatenate([m for m in meshes if m is not None]), ceil


def main():
    pdf = pymupdf.open(PDF)
    levels = [Level(pdf, n, p) for n, p in LEVELS]
    ST = levels[1].T  # stair geometry is read off the first-floor sheet
    Hh = HEIGHTS
    ftf, slab = Hh["floor_to_floor"], Hh["slab"]
    z_floor = [Hh["plinth"], Hh["plinth"] + ftf, Hh["plinth"] + 2 * ftf]
    z_roof = Hh["plinth"] + 3 * ftf

    scene = trimesh.Scene()
    mats = {
        "wall": material((236, 231, 222, 255)),
        "slab": material((178, 176, 172, 255)),
        "lintel": material((240, 238, 233, 255)),
        "glass": material((150, 200, 230, 90), rough=0.05, double=True),
        "ground": material((205, 214, 190, 255)),
        "stair": material((215, 205, 190, 255)),
        "parapet": material((235, 232, 226, 255)),
        "planter": material((120, 150, 90, 255)),
    }

    def add(mesh, name, mat):
        if mesh is None:
            return
        mesh = to_gltf(mesh)
        mesh.visual = trimesh.visual.TextureVisuals(material=mats[mat]) if mat in mats else mesh.visual
        scene.add_geometry(mesh, node_name=name, geom_name=name)

    def add_textured(mesh, name, img):
        if mesh is None:
            return
        uv = mesh.metadata["uv"]
        mesh = to_gltf(mesh)
        mat = trimesh.visual.material.PBRMaterial(baseColorTexture=img, roughnessFactor=0.9,
                                                  metallicFactor=0.0)
        mesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=mat)
        scene.add_geometry(mesh, node_name=name, geom_name=name)

    report = {"heights_in": Hh, "levels": []}
    textures = [plan_texture(lv.page, lv.cal) for lv in levels]

    # ground: the whole plot carries the ground-floor sheet (parking, landscape)
    plot = box(0, 0, 420, 540)
    add_textured(flat(plot, 0.2, uv_box=True), "L0_site_plan", textures[0])
    add(extrude(box(-600, -600, 1020, 1140).difference(plot), -1, 0), "site_surround", "ground")

    for i, lv in enumerate(levels):
        tag = f"L{i}"
        zf = z_floor[i]
        z_ceiling = (z_floor[i + 1] if i < 2 else z_roof) - slab
        # --- floor slab / plinth with holes for the stair and cut-out of the level below
        plate = lv.plate
        holes = []
        if i > 0:
            below = levels[i - 1]
            holes.append(stair_hole(ST))
            holes.append(rect_in(below.T, CUTOUT[below.pn]))
        plate_h = plate.difference(unary_union(holes)) if holes else plate
        if i == 0:
            add(extrude(plate_h, 0, zf - 0.5), f"{tag}_plinth", "slab")
        else:
            add(extrude(plate_h, zf - slab, zf - 0.5), f"{tag}_slab", "slab")
        add_textured(flat(plate_h, zf, uv_box=True), f"{tag}_floor_plan", textures[i])
        # --- stair up from this level; walls under it stop at the stair soffit
        walls = lv.walls
        if i < 2:
            st, ceil = stair_mesh(ST, zf, ftf)
            add(st, f"{tag}_stair", "stair")
            under = []
            for cell, zc in ceil:
                under.append(extrude(walls.intersection(cell), zf, zc))
            walls = walls.difference(unary_union([c for c, _ in ceil]))
            ms = [m for m in under if m is not None]
            if ms:
                add(trimesh.util.concatenate(ms), f"{tag}_walls_under_stair", "wall")
        # --- compound walls (ground floor, away from the house): 5'-0" high
        if i == 0:
            parts = getattr(walls, "geoms", [walls])
            near = lv.plate.buffer(3)
            comp = unary_union([g for g in parts if not g.intersects(near)])
            walls = unary_union([g for g in parts if g.intersects(near)])
            add(extrude(comp, 0, Hh["compound_wall"]), "L0_compound_wall", "parapet")
        # --- thin bars under glazing: low sills, with glass and a beam above
        sb = SILL_BAND.get(lv.pn)
        if sb:
            band = rect_in(lv.T, (sb["x"][0], sb["y"][0], sb["x"][1], sb["y"][1]))
            bars = [g for g in getattr(walls, "geoms", [walls])
                    if g.intersects(band) and min(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]) <= 8
                    and max(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]) >= 60]
            if bars:
                bars_u = unary_union(bars)
                walls = walls.difference(bars_u)
                add(extrude(bars_u, zf, zf + sb["height"]), f"{tag}_sills", "wall")
                gl = [extrude(box(b.bounds[0], (b.bounds[1] + b.bounds[3]) / 2 - 0.5, b.bounds[2],
                                  (b.bounds[1] + b.bounds[3]) / 2 + 0.5), zf + sb["height"], zf + Hh["door_head"])
                      for b in bars]
                add(trimesh.util.concatenate(gl), f"{tag}_sill_glass", "glass")
                add(extrude(bars_u, zf + Hh["door_head"], z_ceiling), f"{tag}_sill_beam", "lintel")
        # --- glazing drawn without walls
        runs = []
        for run in GLASS_RUNS.get(lv.pn, []):
            line = shapely.geometry.LineString([lv.T(*q) for q in run])
            runs.append(line.buffer(2, cap_style=2, join_style=2))
        if runs:
            ru = unary_union(runs)
            add(extrude(ru.buffer(-1.5, join_style=2), zf, zf + Hh["door_head"]), f"{tag}_glass_runs", "glass")
            add(extrude(ru, zf + Hh["door_head"], z_ceiling), f"{tag}_glass_runs_beam", "lintel")
        # --- walls
        add(extrude(walls, zf, z_ceiling), f"{tag}_walls", "wall")
        # --- openings
        counts = {"door": 0, "window": 0, "glass": 0, "opening": 0}
        lintels, sills, glass = [], [], []
        for o in lv.openings:
            k = o["kind"]
            counts[k] += 1
            if k == "opening":
                continue
            head = Hh["door_head"] if k in ("door", "glass") else Hh["window_head"]
            lintels.append(extrude(o["poly"], zf + head, z_ceiling))
            if k in ("window", "glass"):
                sill = Hh["window_sill"]
                if k == "glass":
                    sill = 0
                elif o["length"] <= 30:
                    sill = Hh["vent_sill"]
                elif o["length"] >= 72:
                    sill = 0  # wide glazed openings: full-height sliding doors / glazing
                if sill:
                    sills.append(extrude(o["poly"], zf, zf + sill))
                c = o["poly"].centroid
                if o["axis"] == "x":
                    pane = box(o["poly"].bounds[0], c.y - 0.5, o["poly"].bounds[2], c.y + 0.5)
                else:
                    pane = box(c.x - 0.5, o["poly"].bounds[1], c.x + 0.5, o["poly"].bounds[3])
                glass.append(extrude(pane, zf + sill, zf + head))
        for lst, nm, mt in ((lintels, "lintels", "lintel"), (sills, "sills", "wall"),
                            (glass, "glass", "glass")):
            ms = [m for m in lst if m is not None]
            if ms:
                add(trimesh.util.concatenate(ms), f"{tag}_{nm}", mt)
        report["levels"].append({"level": lv.name, "floor_z_in": zf, "ceiling_in": z_ceiling,
                                 "plate_area_sqft": round(plate.area / 144, 1),
                                 "openings": counts})
        debug_plan(lv, plate_h, HERE / "debug" / f"plan_L{i}.png")

    # --- second floor: walk-on glass skylight, terrace parapets/planters, roof
    sf = levels[2]
    zf = z_floor[2]
    add(extrude(rect_in(sf.T, SF_SKYLIGHT_GLASS), zf - 2, zf), "L2_floor_skylight_glass", "glass")
    outer, inner = rect_in(sf.T, SF_TERRACE["outer"]), rect_in(sf.T, SF_TERRACE["inner"])
    free = rect_in(sf.T, SF_TERRACE["planting_free"])
    add(extrude(outer.difference(inner), zf, zf + Hh["terrace_parapet"]), "L2_terrace_parapet",
        "parapet")
    add(extrude(inner.difference(free), zf, zf + Hh["planter"]), "L2_terrace_planters", "planter")
    lim = SF_ENCLOSED_LIMIT
    x_lim, y_lim = sf.T(lim["max_x"], lim["max_y"])
    enclosed = sf.plate.intersection(box(0, y_lim, x_lim, 540)).union(
        sf.walls.intersection(box(0, y_lim - 12, 420, 540)))
    enclosed = unary_union([Polygon(g.exterior) for g in getattr(enclosed, "geoms", [enclosed])
                            if g.area > 400])
    add(extrude(enclosed, z_roof - slab, z_roof), "roof_slab", "slab")
    ring = enclosed.difference(enclosed.buffer(-4.5, join_style=2))
    add(extrude(ring, z_roof, z_roof + Hh["roof_parapet"]), "roof_parapet", "parapet")

    glb = scene.export(file_type="glb")
    (HERE / "WestVilla_3D.glb").write_bytes(glb)
    report["roof_top_in"] = z_roof
    report["glb_mb"] = round(len(glb) / 1e6, 2)
    (HERE / "debug" / "build_report.json").write_text(json.dumps(report, indent=2))
    make_viewer(glb, report)
    print(json.dumps(report, indent=1))


def debug_plan(lv, plate, out):
    out.parent.mkdir(exist_ok=True)
    s = 2
    im = Image.new("RGB", (int(440 * s), int(560 * s)), "white")
    d = ImageDraw.Draw(im)
    P = lambda x, y: ((x + 10) * s, (550 - y) * s)
    for g in getattr(plate, "geoms", [plate]):
        d.polygon([P(*q) for q in g.exterior.coords], fill=(235, 235, 235), outline=(150, 150, 150))
        for h in g.interiors:
            d.polygon([P(*q) for q in h.coords], fill=(255, 255, 255), outline=(150, 150, 150))
    for g in getattr(lv.walls, "geoms", [lv.walls]):
        d.polygon([P(*q) for q in g.exterior.coords], fill=(40, 40, 40))
    col = {"glass": (150, 0, 200), "door": (220, 120, 0), "window": (0, 120, 220), "opening": (0, 170, 0)}
    for o in lv.openings:
        x0, y0, x1, y1 = o["poly"].bounds
        d.rectangle([P(x0, y1), P(x1, y0)], fill=col[o["kind"]])
    d.text((10, 10), f"{lv.name}: walls black, doors orange, windows blue, open gaps green",
           fill="black")
    im.save(out)


def make_viewer(glb, report):
    lib = HERE / "lib"
    js = "\n".join((lib / f).read_text(encoding="utf-8") for f in
                   ("three.min.js", "GLTFLoader.js", "OrbitControls.js", "PointerLockControls.js"))
    tpl = (HERE / "viewer_template.html").read_text(encoding="utf-8")
    html = (tpl.replace("/*__THREE_LIBS__*/", js)
               .replace("__GLB_BASE64__", base64.b64encode(glb).decode())
               .replace("__REPORT_JSON__", json.dumps(report)))
    (HERE / "WestVilla_3D.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
