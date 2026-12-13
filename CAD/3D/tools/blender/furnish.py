"""
Furnish interior.blend from source/furniture.json.

    blender -b interior.blend -P tools/blender/furnish.py

Rebuilds the collection "Furnishing (furniture.json)" inside "Interior design" and saves
interior.blend. Anything you placed by hand in the other Interior design collections is kept.

Two kinds of item:
  * Poly Haven models (CC0, downloaded by tools/fetch_assets.py into assets/models/) are linked,
    not copied, and placed as collection instances: {"asset": "side_table_01", "at": [x, y], ...}
  * Pieces Poly Haven does not have (sofas, beds, wardrobes, kitchen, vanities, rugs, curtains)
    are built here from simple shapes with bevelled edges: {"make": "bed", ...}

Every item faces -y in its own frame (the Poly Haven convention). "front" (N/S/E/W) or "rot"
(degrees, anticlockwise) or "face": [x, y] (a point to look at) turns it in the plan.
Coordinates are plan metres, the same as house.json; heights are above the item's floor.
"""
import bpy
import bmesh
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scene_setup as S  # noqa: E402
import materials as MAT  # noqa: E402
from shapely.geometry import Polygon, Point  # noqa: E402

ROOT3D = S.ROOT3D
HOUSE = json.loads((ROOT3D / "source" / "house.json").read_text())
FURN = json.loads((ROOT3D / "source" / "furniture.json").read_text())
ASSETS = ROOT3D / "assets" / "models"
FLOOR_Z = {k: v["floor_z"] for k, v in HOUSE["levels"].items()}
SLAB = HOUSE["heights"]["slab"]
CEIL_Z = {"ground": FLOOR_Z["first"] - SLAB, "first": FLOOR_Z["second"] - SLAB, "second": 9.51 - SLAB}
COLL_NAME = "Furnishing (furniture.json)"
FRONT_ROT = {"S": 0, "E": 90, "N": 180, "W": 270}
# which world side is the piece's own left (-x) / right (+x), by the way it faces
SIDES = {"S": {"W": "L", "E": "R"}, "N": {"E": "L", "W": "R"}, "E": {"S": "L", "N": "R"}, "W": {"N": "L", "S": "R"}}


# =============================================================== geometry
class Piece:
    """boxes, cylinders and prisms in the piece's own frame, grouped by edge softness"""

    def __init__(self):
        self.groups = {}  # bevel width -> (bmesh, uv layer, [materials])

    def _g(self, soft):
        if soft not in self.groups:
            bm = bmesh.new()
            self.groups[soft] = (bm, bm.loops.layers.uv.new("UVMap"), [])
        return self.groups[soft]

    def face(self, pts, mat, soft, verts=None):
        bm, uvl, mats = self._g(soft)
        vs = verts or [bm.verts.new(p) for p in pts]
        try:
            f = bm.faces.new(vs)
        except ValueError:
            return
        if mat not in mats:
            mats.append(mat)
        f.material_index = mats.index(mat)
        f.normal_update()
        n = f.normal
        for lp in f.loops:
            x, y, z = lp.vert.co
            lp[uvl].uv = (x, y) if abs(n.z) > 0.7 else ((y, z) if abs(n.x) > abs(n.y) else (x, z))

    def _verts(self, pts, soft):
        bm = self._g(soft)[0]
        return [bm.verts.new(p) for p in pts]

    def box(self, x0, y0, z0, x1, y1, z1, mat, soft=0.004):
        """closed box (shared vertices, so bevel and subdivision work)"""
        if x1 - x0 < 1e-4 or y1 - y0 < 1e-4 or z1 - z0 < 1e-4:
            return
        v = self._verts([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], soft)
        for a, b, c, d in ((4, 5, 6, 7), (3, 2, 1, 0), (0, 1, 5, 4), (2, 3, 7, 6), (3, 0, 4, 7), (1, 2, 6, 5)):
            self.face(None, mat, soft, [v[a], v[b], v[c], v[d]])

    def prism(self, ring, z0, z1, mat, soft=0.004):
        """simple polygon ring [(x, y), ...] anticlockwise, extruded z0..z1 (closed)"""
        n = len(ring)
        lo = self._verts([(x, y, z0) for x, y in ring], soft)
        hi = self._verts([(x, y, z1) for x, y in ring], soft)
        self.face(None, mat, soft, hi)
        self.face(None, mat, soft, lo[::-1])
        for i in range(n):
            j = (i + 1) % n
            self.face(None, mat, soft, [lo[i], lo[j], hi[j], hi[i]])

    def cyl(self, cx, cy, z0, z1, r, mat, soft=0.004, seg=32, ry=None):
        ry = ry or r
        self.prism([(cx + r * math.cos(2 * math.pi * k / seg), cy + ry * math.sin(2 * math.pi * k / seg))
                    for k in range(seg)], z0, z1, mat, soft)

    def finish(self, name, coll, loc, rot_deg):
        root = bpy.data.objects.new(name, None)
        root.empty_display_size = 0.3
        root.location = loc
        root.rotation_euler = (0, 0, math.radians(rot_deg))
        coll.objects.link(root)
        for soft, (bm, _, mats) in self.groups.items():
            me = bpy.data.meshes.new(name)
            bm.to_mesh(me)
            bm.free()
            for m in mats:
                me.materials.append(MAT.get(m))
            for p in me.polygons:
                p.use_smooth = soft >= 0.02
            ob = bpy.data.objects.new(f"{name} ({'soft' if soft >= 0.02 else 'hard'})", me)
            ob.parent = root
            coll.objects.link(ob)
            if soft > 0:
                bv = ob.modifiers.new("Bevel", "BEVEL")
                bv.width = soft
                bv.segments = 2 if soft >= 0.05 else (4 if soft >= 0.02 else 2)
                bv.limit_method = "ANGLE"
                bv.use_clamp_overlap = True
                bv.harden_normals = soft < 0.02
            if soft >= 0.05:  # cushions and pillows: puff them up
                sd = ob.modifiers.new("Soft", "SUBSURF")
                sd.levels, sd.render_levels = 1, 2
        return root


def lamp_light(coll, name, loc, watts, size=0.08, color=(1.0, 0.8, 0.58)):
    ld = bpy.data.lights.new(name, "POINT")
    ld.energy, ld.shadow_soft_size, ld.color = watts, size, color
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    coll.objects.link(ob)
    return ob


# =============================================================== pieces (own frame: front is -y, floor z = 0)
def sofa(p, w, d, h=0.78, seat=0.44, fabric="fabric_oat", arms=(), backs=("B",), cushions=True, base="walnut"):
    """one sofa module. arms/backs: any of L (-x), R (+x), B (back, +y)"""
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    t = 0.2  # back/arm thickness
    p.box(x0 + 0.03, y0 + 0.03, 0.0, x1 - 0.03, y1 - 0.03, 0.09, base, 0.004)  # recessed plinth
    p.box(x0, y0, 0.09, x1, y1, 0.26, fabric, 0.03)                               # upholstered base
    sx0 = x0 + (t if "L" in arms or "L" in backs else 0)
    sx1 = x1 - (t if "R" in arms or "R" in backs else 0)
    sy1 = y1 - (t if "B" in backs else 0)
    if cushions:
        n = max(1, round((sx1 - sx0) / 0.95))
        step = (sx1 - sx0) / n
        for k in range(n):
            p.box(sx0 + k * step + 0.005, y0 + 0.01, 0.26, sx0 + (k + 1) * step - 0.005, sy1, seat, fabric, 0.05)
    if "B" in backs:
        p.box(x0, y1 - t, 0.26, x1, y1, h, fabric, 0.06)
    if "L" in backs:
        p.box(x0, y0, 0.26, x0 + t, y1, h, fabric, 0.06)
    if "R" in backs:
        p.box(x1 - t, y0, 0.26, x1, y1, h, fabric, 0.06)
    for a in arms:
        if a in backs:
            continue
        ax0, ax1 = (x0, x0 + t) if a == "L" else (x1 - t, x1)
        p.box(ax0, y0, 0.26, ax1, y1 - (t if "B" in backs else 0), seat + 0.16, fabric, 0.05)


def curved_sofa(p, cx, cy, r_in, depth, a0, a1, fabric="fabric_cocoa", h=0.76, seat=0.44):
    """an arc of sofa around (cx, cy), seats facing the centre; built in plan coordinates"""
    steps = max(6, int(abs(a1 - a0) / 6))
    ro, rb = r_in + depth, r_in + depth - 0.24

    def ring(ra, rb_, aa, ab):
        A, B = math.radians(aa), math.radians(ab)
        return [(cx + ra * math.cos(A), cy + ra * math.sin(A)), (cx + rb_ * math.cos(A), cy + rb_ * math.sin(A)),
                (cx + rb_ * math.cos(B), cy + rb_ * math.sin(B)), (cx + ra * math.cos(B), cy + ra * math.sin(B))]
    for k in range(steps):
        aa = a0 + (a1 - a0) * k / steps
        ab = a0 + (a1 - a0) * (k + 1) / steps
        p.prism(ring(r_in + 0.03, ro - 0.03, aa, ab), 0.0, 0.09, "walnut", 0.0)
        p.prism(ring(r_in, ro, aa, ab), 0.09, 0.27, fabric, 0.0)
        p.prism(ring(rb, ro, aa, ab), 0.27, h, fabric, 0.0)
    nseat = max(2, round(abs(a1 - a0) / 35))
    for k in range(nseat):
        aa = a0 + (a1 - a0) * k / nseat + 0.6
        ab = a0 + (a1 - a0) * (k + 1) / nseat - 0.6
        sub = 6
        for j in range(sub):
            p.prism(ring(r_in + 0.01, rb, aa + (ab - aa) * j / sub, aa + (ab - aa) * (j + 1) / sub), 0.27, seat,
                    fabric, 0.0)
    for a in (a0, a1):  # rounded ends
        A = math.radians(a)
        mx, my = cx + (r_in + depth / 2) * math.cos(A), cy + (r_in + depth / 2) * math.sin(A)
        p.cyl(mx, my, 0.09, seat + 0.14, depth / 2, fabric, 0.0, 24)


def bed(p, w, l, fabric_base="fabric_taupe", bedding="fabric_linen", throw="fabric_oat"):
    """bed with the head at +y; l includes the 80 mm upholstered headboard"""
    x0, x1, y0, y1 = -w / 2, w / 2, -l / 2, l / 2
    hb = y1 - 0.09
    p.box(x0 - 0.06, hb, 0.0, x1 + 0.06, y1, 1.12, fabric_base, 0.04)          # headboard
    p.box(x0 + 0.05, y0 + 0.05, 0.0, x1 - 0.05, hb - 0.02, 0.1, "walnut", 0.004)  # recessed plinth
    p.box(x0, y0, 0.1, x1, hb, 0.34, fabric_base, 0.03)                         # base
    p.box(x0 + 0.02, y0 + 0.02, 0.34, x1 - 0.02, hb - 0.01, 0.56, bedding, 0.05)   # mattress
    p.box(x0 - 0.02, y0 - 0.02, 0.5, x1 + 0.02, hb - 0.6, 0.6, bedding, 0.05)   # duvet over the mattress
    p.box(x0 - 0.03, y0 - 0.03, 0.55, x1 + 0.03, y0 + 0.55, 0.605, throw, 0.02)  # throw at the foot
    npil = 2 if w < 1.7 else 3
    pw = (w - 0.14) / npil
    for k in range(npil):                                                     # pillows, then cushions
        px = x0 + 0.07 + k * pw
        p.box(px + 0.02, hb - 0.42, 0.56, px + pw - 0.02, hb - 0.06, 0.74, bedding, 0.07)
    for k in range(2):
        px = -0.5 + k * 0.52
        p.box(px, hb - 0.52, 0.6, px + 0.48, hb - 0.38, 0.95, "fabric_sage" if k else fabric_base, 0.06)


def nightstand(p, w=0.5, d=0.42, h=0.5, lamp=True):
    p.box(-w / 2, -d / 2, 0.08, w / 2, d / 2, h, "walnut", 0.006)
    p.box(-w / 2 + 0.03, -d / 2 + 0.03, 0.0, w / 2 - 0.03, d / 2 - 0.03, 0.08, "matte_black", 0.002)
    p.box(-w / 2 + 0.02, -d / 2 - 0.003, h - 0.17, w / 2 - 0.02, -d / 2, h - 0.03, "walnut", 0.003)  # drawer front
    p.box(-0.08, -d / 2 - 0.012, h - 0.11, 0.08, -d / 2 - 0.003, h - 0.095, "brushed_brass", 0.002)
    if lamp:
        p.cyl(0.08, 0.04, h, h + 0.3, 0.07, "ceramic_white", 0.01, 24)
        p.cyl(0.08, 0.04, h + 0.28, h + 0.5, 0.16, "fabric_linen", 0.005, 32)


def wardrobe(p, w, d, h=2.4, body="lacquer_greige", door=0.5):
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    p.box(x0, y0 + 0.03, 0.0, x1, y1, 0.08, "matte_black", 0.002)
    p.box(x0, y0 + 0.02, 0.08, x1, y1, h, body, 0.003)
    n = max(1, round(w / door))
    dw = w / n
    for k in range(n):
        dx0 = x0 + k * dw + 0.002
        dx1 = x0 + (k + 1) * dw - 0.002
        p.box(dx0, y0, 0.085, dx1, y0 + 0.02, h - 0.005, body, 0.002)
        hx = dx1 - 0.05 if k % 2 == 0 else dx0 + 0.05
        p.box(hx - 0.008, y0 - 0.025, 0.9, hx + 0.008, y0, 1.5, "brushed_brass", 0.003)


def counter(p, w, d, h=0.9, body="lacquer_greige", top="quartz_white", sink=None, hob=None, upper=False,
            upper_body="walnut", tall=None):
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    p.box(x0, y0 + 0.06, 0.0, x1, y1, 0.1, "matte_black", 0.002)
    p.box(x0, y0 + 0.02, 0.1, x1, y1, h - 0.04, body, 0.003)
    n = max(1, round(w / 0.6))
    dw = w / n
    for k in range(n):
        dx0, dx1 = x0 + k * dw + 0.002, x0 + (k + 1) * dw - 0.002
        p.box(dx0, y0, 0.105, dx1, y0 + 0.02, h - 0.045, body, 0.002)
        p.box(dx0 + 0.05, y0 - 0.02, h - 0.1, dx1 - 0.05, y0, h - 0.085, "brushed_brass", 0.002)
    p.box(x0 - 0.01, y0 - 0.02, h - 0.04, x1 + 0.01, y1, h, top, 0.004)
    if sink is not None:
        sx = sink
        p.box(sx - 0.38, -0.21, h, sx + 0.38, 0.19, h + 0.002, "chrome", 0.001)
        p.box(sx - 0.35, -0.18, h + 0.002, sx + 0.35, 0.16, h + 0.003, "matte_black", 0.0)
        p.cyl(sx, 0.24, h, h + 0.32, 0.016, "chrome", 0.002, 16)
        p.box(sx - 0.012, 0.03, h + 0.29, sx + 0.012, 0.25, h + 0.32, "chrome", 0.002)
    if hob is not None:
        p.box(hob - 0.3, -0.25, h, hob + 0.3, 0.25, h + 0.006, "black_glass", 0.002)
    if upper:
        p.box(x0, y1 - 0.35, 1.55, x1, y1, 2.3, upper_body, 0.003)
        p.box(x0, y1 - 0.36, 1.5, x1, y1 - 0.34, 1.52, "lamp_glow", 0.0)  # under-cabinet strip
    if tall:  # tall unit (fridge / pantry) at local x range
        tx0, tx1 = tall
        p.box(tx0, y0 + 0.02, 0.0, tx1, y1, 2.3, body, 0.003)
        p.box(tx0 + 0.002, y0, 0.1, (tx0 + tx1) / 2 - 0.002, y0 + 0.02, 2.3, body, 0.002)
        p.box((tx0 + tx1) / 2 + 0.002, y0, 0.1, tx1 - 0.002, y0 + 0.02, 2.3, body, 0.002)


def desk(p, w, d, h=0.75, top="walnut", legs="matte_black"):
    p.box(-w / 2, -d / 2, h - 0.035, w / 2, d / 2, h, top, 0.004)
    for sx in (-w / 2 + 0.03, w / 2 - 0.05):
        p.box(sx, -d / 2 + 0.03, 0.0, sx + 0.02, d / 2 - 0.03, h - 0.035, legs, 0.002)


def table(p, w, d, h=0.75, top="walnut", base="walnut"):
    p.box(-w / 2, -d / 2, h - 0.04, w / 2, d / 2, h, top, 0.006)
    for sx in (-w / 2 + 0.25, w / 2 - 0.33):  # two slab legs, set in from the ends
        p.box(sx, -d / 2 + 0.12, 0.0, sx + 0.08, d / 2 - 0.12, h - 0.04, base, 0.004)


def round_table(p, r, h=0.36, top="travertine", base="travertine"):
    p.cyl(0, 0, h - 0.05, h, r, top, 0.01, 48)
    p.cyl(0, 0, 0.0, h - 0.05, r * 0.55, base, 0.008, 40)


def box(p, w, d, h, mat="walnut", z=0.0, legs=False):
    if legs:
        for sx in (-w / 2 + 0.04, w / 2 - 0.06):
            for sy in (-d / 2 + 0.04, d / 2 - 0.06):
                p.box(sx, sy, z, sx + 0.025, sy + 0.025, z + 0.12, "matte_black", 0.002)
        z += 0.12
        h -= 0.12
    p.box(-w / 2, -d / 2, z, w / 2, d / 2, z + h, mat, 0.006)


def tv(p, w=1.45, h=0.83, z=1.0):
    p.box(-w / 2, -0.03, z, w / 2, 0.0, z + h, "matte_black", 0.003)
    p.box(-w / 2 + 0.006, -0.032, z + 0.006, w / 2 - 0.006, -0.03, z + h - 0.006, "black_glass", 0.0)


def rug(p, w, d, mat="rug_wool", round_=False):
    if round_:
        p.cyl(0, 0, 0.0, 0.012, w / 2, mat, 0.004, 64)
    else:
        p.box(-w / 2, -d / 2, 0.0, w / 2, d / 2, 0.012, mat, 0.004)


def vanity(p, w, d=0.5, top="quartz_white", body="walnut", basins=1, mirror=True):
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    p.box(x0, y0 + 0.02, 0.35, x1, y1, 0.82, body, 0.004)
    p.box(x0 - 0.01, y0, 0.82, x1 + 0.01, y1, 0.86, top, 0.004)
    for k in range(basins):
        bx = x0 + w * (k + 0.5) / basins
        p.cyl(bx, -0.02, 0.86, 1.0, 0.2, "ceramic_white", 0.015, 40, ry=0.16)
        p.cyl(bx, 0.16, 0.86, 1.15, 0.014, "chrome", 0.002, 16)
        p.box(bx - 0.01, 0.0, 1.12, bx + 0.01, 0.17, 1.14, "chrome", 0.002)
        if mirror:
            mw = min(0.8, w / basins - 0.1)
            p.box(bx - mw / 2, y1 - 0.025, 1.1, bx + mw / 2, y1, 1.95, "mirror", 0.004)
            p.box(bx - mw / 2, y1 - 0.03, 1.08, bx + mw / 2, y1 - 0.025, 1.1, "lamp_glow", 0.0)


def wc(p):
    p.box(-0.18, 0.12, 0.25, 0.18, 0.3, 0.42, "ceramic_white", 0.03)       # wall-hung body
    p.cyl(0.0, -0.08, 0.25, 0.42, 0.18, "ceramic_white", 0.02, 32, ry=0.26)
    p.cyl(0.0, -0.08, 0.42, 0.44, 0.185, "ceramic_white", 0.006, 32, ry=0.265)
    p.box(-0.1, 0.27, 1.0, 0.1, 0.3, 1.1, "chrome", 0.003)                 # flush plate


def shelf(p, w, d=0.35, h=2.1, mat="walnut", rows=5):
    t = 0.025
    for sx in (-w / 2, w / 2 - t):
        p.box(sx, -d / 2, 0.0, sx + t, d / 2, h, mat, 0.003)
    for k in range(rows + 1):
        z = 0.06 + k * (h - 0.09) / rows
        p.box(-w / 2 + t, -d / 2, z, w / 2 - t, d / 2, z + t, mat, 0.003)
    p.box(-w / 2 + t, d / 2 - 0.01, 0.0, w / 2 - t, d / 2, h, "lacquer_greige", 0.0)


def panel(p, w, h, mat="walnut", slats=True, z=0.0, t=0.04):
    """wall cladding, fluted when slats"""
    if not slats:
        p.box(-w / 2, -t, z, w / 2, 0.0, z + h, mat, 0.003)
        return
    p.box(-w / 2, -0.012, z, w / 2, 0.0, z + h, "matte_black", 0.0)
    n = int(w / 0.06)
    sw = w / n
    for k in range(n):
        p.box(-w / 2 + k * sw + 0.006, -t, z, -w / 2 + (k + 1) * sw - 0.006, -0.012, z + h, mat, 0.004)


def shower_glass(p, w, h=2.0):
    p.box(-w / 2, -0.005, 0.02, w / 2, 0.005, h, "glass", 0.0)
    p.box(-w / 2, -0.01, h - 0.03, w / 2, 0.01, h, "matte_black", 0.002)


def curtain(p, w, h, folds=0.11, amp=0.045, seg_per_fold=6):
    """sheer curtain panel hanging in the local xz plane (track at the top)"""
    n = max(2, int(w / folds * seg_per_fold))
    rows = 3
    for i in range(n):
        xa, xb = -w / 2 + w * i / n, -w / 2 + w * (i + 1) / n
        ya = amp * math.sin(2 * math.pi * xa / folds)
        yb = amp * math.sin(2 * math.pi * xb / folds)
        for j in range(rows):
            za, zb = h * j / rows, h * (j + 1) / rows
            p.face([(xa, ya, za), (xb, yb, za), (xb, yb, zb), (xa, ya, zb)], "curtain_sheer", 0.0)
    p.box(-w / 2 - 0.05, -0.03, h, w / 2 + 0.05, 0.03, h + 0.03, "matte_black", 0.0)


def table_lamp(p, h=0.55):
    p.cyl(0, 0, 0.0, h * 0.6, 0.08, "ceramic_white", 0.01, 24)
    p.cyl(0, 0, h * 0.55, h, 0.18, "fabric_linen", 0.005, 32)


def floor_lamp(p, h=1.6):
    p.cyl(0, 0, 0.0, 0.02, 0.15, "brushed_brass", 0.004, 32)
    p.cyl(0, 0, 0.02, h - 0.3, 0.012, "brushed_brass", 0.002, 12)
    p.cyl(0, 0, h - 0.32, h, 0.22, "fabric_linen", 0.005, 40)


MAKERS = {"sofa": sofa, "bed": bed, "nightstand": nightstand, "wardrobe": wardrobe, "counter": counter,
          "desk": desk, "table": table, "round_table": round_table, "box": box, "tv": tv, "rug": rug,
          "vanity": vanity, "wc": wc, "shelf": shelf, "panel": panel, "shower_glass": shower_glass,
          "table_lamp": table_lamp, "floor_lamp": floor_lamp}
LAMPS = {"nightstand": (0.08, 0.04, 0.85, 18), "table_lamp": (0, 0, 0.42, 22), "floor_lamp": (0, 0, 1.45, 35)}


# =============================================================== placement
def placement(it):
    """(x, y, rot, params) from at/rect + front/rot/face; rect pieces also get w, d"""
    prm = {k: v for k, v in it.items() if k not in ("make", "asset", "level", "room", "at", "rect", "front", "rot",
                                                    "face", "z", "scale", "hang", "note", "light", "name",
                                                    "arms_side", "backs_side")}
    front = it.get("front", "S")
    rot = FRONT_ROT[front]
    if "rect" in it:
        x0, y0, x1, y1 = it["rect"]
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        ex, ey = x1 - x0, y1 - y0
        w, d = (ex, ey) if front in ("S", "N") else (ey, ex)
        if it.get("make") == "bed":
            prm.setdefault("w", w)
            prm.setdefault("l", d)
        elif it.get("make") == "rug" and prm.get("round_"):
            prm.setdefault("w", w)
        else:
            prm.setdefault("w", w)
            prm.setdefault("d", d)
    else:
        x, y = it["at"]
    if "rot" in it:
        rot = it["rot"]
    if "face" in it:
        fx, fy = it["face"]
        rot = math.degrees(math.atan2(fy - y, fx - x)) + 90  # local -y points at the target
    side = SIDES[front]
    if "arms_side" in it:
        prm["arms"] = [side[s] for s in it["arms_side"]]
    if "backs_side" in it:
        prm["backs"] = ["B"] + [side[s] for s in it["backs_side"]]
    return x, y, rot, prm


_linked = {}


def asset_collection(name):
    if name in _linked:
        return _linked[name]
    hits = sorted(ASSETS.glob(f"*/{name}/*.blend"))
    if not hits:
        print(f"  ! missing asset {name}: run  python tools/fetch_assets.py models")
        _linked[name] = None
        return None
    with bpy.data.libraries.load(str(hits[0]), link=True, relative=True) as (src, dst):
        dst.collections = [c for c in src.collections if c == name] or src.collections[:1]
    _linked[name] = dst.collections[0]
    return _linked[name]


def asset_top(c):
    from mathutils import Vector
    zs = [(o.matrix_world @ Vector(v)).z for o in c.all_objects if o.type == "MESH" for v in o.bound_box]
    return max(zs) if zs else 0.0


def place_asset(it, coll, name):
    c = asset_collection(it["asset"])
    if c is None:
        return None
    x, y, rot, _ = placement(it)
    lvl = it["level"]
    s = it.get("scale", 1.0)
    z = FLOOR_Z[lvl] + it.get("z", 0.0)
    if it.get("hang"):
        z = CEIL_Z[lvl] - asset_top(c) * s - it.get("drop", 0.0)
    e = bpy.data.objects.new(name, None)
    e.instance_type = "COLLECTION"
    e.instance_collection = c
    e.location = (x, y, z)
    e.rotation_euler = (0, 0, math.radians(rot))
    e.scale = (s, s, s)
    coll.objects.link(e)
    if it.get("light"):
        lamp_light(coll, name + " light", (x, y, z + it.get("light_z", 0.5) * s), it["light"])
    return e


def place_made(it, coll, name):
    kind = it["make"]
    lvl = it["level"]
    z = FLOOR_Z[lvl] + it.get("z", 0.0)
    p = Piece()
    if kind == "curved_sofa":
        cx, cy = it["center"]
        curved_sofa(p, 0.0, 0.0, it["r"], it.get("depth", 0.95), it["from"], it["to"], it.get("fabric", "fabric_cocoa"))
        root = p.finish(name, coll, (cx, cy, z), 0)
        return root
    x, y, rot, prm = placement(it)
    if kind == "counter":  # sink/hob given as plan points -> distance along the counter
        c, s_ = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        for key in ("sink", "hob"):
            if isinstance(prm.get(key), list):
                dx, dy = prm[key][0] - x, prm[key][1] - y
                prm[key] = dx * c + dy * s_
    MAKERS[kind](p, **prm)
    root = p.finish(name, coll, (x, y, z), rot)
    if kind in LAMPS and it.get("lamp", True) and prm.get("lamp", True):
        lx, ly, lz, watts = LAMPS[kind]
        light = lamp_light(coll, name + " light", (lx, ly, lz), it.get("light", watts))
        if kind == "nightstand":
            light.location.z = prm.get("h", 0.5) + 0.35
        light.parent = root
    return root


# =============================================================== curtains along big exterior windows
def room_polys(level):
    out = []
    for ob in bpy.data.collections["Room markers"].all_objects:
        if "outline" in ob and ob["level"] == level:
            c = list(ob["outline"])
            out.append((ob["room"], bool(ob["outdoor"]), Polygon(list(zip(c[0::2], c[1::2])))))
    return out


def auto_curtains(coll):
    cfg = FURN.get("curtains", {})
    if not cfg.get("auto", True):
        return 0
    skip_rooms = cfg.get("skip_rooms", [])
    skip_ids = set(cfg.get("skip", []))
    count = 0
    for lvl, L in HOUSE["levels"].items():
        rooms = room_polys(lvl)
        for o in L["openings"]:
            if not o.get("exterior") or o["kind"] not in ("window", "glass") or o["width_m"] < cfg.get("min_width", 1.0):
                continue
            if o["id"] in skip_ids:
                continue
            x0, y0, x1, y1 = o["rect"]
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            along_x = o["axis"] == "x"
            half = ((y1 - y0) if along_x else (x1 - x0)) / 2
            inside = None
            for sgn in (1, -1):
                off = half + 0.3
                pt = Point(cx, cy + sgn * off) if along_x else Point(cx + sgn * off, cy)
                for room, outdoor, poly in rooms:
                    if poly.contains(pt) and not outdoor and not any(k in room for k in skip_rooms):
                        inside = (sgn, room)
            if inside is None:
                continue
            sgn, room = inside
            gap = half + cfg.get("offset", 0.14)
            width = (x1 - x0) if along_x else (y1 - y0)
            ceil = CEIL_Z[lvl] - 0.03
            fz = FLOOR_Z[lvl] + 0.015
            # two panels gathered towards the sides, each covering ~35 % of the opening
            pw = width * cfg.get("cover", 0.35) + 0.15
            for side in (-1, 1):
                p = Piece()
                curtain(p, pw, ceil - fz)
                offs = side * (width / 2 + 0.15 - pw / 2)
                if along_x:
                    loc = (cx + offs, cy + sgn * gap, fz)
                    rot = 0
                else:
                    loc = (cx + sgn * gap, cy + offs, fz)
                    rot = 90
                p.finish(f"Curtain - {lvl} - {room} - {o['id']} {'L' if side < 0 else 'R'}", coll, loc, rot)
                count += 1
    return count


# =============================================================== main
def cameras(parent):
    for c in FURN.get("cameras", []):
        lvl = c["level"]
        z = FLOOR_Z[lvl]
        x, y = c["at"]
        tx, ty = c["look_at"]
        S.camera(bpy.context.scene, f"Camera - {lvl} - {c['room']}", (x, y, z + c.get("h", 1.35)),
                 (tx, ty, z + c.get("look_h", 1.1)), c.get("lens", 16), parent)


def main():
    scene = bpy.context.scene
    S.link_architecture(scene)
    idc = bpy.data.collections.get("Interior design")
    old = bpy.data.collections.get(COLL_NAME)
    if old:
        for ob in list(old.all_objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.collections.remove(old)
    # rebuild the catalogue materials this file owns, so edits to materials.py show up
    for mname in MAT.catalogue():
        m = bpy.data.materials.get(mname)
        if m is not None and m.library is None:
            bpy.data.materials.remove(m)
    coll = bpy.data.collections.new(COLL_NAME)
    (idc or scene.collection).children.link(coll)
    sub = {}
    n = 0
    for i, it in enumerate(FURN["items"]):
        room = it.get("room", "misc")
        key = f"{it['level']} - {room}"
        if key not in sub:
            sub[key] = bpy.data.collections.new(key)
            coll.children.link(sub[key])
        label = it.get("name") or it.get("asset") or it.get("make")
        name = f"{label} [{key}] #{i:03d}"
        ob = place_asset(it, sub[key], name) if "asset" in it else place_made(it, sub[key], name)
        n += ob is not None
    cc = bpy.data.collections.new("Curtains (auto)")
    coll.children.link(cc)
    nc = auto_curtains(cc)
    camc = bpy.data.collections["Cameras"] if "Cameras" in bpy.data.collections else coll
    for ob in list(camc.objects):
        if ob.name.startswith("Camera - ") and ob.get("from_furniture_json"):
            bpy.data.objects.remove(ob, do_unlink=True)
    before = set(bpy.data.objects.keys())
    cameras(camc)
    for k in set(bpy.data.objects.keys()) - before:
        bpy.data.objects[k]["from_furniture_json"] = True
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile()
    print(f"FURNISHED {n} items, {nc} curtain panels -> {bpy.data.filepath}")


main()
