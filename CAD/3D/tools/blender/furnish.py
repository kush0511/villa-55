"""
Furnish interior.blend from source/furniture.json.

    blender -b interior.blend -P tools/blender/furnish.py

Rebuilds the collection "Furnishing (furniture.json)" inside "Interior design" and saves
interior.blend. Anything you placed by hand in the other Interior design collections is kept.

Two kinds of item:
  * Poly Haven models (CC0, downloaded by tools/fetch_assets.py into assets/models/) are linked,
    not copied, and placed as collection instances: {"asset": "side_table_01", "at": [x, y], ...}
  * Everything else is built here, procedurally and low-poly (bevel/subdivision modifiers do the
    softening): sofas with loose cushions, beds with draped duvets, chairs, tables, art canvases,
    books, bottles, lamps and pendants, planters and plants (areca palms, standard trees, bonsai,
    snake plants), bathroom fittings, kitchen styling, lanterns and string lights:
    {"make": "bed", ...}. See MAKERS at the bottom for the list.

Every item faces -y in its own frame (the Poly Haven convention). "front" (N/S/E/W) or "rot"
(degrees, anticlockwise) or "face": [x, y] (a point to look at) turns it in the plan.
Coordinates are plan metres, the same as house.json; heights are above the item's floor.
Wall pieces (art, mirrors, panels, tv_wall, bar) have their back at local y = 0, so "at" is a
point on the wall face.
"""
import bpy
import bmesh
import json
import math
import pathlib
import random
import sys
from contextlib import contextmanager
from mathutils import Matrix, Vector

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

# smoothing groups: (bevel width, smooth shading, subdivision levels)
SM = (0.0, True, 0)      # smooth, no modifiers (lathes, tubes, leaves)
SM1 = (0.0, True, 1)     # smooth + one subdivision (cloth, cushions built as surfaces)
HARD = (0.0, False, 0)


def L(r, g, b):
    """sRGB (0..1, as picked on screen) -> linear, for colours"""
    return tuple(((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92 for v in (r, g, b))


# =============================================================== geometry
class Piece:
    """meshes in the piece's own frame, grouped by edge treatment; p.at(...) nests transforms"""

    def __init__(self, seed=0):
        self.groups = {}  # key -> (bmesh, uv layer, colour layer, [materials])
        self.M = Matrix.Identity(4)
        self.rng = random.Random(seed)

    @staticmethod
    def _key(soft):
        if isinstance(soft, tuple):
            return soft
        return (soft, soft >= 0.02, 1 if soft >= 0.05 else 0)

    def _g(self, soft):
        k = self._key(soft)
        if k not in self.groups:
            bm = bmesh.new()
            self.groups[k] = (bm, bm.loops.layers.uv.new("UVMap"), bm.loops.layers.float_color.new("Col"), [])
        return self.groups[k]

    @contextmanager
    def at(self, x=0.0, y=0.0, z=0.0, rz=0.0, rx=0.0, ry=0.0, s=None):
        old = self.M
        T = (Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(rz), 4, "Z")
             @ Matrix.Rotation(math.radians(ry), 4, "Y") @ Matrix.Rotation(math.radians(rx), 4, "X"))
        if s is not None:
            sx, sy, sz = (s, s, s) if isinstance(s, (int, float)) else s
            T = T @ Matrix.Diagonal((sx, sy, sz, 1.0))
        self.M = old @ T
        try:
            yield
        finally:
            self.M = old

    def _verts(self, pts, soft):
        bm = self._g(soft)[0]
        return [bm.verts.new(self.M @ Vector(p)) for p in pts]

    def face(self, pts, mat, soft, verts=None, col=None, uvs=None):
        bm, uvl, cl, mats = self._g(soft)
        vs = verts or self._verts(pts, soft)
        try:
            f = bm.faces.new(vs)
        except ValueError:
            return None
        if mat not in mats:
            mats.append(mat)
        f.material_index = mats.index(mat)
        f.normal_update()
        n = f.normal
        c = (*col, 1.0) if col else (1.0, 1.0, 1.0, 1.0)
        for i, lp in enumerate(f.loops):
            if uvs:
                lp[uvl].uv = uvs[i]
            else:
                x, y, z = lp.vert.co
                lp[uvl].uv = (x, y) if abs(n.z) > 0.7 else ((y, z) if abs(n.x) > abs(n.y) else (x, z))
            lp[cl] = c
        return f

    def mesh(self, pts, faces, mat, soft=SM, col=None, uvs=None):
        """generic mesh: pts [(x, y, z)], faces [[i, j, k, ...]]; uvs per vertex (optional)"""
        vs = self._verts(pts, soft)
        for fi in faces:
            self.face(None, mat, soft, [vs[i] for i in fi], col, [uvs[i] for i in fi] if uvs else None)
        return vs

    def box(self, x0, y0, z0, x1, y1, z1, mat, soft=0.004, col=None):
        """closed box (shared vertices, so bevel and subdivision work)"""
        if x1 - x0 < 1e-4 or y1 - y0 < 1e-4 or z1 - z0 < 1e-4:
            return
        v = self._verts([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], soft)
        for a, b, c, d in ((4, 5, 6, 7), (3, 2, 1, 0), (0, 1, 5, 4), (2, 3, 7, 6), (3, 0, 4, 7), (1, 2, 6, 5)):
            self.face(None, mat, soft, [v[a], v[b], v[c], v[d]], col)

    def prism(self, ring, z0, z1, mat, soft=0.004, col=None, top=True, bottom=True):
        """simple polygon ring [(x, y), ...] anticlockwise, extruded z0..z1 (closed)"""
        n = len(ring)
        lo = self._verts([(x, y, z0) for x, y in ring], soft)
        hi = self._verts([(x, y, z1) for x, y in ring], soft)
        if top:
            self.face(None, mat, soft, hi, col)
        if bottom:
            self.face(None, mat, soft, lo[::-1], col)
        for i in range(n):
            j = (i + 1) % n
            self.face(None, mat, soft, [lo[i], lo[j], hi[j], hi[i]], col)

    def cyl(self, cx, cy, z0, z1, r, mat, soft=0.004, seg=32, ry=None, col=None):
        ry = ry or r
        self.prism([(cx + r * math.cos(2 * math.pi * k / seg), cy + ry * math.sin(2 * math.pi * k / seg))
                    for k in range(seg)], z0, z1, mat, soft, col)

    def lathe(self, prof, mat, soft=SM, seg=32, col=None, cap0=True, cap1=True, cx=0.0, cy=0.0, ry=1.0):
        """surface of revolution: prof [(r, z), ...] bottom to top; r = 0 closes to a point"""
        rings = []
        for r, z in prof:
            if r < 1e-5:
                rings.append(self._verts([(cx, cy, z)], soft))
            else:
                rings.append(self._verts([(cx + r * math.cos(2 * math.pi * k / seg),
                                           cy + ry * r * math.sin(2 * math.pi * k / seg), z) for k in range(seg)], soft))
        for a, b in zip(rings, rings[1:]):
            for k in range(seg):
                k1 = (k + 1) % seg
                if len(a) == 1 and len(b) == 1:
                    continue
                if len(a) == 1:
                    self.face(None, mat, soft, [a[0], b[k], b[k1]], col)
                elif len(b) == 1:
                    self.face(None, mat, soft, [a[k], a[k1], b[0]], col)
                else:
                    self.face(None, mat, soft, [a[k], a[k1], b[k1], b[k]], col)
        if cap0 and len(rings[0]) > 1:
            self.face(None, mat, soft, rings[0][::-1], col)
        if cap1 and len(rings[-1]) > 1:
            self.face(None, mat, soft, rings[-1], col)

    def tube(self, path, r, mat, soft=SM, seg=8, col=None, caps=True):
        """a tube along path [(x, y, z), ...]; r a number or one radius per point"""
        P = [Vector(q) for q in path]
        R = r if isinstance(r, (list, tuple)) else [r] * len(P)
        rings = []
        prev_n = None
        for i, q in enumerate(P):
            t = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
            if prev_n is None:
                a = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
                nrm = t.cross(a).normalized()
            else:
                nrm = (prev_n - t * prev_n.dot(t)).normalized()
            prev_n = nrm
            bi = t.cross(nrm)
            rings.append(self._verts([tuple(q + R[i] * (math.cos(2 * math.pi * k / seg) * nrm +
                                                         math.sin(2 * math.pi * k / seg) * bi)) for k in range(seg)], soft))
        for a, b in zip(rings, rings[1:]):
            for k in range(seg):
                k1 = (k + 1) % seg
                self.face(None, mat, soft, [a[k], a[k1], b[k1], b[k]], col)
        if caps:
            self.face(None, mat, soft, rings[0][::-1], col)
            self.face(None, mat, soft, rings[-1], col)

    def grid(self, fn, nu, nv, mat, soft=SM1, col=None, closed_u=False):
        """parametric surface: fn(u, v) -> (x, y, z), u, v in 0..1"""
        cols = nu if closed_u else nu + 1
        pts = [fn((i % nu) / nu if closed_u else i / nu, j / nv) for j in range(nv + 1) for i in range(cols)]
        uvs = [(i / nu, j / nv) for j in range(nv + 1) for i in range(cols)]
        faces = []
        for j in range(nv):
            for i in range(nu):
                i1 = (i + 1) % cols if closed_u else i + 1
                faces.append([j * cols + i, j * cols + i1, (j + 1) * cols + i1, (j + 1) * cols + i])
        return self.mesh(pts, faces, mat, soft, col, uvs)

    def finish(self, name, coll, loc, rot_deg):
        root = bpy.data.objects.new(name, None)
        root.empty_display_size = 0.3
        root.location = loc
        root.rotation_euler = (0, 0, math.radians(rot_deg))
        coll.objects.link(root)
        for (bev, smooth, subd), (bm, _, _, mats) in self.groups.items():
            me = bpy.data.meshes.new(name)
            bm.to_mesh(me)
            bm.free()
            for m in mats:
                me.materials.append(MAT.get(m))
            for p in me.polygons:
                p.use_smooth = smooth
            tag = "soft" if smooth else "hard"
            ob = bpy.data.objects.new(f"{name} ({tag}{' ' + str(bev) if bev else ''}{' sd' if subd else ''})", me)
            ob.parent = root
            coll.objects.link(ob)
            if bev > 0:
                bv = ob.modifiers.new("Bevel", "BEVEL")
                bv.width = bev
                bv.segments = 2 if bev >= 0.05 else (4 if bev >= 0.02 else 2)
                bv.limit_method = "ANGLE"
                bv.use_clamp_overlap = True
                bv.harden_normals = bev < 0.02
            if subd:
                sd = ob.modifiers.new("Soft", "SUBSURF")
                sd.levels, sd.render_levels = subd, subd + (1 if bev >= 0.05 else 0)
        return root


# --------------------------------------------------------------- 2D outlines
def rrect(w, d, r, seg=6):
    """rounded rectangle centred on 0, anticlockwise"""
    r = min(r, w / 2 - 1e-3, d / 2 - 1e-3)
    out = []
    for cx, cy, a0 in ((w / 2 - r, -d / 2 + r, -90), (w / 2 - r, d / 2 - r, 0), (-w / 2 + r, d / 2 - r, 90),
                       (-w / 2 + r, -d / 2 + r, 180)):
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def superellipse(w, d, n=3.0, seg=64, wobble=0.0, rng=None):
    out = []
    ph = rng.random() * 6.28 if rng else 0.0
    for k in range(seg):
        a = 2 * math.pi * k / seg
        c, s = math.cos(a), math.sin(a)
        f = 1 + wobble * math.sin(2 * a + ph) + wobble * 0.5 * math.sin(3 * a + 2 * ph)
        out.append((f * w / 2 * math.copysign(abs(c) ** (2 / n), c), f * d / 2 * math.copysign(abs(s) ** (2 / n), s)))
    return out


def arc_ring(cx, cy, r_in, r_out, a0, a1, steps):
    """a ring sector as one simple polygon (outer arc then inner arc back)"""
    o = [(cx + r_out * math.cos(math.radians(a0 + (a1 - a0) * k / steps)),
          cy + r_out * math.sin(math.radians(a0 + (a1 - a0) * k / steps))) for k in range(steps + 1)]
    i = [(cx + r_in * math.cos(math.radians(a0 + (a1 - a0) * k / steps)),
          cy + r_in * math.sin(math.radians(a0 + (a1 - a0) * k / steps))) for k in range(steps, -1, -1)]
    ring = o + i
    # keep it anticlockwise
    area = sum(ring[k][0] * ring[(k + 1) % len(ring)][1] - ring[(k + 1) % len(ring)][0] * ring[k][1]
               for k in range(len(ring)))
    return ring if area > 0 else ring[::-1]


# =============================================================== materials (registered into materials.py)
# Names the MATERIALS module may also define get its version when present; ours is only a fallback.
def _put(b, node, name, v):
    if name not in node.inputs:
        return
    if isinstance(v, bpy.types.NodeSocket):
        b.link(v, node.inputs[name])
    else:
        node.inputs[name].default_value = (*v, 1.0) if isinstance(v, tuple) and len(v) == 3 else v


def _bsdf(b, color, rough=0.5, metal=0.0, normal=None, coat=0.0, sheen=0.0, trans=0.0, ior=1.45, ss=0.0,
          emit=None, estr=0.0, spec=0.5, alpha=1.0):
    p = b.n("ShaderNodeBsdfPrincipled")
    for k, v in (("Base Color", color), ("Roughness", rough), ("Metallic", metal), ("Coat Weight", coat),
                 ("Sheen Weight", sheen), ("Sheen Roughness", 0.5), ("Transmission Weight", trans), ("IOR", ior),
                 ("Subsurface Weight", ss), ("Specular IOR Level", spec), ("Alpha", alpha)):
        _put(b, p, k, v)
    if normal is not None:
        b.link(normal, p.inputs["Normal"])
    if emit is not None:
        _put(b, p, "Emission Color", emit)
        _put(b, p, "Emission Strength", estr)
    return p.outputs["BSDF"]


def _co(b, kind="Object"):
    return b.n("ShaderNodeTexCoord").outputs[kind]


def _noise(b, vec, scale, detail=3.0, rough=0.5, dist=0.0):
    nz = b.n("ShaderNodeTexNoise")
    for k, v in (("Scale", scale), ("Detail", detail), ("Roughness", rough), ("Distortion", dist)):
        _put(b, nz, k, v)
    b.link(vec, nz.inputs["Vector"])
    return nz.outputs["Fac"]


def _ramp(b, fac, stops):
    r = b.n("ShaderNodeValToRGB")
    els = r.color_ramp.elements
    while len(els) < len(stops):
        els.new(0.5)
    for el, (pos, col) in zip(els, stops):
        el.position, el.color = pos, (*col, 1.0)
    b.link(fac, r.inputs["Fac"])
    return r.outputs["Color"]


def _bump(b, h, strength, dist=0.01):
    bp = b.n("ShaderNodeBump")
    _put(b, bp, "Strength", strength)
    _put(b, bp, "Distance", dist)
    b.link(h, bp.inputs["Height"])
    return bp.outputs["Normal"]


def _mix(b, a, c, fac, blend="MIX"):
    m = b.n("ShaderNodeMix")
    m.data_type, m.blend_type = "RGBA", blend
    for sock, v in ((m.inputs[0], fac), (m.inputs[6], a), (m.inputs[7], c)):
        if isinstance(v, bpy.types.NodeSocket):
            b.link(v, sock)
        else:
            sock.default_value = (*v, 1.0) if isinstance(v, tuple) else v
    return m.outputs[2]


def _math(b, op, a, c=0.0, clamp=False):
    m = b.n("ShaderNodeMath")
    m.operation, m.use_clamp = op, clamp
    for sock, v in ((m.inputs[0], a), (m.inputs[1], c)):
        if isinstance(v, bpy.types.NodeSocket):
            b.link(v, sock)
        else:
            sock.default_value = v
    return m.outputs[0]


def _attr(b, name="Col"):
    a = b.n("ShaderNodeAttribute")
    a.attribute_name = name
    return a.outputs["Color"]


def _shader_mix(b, s1, s2, fac):
    m = b.n("ShaderNodeMixShader")
    m.inputs[0].default_value = fac
    b.link(s1, m.inputs[1])
    b.link(s2, m.inputs[2])
    return m.outputs[0]


def reg(name, fn):
    if not hasattr(MAT, "m_" + name):
        MAT.register(name, fn)


def solid(color, rough=0.5, metal=0.0, coat=0.0, bumpscale=0.0, bumpstr=0.0, sheen=0.0):
    def f(b):
        nrm = _bump(b, _noise(b, _co(b), bumpscale, 3), bumpstr, 0.002) if bumpstr else None
        return _bsdf(b, color, rough, metal, nrm, coat, sheen)
    return f


def fabric(color, rough=0.92, sheen=0.35, weave=800.0, strength=0.15, boucle=False, mott=0.12):
    """woven upholstery: fine weave bump, sheen, slight colour mottling (object coordinates, metres)"""
    def f(b):
        co = _co(b)
        dark = tuple(c * (1 - mott) for c in color)
        col = _ramp(b, _noise(b, co, 5.0, 3), [(0.3, dark), (0.7, color)])
        if boucle:
            vo = b.n("ShaderNodeTexVoronoi")
            _put(b, vo, "Scale", 260.0)
            b.link(co, vo.inputs["Vector"])
            h = _math(b, "ADD", vo.outputs["Distance"], _math(b, "MULTIPLY", _noise(b, co, 600, 2), 0.5))
            nrm = _bump(b, h, 0.55, 0.003)
        else:
            nrm = _bump(b, _noise(b, co, weave, 2), strength, 0.002)
        return _bsdf(b, col, rough, normal=nrm, sheen=sheen)
    return f


def leather(color, rough=0.42):
    def f(b):
        co = _co(b)
        col = _ramp(b, _noise(b, co, 8, 3), [(0.3, tuple(c * 0.8 for c in color)), (0.75, color)])
        return _bsdf(b, col, rough, normal=_bump(b, _noise(b, co, 500, 3), 0.12, 0.002), coat=0.15, sheen=0.1)
    return f


def glass(color=(0.95, 0.97, 0.96), rough=0.02, ior=1.5):
    def f(b):
        return _bsdf(b, color, rough, trans=1.0, ior=ior, spec=0.5)
    return f


def emission(color, strength):
    def f(b):
        e = b.n("ShaderNodeEmission")
        _put(b, e, "Color", color)
        _put(b, e, "Strength", strength)
        return e.outputs[0]
    return f


def m_vcol(rough=0.55, coat=0.0):
    def f(b):
        return _bsdf(b, _attr(b), rough, coat=coat, normal=_bump(b, _noise(b, _co(b), 300, 2), 0.05, 0.002))
    return f


def m_leaf(b):
    co = _co(b)
    base = _attr(b)
    var = _ramp(b, _noise(b, co, 18, 3), [(0.25, (0.8, 0.8, 0.8)), (0.75, (1.15, 1.15, 1.1))])
    col = _mix(b, base, var, 1.0, "MULTIPLY")
    vein = _bump(b, _noise(b, co, 160, 2), 0.15, 0.002)
    s1 = _bsdf(b, col, 0.42, normal=vein, spec=0.45, sheen=0.1)
    tr = b.n("ShaderNodeBsdfTranslucent")
    b.link(_mix(b, col, (1.6, 1.8, 1.1), 1.0, "MULTIPLY"), tr.inputs["Color"])
    return _shader_mix(b, s1, tr.outputs[0], 0.28)


def m_rug_marble(b):
    """large abstract rug: cream and soft greys with marbled drifts (brochure living and lounge)"""
    co = _co(b)
    big = _noise(b, co, 0.9, 6, 0.6, 1.8)
    col = _ramp(b, big, [(0.3, L(0.80, 0.78, 0.74)), (0.46, L(0.66, 0.65, 0.62)), (0.52, L(0.86, 0.85, 0.82)),
                         (0.62, L(0.60, 0.60, 0.58)), (0.75, L(0.78, 0.76, 0.72))])
    pile = _noise(b, co, 380, 4)
    return _bsdf(b, col, 1.0, normal=_bump(b, pile, 0.6, 0.004), sheen=1.0)


def m_rug_dusk(b):
    """dark abstract rug (second-floor lounge): charcoal, mauve and stone washes"""
    co = _co(b)
    big = _noise(b, co, 1.2, 8, 0.65, 2.5)
    col = _ramp(b, big, [(0.28, L(0.22, 0.2, 0.22)), (0.42, L(0.45, 0.41, 0.43)), (0.5, L(0.75, 0.72, 0.7)),
                         (0.6, L(0.36, 0.33, 0.36)), (0.75, L(0.62, 0.6, 0.6))])
    return _bsdf(b, col, 1.0, normal=_bump(b, _noise(b, co, 380, 4), 0.6, 0.004), sheen=1.0)


def m_rug_stone(b):
    """flat-weave stone rug with a faint border (dining, bedrooms)"""
    co = _co(b)
    col = _ramp(b, _noise(b, co, 3.0, 5), [(0.35, L(0.52, 0.5, 0.47)), (0.65, L(0.6, 0.58, 0.55))])
    return _bsdf(b, col, 1.0, normal=_bump(b, _noise(b, co, 420, 3), 0.5, 0.003), sheen=0.8)


def m_rug_jute(b):
    co = _co(b)
    w = b.n("ShaderNodeTexWave")
    _put(b, w, "Scale", 90.0)
    _put(b, w, "Distortion", 2.0)
    b.link(co, w.inputs["Vector"])
    col = _ramp(b, w.outputs["Fac"], [(0.2, L(0.55, 0.47, 0.36)), (0.8, L(0.68, 0.6, 0.48))])
    return _bsdf(b, col, 1.0, normal=_bump(b, w.outputs["Fac"], 0.5, 0.004))


def m_marble_slab(b):
    co = _co(b)
    w = b.n("ShaderNodeTexWave")
    for k, v in (("Scale", 1.6), ("Distortion", 11.0), ("Detail", 8.0), ("Detail Scale", 2.5)):
        _put(b, w, k, v)
    b.link(co, w.inputs["Vector"])
    col = _ramp(b, w.outputs["Fac"], [(0.0, L(0.45, 0.47, 0.47)), (0.05, L(0.88, 0.88, 0.86)), (1.0, L(0.95, 0.95, 0.93))])
    return _bsdf(b, col, 0.12, coat=0.4)


def m_candle_flame(b):
    e = b.n("ShaderNodeEmission")
    _put(b, e, "Color", (1.0, 0.55, 0.18))
    _put(b, e, "Strength", 40.0)
    return e.outputs[0]


def m_screen_glow(b):
    """a monitor showing a soft warm desktop photo (dim)"""
    co = _co(b, "UV")
    col = _ramp(b, _noise(b, co, 2.0, 2), [(0.3, (0.12, 0.16, 0.2)), (0.7, (0.5, 0.42, 0.3))])
    e = b.n("ShaderNodeEmission")
    b.link(col, e.inputs["Color"])
    _put(b, e, "Strength", 1.2)
    return e.outputs[0]


# --------------------------------------------------------------- art canvases (procedural compositions)
def _shape_mask(b, uvv, sh):
    """mask 0..1 for one shape in canvas UV (0..1, v up)"""
    kind = sh[0]
    e = 0.004
    if kind in ("circle", "ellipse", "half_lo", "half_hi"):
        cx, cy = sh[1], sh[2]
        rx = sh[3]
        ry = sh[4] if kind == "ellipse" else rx
        d = b.n("ShaderNodeVectorMath")
        d.operation = "SUBTRACT"
        b.link(uvv, d.inputs[0])
        d.inputs[1].default_value = (cx, cy, 0)
        sc = b.n("ShaderNodeVectorMath")
        sc.operation = "MULTIPLY"
        b.link(d.outputs[0], sc.inputs[0])
        sc.inputs[1].default_value = (1 / rx, 1 / ry, 1)
        ln = b.n("ShaderNodeVectorMath")
        ln.operation = "LENGTH"
        b.link(sc.outputs[0], ln.inputs[0])
        mr = b.n("ShaderNodeMapRange")
        b.link(ln.outputs["Value"], mr.inputs["Value"])
        mr.inputs["From Min"].default_value = 1 - e / rx
        mr.inputs["From Max"].default_value = 1 + e / rx
        mr.inputs["To Min"].default_value = 1.0
        mr.inputs["To Max"].default_value = 0.0
        m = mr.outputs["Result"]
        if kind in ("half_lo", "half_hi"):
            m = _math(b, "MULTIPLY", m, _shape_mask(b, uvv, ("rect", -1, -1 if kind == "half_lo" else cy,
                                                              2, cy if kind == "half_lo" else 2)))
        return m
    if kind == "rect":
        x0, y0, x1, y1 = sh[1:5]
        sep = b.n("ShaderNodeSeparateXYZ")
        b.link(uvv, sep.inputs[0])
        m = None
        for comp, lo, hi in ((sep.outputs[0], x0, x1), (sep.outputs[1], y0, y1)):
            for edge, up in ((lo, True), (hi, False)):
                mr = b.n("ShaderNodeMapRange")
                b.link(comp, mr.inputs["Value"])
                mr.inputs["From Min"].default_value = edge - e
                mr.inputs["From Max"].default_value = edge + e
                mr.inputs["To Min"].default_value = 0.0 if up else 1.0
                mr.inputs["To Max"].default_value = 1.0 if up else 0.0
                m = mr.outputs["Result"] if m is None else _math(b, "MULTIPLY", m, mr.outputs["Result"])
        return m
    raise ValueError(kind)


def art(bg, shapes, texture=0.06):
    """flat-colour abstract canvas: shapes [(colour, shape, [cutout shapes])] in canvas UV"""
    def f(b):
        uvv = _co(b, "UV")
        col = bg
        for c, sh, *cut in shapes:
            m = _shape_mask(b, uvv, sh)
            for cs in (cut[0] if cut else []):
                m = _math(b, "MULTIPLY", m, _math(b, "SUBTRACT", 1.0, _shape_mask(b, uvv, cs)))
            col = _mix(b, col, c, m)
        brush = _ramp(b, _noise(b, uvv, 25, 6, 0.6), [(0.2, (1 - texture,) * 3), (0.8, (1.0, 1.0, 1.0))])
        col = _mix(b, col, brush, 1.0, "MULTIPLY")
        weave = _noise(b, _co(b, "Object"), 900, 2)
        return _bsdf(b, col, 0.85, normal=_bump(b, weave, 0.12, 0.002), spec=0.3)
    return f


def art_wash(stops, scale=1.4, dist=2.0, wave=False):
    """painterly washes (mountain / swirl / cloud canvases)"""
    def f(b):
        uvv = _co(b, "UV")
        if wave:
            w = b.n("ShaderNodeTexWave")
            for k, v in (("Scale", scale), ("Distortion", dist), ("Detail", 4.0), ("Detail Scale", 1.5)):
                _put(b, w, k, v)
            w.wave_type = "RINGS"
            b.link(uvv, w.inputs["Vector"])
            fac = w.outputs["Fac"]
        else:
            fac = _noise(b, uvv, scale, 8, 0.62, dist)
        col = _ramp(b, fac, stops)
        weave = _noise(b, _co(b, "Object"), 900, 2)
        h = _math(b, "ADD", weave, _math(b, "MULTIPLY", fac, 0.6))
        return _bsdf(b, col, 0.8, normal=_bump(b, h, 0.15, 0.002), spec=0.3)
    return f


def register_materials():
    # names the MATERIALS module also provides (theirs win when present)
    reg("leather_tan", leather(L(0.55, 0.36, 0.22)))
    reg("leather_black", leather(L(0.07, 0.065, 0.06), 0.38))
    reg("fabric_boucle", fabric(L(0.86, 0.83, 0.77), boucle=True))
    reg("fabric_velvet_rust", fabric(L(0.55, 0.25, 0.13), rough=0.7, sheen=1.0, weave=1500, strength=0.05))
    reg("paper_book", solid(L(0.90, 0.87, 0.80), 0.85))
    reg("towel_white", fabric(L(0.92, 0.91, 0.88), rough=1.0, sheen=0.6, weave=420, strength=0.6))
    reg("planter_fluted_concrete", solid(L(0.66, 0.65, 0.62), 0.85, bumpscale=90, bumpstr=0.25))
    reg("soil_dark", solid(L(0.16, 0.12, 0.09), 1.0, bumpscale=120, bumpstr=0.6))
    reg("terrazzo", solid(L(0.86, 0.85, 0.82), 0.25, bumpscale=60, bumpstr=0.03))
    reg("wood_slat_walnut", MAT.m_walnut if hasattr(MAT, "m_walnut") else solid(L(0.3, 0.18, 0.1), 0.4))
    reg("black_metal", solid(L(0.05, 0.05, 0.05), 0.45, 0.8))
    reg("steel_brushed", solid(L(0.7, 0.7, 0.7), 0.28, 1.0))
    # our own
    reg("fabric_stone", fabric(L(0.62, 0.55, 0.47)))               # living sectional (brochure: light taupe)
    reg("fabric_cream", fabric(L(0.86, 0.83, 0.77)))               # first-floor curved sofa (img-007)
    reg("fabric_mocha", fabric(L(0.47, 0.31, 0.21), sheen=0.45))   # cocoa sofa (img-005)
    reg("fabric_beige", fabric(L(0.76, 0.69, 0.60)))               # dining chairs
    reg("fabric_charcoal", fabric(L(0.30, 0.30, 0.31), sheen=0.5))  # second-floor sofa (img-008)
    reg("fabric_white", fabric(L(0.93, 0.92, 0.89), rough=0.95, sheen=0.3, weave=1100, strength=0.08))
    reg("fabric_ivory", fabric(L(0.88, 0.85, 0.78), rough=0.95))
    reg("fabric_olive", fabric(L(0.42, 0.42, 0.3), sheen=0.6))
    reg("fabric_navy", fabric(L(0.17, 0.2, 0.28), rough=0.75, sheen=0.9, weave=1500, strength=0.05))
    reg("fabric_ochre", fabric(L(0.74, 0.55, 0.28), rough=0.75, sheen=0.9, weave=1500, strength=0.05))
    reg("fabric_blush", fabric(L(0.80, 0.64, 0.58), rough=0.8, sheen=0.7))
    reg("fabric_pattern", fabric(L(0.62, 0.58, 0.52), weave=140, strength=0.35))
    reg("fabric_knit", fabric(L(0.80, 0.77, 0.71), rough=1.0, sheen=0.4, weave=180, strength=0.55))
    reg("fabric_knit_grey", fabric(L(0.55, 0.54, 0.52), rough=1.0, sheen=0.4, weave=180, strength=0.55))
    reg("curtain_linen", fabric(L(0.72, 0.68, 0.61), rough=0.95, sheen=0.2, weave=700, strength=0.1))
    reg("rug_marble", m_rug_marble)
    reg("rug_dusk", m_rug_dusk)
    reg("rug_stone", m_rug_stone)
    reg("rug_jute", m_rug_jute)
    reg("rug_bath", fabric(L(0.9, 0.89, 0.86), rough=1.0, sheen=0.8, weave=300, strength=0.8))
    reg("leaf", m_leaf)
    reg("bark", solid(L(0.30, 0.25, 0.2), 0.9, bumpscale=80, bumpstr=0.4))
    reg("stem_green", solid(L(0.35, 0.42, 0.2), 0.6))
    reg("vcol", m_vcol())
    reg("vcol_gloss", m_vcol(0.18, 0.4))
    reg("glass_clear", glass())
    reg("glass_amber", glass(L(0.85, 0.55, 0.25), 0.03))
    reg("glass_smoke", glass(L(0.55, 0.55, 0.55), 0.03))
    reg("glass_green", glass(L(0.45, 0.62, 0.45), 0.03))
    reg("glass_frosted", glass((0.95, 0.95, 0.95), 0.3))
    reg("liquor_amber", glass(L(0.75, 0.38, 0.1), 0.05, 1.33))
    reg("bulb_warm", emission((1.0, 0.72, 0.42), 25.0))
    reg("led_warm", emission((1.0, 0.78, 0.5), 6.0))
    reg("candle_wax", solid(L(0.93, 0.9, 0.84), 0.5, sheen=0.3))
    reg("candle_flame", m_candle_flame)
    reg("gold", solid(L(0.86, 0.66, 0.32), 0.22, 1.0))
    reg("gold_satin", solid(L(0.8, 0.62, 0.32), 0.38, 1.0, bumpscale=200, bumpstr=0.1))
    reg("marble_slab", m_marble_slab)
    reg("ceramic_matte", solid(L(0.88, 0.86, 0.82), 0.6, bumpscale=150, bumpstr=0.05))
    reg("ceramic_sand", solid(L(0.78, 0.7, 0.6), 0.65, bumpscale=150, bumpstr=0.08))
    reg("ceramic_black", solid(L(0.08, 0.08, 0.08), 0.55, bumpscale=150, bumpstr=0.05))
    reg("ceramic_sage", solid(L(0.6, 0.64, 0.56), 0.6))
    reg("ceramic_rust", solid(L(0.62, 0.32, 0.18), 0.6))
    reg("terracotta_pot", solid(L(0.66, 0.38, 0.25), 0.85, bumpscale=80, bumpstr=0.2))
    reg("concrete_light", solid(L(0.7, 0.69, 0.66), 0.85, bumpscale=70, bumpstr=0.25))
    reg("screen_white", solid(L(0.95, 0.95, 0.94), 0.9))
    reg("screen_glow", m_screen_glow)
    reg("aluminium_dark", solid(L(0.12, 0.12, 0.13), 0.35, 0.8))
    reg("paper_white", solid(L(0.94, 0.93, 0.9), 0.8))
    reg("fruit_green", solid(L(0.45, 0.62, 0.2), 0.35, coat=0.3))
    # canvases (UV 0..1, v up), colours picked from the brochure renders
    reg("art_warm_shapes", art(L(0.93, 0.90, 0.85), [            # img-003
        (L(0.84, 0.76, 0.67), ("ellipse", 0.42, 0.8, 0.4, 0.12)),
        (L(0.84, 0.76, 0.67), ("rect", 0.02, 0.62, 0.5, 0.8)),
        (L(0.1, 0.1, 0.1), ("rect", 0.27, 0.36, 0.295, 0.74)),
        (L(0.80, 0.58, 0.20), ("circle", 0.62, 0.6, 0.11)),
        (L(0.1, 0.12, 0.22), ("half_lo", 0.62, 0.43, 0.15)),
        (L(0.1, 0.12, 0.22), ("half_lo", 0.62, 0.3, 0.12)),
        (L(0.55, 0.2, 0.1), ("rect", 0.0, 0.08, 0.26, 0.42), [("circle", 0.26, 0.25, 0.1)]),
        (L(0.84, 0.76, 0.67), ("rect", 0.0, 0.0, 1.0, 0.04))]))
    reg("art_blush", art(L(0.92, 0.89, 0.85), [                   # img-002
        (L(0.06, 0.07, 0.12), ("rect", 0.0, 0.0, 0.42, 1.0), [("ellipse", 0.42, 0.5, 0.12, 0.5)]),
        (L(0.80, 0.62, 0.53), ("ellipse", 0.66, 0.62, 0.22, 0.36)),
        (L(0.86, 0.72, 0.64), ("ellipse", 0.72, 0.3, 0.18, 0.22)),
        (L(0.69, 0.5, 0.42), ("half_hi", 0.5, 0.82, 0.14))]))
    reg("art_still_life", art(L(0.74, 0.70, 0.66), [              # img-005, left
        (L(0.90, 0.88, 0.84), ("rect", 0.0, 0.0, 1.0, 0.3)),
        (L(0.25, 0.22, 0.2), ("rect", 0.597, 0.6, 0.603, 1.0)),
        (L(0.72, 0.32, 0.16), ("half_hi", 0.6, 0.55, 0.09)),
        (L(0.72, 0.32, 0.16), ("rect", 0.57, 0.6, 0.63, 0.64)),
        (L(0.06, 0.06, 0.06), ("rect", 0.2, 0.26, 0.3, 0.42)),
        (L(0.06, 0.06, 0.06), ("ellipse", 0.25, 0.42, 0.04, 0.02)),
        (L(0.88, 0.58, 0.5), ("rect", 0.42, 0.2, 0.5, 0.27)),
        (L(0.88, 0.58, 0.5), ("rect", 0.38, 0.1, 0.46, 0.17))]))
    reg("art_mountain", art_wash([(0.15, L(0.62, 0.16, 0.1)), (0.35, L(0.85, 0.45, 0.32)),       # img-008
                                  (0.5, L(0.93, 0.85, 0.75)), (0.62, L(0.78, 0.55, 0.3)),
                                  (0.8, L(0.55, 0.62, 0.72))], scale=2.2, dist=3.0))
    reg("art_swirl", art_wash([(0.1, L(0.72, 0.64, 0.52)), (0.5, L(0.9, 0.86, 0.78)),           # img-007
                               (0.9, L(0.8, 0.72, 0.6))], scale=2.5, dist=6.0, wave=True))
    reg("art_cloud", art_wash([(0.2, L(0.78, 0.8, 0.78)), (0.45, L(0.93, 0.92, 0.9)),
                               (0.6, L(0.62, 0.68, 0.66)), (0.85, L(0.85, 0.82, 0.76))], scale=1.6, dist=2.5))
    reg("art_ochre", art(L(0.90, 0.86, 0.79), [
        (L(0.78, 0.55, 0.25), ("circle", 0.38, 0.58, 0.24)),
        (L(0.35, 0.33, 0.3), ("half_hi", 0.62, 0.32, 0.22)),
        (L(0.62, 0.3, 0.18), ("rect", 0.15, 0.12, 0.85, 0.16))]))


# =============================================================== soft furnishing shapes
def pillow(p, w, h, t, mat, col=None, n=10, sag=0.0):
    """a stuffed cushion lying in the local xy plane (thickness along z), pinched at the seams"""
    def f(u, v):
        return max(0.0, (1 - abs(u) ** 3) * (1 - abs(v) ** 3)) ** 0.55
    rng = p.rng
    ph = rng.random() * 6.28
    pts, idx = [], {}

    def vid(i, j, top):
        u, v = -1 + 2 * i / n, -1 + 2 * j / n
        border = i in (0, n) or j in (0, n)
        key = (i, j, True if border else top)
        if key not in idx:
            fz = f(u, v)
            wob = 1 + 0.03 * math.sin(3 * u + ph) * fz
            z = (t / 2) * fz * wob * (1 if top else -1) - sag * fz * fz
            idx[key] = len(pts)
            pts.append((u * w / 2 * (1 + 0.02 * (1 - abs(v))), v * h / 2, z))
        return idx[key]
    faces = []
    for j in range(n):
        for i in range(n):
            faces.append([vid(i, j, True), vid(i + 1, j, True), vid(i + 1, j + 1, True), vid(i, j + 1, True)])
            faces.append([vid(i, j + 1, False), vid(i + 1, j + 1, False), vid(i + 1, j, False), vid(i, j, False)])
    p.mesh(pts, faces, mat, SM1, col)


def standing_pillow(p, x, y, z, w, h, t, mat, lean=15.0, rz=0.0, sag=0.0):
    """a cushion stood on its bottom edge at (x, y, z), leaning back (towards +y) by lean degrees"""
    with p.at(x, y, z, rz=rz):
        with p.at(0, 0, h / 2 * math.cos(math.radians(lean)), rx=90 - lean):
            pillow(p, w, h, t, mat, sag=sag)


def drape(p, x0, x1, y0, y1, top, hang, mat, sides=True, foot=True, head=False, amp=0.02, wav=0.16,
          lift=0.012, step=0.045, r=0.05, hang_foot=None, tuck=0.0):
    """a cloth laid over a box top (x0..x1, y0..y1 at height top) falling `hang` over the
    sides/foot (foot = -y end) with soft folds; returns nothing (adds a smooth surface)"""
    rng = p.rng
    hf = hang if hang_foot is None else hang_foot
    W, Lh = x1 - x0, y1 - y0
    sx0 = x0 - (hang if sides else 0)
    sx1 = x1 + (hang if sides else 0)
    sy0 = y0 - (hf if foot else 0)
    sy1 = y1 + (hang if head else 0)
    nu = max(4, int((sx1 - sx0) / step))
    nv = max(4, int((sy1 - sy0) / step))
    ph = [rng.random() * 6.28 for _ in range(6)]
    k = 2 * math.pi / wav

    def bend(d):
        """arc length d past the edge -> (outward, down)"""
        q = math.pi * r / 2
        if d <= 0:
            return 0.0, 0.0
        if d < q:
            a = d / r
            return r * math.sin(a), r * (1 - math.cos(a))
        return r, r + (d - q)

    def fn(u, v):
        s = sx0 + (sx1 - sx0) * u
        t = sy0 + (sy1 - sy0) * v
        cx = min(max(s, x0), x1)
        cy = min(max(t, y0), y1)
        dx = s - cx
        dy = t - cy
        d = math.hypot(dx, dy)
        z = top + lift * (math.sin(5.1 * cx + ph[0]) * math.sin(4.3 * cy + ph[1]) * 0.6
                          + 0.4 * math.sin(9.7 * cx + 3.1 * cy + ph[2]))
        z += 0.012 * (1 - ((cx - (x0 + x1) / 2) / (W / 2)) ** 2)  # fuller in the middle
        if d < 1e-6:
            return (cx, cy, z)
        o, dn = bend(d)
        ux, uy = dx / d, dy / d
        along = cx * abs(uy) + cy * abs(ux)
        # folds only push outward, so the cloth never dips into the box it hangs over
        fold = amp * min(1.0, dn / 0.15) * (1.45 + math.sin(k * along + ph[3]) + 0.45 * math.sin(2.3 * k * along + ph[4]))
        o += fold + tuck * dn + 0.006 * min(1.0, dn / 0.03)
        return (cx + ux * o, cy + uy * o, z - dn)
    p.grid(fn, nu, nv, mat, SM1)


# =============================================================== furniture (own frame: front is -y, floor z = 0)
def sofa(p, w, d, h=0.74, seat=0.43, fabric="fabric_stone", arms=(), backs=("B",), cushions=True, base="plinth",
         pillows=(), throw=None, back_cushions=True, arm_h=None, **_):
    """one sofa module. arms/backs: any of L (-x), R (+x), B (back, +y)
    base: plinth (recessed dark), legs (black metal), frame (outdoor aluminium)"""
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    t = 0.22 if base != "frame" else 0.12
    outdoor = base == "frame"
    zb = 0.08
    if base == "plinth":
        p.box(x0 + 0.04, y0 + 0.04, 0.0, x1 - 0.04, y1 - 0.04, zb, "matte_black", 0.004)
    elif base == "legs":
        for sx in (x0 + 0.06, x1 - 0.06):
            for sy in (y0 + 0.06, y1 - 0.06):
                p.cyl(sx, sy, 0.0, zb, 0.018, "black_metal", 0.002, 12)
    else:  # aluminium frame on slim legs
        zb = 0.14
        for sx in (x0 + 0.02, x1 - 0.04):
            for sy in (y0 + 0.02, y1 - 0.04):
                p.box(sx, sy, 0.0, sx + 0.025, sy + 0.025, zb, "aluminium_dark", 0.003)
        p.box(x0, y0, zb, x1, y1, zb + 0.05, "aluminium_dark", 0.004)
    body_top = 0.25 if not outdoor else zb + 0.07
    if not outdoor:
        p.box(x0, y0, zb, x1, y1, body_top, fabric, 0.04)
    sx0 = x0 + (t if "L" in arms or "L" in backs else 0)
    sx1 = x1 - (t if "R" in arms or "R" in backs else 0)
    sy1 = y1 - (t if "B" in backs else 0)
    seat_top = seat if not outdoor else zb + 0.07 + 0.17
    if cushions:
        n = max(1, round((sx1 - sx0) / 0.9))
        step = (sx1 - sx0) / n
        for k in range(n):
            p.box(sx0 + k * step + 0.006, y0 + 0.01, body_top, sx0 + (k + 1) * step - 0.006, sy1 - 0.01, seat_top,
                  fabric, 0.05)
    bh = h - 0.14 if back_cushions else h
    if "B" in backs:
        p.box(x0, y1 - t, body_top if not outdoor else zb + 0.05, x1, y1, bh if not outdoor else zb + 0.4,
              fabric if not outdoor else "aluminium_dark", 0.05 if not outdoor else 0.004)
    for sd in ("L", "R"):
        if sd in backs:
            ax0, ax1 = (x0, x0 + t) if sd == "L" else (x1 - t, x1)
            p.box(ax0, y0, body_top, ax1, y1, bh, fabric, 0.05)
    for a in arms:
        if a in backs:
            continue
        ax0, ax1 = (x0, x0 + t) if a == "L" else (x1 - t, x1)
        if outdoor:
            p.box(ax0 + 0.02, y0, zb + 0.05, ax1 - 0.02, y1 - 0.02, seat_top + 0.2, fabric, 0.03)
        else:
            p.box(ax0, y0, body_top, ax1, y1 - (t * 0.6 if "B" in backs else 0), arm_h or seat + 0.17, fabric, 0.05)
    # loose back cushions leaning on the back
    if back_cushions and "B" in backs:
        n = max(1, round((sx1 - sx0) / 0.85))
        step = (sx1 - sx0) / n
        ch = (h - seat_top) + (0.05 if not outdoor else 0.18)
        for k in range(n):
            cx = sx0 + (k + 0.5) * step
            standing_pillow(p, cx, sy1 - 0.09, seat_top - 0.02, step - 0.03, ch, 0.17 if not outdoor else 0.2,
                            fabric, lean=14 + p.rng.uniform(-2, 2))
    for sd in ("L", "R"):  # side backs of a corner module get a cushion too
        if back_cushions and sd in backs and "B" in backs:
            cx = sx0 + 0.09 if sd == "L" else sx1 - 0.09
            standing_pillow(p, cx, (y0 + sy1) / 2 - 0.05, seat_top - 0.02, (sy1 - y0) - 0.15, h - seat_top + 0.05, 0.17,
                            fabric, lean=14, rz=90 if sd == "R" else -90)
    # throw pillows along the back, in the order given
    if pillows:
        n = len(pillows)
        span = (sx1 - sx0) - 0.1
        for k, pm in enumerate(pillows):
            cx = sx0 + 0.05 + span * (k + 0.5) / n + p.rng.uniform(-0.04, 0.04)
            size = 0.5 if k % 3 != 2 else 0.42
            standing_pillow(p, cx, sy1 - 0.27, seat_top - 0.02, size, size, 0.16, pm,
                            lean=22 + p.rng.uniform(-6, 6), rz=p.rng.uniform(-12, 12))
    if throw:
        side = "R" if "R" in arms else ("L" if "L" in arms else None)
        if side:  # over the arm
            ax0, ax1 = (x0, x0 + t) if side == "L" else (x1 - t, x1)
            drape(p, ax0 - 0.01, ax1 + 0.01, y0 + 0.25, y0 + 0.62, (arm_h or seat + 0.17) + 0.012, 0.26, throw,
                  foot=False, amp=0.025, r=0.04)
        else:  # folded on the seat corner
            p.box(sx1 - 0.65, y0 + 0.1, seat_top, sx1 - 0.15, y0 + 0.5, seat_top + 0.05, throw, 0.02)


def curved_sofa(p, cx, cy, r_in, depth, a0, a1, fabric="fabric_mocha", h=0.72, seat=0.42, pillows=(), throw=None,
                **_):
    """an arc of sofa around (cx, cy), seats facing the centre; built in plan coordinates"""
    steps = max(8, int(abs(a1 - a0) / 4))
    ro = r_in + depth
    rb = ro - 0.24
    p.prism(arc_ring(cx, cy, r_in + 0.05, ro - 0.05, a0, a1, steps), 0.0, 0.07, "matte_black", 0.004)
    p.prism(arc_ring(cx, cy, r_in, ro, a0, a1, steps), 0.07, 0.25, fabric, 0.04)
    p.prism(arc_ring(cx, cy, rb, ro, a0 + 1, a1 - 1, steps), 0.25, h - 0.1, fabric, 0.06)
    nseat = max(2, round(abs(a1 - a0) / 32))
    for k in range(nseat):
        aa = a0 + (a1 - a0) * k / nseat + 0.5
        ab = a0 + (a1 - a0) * (k + 1) / nseat - 0.5
        p.prism(arc_ring(cx, cy, r_in + 0.01, rb - 0.005, aa, ab, 8), 0.25, seat, fabric, 0.05)
        am = math.radians((aa + ab) / 2)
        rr = rb - 0.1
        # back cushion facing the centre
        standing_pillow(p, cx + rr * math.cos(am), cy + rr * math.sin(am), seat - 0.02,
                        0.8 * abs(ab - aa) / 57.3 * rr, h - seat + 0.04, 0.16, fabric,
                        lean=14, rz=math.degrees(am) - 90)
    for a in (a0, a1):  # rounded arm ends
        A = math.radians(a)
        mx, my = cx + (r_in + depth / 2) * math.cos(A), cy + (r_in + depth / 2) * math.sin(A)
        p.cyl(mx, my, 0.07, seat + 0.12, depth / 2, fabric, 0.06, 28)
    n = len(pillows)
    for k, pm in enumerate(pillows):
        am = math.radians(a0 + (a1 - a0) * (k + 1) / (n + 1) + p.rng.uniform(-3, 3))
        rr = rb - 0.3
        standing_pillow(p, cx + rr * math.cos(am), cy + rr * math.sin(am), seat - 0.02, 0.48, 0.48, 0.16, pm,
                        lean=24, rz=math.degrees(am) - 90 + p.rng.uniform(-10, 10))
    if throw:
        am = math.radians(a0 + (a1 - a0) * 0.8)
        rr = r_in + depth * 0.45
        with p.at(cx + rr * math.cos(am), cy + rr * math.sin(am), 0, rz=math.degrees(am) - 90):
            drape(p, -0.3, 0.3, -0.25, 0.3, seat + 0.01, 0.18, throw, sides=False, foot=True, amp=0.02)


def lounge_ottoman(p, w=1.1, d=0.75, h=0.4, fabric="fabric_cream", throw=None, **_):
    """a soft pebble ottoman (img-007)"""
    p.prism(superellipse(w - 0.08, d - 0.08, 3.0, 40), 0.0, 0.06, "matte_black", 0.004)
    p.prism(superellipse(w, d, 2.6, 48, 0.03, p.rng), 0.04, h, fabric, 0.09)
    if throw:
        drape(p, -0.25, 0.25, -d / 2 + 0.02, d / 2 - 0.02, h + 0.02, 0.2, throw, sides=False, foot=True, head=True,
              amp=0.02, r=0.06)


def pouf(p, r=0.3, h=0.42, fabric="fabric_boucle", **_):
    p.cyl(0, 0, 0, h, r, fabric, 0.09, 36)


def armchair(p, w=0.78, d=0.78, h=0.72, seat=0.42, fabric="fabric_boucle", base="plinth", pillow_mat=None, **_):
    """tub armchair with a curved shell back (img-003 swivel chair)"""
    r = w / 2
    if base == "plinth":
        p.cyl(0, 0, 0, 0.06, r * 0.75, "matte_black", 0.004, 32)
    else:
        for a in (45, 135, 225, 315):
            A = math.radians(a)
            p.tube([(0.8 * r * math.cos(A), 0.8 * r * math.sin(A), 0), (0.7 * r * math.cos(A), 0.7 * r * math.sin(A), 0.12)],
                   0.015, "walnut", SM, 10)
    p.cyl(0, 0, 0.06, 0.26, r, fabric, 0.05, 40, ry=d / 2)
    p.cyl(0, -0.02, 0.26, seat, r - 0.1, fabric, 0.06, 32, ry=d / 2 - 0.12)
    p.prism(arc_ring(0, 0, r - 0.13, r, -30, 210, 24), 0.24, h, fabric, 0.06)
    if pillow_mat:
        standing_pillow(p, 0, 0.12, seat - 0.02, 0.42, 0.32, 0.14, pillow_mat, lean=22)


def dining_chair(p, fabric="fabric_beige", legs="walnut", seat=0.47, **_):
    """modern upholstered dining chair: curved shell back on slim tapered legs (img-004)"""
    for sx, sy in ((-0.2, -0.19), (0.2, -0.19), (-0.19, 0.17), (0.19, 0.17)):
        p.tube([(sx * 1.08, sy * 1.12, 0.0), (sx, sy, seat - 0.06)], [0.011, 0.017], legs, SM, 10)
    p.prism(rrect(0.48, 0.46, 0.12, 5), seat - 0.07, seat - 0.05, legs, 0.004)
    with p.at(0, -0.02, 0):
        p.prism(superellipse(0.5, 0.47, 3.2, 40), seat - 0.05, seat + 0.02, fabric, 0.03)
    p.prism(arc_ring(0, -0.02, 0.215, 0.265, 15, 165, 20), seat - 0.02, seat + 0.33, fabric, 0.03)
    p.prism(arc_ring(0, -0.02, 0.24, 0.255, 19, 161, 20), seat + 0.33, seat + 0.334, "gold_satin", 0.001)


def task_chair(p, fabric="fabric_charcoal", **_):
    """office chair: five-star base, mesh-look back, padded seat"""
    for k in range(5):
        a = math.radians(90 + 72 * k)
        p.tube([(0, 0, 0.09), (0.3 * math.cos(a), 0.3 * math.sin(a), 0.06)], 0.016, "aluminium_dark", SM, 8)
        p.cyl(0.3 * math.cos(a), 0.3 * math.sin(a), 0.0, 0.05, 0.025, "matte_black", 0.004, 12)
    p.cyl(0, 0, 0.08, 0.42, 0.025, "chrome", 0.002, 16)
    p.prism(rrect(0.5, 0.48, 0.1, 5), 0.42, 0.5, fabric, 0.04)
    with p.at(0, 0.27, 0.55, rx=-8):
        p.prism(rrect(0.46, 0.05, 0.02, 3), 0.0, 0.52, fabric, 0.02)
    p.box(-0.015, 0.2, 0.42, 0.015, 0.28, 0.6, "aluminium_dark", 0.004)
    for sx in (-0.26, 0.26):
        p.box(sx - 0.015, -0.05, 0.48, sx + 0.015, 0.05, 0.66, "aluminium_dark", 0.004)
        p.box(sx - 0.03, -0.14, 0.66, sx + 0.03, 0.12, 0.69, "matte_black", 0.01)


def bar_stool(p, seat=0.66, leather_mat="leather_tan", wood="walnut", **_):
    """walnut counter stool with a leather seat and low back (img-008)"""
    for sx, sy in ((-0.17, -0.17), (0.17, -0.17), (-0.17, 0.17), (0.17, 0.17)):
        p.tube([(sx * 1.1, sy * 1.1, 0), (sx * 0.95, sy * 0.95, seat - 0.04)], [0.016, 0.02], wood, SM, 10)
    for z in (0.22,):
        p.box(-0.18, -0.2, z, 0.18, -0.17, z + 0.025, wood, 0.004)
        p.box(-0.18, 0.17, z, 0.18, 0.2, z + 0.025, wood, 0.004)
        p.box(-0.2, -0.18, z + 0.1, -0.17, 0.18, z + 0.125, wood, 0.004)
        p.box(0.17, -0.18, z + 0.1, 0.2, 0.18, z + 0.125, wood, 0.004)
    p.prism(superellipse(0.44, 0.42, 3.0, 32), seat - 0.04, seat + 0.03, leather_mat, 0.025)
    p.prism(arc_ring(0, -0.02, 0.17, 0.215, 25, 155, 16), seat + 0.04, seat + 0.24, leather_mat, 0.025)
    for a in (35, 145):
        A = math.radians(a)
        p.tube([(0.19 * math.cos(A), -0.02 + 0.19 * math.sin(A), seat), (0.19 * math.cos(A), -0.02 + 0.19 * math.sin(A), seat + 0.06)],
               0.012, wood, SM, 8)


def footstool(p, leather_mat="leather_black", **_):
    """Eames-style ottoman to go with the lounge chair"""
    for k in range(4):
        a = math.radians(45 + 90 * k)
        p.tube([(0, 0, 0.12), (0.26 * math.cos(a), 0.26 * math.sin(a), 0.03)], 0.012, "aluminium_dark", SM, 8)
    p.cyl(0, 0, 0.1, 0.24, 0.02, "aluminium_dark", 0.002, 12)
    p.prism(rrect(0.62, 0.48, 0.14, 6), 0.24, 0.29, "walnut", 0.006)
    p.prism(rrect(0.6, 0.46, 0.13, 6), 0.29, 0.39, leather_mat, 0.035)


def coffee_table(p, w=1.3, d=0.7, h=0.36, top="travertine", base="walnut", style="rounded", **_):
    """sculptural low table: thick rounded top on a recessed block base (img-005 / img-003 / img-008)"""
    if style == "pebble":
        ring = superellipse(w, d, 2.4, 56, 0.05, p.rng)
        p.prism(ring, h - 0.045, h, top, 0.012)
        p.prism(superellipse(w * 0.55, d * 0.5, 2.6, 40), 0.0, h - 0.045, base, 0.01)
        return
    if style == "brass":  # dark top in a brass tray on a brass block (img-003, img-008)
        p.prism(rrect(w, d, 0.1, 6), h - 0.06, h - 0.005, base, 0.006)
        p.prism(rrect(w - 0.04, d - 0.04, 0.09, 6), h - 0.015, h, top, 0.004)
        p.prism(rrect(w * 0.62, d * 0.62, 0.06, 5), 0.0, h - 0.06, base, 0.006)
        return
    p.prism(rrect(w, d, 0.16, 8), h - 0.055, h - 0.035, base, 0.004)            # walnut edge band
    p.prism(rrect(w - 0.01, d - 0.01, 0.155, 8), h - 0.035, h, top, 0.008)      # travertine slab
    p.prism(rrect(w * 0.42, d * 0.55, 0.05, 4), 0.0, h - 0.055, base, 0.006)    # block base
    p.box(-w * 0.32, -d * 0.18, h, -w * 0.12, d * 0.1, h + 0.004, base, 0.002)  # inlaid walnut tray


def side_table(p, r=0.24, h=0.5, top="travertine", base="travertine", style="drum", **_):
    if style == "drum":
        p.lathe([(r * 0.8, 0.0), (r * 0.7, h * 0.5), (r * 0.82, h - 0.04), (r, h - 0.03), (r, h), (0, h)], base,
                SM, 40)
    elif style == "brass":
        p.cyl(0, 0, 0, 0.02, r * 0.6, "gold_satin", 0.004, 32)
        p.cyl(0, 0, 0.02, h - 0.03, 0.02, "gold_satin", 0.002, 12)
        p.cyl(0, 0, h - 0.03, h, r, top, 0.006, 40)
    else:  # pedestal
        p.cyl(0, 0, 0, h - 0.04, r * 0.45, base, 0.006, 32)
        p.cyl(0, 0, h - 0.04, h, r, top, 0.008, 40)


def table(p, w, d, h=0.75, top="walnut", base="walnut", style="legs", **_):
    """dining table: rounded walnut top on splayed tapered legs (img-004)"""
    p.prism(rrect(w, d, 0.06, 4), h - 0.035, h, top, 0.006)
    p.prism(rrect(w - 0.2, d - 0.16, 0.03, 3), h - 0.09, h - 0.035, base, 0.004)
    if style == "legs":
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = sx * (w / 2 - 0.16), sy * (d / 2 - 0.13)
                p.tube([(x + sx * 0.07, y + sy * 0.03, 0.0), (x, y, h - 0.07)], [0.018, 0.03], base, SM, 12)
    else:
        for sx in (-w / 2 + 0.25, w / 2 - 0.33):
            p.box(sx, -d / 2 + 0.12, 0.0, sx + 0.08, d / 2 - 0.12, h - 0.04, base, 0.004)


def outdoor_table(p, w=1.1, d=0.75, h=0.34, **_):
    """teak coffee table with a slatted top and frame legs (img-009/010)"""
    n = int(d / 0.1)
    sw = d / n
    for k in range(n):
        p.box(-w / 2, -d / 2 + k * sw + 0.004, h - 0.035, w / 2, -d / 2 + (k + 1) * sw - 0.004, h, "teak", 0.004)
    for sx in (-w / 2 + 0.04, w / 2 - 0.1):
        p.box(sx, -d / 2 + 0.03, 0.0, sx + 0.06, d / 2 - 0.03, 0.05, "teak", 0.004)
        p.box(sx, -d / 2 + 0.03, 0.05, sx + 0.06, -d / 2 + 0.09, h - 0.035, "teak", 0.004)
        p.box(sx, d / 2 - 0.09, 0.05, sx + 0.06, d / 2 - 0.03, h - 0.035, "teak", 0.004)
    p.box(-w / 2 + 0.04, -d / 2 + 0.03, h - 0.08, w / 2 - 0.04, -d / 2 + 0.07, h - 0.035, "teak", 0.004)
    p.box(-w / 2 + 0.04, d / 2 - 0.07, h - 0.08, w / 2 - 0.04, d / 2 - 0.03, h - 0.035, "teak", 0.004)


def bistro_set(p, **_):
    """small round teak-and-black table with two slatted chairs (balcony)"""
    p.cyl(0, 0, 0, 0.02, 0.22, "black_metal", 0.004, 24)
    p.cyl(0, 0, 0.02, 0.7, 0.02, "black_metal", 0.002, 12)
    p.cyl(0, 0, 0.7, 0.73, 0.33, "teak", 0.005, 40)
    for sx in (-0.55, 0.55):
        with p.at(sx, 0, 0, rz=90 if sx < 0 else -90):
            for lx, ly in ((-0.2, -0.2), (0.2, -0.2), (-0.2, 0.2), (0.2, 0.2)):
                p.tube([(lx, ly, 0), (lx * 0.95, ly * 0.95, 0.44)], 0.012, "black_metal", SM, 8)
            for k in range(4):
                p.box(-0.22, -0.22 + k * 0.11 + 0.005, 0.44, 0.22, -0.22 + (k + 1) * 0.11 - 0.005, 0.465, "teak", 0.003)
            with p.at(0, 0.24, 0.47, rx=-12):
                for k in range(3):
                    p.box(-0.22, -0.012, 0.1 + k * 0.1, 0.22, 0.012, 0.17 + k * 0.1, "teak", 0.003)
                for lx in (-0.2, 0.2):
                    p.tube([(lx, 0, -0.03), (lx, 0, 0.4)], 0.01, "black_metal", SM, 8)


def bed(p, w, l, fabric_base="fabric_stone", bedding="fabric_white", duvet=None, throw="fabric_knit",
        cushions=("fabric_velvet_rust", "fabric_boucle"), headboard="channel", euro=None, **_):
    """bed with the head at +y; l includes the upholstered headboard. Layered: draped duvet with a
    turned-down sheet, throw across the foot, sleeping pillows, euro shams and accent cushions"""
    duvet = duvet or bedding
    euro = euro or fabric_base
    x0, x1, y0, y1 = -w / 2, w / 2, -l / 2, l / 2
    hb = y1 - 0.1
    if headboard == "channel":
        p.box(x0 - 0.1, hb + 0.02, 0.0, x1 + 0.1, y1, 1.15, fabric_base, 0.02)
        n = max(6, round((w + 0.2) / 0.22))
        cw = (w + 0.2) / n
        for k in range(n):
            p.box(x0 - 0.1 + k * cw + 0.004, hb - 0.03, 0.3, x0 - 0.1 + (k + 1) * cw - 0.004, hb + 0.04, 1.12,
                  fabric_base, 0.05)
    else:
        p.box(x0 - 0.08, hb, 0.0, x1 + 0.08, y1, 1.1, fabric_base, 0.05)
    p.box(x0 + 0.06, y0 + 0.06, 0.0, x1 - 0.06, hb - 0.04, 0.08, "matte_black", 0.004)  # recessed plinth
    p.box(x0, y0, 0.08, x1, hb - 0.03, 0.32, fabric_base, 0.03)                          # upholstered base
    p.box(x0 + 0.03, y0 + 0.03, 0.32, x1 - 0.03, hb - 0.04, 0.55, bedding, 0.05)         # mattress
    top = 0.6
    turn = hb - 0.72
    drape(p, x0 + 0.03, x1 - 0.03, y0 + 0.03, turn, top, 0.27, duvet, amp=0.012, wav=0.24, lift=0.012, r=0.05)
    drape(p, x0 + 0.03, x1 - 0.03, turn - 0.32, turn + 0.02, top + 0.03, 0.12, bedding, foot=False, amp=0.01,
          lift=0.006, r=0.04)  # the turned-down top of the duvet
    if throw:
        drape(p, x0 + 0.02, x1 - 0.02, y0 + 0.1, y0 + 0.62, top + 0.035, 0.34, throw, foot=False, amp=0.025, lift=0.008,
              r=0.04)
    npil = 2 if w < 1.7 else 2
    pw = (w - 0.12) / npil
    for k in range(npil):  # sleeping pillows, leaning on the euro shams
        cx = x0 + 0.06 + (k + 0.5) * pw
        standing_pillow(p, cx, hb - 0.42, 0.55, pw - 0.06, 0.5, 0.16, bedding, lean=62, rz=p.rng.uniform(-3, 3))
    for k in range(npil):  # euro shams against the headboard
        cx = x0 + 0.06 + (k + 0.5) * pw
        standing_pillow(p, cx, hb - 0.2, 0.55, pw - 0.04, 0.62, 0.18, euro, lean=12)
    cz = list(cushions)
    for k, pm in enumerate(cz):  # accent cushions in front
        cx = (k - (len(cz) - 1) / 2) * 0.46
        standing_pillow(p, cx, hb - 0.62, 0.57, 0.46, 0.46, 0.15, pm, lean=28, rz=p.rng.uniform(-8, 8))
    standing_pillow(p, 0, hb - 0.8, 0.57, 0.55, 0.3, 0.13, cz[0] if cz else fabric_base, lean=34)  # lumbar


def nightstand(p, w=0.5, d=0.42, h=0.52, body="walnut", **_):
    p.box(-w / 2, -d / 2, 0.1, w / 2, d / 2, h, body, 0.006)
    p.box(-w / 2 + 0.04, -d / 2 + 0.04, 0.0, w / 2 - 0.04, d / 2 - 0.04, 0.1, "matte_black", 0.002)
    p.box(-w / 2 + 0.015, -d / 2 - 0.004, h - 0.19, w / 2 - 0.015, -d / 2, h - 0.03, body, 0.003)
    p.box(-w / 2 + 0.015, -d / 2 - 0.004, 0.11, w / 2 - 0.015, -d / 2, h - 0.2, body, 0.003)
    p.box(-0.06, -d / 2 - 0.016, h - 0.12, 0.06, -d / 2 - 0.004, h - 0.105, "gold_satin", 0.002)


def wardrobe(p, w, d, h=2.4, body="lacquer_greige", door=0.5, **_):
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
        p.box(hx - 0.008, y0 - 0.025, 0.9, hx + 0.008, y0, 1.5, "gold_satin", 0.003)


def counter(p, w, d, h=0.9, body="lacquer_greige", top="quartz_white", sink=None, hob=None, upper=False,
            upper_body="walnut", tall=None, **_):
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    runs = [(x0, x1)]
    if tall:  # the base run stops at the tall unit
        tx0, tx1 = tall
        runs = [r for r in ((x0, tx0), (tx1, x1)) if r[1] - r[0] > 0.05]
    for rx0, rx1 in runs:
        p.box(rx0, y0 + 0.06, 0.0, rx1, y1, 0.1, "matte_black", 0.002)
        p.box(rx0, y0 + 0.02, 0.1, rx1, y1, h - 0.04, body, 0.003)
        n = max(1, round((rx1 - rx0) / 0.6))
        dw = (rx1 - rx0) / n
        for k in range(n):
            dx0, dx1 = rx0 + k * dw + 0.002, rx0 + (k + 1) * dw - 0.002
            p.box(dx0, y0, 0.105, dx1, y0 + 0.02, h - 0.045, body, 0.002)
            p.box(dx0 + 0.05, y0 - 0.02, h - 0.1, dx1 - 0.05, y0, h - 0.085, "gold_satin", 0.002)
        p.box(rx0 - (0.01 if rx0 == x0 else 0.0), y0 - 0.02, h - 0.04, rx1 + (0.01 if rx1 == x1 else 0.0), y1, h, top,
              0.004)
    if sink is not None:
        sx = sink
        p.box(sx - 0.38, -0.21, h, sx + 0.38, 0.19, h + 0.002, "chrome", 0.001)
        p.box(sx - 0.35, -0.18, h + 0.002, sx + 0.35, 0.16, h + 0.003, "matte_black", 0.0)
        p.tube([(sx, 0.24, h), (sx, 0.24, h + 0.36), (sx, 0.18, h + 0.42), (sx, 0.08, h + 0.4)], 0.014, "chrome", SM, 12)
    if hob is not None:
        p.box(hob - 0.3, -0.25, h, hob + 0.3, 0.25, h + 0.006, "black_glass", 0.002)
        for hx, hy, rr in ((-0.15, -0.1, 0.09), (0.15, -0.1, 0.07), (-0.15, 0.12, 0.07), (0.15, 0.12, 0.09)):
            p.cyl(hob + hx, hy, h + 0.006, h + 0.0065, rr, "aluminium_dark", 0.0, 32)
    if upper:
        p.box(x0, y1 - 0.35, 1.55, x1, y1, 2.3, upper_body, 0.003)
        p.box(x0, y1 - 0.36, 1.5, x1, y1 - 0.34, 1.52, "led_warm", 0.0)  # under-cabinet strip
    if tall:  # tall unit (fridge / pantry) at local x range
        p.box(tx0, y0 + 0.06, 0.0, tx1, y1, 0.1, "matte_black", 0.002)
        p.box(tx0, y0 + 0.02, 0.1, tx1, y1, 2.3, body, 0.003)
        p.box(tx0 + 0.002, y0, 0.1, (tx0 + tx1) / 2 - 0.002, y0 + 0.02, 2.3, body, 0.002)
        p.box((tx0 + tx1) / 2 + 0.002, y0, 0.1, tx1 - 0.002, y0 + 0.02, 2.3, body, 0.002)
        for hx in ((tx0 + tx1) / 2 - 0.04, (tx0 + tx1) / 2 + 0.03):  # long bar pulls
            p.box(hx, y0 - 0.025, 0.9, hx + 0.012, y0, 1.6, "gold_satin", 0.002)


def desk(p, w, d, h=0.75, top="walnut", legs="black_metal", drawer=True, **_):
    p.box(-w / 2, -d / 2, h - 0.03, w / 2, d / 2, h, top, 0.004)
    for sx in (-w / 2 + 0.03, w / 2 - 0.05):
        p.box(sx, -d / 2 + 0.03, 0.0, sx + 0.02, d / 2 - 0.03, 0.02, legs, 0.002)
        p.box(sx, -0.01, 0.02, sx + 0.02, 0.01, h - 0.03, legs, 0.002)
        p.box(sx, -d / 2 + 0.03, h - 0.06, sx + 0.02, d / 2 - 0.03, h - 0.03, legs, 0.002)
    if drawer and w > 1.0:
        p.box(w / 2 - 0.5, -d / 2 + 0.03, h - 0.15, w / 2 - 0.08, d / 2 - 0.03, h - 0.03, top, 0.004)


def sideboard(p, w, d=0.45, h=0.78, body="walnut", top="walnut", legs=True, **_):
    """walnut sideboard / console with fluted doors"""
    z0 = 0.14 if legs else 0.0
    if legs:
        for sx in (-w / 2 + 0.06, w / 2 - 0.06):
            for sy in (-d / 2 + 0.06, d / 2 - 0.06):
                p.tube([(sx, sy, 0), (sx, sy, z0)], [0.012, 0.018], "walnut", SM, 10)
    p.box(-w / 2, -d / 2 + 0.01, z0, w / 2, d / 2, h - 0.02, body, 0.004)
    p.box(-w / 2 - 0.005, -d / 2, h - 0.02, w / 2 + 0.005, d / 2, h, top, 0.004)
    n = int((w - 0.02) / 0.03)
    fw = (w - 0.02) / n
    for k in range(n):
        x = -w / 2 + 0.01 + (k + 0.5) * fw
        p.cyl(x, -d / 2 + 0.01, z0 + 0.02, h - 0.04, fw / 2, body, SM, 8, ry=0.008)


def shelf(p, w, d=0.35, h=2.1, mat="walnut", rows=5, back="lacquer_greige", led=False, **_):
    t = 0.025
    for sx in (-w / 2, w / 2 - t):
        p.box(sx, -d / 2, 0.0, sx + t, d / 2, h, mat, 0.003)
    for k in range(rows + 1):
        z = 0.06 + k * (h - 0.09) / rows
        p.box(-w / 2 + t, -d / 2, z, w / 2 - t, d / 2, z + t, mat, 0.003)
        if led and 0 < k:
            p.box(-w / 2 + t, -d / 2 + 0.02, z - 0.004, w / 2 - t, -d / 2 + 0.035, z, "led_warm", 0.0)
    if back:
        p.box(-w / 2 + t, d / 2 - 0.01, 0.0, w / 2 - t, d / 2, h, back, 0.0)


def floating_shelf(p, w=1.0, d=0.24, t=0.04, mat="walnut", **_):
    p.box(-w / 2, -d, 0, w / 2, 0, t, mat, 0.004)


def box(p, w, d, h, mat="walnut", z=0.0, legs=False, **_):
    if legs:
        for sx in (-w / 2 + 0.04, w / 2 - 0.06):
            for sy in (-d / 2 + 0.04, d / 2 - 0.06):
                p.box(sx, sy, z, sx + 0.025, sy + 0.025, z + 0.12, "matte_black", 0.002)
        z += 0.12
        h -= 0.12
    p.box(-w / 2, -d / 2, z, w / 2, d / 2, z + h, mat, 0.006)


def bench(p, w, d=0.42, h=0.42, top="walnut", cushion=None, **_):
    """long walnut bench / window seat with an optional seat pad"""
    p.box(-w / 2 + 0.04, -d / 2 + 0.04, 0, w / 2 - 0.04, d / 2 - 0.04, 0.06, "matte_black", 0.002)
    p.box(-w / 2, -d / 2, 0.06, w / 2, d / 2, h, top, 0.006)
    if cushion:
        p.box(-w / 2 + 0.02, -d / 2 + 0.02, h, w / 2 - 0.02, d / 2 - 0.02, h + 0.06, cushion, 0.03)


def tv(p, w=1.45, h=0.83, z=1.0, **_):
    p.box(-w / 2, -0.03, z, w / 2, 0.0, z + h, "matte_black", 0.003)
    p.box(-w / 2 + 0.006, -0.032, z + 0.006, w / 2 - 0.006, -0.03, z + h - 0.006, "black_glass", 0.0)


def tv_wall(p, w=2.0, h=2.88, tv_w=1.65, tv_h=0.95, tv_z=1.05, console=1.9, console_z=0.32, slat=0.09,
            gap=0.012, mat="walnut", niche=True, console_mat="stone_charcoal", **_):
    """walnut slatted TV wall with a floating console lit from underneath (img-003)"""
    p.box(-w / 2, -0.015, 0, w / 2, 0.0, h, "matte_black", 0.0)
    n = int(w / slat)
    sw = w / n
    for k in range(n):
        x = -w / 2 + k * sw
        depth = 0.045 if k % 3 else 0.06
        p.box(x + gap / 2, -depth, 0.0, x + sw - gap / 2, -0.015, h, mat, 0.004)
    tv(p, tv_w, tv_h, tv_z)
    with p.at(0, -0.06, 0):
        p.box(-tv_w / 2, -0.035, tv_z, tv_w / 2, -0.005, tv_z + tv_h, "matte_black", 0.003)
        p.box(-tv_w / 2 + 0.005, -0.037, tv_z + 0.005, tv_w / 2 - 0.005, -0.035, tv_z + tv_h - 0.005, "black_glass", 0.0)
    cd = 0.42
    p.box(-console / 2, -0.06 - cd, console_z, console / 2, -0.06, console_z + 0.16, console_mat, 0.006)
    p.box(-console / 2 + 0.04, -0.06 - cd + 0.06, console_z - 0.006, console / 2 - 0.04, -0.06 - cd + 0.08, console_z,
          "led_warm", 0.0)
    if niche:  # glowing slot above the console
        p.box(-console / 2 + 0.05, -0.062, console_z + 0.17, console / 2 - 0.05, -0.06, console_z + 0.19, "led_warm", 0.0)


def panel(p, w, h, mat="walnut", slats=True, z=0.0, t=0.04, **_):
    """wall cladding, fluted when slats"""
    if not slats:
        p.box(-w / 2, -t, z, w / 2, 0.0, z + h, mat, 0.003)
        return
    p.box(-w / 2, -0.012, z, w / 2, 0.0, z + h, "matte_black", 0.0)
    n = int(w / 0.06)
    sw = w / n
    for k in range(n):
        p.box(-w / 2 + k * sw + 0.006, -t, z, -w / 2 + (k + 1) * sw - 0.006, -0.012, z + h, mat, 0.004)


def pooja(p, w=0.75, d=0.4, h=2.4, **_):
    """pooja unit: walnut base cabinet, backlit brass-and-marble niche, brass diya and bells"""
    p.box(-w / 2, -d, 0.1, w / 2, 0.0, 0.85, "walnut", 0.004)
    p.box(-w / 2 + 0.03, -d + 0.03, 0.0, w / 2 - 0.03, -0.03, 0.1, "matte_black", 0.002)
    p.box(-w / 2, -0.03, 0.85, w / 2, 0.0, h, "marble_slab", 0.002)
    p.box(-w / 2, -d + 0.08, h - 0.08, w / 2, 0.0, h, "walnut", 0.004)
    p.box(-w / 2 + 0.03, -0.035, h - 0.1, w / 2 - 0.03, -0.03, h - 0.085, "led_warm", 0.0)
    p.cyl(0, -0.04, 1.35, 1.351, 0.2, "gold", SM, 48)  # brass halo
    p.lathe([(0.0, 0.85), (0.06, 0.86), (0.05, 0.9), (0.02, 0.94), (0.0, 0.94)], "gold", SM, 24, cx=0, cy=-0.2)
    p.cyl(0, -0.2, 0.94, 0.955, 0.004, "candle_flame", SM, 8)
    for sx in (-0.22, 0.22):
        p.lathe([(0.0, 0.85), (0.05, 0.85), (0.04, 0.95), (0.015, 1.12), (0.025, 1.16), (0.0, 1.17)], "gold", SM, 20,
                cx=sx, cy=-0.25)


def rug(p, w, d=None, mat="rug_stone", round_=False, shape="rect", **_):
    if round_ or shape == "round":
        p.cyl(0, 0, 0.0, 0.014, w / 2, mat, 0.006, 72)
    elif shape == "organic":
        p.prism(superellipse(w, d, 2.4, 72, 0.04, p.rng), 0.0, 0.016, mat, 0.006)
    else:
        p.prism(rrect(w, d, 0.04, 3), 0.0, 0.014, mat, 0.006)


def curtain(p, w, h, folds=0.11, amp=0.045, seg_per_fold=6, mat="curtain_sheer", track=True):
    """curtain panel hanging in the local xz plane (track at the top)"""
    n = max(2, int(w / folds * seg_per_fold))
    rows = 3
    for i in range(n):
        xa, xb = -w / 2 + w * i / n, -w / 2 + w * (i + 1) / n
        ya = amp * math.sin(2 * math.pi * xa / folds)
        yb = amp * math.sin(2 * math.pi * xb / folds)
        for j in range(rows):
            za, zb = h * j / rows, h * (j + 1) / rows
            p.face([(xa, ya, za), (xb, yb, za), (xb, yb, zb), (xa, ya, zb)], mat, 0.0)
    if track:
        p.box(-w / 2 - 0.05, -0.03, h, w / 2 + 0.05, 0.03, h + 0.03, "matte_black", 0.0)


# =============================================================== decor
BOOK_PALETTES = {
    "warm": [(0.9, 0.87, 0.8), (0.78, 0.7, 0.58), (0.2, 0.19, 0.18), (0.62, 0.32, 0.2), (0.85, 0.8, 0.7),
             (0.55, 0.5, 0.42), (0.95, 0.94, 0.9), (0.42, 0.45, 0.38), (0.72, 0.55, 0.3)],
    "cool": [(0.9, 0.9, 0.88), (0.2, 0.23, 0.3), (0.55, 0.6, 0.62), (0.85, 0.82, 0.76), (0.12, 0.12, 0.12),
             (0.62, 0.65, 0.58), (0.95, 0.95, 0.93), (0.7, 0.62, 0.52)],
}


def one_book(p, x0, x1, d, hgt, col, z=0.0):
    """book standing on z with its spine facing -y, occupying x0..x1"""
    c = L(*col)
    p.box(x0, -d / 2, z, x1, -d / 2 + 0.004, z + hgt, "vcol", 0.0015, c)                    # spine
    p.box(x0, -d / 2, z, x0 + 0.0025, d / 2, z + hgt, "vcol", 0.0, c)                        # boards
    p.box(x1 - 0.0025, -d / 2, z, x1, d / 2, z + hgt, "vcol", 0.0, c)
    p.box(x0 + 0.0025, -d / 2 + 0.004, z + 0.003, x1 - 0.0025, d / 2 - 0.003, z + hgt - 0.003, "paper_book", 0.0)


def books(p, w=0.6, mode="row", n=None, palette="warm", hmin=0.19, hmax=0.29, lean=True, **_):
    """a row of books along local x (w wide), or a stack (mode stack, n books)"""
    rng = p.rng
    pal = BOOK_PALETTES.get(palette, BOOK_PALETTES["warm"])
    if mode == "stack":
        z = 0.0
        for k in range(n or 3):
            bw = rng.uniform(0.2, 0.3)
            bd = bw * rng.uniform(0.7, 0.85)
            t = rng.uniform(0.02, 0.04)
            with p.at(rng.uniform(-0.01, 0.01), rng.uniform(-0.01, 0.01), z, rz=rng.uniform(-8, 8)):
                with p.at(0, 0, 0, ry=90):  # lying flat: the book's own x (thickness) becomes up
                    one_book(p, -t, 0, bd, bw, rng.choice(pal), z=-bw / 2)
            z += t
        return
    x = -w / 2
    while True:
        t = rng.uniform(0.018, 0.045)
        if x + t > w / 2:
            break
        hgt = rng.uniform(hmin, hmax)
        d = rng.uniform(0.15, 0.2)
        one_book(p, x, x + t, d, hgt, rng.choice(pal))
        x += t + 0.001
        if n and x > -w / 2 + n * 0.035:
            break


def art_canvas(p, w=1.0, h=1.2, art="art_warm_shapes", frame="oak_light", depth=0.04, gap=0.012, **_):
    """framed canvas hung with its back on the wall (local y = 0), front towards -y, bottom at z = 0"""
    uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]
    p.box(-w / 2, -depth, 0, w / 2, -0.005, h, "paper_white", 0.002)
    p.face([(-w / 2, -depth - 0.001, 0), (w / 2, -depth - 0.001, 0), (w / 2, -depth - 0.001, h), (-w / 2, -depth - 0.001, h)],
           art, HARD, uvs=uvs)
    if frame:
        fw = 0.018
        X0, X1, Z0, Z1 = -w / 2 - gap - fw, w / 2 + gap + fw, -gap - fw, h + gap + fw
        D = -depth - 0.006
        p.box(X0, D, Z0, X1, 0, Z0 + fw, frame, 0.002)
        p.box(X0, D, Z1 - fw, X1, 0, Z1, frame, 0.002)
        p.box(X0, D, Z0 + fw, X0 + fw, 0, Z1 - fw, frame, 0.002)
        p.box(X1 - fw, D, Z0 + fw, X1, 0, Z1 - fw, frame, 0.002)
        p.box(X0 + fw, -0.004, Z0 + fw, X1 - fw, 0, Z1 - fw, "paper_white", 0.0)


def picture_light(p, w=0.6, **_):
    """brass picture light: wall plate, two arms, bar with a glowing underside; origin at the plate"""
    p.box(-0.05, -0.012, -0.03, 0.05, 0.0, 0.03, "gold_satin", 0.003)
    for sx in (-0.03, 0.03):
        p.tube([(sx, -0.01, 0), (sx, -0.12, 0.05), (sx * 3, -0.2, 0.06)], 0.005, "gold_satin", SM, 8)
    with p.at(0, -0.2, 0.06, ry=90):
        p.lathe([(0.0, -w / 2), (0.016, -w / 2), (0.016, w / 2), (0.0, w / 2)], "gold_satin", SM, 16)
    p.box(-w / 2 + 0.02, -0.207, 0.043, w / 2 - 0.02, -0.193, 0.045, "led_warm", 0.0)


def mirror_round(p, r=0.45, frame="gold_satin", **_):
    with p.at(0, 0, r, rx=90):
        p.cyl(0, 0, 0.0, 0.025, r + 0.015, frame, 0.004, 64)
        p.cyl(0, 0, 0.025, 0.027, r, "mirror", 0.0, 64)


def vase(p, style="bottle", mat="ceramic_matte", h=0.3, **_):
    prof = {
        "bottle": [(0.0, 0), (0.06, 0), (0.09, 0.08), (0.095, 0.16), (0.06, 0.24), (0.025, 0.3), (0.03, 0.34), (0.0, 0.34)],
        "round": [(0.0, 0), (0.07, 0), (0.12, 0.07), (0.13, 0.13), (0.1, 0.2), (0.06, 0.24), (0.065, 0.26), (0.0, 0.26)],
        "tall": [(0.0, 0), (0.05, 0), (0.07, 0.2), (0.06, 0.38), (0.045, 0.46), (0.05, 0.5), (0.0, 0.5)],
        "bowl": [(0.0, 0), (0.06, 0), (0.15, 0.06), (0.18, 0.1), (0.17, 0.1), (0.14, 0.065), (0.0, 0.03)],
        "cylinder": [(0.0, 0), (0.08, 0), (0.08, 0.3), (0.0, 0.3)],
        "amphora": [(0.0, 0), (0.05, 0), (0.12, 0.12), (0.13, 0.2), (0.08, 0.32), (0.05, 0.38), (0.07, 0.42), (0.0, 0.42)],
    }[style]
    top = max(z for _, z in prof)
    s = h / top if style != "bowl" else 1.0
    with p.at(0, 0, 0, s=(s, s, s)):
        p.lathe(prof, mat, SM, 40, cap0=True, cap1=False)


def branches(p, h=0.7, n=5, blossom=False, mat="bark", leaf_col=None, z0=0.0, **_):
    """a few slender branches for a vase (dry or with tiny leaves / blossoms)"""
    rng = p.rng
    for k in range(n):
        a = rng.uniform(0, 6.28)
        tilt = rng.uniform(0.08, 0.35)
        L_ = h * rng.uniform(0.7, 1.0)
        pts = []
        for j in range(6):
            t = j / 5
            pts.append((math.cos(a) * tilt * L_ * t + 0.01 * math.sin(7 * t + k), math.sin(a) * tilt * L_ * t,
                        z0 + L_ * t))
        p.tube(pts, [0.006 * (1 - 0.7 * j / 5) for j in range(6)], mat, SM, 5)
        for j in range(3, 6):
            q = Vector(pts[j])
            for m in range(3 if blossom else 2):
                d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.2, 1))).normalized()
                if blossom:
                    with p.at(*(q + d * 0.03)):
                        p.lathe([(0.0, -0.008), (0.012, -0.004), (0.012, 0.004), (0.0, 0.008)], "fabric_white", SM, 8)
                else:
                    leaf(p, q, d, 0.05, 0.016, leaf_col or L(0.36, 0.42, 0.22))


def bouquet(p, n=7, h=0.42, col=(0.95, 0.93, 0.88), **_):
    """white flower heads (protea / peony-like) with green leaves, for a vase"""
    rng = p.rng
    for k in range(n):
        a = rng.uniform(0, 6.28)
        r = rng.uniform(0.0, 0.06)
        top = Vector((r * math.cos(a) * 2.2, r * math.sin(a) * 2.2, h * rng.uniform(0.8, 1.0)))
        p.tube([(0, 0, 0), tuple(top * 0.5), tuple(top)], 0.004, "stem_green", SM, 5)
        c = L(*col) if k % 3 else L(0.95, 0.88, 0.85)
        for m in range(14):  # petals around the head
            ang = 2 * math.pi * m / 14 + rng.uniform(-0.1, 0.1)
            d = Vector((math.cos(ang), math.sin(ang), 0.9 + (m % 2) * 0.6)).normalized()
            leaf(p, top, d, 0.055, 0.03, c, bend=0.15, fold=0.2)
        for m in range(2):
            d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0.3)).normalized()
            leaf(p, top * 0.6, d, 0.11, 0.035, L(0.24, 0.36, 0.16))


def tray(p, w=0.4, d=0.25, mat="walnut", round_=False, **_):
    if round_:
        p.cyl(0, 0, 0, 0.006, w / 2, mat, 0.003, 40)
        p.lathe([(w / 2 - 0.006, 0.0), (w / 2, 0.0), (w / 2, 0.022), (w / 2 - 0.006, 0.022)], mat, SM, 40, cap0=False, cap1=False)
        return
    p.prism(rrect(w, d, 0.03, 4), 0, 0.006, mat, 0.003)
    for x0, y0, x1, y1 in ((-w / 2, -d / 2, w / 2, -d / 2 + 0.006), (-w / 2, d / 2 - 0.006, w / 2, d / 2),
                           (-w / 2, -d / 2, -w / 2 + 0.006, d / 2), (w / 2 - 0.006, -d / 2, w / 2, d / 2)):
        p.box(x0, y0, 0, x1, y1, 0.025, mat, 0.002)


def candle(p, r=0.035, h=0.18, holder="gold_satin", lit=False, **_):
    p.cyl(0, 0, 0, 0.02, r + 0.02, holder, 0.004, 24)
    p.cyl(0, 0, 0.02, 0.02 + h, r, "candle_wax", 0.004, 24)
    if lit:
        p.lathe([(0.0, 0.02 + h + 0.005), (0.007, 0.02 + h + 0.015), (0.0, 0.02 + h + 0.04)], "candle_flame", SM, 10)


def bottle(p, kind="wine", glass_mat="glass_green", label=True, **_):
    prof = {
        "wine": [(0.0, 0), (0.037, 0), (0.037, 0.2), (0.03, 0.24), (0.014, 0.27), (0.013, 0.32), (0.0, 0.32)],
        "whisky": [(0.0, 0), (0.045, 0), (0.046, 0.18), (0.04, 0.21), (0.016, 0.23), (0.016, 0.27), (0.0, 0.27)],
        "gin": [(0.0, 0), (0.04, 0), (0.042, 0.03), (0.042, 0.19), (0.03, 0.22), (0.016, 0.24), (0.017, 0.29), (0.0, 0.29)],
        "decanter": [(0.0, 0), (0.06, 0), (0.09, 0.05), (0.085, 0.14), (0.03, 0.2), (0.025, 0.25), (0.035, 0.28), (0.0, 0.28)],
    }[kind]
    seg = 6 if kind == "whisky" else 24
    p.lathe(prof, glass_mat, SM, seg)
    if kind in ("whisky", "decanter", "gin"):
        inner = [(max(0.0, r - 0.004), z * 0.62 + 0.004) for r, z in prof[:4]] + [(0.0, prof[3][1] * 0.62)]
        p.lathe(inner, "liquor_amber" if kind != "gin" else "glass_clear", SM, seg)
    top = prof[-1][1]
    p.cyl(0, 0, top - 0.005, top + 0.02, 0.014, "matte_black" if kind != "decanter" else "glass_clear", 0.002, 12)
    if label and kind != "decanter":
        r0 = prof[2][0] + 0.001
        p.lathe([(r0, 0.06), (r0, 0.13)], "paper_white" if kind != "gin" else "vcol", SM, seg, cap0=False, cap1=False,
                col=L(0.85, 0.8, 0.7))


def bar(p, w=1.2, h=2.6, d=0.55, counter_h=0.95, shelf_d=0.3, back="terracotta_smooth", **_):
    """home bar (img-008): walnut-framed open shelving on a terracotta back panel with LED-lit shelves of
    bottles and glasses, over a walnut bar cabinet with a stone counter. Back on the wall at y=+d/2... the
    piece's back is local +y; front (stools) at -y"""
    rng = p.rng
    yb = d / 2  # wall
    # back panel and walnut frame
    p.box(-w / 2, yb - 0.02, 0.0, w / 2, yb, h, back, 0.002)
    t = 0.035
    for sx in (-w / 2, w / 2 - t):
        p.box(sx, yb - shelf_d, counter_h, sx + t, yb, h, "walnut", 0.003)
    p.box(-w / 2, yb - shelf_d, h - t, w / 2, yb, h, "walnut", 0.003)
    # bar cabinet: fluted walnut front, stone top overhanging toward the stools
    p.box(-w / 2, -d / 2 + 0.06, 0.0, w / 2, yb, 0.08, "matte_black", 0.0)
    p.box(-w / 2, -d / 2 + 0.03, 0.08, w / 2, yb, counter_h - 0.04, "walnut", 0.003)
    nf = int(w / 0.045)
    for k in range(nf):
        fx = -w / 2 + (k + 0.5) * w / nf
        p.cyl(fx, -d / 2 + 0.03, 0.1, counter_h - 0.06, w / nf * 0.5, "walnut", 0.0, 8)
    p.box(-w / 2 - 0.03, -d / 2 - 0.06, counter_h - 0.04, w / 2 + 0.03, yb, counter_h, "stone_charcoal", 0.004)
    # shelves with LED strips
    levels = [counter_h + 0.42, counter_h + 0.82, counter_h + 1.2]
    for z in levels:
        p.box(-w / 2 + t, yb - shelf_d, z - 0.03, w / 2 - t, yb - 0.02, z, "walnut", 0.002)
        p.box(-w / 2 + t, yb - shelf_d + 0.01, z - 0.034, w / 2 - t, yb - shelf_d + 0.03, z - 0.03, "led_warm", 0.0)
    p.box(-w / 2 + t, yb - 0.05, h - t - 0.01, w / 2 - t, yb - 0.03, h - t, "led_warm", 0.0)
    # bottles on the counter-back zone and the first two shelves; glasses on the top shelf
    kinds = ["wine", "whisky", "gin", "decanter", "wine", "whisky"]
    mats = {"wine": ["glass_green", "glass_amber"], "whisky": ["glass_clear"], "gin": ["glass_clear", "glass_green"],
            "decanter": ["glass_clear"]}
    for zi, z in enumerate([counter_h] + levels[:2]):
        x = -w / 2 + t + 0.07
        while x < w / 2 - t - 0.07:
            k = rng.choice(kinds)
            with p.at(x, yb - shelf_d / 2 + rng.uniform(-0.03, 0.03), z, rz=rng.uniform(0, 360)):
                bottle(p, k, rng.choice(mats[k]), label=rng.random() < 0.7)
            x += rng.uniform(0.1, 0.15) + (0.05 if k == "decanter" else 0.0)
            if zi == 0 and rng.random() < 0.25:
                x += 0.12
    z = levels[2]
    x = -w / 2 + t + 0.06
    while x < w / 2 - t - 0.05:
        for yy in (yb - shelf_d * 0.65, yb - shelf_d * 0.3):
            with p.at(x, yy, z):
                glass_cup(p, "wine" if x < 0 else "tumbler")
        x += 0.095
    # a tray with tumblers and a bowl of lemons on the counter
    with p.at(-w * 0.25, -d * 0.15, counter_h):
        tray(p, 0.34, 0.22, "gold_satin")
        for gx in (-0.08, 0.0, 0.08):
            with p.at(gx, 0.0, 0.012):
                glass_cup(p, "tumbler")
    with p.at(w * 0.28, -d * 0.1, counter_h):
        fruit_bowl(p, 0.11, ("lemon", "lemon", "green"), 4, "ceramic_black")


def glass_cup(p, kind="tumbler", **_):
    prof = {"tumbler": [(0.0, 0), (0.036, 0), (0.04, 0.09), (0.036, 0.09), (0.032, 0.012), (0.0, 0.012)],
            "wine": [(0.0, 0), (0.035, 0), (0.035, 0.003), (0.004, 0.006), (0.004, 0.1), (0.04, 0.14), (0.042, 0.19),
                     (0.039, 0.19), (0.037, 0.14), (0.0, 0.105)],
            "carafe": [(0.0, 0), (0.05, 0), (0.055, 0.12), (0.03, 0.2), (0.022, 0.26), (0.019, 0.26), (0.0, 0.2)]}[kind]
    p.lathe(prof, "glass_clear", SM, 24, cap0=True, cap1=False)
    if kind == "carafe":
        p.cyl(0, 0, 0.255, 0.29, 0.02, "oak_light", 0.003, 16)


def fruit_bowl(p, r=0.17, fruit=("apple", "lemon", "pomegranate"), n=6, mat="ceramic_matte", **_):
    """shallow bowl with procedural fruit"""
    p.lathe([(0.0, 0), (r * 0.45, 0), (r * 0.9, 0.05), (r, 0.085), (r - 0.008, 0.085), (r * 0.85, 0.052),
             (r * 0.4, 0.012), (0.0, 0.012)], mat, SM, 40)
    rng = p.rng
    cols = {"apple": L(0.6, 0.12, 0.08), "lemon": L(0.92, 0.75, 0.2), "pomegranate": L(0.55, 0.08, 0.12),
            "green": L(0.5, 0.65, 0.2), "orange": L(0.9, 0.5, 0.12), "plum": L(0.32, 0.08, 0.2)}
    for k in range(n):
        a = 2 * math.pi * k / n + rng.uniform(-0.2, 0.2)
        rr = r * 0.45 if k < n - 1 else 0.0
        fr = rng.uniform(0.035, 0.042)
        z = 0.02 + fr + (0.03 if rr == 0 else 0)
        kind = fruit[k % len(fruit)]
        with p.at(rr * math.cos(a), rr * math.sin(a), z, rz=rng.uniform(0, 360), s=(1, 1, 0.9 if kind != "lemon" else 1.25)):
            p.lathe([(0.0, -fr), (fr * 0.7, -fr * 0.8), (fr, 0), (fr * 0.75, fr * 0.8), (0.0, fr * 0.92)], "vcol_gloss", SM, 16,
                    col=cols.get(kind, cols["apple"]))


def kettle(p, mat="steel_brushed", **_):
    p.lathe([(0.0, 0), (0.085, 0), (0.095, 0.06), (0.09, 0.15), (0.06, 0.2), (0.025, 0.21), (0.0, 0.21)], mat, SM, 32)
    p.lathe([(0.0, 0.205), (0.025, 0.205), (0.02, 0.225), (0.008, 0.235), (0.0, 0.235)], "matte_black", SM, 16)
    p.tube([(0.0, 0.07, 0.17), (0.0, 0.12, 0.2), (0.0, 0.14, 0.12), (0.0, 0.09, 0.06)], 0.011, "matte_black", SM, 10)
    p.tube([(0.0, -0.08, 0.06), (0.0, -0.13, 0.14), (0.0, -0.15, 0.17)], [0.018, 0.01, 0.008], mat, SM, 10)


def canisters(p, n=3, mat="ceramic_matte", lid="oak_light", **_):
    for k in range(n):
        h = 0.22 - 0.04 * k
        r = 0.06
        x = (k - (n - 1) / 2) * 0.14
        p.cyl(x, 0, 0, h, r, mat, 0.006, 32)
        p.cyl(x, 0, h, h + 0.03, r + 0.003, lid, 0.006, 32)


def utensil_crock(p, **_):
    p.lathe([(0.0, 0), (0.06, 0), (0.065, 0.16), (0.058, 0.16), (0.054, 0.01), (0.0, 0.01)], "ceramic_black", SM, 28)
    for k in range(5):
        a = 2 * math.pi * k / 5
        top = (0.03 * math.cos(a) + 0.02 * math.cos(a), 0.03 * math.sin(a), 0.33 - 0.02 * k)
        p.tube([(0.02 * math.cos(a), 0.02 * math.sin(a), 0.02), top], 0.006, "walnut" if k % 2 else "black_metal", SM, 6)
        with p.at(*top):
            p.lathe([(0.0, -0.01), (0.022, 0.0), (0.02, 0.05), (0.0, 0.06)], "walnut" if k % 2 else "black_metal", SM, 10)


def chopping_board(p, w=0.45, d=0.28, **_):
    p.prism(rrect(w, d, 0.04, 5), 0, 0.025, "oak_light", 0.004)
    p.prism(rrect(0.07, 0.03, 0.014, 3), 0.025, 0.026, "oak_light", 0.0)


def soap_dispenser(p, mat="glass_amber", **_):
    p.lathe([(0.0, 0), (0.035, 0), (0.035, 0.13), (0.018, 0.15), (0.0, 0.15)], mat, SM, 6)
    p.cyl(0, 0, 0.15, 0.17, 0.012, "matte_black", 0.002, 12)
    p.box(-0.005, -0.04, 0.18, 0.005, 0.0, 0.19, "matte_black", 0.002)
    p.cyl(0, 0, 0.17, 0.19, 0.006, "matte_black", 0.0, 10)
    p.lathe([(0.0355, 0.04), (0.0355, 0.09)], "paper_white", SM, 6, cap0=False, cap1=False)


def diffuser(p, **_):
    p.lathe([(0.0, 0), (0.04, 0), (0.045, 0.06), (0.02, 0.1), (0.012, 0.11), (0.0, 0.11)], "glass_amber", SM, 24)
    for k in range(7):
        a = 2 * math.pi * k / 7
        p.tube([(0, 0, 0.05), (0.07 * math.cos(a), 0.07 * math.sin(a), 0.34)], 0.0025, "bark", SM, 4)


def towel(p, w=0.5, h=0.5, mat="towel_white", folds=3, **_):
    """a towel folded over a bar (bar along local x at z = h, towel hanging both sides)"""
    for side in (-1, 1):
        drop = h if side < 0 else h * 0.82
        p.box(-w / 2, side * 0.012 - 0.008, h - drop, w / 2, side * 0.012 + 0.008, h, mat, 0.008)
    with p.at(0, 0, h, ry=90):
        p.lathe([(0.0, -w / 2), (0.02, -w / 2), (0.02, w / 2), (0.0, w / 2)], mat, SM, 16)


def towel_rail(p, w=0.6, n_towels=2, mat="towel_white", **_):
    """wall towel rail at its height (origin on the wall, rail 0.08 out) with towels"""
    for sx in (-w / 2, w / 2):
        p.tube([(sx, 0, 0), (sx, -0.08, 0)], 0.012, "chrome", SM, 12)
    with p.at(0, -0.08, 0, ry=90):
        p.lathe([(0.0, -w / 2), (0.011, -w / 2), (0.011, w / 2), (0.0, w / 2)], "chrome", SM, 16)
    for k in range(n_towels):
        tw = (w - 0.1) / n_towels
        x = -w / 2 + 0.05 + (k + 0.5) * tw
        with p.at(x, -0.08, -0.55 + 0.012 - 0.02 * k):
            towel(p, tw - 0.03, 0.55, mat)


def folded_towels(p, n=3, w=0.32, d=0.22, mat="towel_white", **_):
    z = 0.0
    for k in range(n):
        p.box(-w / 2, -d / 2, z, w / 2, d / 2, z + 0.045, mat, 0.02)
        z += 0.046


def lantern(p, s=0.5, lit=True, **_):
    """teak and glass lantern with a candle (img-010)"""
    w = s * 0.5
    h = s
    f = 0.02
    for sx in (-w / 2, w / 2 - f):
        for sy in (-w / 2, w / 2 - f):
            p.box(sx, sy, 0, sx + f, sy + f, h, "teak", 0.003)
    for z in (0.0, h - f):
        p.box(-w / 2, -w / 2, z, w / 2, w / 2, z + f, "teak", 0.003)
    p.box(-w / 2 - 0.01, -w / 2 - 0.01, h, w / 2 + 0.01, w / 2 + 0.01, h + 0.015, "teak", 0.003)
    p.tube([(-w / 4, 0, h + 0.015), (-w / 4, 0, h + 0.09), (w / 4, 0, h + 0.09), (w / 4, 0, h + 0.015)], 0.006,
           "black_metal", SM, 8)
    g = w / 2 - f / 2
    for a in range(4):
        with p.at(0, 0, 0, rz=90 * a):
            p.face([(-g, -g, f), (g, -g, f), (g, -g, h - f), (-g, -g, h - f)], "glass_clear", HARD)
    with p.at(0, 0, f):
        candle(p, 0.04 * s / 0.5 + 0.01, h * 0.45, "teak", lit)


def string_lights(p, pts, sag=0.12, spacing=0.22, **_):
    """festoon bulbs on a black wire between consecutive points [(x, y, z), ...] (plan, z above floor)"""
    for a, b in zip(pts, pts[1:]):
        A, B = Vector(a), Vector(b)
        n = max(2, int((B - A).length / spacing))
        line = []
        for k in range(n + 1):
            t = k / n
            q = A.lerp(B, t)
            q.z -= sag * 4 * t * (1 - t)
            line.append(q)
        p.tube([tuple(q) for q in line], 0.003, "matte_black", SM, 4, caps=False)
        for q in line[1:-1]:
            with p.at(q.x, q.y, q.z - 0.025):
                p.lathe([(0.0, -0.025), (0.016, -0.018), (0.018, 0.0), (0.008, 0.015), (0.0, 0.02)], "bulb_warm", SM, 10)
                p.cyl(0, 0, 0.015, 0.03, 0.007, "matte_black", 0.0, 8)


def projector(p, **_):
    """ceiling projector on a short drop rod (origin at the ceiling)"""
    p.cyl(0, 0, -0.02, 0.0, 0.06, "screen_white", 0.003, 24)
    p.cyl(0, 0, -0.25, -0.02, 0.015, "screen_white", 0.002, 12)
    p.box(-0.16, -0.14, -0.36, 0.16, 0.14, -0.25, "screen_white", 0.02)
    with p.at(0.07, -0.14, -0.305, rx=90):
        p.cyl(0, 0, 0, 0.02, 0.035, "black_glass", 0.003, 24)


def screen_box(p, w=2.4, **_):
    """recessed motorised projection screen casing at the ceiling (origin at the ceiling, wall plane)"""
    p.box(-w / 2, -0.12, -0.1, w / 2, 0.0, 0.0, "screen_white", 0.004)


def flower_wall(p, n=7, r=0.55, **_):
    """gold flower wall sculpture: overlapping open flowers, ruffled petals around a domed centre (img-005)"""
    rng = p.rng
    spots = [(0.0, 0.0, 0.28), (0.36, 0.26, 0.24), (-0.34, -0.24, 0.24), (0.3, -0.32, 0.2), (-0.36, 0.26, 0.17),
             (0.62, -0.02, 0.15), (-0.05, 0.5, 0.15), (0.02, -0.55, 0.13)][:n]
    for k, (x, z, rr) in enumerate(spots):
        rr *= r / 0.55
        x *= r / 0.55
        z *= r / 0.55
        with p.at(x, -0.01 - 0.015 * (k % 3), z, rx=90, rz=rng.uniform(0, 360)):
            p.lathe([(0.0, 0.0), (rr * 0.85, 0.0), (rr * 0.8, 0.01), (0.0, 0.012)], "gold_satin", SM, 32)
            for layer, (sc, dz, npet) in enumerate(((1.0, 0.01, 13), (0.75, 0.03, 11), (0.5, 0.05, 9))):
                for m in range(npet):
                    a = 2 * math.pi * (m + 0.5 * layer) / npet + rng.uniform(-0.08, 0.08)
                    d = Vector((math.cos(a), math.sin(a), 0.15 + 0.3 * layer + rng.uniform(-0.1, 0.1)))
                    leaf(p, Vector((0, 0, dz)), d.normalized(), rr * sc, rr * sc * 0.75, None, bend=-0.06 * (layer + 1),
                         fold=-0.12, mat="gold", seg=5, round_=True, twist=rng.uniform(-0.3, 0.3))
            p.lathe([(0.0, 0.03), (rr * 0.2, 0.05), (rr * 0.16, 0.09), (0.0, 0.1)], "gold_satin", SM, 20)


def leaf(p, base, d, length, width, col, bend=0.3, fold=0.25, seg=3, mat="leaf", up=None, twist=0.0, round_=False):
    """one leaf: midrib from base along d, drooping by bend, V-folded along the rib"""
    base = Vector(base)
    d = Vector(d).normalized()
    up = Vector(up) if up is not None else Vector((0, 0, 1))
    side = d.cross(up)
    if side.length < 1e-4:
        side = d.cross(Vector((1, 0, 0)))
    side.normalize()
    nrm = side.cross(d).normalized()
    pts = []
    rows = []
    for k in range(seg + 1):
        t = k / seg
        c = base + d * (length * t) - up * (bend * length * t * t)
        if round_:  # petal: widest near the tip, rounded end
            hw = width / 2 * (math.sin(math.pi * (0.15 + 0.7 * t)) ** 0.5 * min(1.0, 3 * t)) if t < 1 else width * 0.18
        else:
            hw = width / 2 * (math.sin(math.pi * min(t * 1.15, 1.0)) ** 0.7 if t < 1 else 0.0)
        tw = twist * t
        s = side * math.cos(tw) + nrm * math.sin(tw)
        if hw < 1e-5:
            rows.append([len(pts)])
            pts.append(tuple(c))
        else:
            rows.append([len(pts), len(pts) + 1])
            pts.append(tuple(c - s * hw - nrm * (fold * hw)))
            pts.append(tuple(c + s * hw - nrm * (fold * hw)))
            # midrib raised: the V fold
    faces = []
    for a, b in zip(rows, rows[1:]):
        if len(a) == 1 and len(b) == 2:
            faces.append([a[0], b[0], b[1]])
        elif len(a) == 2 and len(b) == 1:
            faces.append([a[0], b[0], a[1]][::-1])
        elif len(a) == 2 and len(b) == 2:
            faces.append([a[0], b[0], b[1], a[1]][::-1])
    p.mesh(pts, faces, mat, SM, col)


# =============================================================== plants (procedural, low poly)
GREENS = {
    "areca": [L(0.42, 0.56, 0.2), L(0.36, 0.5, 0.17), L(0.5, 0.62, 0.24), L(0.3, 0.45, 0.15)],
    "ficus": [L(0.13, 0.25, 0.09), L(0.18, 0.3, 0.11), L(0.1, 0.2, 0.07), L(0.22, 0.34, 0.12)],
    "olive": [L(0.26, 0.32, 0.22), L(0.32, 0.38, 0.27), L(0.22, 0.28, 0.19)],
    "bonsai": [L(0.2, 0.32, 0.14), L(0.26, 0.38, 0.17), L(0.15, 0.27, 0.11)],
    "snake": [L(0.16, 0.3, 0.14), L(0.22, 0.36, 0.17), L(0.12, 0.24, 0.1)],
    "herb": [L(0.3, 0.5, 0.18), L(0.36, 0.56, 0.2)],
}


def areca(p, h=1.7, stems=13, z0=0.0, spread=1.0):
    """areca palm: arching fronds of narrow leaflets from a clump of canes (the brochure palms)"""
    rng = p.rng
    g = GREENS["areca"]
    for k in range(stems):
        a = 2 * math.pi * k / stems + rng.uniform(-0.3, 0.3)
        out = Vector((math.cos(a), math.sin(a), 0))
        base = Vector((0.04 * out.x, 0.04 * out.y, z0))
        Lf = h * rng.uniform(0.7, 1.08)
        tilt = rng.uniform(0.06, 0.3) * spread
        # cane then rachis: a curve rising and arching outward
        path = []
        for j in range(9):
            t = j / 8
            q = base + out * (tilt * Lf * t + 0.38 * Lf * t ** 2.5 * spread) + Vector((0, 0, Lf * (t - 0.2 * t ** 3)))
            path.append(q)
        p.tube([tuple(q) for q in path], [0.013 * (1 - 0.8 * j / 8) + 0.002 for j in range(9)], "stem_green", SM, 6,
               caps=False)
        side = out.cross(Vector((0, 0, 1))).normalized()
        npairs = int(40 * Lf / h)
        for j in range(npairs):
            t = 0.38 + 0.6 * j / npairs
            i = min(7, int(t * 8))
            f = t * 8 - i
            q = path[i].lerp(path[i + 1], f)
            tang = (path[i + 1] - path[i]).normalized()
            ln = 0.36 * math.sin(math.pi * (0.12 + 0.88 * (j + 0.5) / npairs)) * min(1.0, Lf / h) + 0.07
            for sgn in (-1, 1):
                dd = (tang * 0.6 + side * sgn * 0.75 + Vector((0, 0, 0.2))).normalized()
                leaf(p, q, dd, ln, 0.032, rng.choice(g), bend=0.45, fold=0.3, seg=3, twist=0.35 * sgn)


def standard_tree(p, h=1.7, crown=0.42, kind="ficus", leaves=2600, z0=0.0, trunk_h=None):
    """lollipop / standard tree (img-011): a straight trunk and a round crown of small leaves"""
    rng = p.rng
    g = GREENS.get(kind, GREENS["ficus"])
    trunk_h = trunk_h or h - 2 * crown * 0.9
    cz = z0 + h - crown
    p.tube([(0, 0, z0), (0.01, 0.0, z0 + trunk_h * 0.5), (-0.005, 0.01, cz)], [0.025, 0.02, 0.014], "bark", SM, 8)
    clumps = [Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.8, 1))).normalized() * crown * rng.uniform(0.55, 0.85)
              for _ in range(34)]
    for c in clumps:
        p.tube([(0, 0, cz - crown * 0.4), tuple(Vector((0, 0, cz)) + c * 0.8)], [0.01, 0.004], "bark", SM, 5)
    for k in range(leaves):
        c = rng.choice(clumps)
        q = Vector((0, 0, cz)) + c + Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))) * crown * 0.15
        d = (q - Vector((0, 0, cz))).normalized()
        d = (d + Vector((rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8), rng.uniform(-0.3, 0.8)))).normalized()
        ln = rng.uniform(0.06, 0.09) if kind != "olive" else rng.uniform(0.06, 0.08)
        wd = ln * (0.5 if kind != "olive" else 0.25)
        leaf(p, q, d, ln, wd, rng.choice(g), bend=0.1, fold=0.2, seg=2)


def bonsai(p, h=0.55, z0=0.0, pads=6, leaves=2200):
    """juniper-style bonsai: a twisting trunk with flat foliage pads (img-002/004)"""
    rng = p.rng
    g = GREENS["bonsai"]
    pts = [Vector((0, 0, z0)), Vector((0.06, 0.02, z0 + h * 0.18)), Vector((-0.04, 0.0, z0 + h * 0.38)),
           Vector((0.02, -0.03, z0 + h * 0.58)), Vector((0.1, 0.0, z0 + h * 0.75))]
    p.tube([tuple(q) for q in pts], [0.05, 0.04, 0.03, 0.022, 0.014], "bark", SM, 9)
    pad_c = []
    for k in range(pads):
        t = 0.35 + 0.65 * k / max(1, pads - 1)
        i = min(len(pts) - 2, int(t * (len(pts) - 1)))
        root = pts[i].lerp(pts[i + 1], t * (len(pts) - 1) - i)
        a = rng.uniform(0, 6.28) if k < pads - 1 else 0.3
        reach = h * rng.uniform(0.25, 0.45) if k < pads - 1 else h * 0.15
        c = root + Vector((reach * math.cos(a), reach * math.sin(a), h * rng.uniform(0.02, 0.1)))
        p.tube([tuple(root), tuple(root.lerp(c, 0.5) + Vector((0, 0, 0.02))), tuple(c)], [0.014, 0.01, 0.006], "bark", SM, 6)
        pad_c.append((c, h * rng.uniform(0.16, 0.24)))
    for k in range(leaves):
        c, r = pad_c[k % len(pad_c)]
        q = c + Vector((rng.gauss(0, r * 0.38), rng.gauss(0, r * 0.38), abs(rng.gauss(0, r * 0.14)) + 0.005))
        d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.0, 0.6))).normalized()
        leaf(p, q, d, rng.uniform(0.03, 0.045), 0.012, rng.choice(g), bend=0.05, fold=0.1, seg=2)


def snake_plant(p, h=0.8, n=11, z0=0.0):
    rng = p.rng
    g = GREENS["snake"]
    for k in range(n):
        a = rng.uniform(0, 6.28)
        r = rng.uniform(0.0, 0.07)
        base = Vector((r * math.cos(a), r * math.sin(a), z0))
        d = Vector((math.cos(a) * rng.uniform(0.05, 0.25), math.sin(a) * rng.uniform(0.05, 0.25), 1)).normalized()
        leaf(p, base, d, h * rng.uniform(0.55, 1.0), rng.uniform(0.05, 0.075), rng.choice(g), bend=-0.03, fold=0.15,
             seg=5, up=Vector((math.cos(a + 1.57), math.sin(a + 1.57), 0)), twist=rng.uniform(-0.6, 0.6))


def herb(p, h=0.18, n=40, z0=0.0):
    rng = p.rng
    for k in range(n):
        a = rng.uniform(0, 6.28)
        r = rng.uniform(0.0, 0.06)
        q = Vector((r * math.cos(a), r * math.sin(a), z0 + rng.uniform(0.02, h)))
        d = Vector((math.cos(a), math.sin(a), rng.uniform(0.2, 1.0))).normalized()
        p.tube([(q.x * 0.3, q.y * 0.3, z0), tuple(q)], 0.002, "stem_green", SM, 4, caps=False)
        leaf(p, q, d, rng.uniform(0.03, 0.05), 0.022, rng.choice(GREENS["herb"]), bend=0.2, fold=0.3, seg=2)


def leafy(p, h=0.5, n=14, z0=0.0, kind="calathea"):
    """broad leaves on stalks (calathea / alocasia-ish), for low pots"""
    rng = p.rng
    for k in range(n):
        a = 2 * math.pi * k / n + rng.uniform(-0.3, 0.3)
        ln = h * rng.uniform(0.6, 1.0)
        out = Vector((math.cos(a), math.sin(a), 0))
        top = Vector((0, 0, z0)) + out * ln * 0.35 + Vector((0, 0, ln * 0.7))
        p.tube([(0, 0, z0), tuple(top)], 0.004, "stem_green", SM, 4, caps=False)
        d = (out + Vector((0, 0, 0.5))).normalized()
        leaf(p, top, d, ln * 0.5, ln * 0.32, rng.choice(GREENS["ficus"]), bend=0.25, fold=0.15, seg=4)


def pot(p, style="fluted_walnut", r=0.25, h=0.5, soil=True, pebbles=False):
    """planters: fluted_walnut (slatted wood), fluted_concrete, round (matte ceramic), bowl, cylinder_concrete,
    terracotta, glass_box (bonsai plinth: glass box on a marble block). Returns the soil height."""
    rng = p.rng
    if style in ("fluted_walnut", "fluted_concrete", "fluted_black"):
        mat = {"fluted_walnut": "walnut", "fluted_concrete": "planter_fluted_concrete", "fluted_black": "ceramic_black"}[style]
        n = 28 if style == "fluted_walnut" else 36
        seg = n * 4
        ring = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            f = abs(math.cos(math.pi * (k % 4) / 4 - math.pi / 2 + math.pi / 8))
            rr = r - 0.012 * (1 - math.sin(math.pi * (k % 4) / 4)) if style != "fluted_walnut" else r - (0.01 if k % 4 == 3 else 0.0)
            ring.append((rr * math.cos(a), rr * math.sin(a)))
        p.prism(ring, 0.0, h, mat, SM)
        p.cyl(0, 0, h - 0.002, h + 0.006, r + 0.004, "matte_black" if style == "fluted_walnut" else mat, 0.002, 48)
        top = h
    elif style == "round":
        p.lathe([(0.0, 0), (r * 0.72, 0), (r, h * 0.35), (r * 0.98, h * 0.85), (r * 0.9, h), (r * 0.85, h),
                 (r * 0.85, h - 0.04), (0.0, h - 0.04)], "ceramic_matte", SM, 40)
        top = h - 0.02
    elif style == "bowl":
        p.lathe([(0.0, 0), (r * 0.5, 0), (r * 0.9, h * 0.6), (r, h), (r * 0.94, h), (0.0, h - 0.03)], "ceramic_sand", SM, 40)
        top = h - 0.02
    elif style == "cylinder_concrete":
        p.cyl(0, 0, 0, 0.04, r + 0.03, "concrete_light", 0.006, 40)
        p.lathe([(0.0, 0.04), (r, 0.04), (r, h), (r - 0.025, h), (r - 0.025, h - 0.04), (0.0, h - 0.04)],
                "concrete_light", SM, 48)
        top = h - 0.03
    elif style == "terracotta":
        p.lathe([(0.0, 0), (r * 0.7, 0), (r, h * 0.9), (r * 1.06, h * 0.9), (r * 1.06, h), (r * 0.95, h), (0.0, h - 0.04)],
                "terracotta_pot", SM, 32)
        top = h - 0.02
    elif style == "black":
        p.lathe([(0.0, 0), (r * 0.8, 0), (r, h), (r * 0.94, h), (0.0, h - 0.04)], "ceramic_black", SM, 40)
        top = h - 0.02
    elif style == "glass_box":  # bonsai on a marble block in a glass box (img-002/004)
        p.box(-r * 1.6, -r * 1.1, 0, r * 1.6, r * 1.1, h * 0.55, "marble_slab", 0.004)
        p.box(-r * 1.3, -r * 0.8, h * 0.55, r * 1.3, r * 0.8, h, "glass_clear", 0.002)
        for sx in (-r * 1.3, r * 1.3 - 0.006):
            for sy in (-r * 0.8, r * 0.8 - 0.006):
                p.box(sx, sy, h * 0.55, sx + 0.006, sy + 0.006, h, "gold_satin", 0.0)
        p.box(-r * 1.25, -r * 0.75, h * 0.55, r * 1.25, r * 0.75, h * 0.55 + 0.05, "marble_slab", 0.0)
        for k in range(60):
            with p.at(rng.uniform(-r * 1.2, r * 1.2), rng.uniform(-r * 0.7, r * 0.7), h * 0.55 + 0.05, s=(1, 0.8, 0.6)):
                p.lathe([(0.0, 0), (0.022, 0.012), (0.0, 0.028)], "ceramic_matte", SM, 8)
        return h * 0.55 + 0.06
    else:
        raise ValueError(style)
    if soil:
        p.cyl(0, 0, top - 0.04, top - 0.025, r * 0.9, "soil_dark", 0.0, 32)
        if pebbles:
            for k in range(26):
                a = rng.uniform(0, 6.28)
                rr = r * 0.8 * math.sqrt(rng.random())
                with p.at(rr * math.cos(a), rr * math.sin(a), top - 0.025, s=(1, 0.8, 0.55)):
                    p.lathe([(0.0, 0), (0.02, 0.01), (0.0, 0.025)], "concrete_light", SM, 8)
    return top - 0.025


def plant(p, kind="areca", pot_style="fluted_walnut", r=0.25, pot_h=0.45, h=1.7, pebbles=False, **kw):
    """a planter with a procedural plant: areca, ficus, olive, bonsai, snake, herb, leafy, none"""
    top = pot(p, pot_style, r, pot_h, pebbles=pebbles) if pot_style else 0.0
    if kind == "areca":
        areca(p, h - top, kw.get("stems", 9), top, kw.get("spread", 1.0))
    elif kind in ("ficus", "olive"):
        standard_tree(p, h - top, kw.get("crown", 0.4), kind, kw.get("leaves", 2600), top)
    elif kind == "bonsai":
        bonsai(p, h - top, top)
    elif kind == "snake":
        snake_plant(p, h - top, kw.get("n", 11), top)
    elif kind == "herb":
        herb(p, h - top, kw.get("n", 40), top)
    elif kind == "leafy":
        leafy(p, h - top, kw.get("n", 14), top)
    return top


# =============================================================== lighting fixtures
def table_lamp(p, h=0.55, base="ceramic_matte", shade="fabric_ivory", **_):
    p.lathe([(0.0, 0), (0.07, 0), (0.1, h * 0.2), (0.09, h * 0.42), (0.03, h * 0.55), (0.012, h * 0.6), (0.0, h * 0.6)],
            base, SM, 32)
    p.cyl(0, 0, h * 0.6, h * 0.66, 0.006, "gold_satin", 0.0, 8)
    p.lathe([(0.17, h * 0.58), (0.15, h), (0.148, h), (0.168, h * 0.58)], shade, SM, 40, cap0=False, cap1=False)


def floor_lamp(p, h=1.6, shade="fabric_ivory", **_):
    p.cyl(0, 0, 0.0, 0.02, 0.15, "gold_satin", 0.004, 32)
    p.cyl(0, 0, 0.02, h - 0.3, 0.012, "gold_satin", 0.002, 12)
    p.lathe([(0.23, h - 0.34), (0.2, h), (0.198, h), (0.228, h - 0.34)], shade, SM, 40, cap0=False, cap1=False)


def arc_lamp(p, h=2.0, reach=1.4, **_):
    """arc floor lamp, base at origin, shade at -y reach"""
    p.cyl(0, 0, 0, 0.05, 0.17, "marble_slab", 0.006, 32)
    pts = [(0, 0, 0.05), (0, 0, h * 0.7), (0, -reach * 0.3, h), (0, -reach * 0.75, h * 0.98), (0, -reach, h * 0.85)]
    p.tube(pts, 0.012, "gold_satin", SM, 10)
    with p.at(0, -reach, h * 0.85 - 0.05):
        p.lathe([(0.0, 0.1), (0.04, 0.09), (0.2, -0.02), (0.19, -0.025), (0.035, 0.08), (0.0, 0.085)], "gold_satin", SM, 32)


def desk_lamp(p, **_):
    p.cyl(0, 0, 0, 0.02, 0.08, "matte_black", 0.004, 24)
    p.tube([(0, 0, 0.02), (0.0, 0.05, 0.3), (0.0, -0.15, 0.42)], 0.007, "matte_black", SM, 8)
    with p.at(0, -0.15, 0.41, rx=-25):
        p.lathe([(0.0, 0.03), (0.02, 0.03), (0.06, -0.05), (0.058, -0.05), (0.0, 0.025)], "matte_black", SM, 24)


def pendant_discs(p, ceil_h=2.9, n=9, spread=0.5, drop=0.9, length=0.0, glass_mat="glass_clear", rim="gold", **_):
    """cluster of glass lily-pad discs on fine wires (img-005 / img-004). length > 0 spreads them along x"""
    rng = p.rng
    for k in range(n):
        if length:
            x = -length / 2 + length * (k + 0.5) / n + rng.uniform(-0.05, 0.05)
            y = rng.uniform(-0.12, 0.12)
        else:
            a = rng.uniform(0, 6.28)
            rr = spread * math.sqrt(rng.random())
            x, y = rr * math.cos(a), rr * math.sin(a)
        z = ceil_h - drop - rng.uniform(-0.25, 0.25)
        R = rng.uniform(0.14, 0.22)
        p.tube([(x, y, ceil_h), (x, y, z + 0.03)], 0.0012, "chrome", SM, 4, caps=False)
        p.cyl(x, y, ceil_h - 0.01, ceil_h, 0.025, "chrome", 0.0, 12)
        ph = rng.uniform(0, 6.28)
        tilt = rng.uniform(-12, 12)
        with p.at(x, y, z, rx=tilt, rz=rng.uniform(0, 360)):
            def fn(u, v, R=R, ph=ph):
                a = 2 * math.pi * u
                rad = R * v * (1 + 0.14 * math.sin(2 * a + ph) + 0.06 * math.sin(3 * a))
                return (rad * math.cos(a), rad * math.sin(a), 0.03 * v * v + 0.012 * math.sin(3 * a + ph) * v)
            p.grid(fn, 32, 4, glass_mat, SM, closed_u=True)
            p.tube([fn(j / 32, 1.0) for j in range(33)], 0.005, rim, SM, 6, caps=False)
            p.lathe([(0.0, -0.01), (0.018, 0.0), (0.016, 0.03), (0.0, 0.04)], "bulb_warm", SM, 12)


def pendant_petals(p, ceil_h=2.9, r=0.42, drop=1.0, n=34, **_):
    """sculptural wreath of brass and white petals (img-003 living room)"""
    rng = p.rng
    zc = ceil_h - drop
    for k in range(4):
        a = 2 * math.pi * k / 4
        p.tube([(r * 0.8 * math.cos(a), r * 0.8 * math.sin(a), ceil_h), (r * 0.8 * math.cos(a), r * 0.8 * math.sin(a), zc)],
               0.001, "chrome", SM, 4, caps=False)
    p.cyl(0, 0, ceil_h - 0.012, ceil_h, 0.1, "gold_satin", 0.002, 24)
    for k in range(n):
        a = 2 * math.pi * k / n + rng.uniform(-0.05, 0.05)
        c = Vector((r * math.cos(a), r * math.sin(a), zc + rng.uniform(-0.08, 0.08)))
        tang = Vector((-math.sin(a), math.cos(a), 0))
        d = (tang * rng.choice((-1, 1)) + Vector((0, 0, rng.uniform(-0.6, 0.6))) + Vector((math.cos(a), math.sin(a), 0)) * rng.uniform(-0.5, 0.5)).normalized()
        mat = "gold" if k % 3 else "ceramic_white"
        leaf(p, c - d * 0.1, d, rng.uniform(0.2, 0.28), rng.uniform(0.07, 0.1), None, bend=rng.uniform(-0.25, 0.25),
             fold=0.45, mat=mat, seg=4, up=Vector((math.cos(a), math.sin(a), 0.3)))
    p.tube([tuple(Vector((r * math.cos(2 * math.pi * j / 40), r * math.sin(2 * math.pi * j / 40), zc))) for j in range(41)],
           0.006, "led_warm", SM, 6, caps=False)


def pendant_drum(p, ceil_h=2.9, drop=0.9, r=0.25, shade="fabric_ivory", **_):
    p.tube([(0, 0, ceil_h), (0, 0, ceil_h - drop + 0.2)], 0.002, "matte_black", SM, 4, caps=False)
    p.cyl(0, 0, ceil_h - 0.012, ceil_h, 0.05, "matte_black", 0.0, 16)
    z = ceil_h - drop
    p.lathe([(r, z), (r, z + 0.22), (r - 0.002, z + 0.22), (r - 0.002, z)], shade, SM, 40, cap0=False, cap1=False)


# =============================================================== bathroom and kitchen fittings
def vanity(p, w, d=0.5, top="quartz_white", body="walnut", basins=1, mirror=True, led=True, **_):
    """floating walnut drawer unit, thick quartz slab, vessel basins, wall spouts, backlit mirror (img-006)"""
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    p.box(x0 + 0.02, y0 + 0.04, 0.42, x1 - 0.02, y1, 0.72, body, 0.004)
    nd = max(1, round(w / 0.6))
    for k in range(nd):
        dx0 = x0 + 0.02 + (w - 0.04) * k / nd + 0.002
        dx1 = x0 + 0.02 + (w - 0.04) * (k + 1) / nd - 0.002
        p.box(dx0, y0 + 0.02, 0.43, dx1, y0 + 0.04, 0.715, body, 0.003)
        p.box(dx0 + 0.04, y0 + 0.02, 0.705, dx1 - 0.04, y0 + 0.021, 0.715, "matte_black", 0.0)
    p.box(x0, y0, 0.72, x1, y1, 0.8, top, 0.006)
    if led:
        p.box(x0 + 0.04, y0 + 0.06, 0.416, x1 - 0.04, y0 + 0.08, 0.42, "led_warm", 0.0)
    for k in range(basins):
        bx = x0 + w * (k + 0.5) / basins
        with p.at(bx, -0.03, 0.8, s=(1.0, 0.78, 1.0)):
            p.lathe([(0.0, 0), (0.1, 0), (0.2, 0.06), (0.22, 0.13), (0.21, 0.135), (0.19, 0.08), (0.08, 0.025),
                     (0.0, 0.02)], "ceramic_white", SM, 40)
        with p.at(bx, y1, 1.07, rx=90):
            p.cyl(0, 0, 0.0, 0.01, 0.03, "chrome", 0.002, 20)
            p.cyl(0, 0, 0.01, 0.18, 0.009, "chrome", 0.002, 12)
        with p.at(bx + 0.12, y1, 1.07, rx=90):
            p.cyl(0, 0, 0.0, 0.035, 0.022, "chrome", 0.003, 20)
    if mirror:
        mw = min(w - 0.1, 1.6)
        mz0, mz1 = 1.15, 1.95
        p.box(-mw / 2, y1 - 0.035, mz0, mw / 2, y1 - 0.03, mz1, "mirror", 0.003)
        p.box(-mw / 2 + 0.03, y1 - 0.03, mz0 + 0.03, mw / 2 - 0.03, y1 - 0.005, mz1 - 0.03, "matte_black", 0.0)
        if led:
            for x0_, x1_, z0_, z1_ in ((-mw / 2 + 0.02, mw / 2 - 0.02, mz1 - 0.05, mz1 - 0.035),
                                       (-mw / 2 + 0.02, mw / 2 - 0.02, mz0 + 0.035, mz0 + 0.05),
                                       (-mw / 2 + 0.02, -mw / 2 + 0.035, mz0 + 0.05, mz1 - 0.05),
                                       (mw / 2 - 0.035, mw / 2 - 0.02, mz0 + 0.05, mz1 - 0.05)):
                p.box(x0_, y1 - 0.029, z0_, x1_, y1 - 0.006, z1_, "led_warm", 0.0)


def wc(p, **_):
    """wall-hung egg-shaped WC with a slim seat and a flush plate (back at local +y 0.3)"""
    with p.at(0, -0.02, 0.27, s=(1.0, 1.45, 1.0)):
        p.lathe([(0.0, 0), (0.09, 0.0), (0.17, 0.06), (0.185, 0.13), (0.18, 0.155), (0.0, 0.155)], "ceramic_white", SM, 40)
    p.box(-0.16, 0.12, 0.27, 0.16, 0.3, 0.43, "ceramic_white", 0.04)
    with p.at(0, -0.03, 0.428, s=(1.0, 1.4, 1.0)):
        p.cyl(0, 0, 0.0, 0.018, 0.18, "ceramic_white", 0.006, 40)
    p.box(-0.12, 0.28, 0.98, 0.12, 0.3, 1.14, "chrome", 0.003)
    p.box(-0.004, 0.275, 1.0, 0.004, 0.28, 1.12, "matte_black", 0.0)


def bath_mat(p, w=0.75, d=0.45, **_):
    p.prism(rrect(w, d, 0.03, 4), 0, 0.012, "rug_bath", 0.005)


def laptop(p, open_deg=110, **_):
    w, d = 0.31, 0.215
    p.prism(rrect(w, d, 0.01, 3), 0, 0.012, "steel_brushed", 0.002)
    p.box(-0.12, -0.01, 0.012, 0.12, 0.09, 0.0125, "matte_black", 0.0)
    with p.at(0, d / 2, 0.012, rx=open_deg - 90):
        with p.at(0, 0, 0, rx=90):
            p.prism(rrect(w, 0.007, 0.003, 2), 0, d, "steel_brushed", 0.0)
        p.face([(-w / 2 + 0.01, -0.0075, 0.01), (w / 2 - 0.01, -0.0075, 0.01), (w / 2 - 0.01, -0.0075, d - 0.01),
                (-w / 2 + 0.01, -0.0075, d - 0.01)], "screen_glow", HARD, uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])


def monitor(p, w=0.62, h=0.36, **_):
    p.prism(rrect(0.24, 0.18, 0.03, 4), 0, 0.012, "aluminium_dark", 0.002)
    p.box(-0.025, 0.05, 0.012, 0.025, 0.065, 0.25, "aluminium_dark", 0.003)
    z0 = 0.12
    p.box(-w / 2, 0.0, z0, w / 2, 0.025, z0 + h, "aluminium_dark", 0.004)
    p.face([(-w / 2 + 0.008, -0.001, z0 + 0.012), (w / 2 - 0.008, -0.001, z0 + 0.012), (w / 2 - 0.008, -0.001, z0 + h - 0.008),
            (-w / 2 + 0.008, -0.001, z0 + h - 0.008)], "screen_glow", HARD, uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
    with p.at(0, -0.25, 0):
        p.prism(rrect(0.42, 0.13, 0.008, 2), 0, 0.012, "screen_white", 0.002)
    with p.at(0.3, -0.25, 0):
        p.prism(superellipse(0.06, 0.1, 2.5, 16), 0, 0.02, "screen_white", 0.006)


def notebook(p, w=0.21, d=0.28, col=(0.2, 0.2, 0.22), **_):
    p.box(-w / 2, -d / 2, 0, w / 2, d / 2, 0.012, "vcol", 0.002, L(*col))


MAKERS = {
    # seating
    "sofa": sofa, "lounge_ottoman": lounge_ottoman, "pouf": pouf, "armchair": armchair,
    "dining_chair": dining_chair, "task_chair": task_chair, "bar_stool": bar_stool, "footstool": footstool,
    # tables and storage
    "coffee_table": coffee_table, "side_table": side_table, "table": table, "outdoor_table": outdoor_table,
    "bistro_set": bistro_set, "desk": desk, "sideboard": sideboard, "shelf": shelf, "floating_shelf": floating_shelf,
    "box": box, "bench": bench, "nightstand": nightstand, "wardrobe": wardrobe, "counter": counter,
    # beds and soft furnishing
    "bed": bed, "rug": rug,
    # walls
    "tv": tv, "tv_wall": tv_wall, "panel": panel, "pooja": pooja, "art": art_canvas, "picture_light": picture_light,
    "mirror_round": mirror_round, "flower_wall": flower_wall, "screen_box": screen_box,
    # decor
    "books": books, "vase": vase, "branches": branches, "bouquet": bouquet, "tray": tray, "candle": candle,
    "bottle": bottle, "glass": glass_cup, "fruit_bowl": fruit_bowl, "kettle": kettle, "canisters": canisters,
    "utensil_crock": utensil_crock, "chopping_board": chopping_board, "bar": bar, "lantern": lantern, "notebook": notebook,
    "laptop": laptop, "monitor": monitor,
    # plants
    "plant": plant,
    # light fittings
    "table_lamp": table_lamp, "floor_lamp": floor_lamp, "arc_lamp": arc_lamp, "desk_lamp": desk_lamp,
    "pendant_discs": pendant_discs, "pendant_petals": pendant_petals, "pendant_drum": pendant_drum,
    "projector": projector,
    # bathroom
    "vanity": vanity, "wc": wc, "towel_rail": towel_rail, "folded_towels": folded_towels, "soap": soap_dispenser,
    "diffuser": diffuser, "bath_mat": bath_mat,
}
# lights that come with a piece: (x, y, z, watts) in its own frame
LAMPS = {"table_lamp": (0, 0, 0.42, 22), "floor_lamp": (0, 0, 1.45, 35), "desk_lamp": (0, -0.15, 0.36, 8),
         "arc_lamp": (0, -1.4, 1.62, 40)}
CEILING_KINDS = ("pendant_discs", "pendant_petals", "pendant_drum")  # built down from the ceiling
ABS_KINDS = ("curved_sofa", "string_lights")  # built in plan coordinates


# =============================================================== placement
RESERVED = ("make", "asset", "level", "room", "at", "rect", "front", "rot", "face", "z", "scale", "hang", "note",
            "light", "name", "arms_side", "backs_side", "light_z", "light_size", "drop_z", "plant_asset",
            "plant_scale", "plant_rot", "seed", "light_color", "spot")


def placement(it):
    """(x, y, rot, params) from at/rect + front/rot/face; rect pieces also get w, d"""
    prm = {k: v for k, v in it.items() if k not in RESERVED}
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
        elif it.get("make") == "rug" and (prm.get("round_") or prm.get("shape") == "round"):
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
    zs = [(o.matrix_world @ Vector(v)).z for o in c.all_objects if o.type == "MESH" for v in o.bound_box]
    return max(zs) if zs else 0.0


def instance(coll, name, asset, loc, rot, s, parent=None):
    c = asset_collection(asset)
    if c is None:
        return None
    e = bpy.data.objects.new(name, None)
    e.instance_type = "COLLECTION"
    e.instance_collection = c
    e.location = loc
    e.rotation_euler = (0, 0, math.radians(rot))
    e.scale = (s, s, s)
    coll.objects.link(e)
    if parent is not None:
        e.parent = parent
    return e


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
    e = instance(coll, name, it["asset"], (x, y, z), rot, s)
    if it.get("light"):
        lamp_light(coll, name + " light", (x, y, z + it.get("light_z", 0.5) * s), it["light"])
    return e


def lamp_light(coll, name, loc, watts, size=0.08, color=(1.0, 0.8, 0.58), kind="POINT"):
    ld = bpy.data.lights.new(name, kind)
    ld.energy, ld.color = watts, color
    if kind == "POINT":
        ld.shadow_soft_size = size
    elif kind == "AREA":
        ld.shape, ld.size, ld.size_y = "RECTANGLE", size, 0.06
    elif kind == "SPOT":
        ld.shadow_soft_size = size
        ld.spot_size, ld.spot_blend = math.radians(70), 0.6
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    coll.objects.link(ob)
    return ob


def place_made(it, coll, name):
    kind = it["make"]
    lvl = it["level"]
    z = FLOOR_Z[lvl] + it.get("z", 0.0)
    p = Piece(seed=it.get("seed", sum(map(ord, name))))
    if kind in ABS_KINDS:
        prm = {k: v for k, v in it.items() if k not in RESERVED}
        if kind == "curved_sofa":
            cx, cy = it["center"]
            prm.pop("center", None)
            r, depth = prm.pop("r"), prm.pop("depth", 0.95)
            a0, a1 = prm.pop("from"), prm.pop("to")
            curved_sofa(p, 0.0, 0.0, r, depth, a0, a1, **prm)
            return p.finish(name, coll, (cx, cy, z), 0)
        pts = [tuple(q) for q in prm.pop("points")]
        string_lights(p, pts, **prm)
        root = p.finish(name, coll, (0, 0, z), 0)
        if it.get("light"):  # a few real lights along the run for the dusk shot
            for k, (a, b) in enumerate(zip(pts, pts[1:])):
                mid = (Vector(a) + Vector(b)) / 2
                lamp_light(coll, f"{name} light {k}", (mid.x, mid.y, z + mid.z - 0.2), it["light"], 0.3)
        return root
    x, y, rot, prm = placement(it)
    if kind in CEILING_KINDS:
        prm.setdefault("ceil_h", CEIL_Z[lvl] - FLOOR_Z[lvl] - it.get("z", 0.0))
    if kind == "counter":  # sink/hob given as plan points -> distance along the counter
        c, s_ = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        for key in ("sink", "hob"):
            if isinstance(prm.get(key), list):
                dx, dy = prm[key][0] - x, prm[key][1] - y
                prm[key] = dx * c + dy * s_
    top = MAKERS[kind](p, **prm)
    root = p.finish(name, coll, (x, y, z), rot)
    if it.get("plant_asset"):  # a Poly Haven plant set into the planter's soil
        instance(coll, name + " plant", it["plant_asset"], (0, 0, top or 0.0), it.get("plant_rot", 0),
                 it.get("plant_scale", 1.0), root)
    watts = it.get("light", LAMPS.get(kind, (0, 0, 0, 0))[3] if kind in LAMPS else 0)
    if watts and kind in LAMPS:
        lx, ly, lz, _ = LAMPS[kind]
        if kind == "table_lamp":
            lz = prm.get("h", 0.55) * 0.78
        light = lamp_light(coll, name + " light", (lx, ly, lz), watts, 0.1)
        light.parent = root
    elif watts and kind in CEILING_KINDS:
        ch = prm["ceil_h"]
        light = lamp_light(coll, name + " light", (0, 0, ch - prm.get("drop", 0.9) - 0.05), watts,
                           it.get("light_size", 0.35))
        light.parent = root
    elif watts and kind == "picture_light":
        light = lamp_light(coll, name + " light", (0, -0.2, 0.03), watts, prm.get("w", 0.6), kind="AREA")
        light.rotation_euler = (math.radians(-25), 0, 0)
        light.parent = root
    elif watts and kind in ("lantern", "candle"):
        light = lamp_light(coll, name + " light", (0, 0, prm.get("s", 0.5) * 0.5), watts, 0.02,
                           color=(1.0, 0.6, 0.3))
        light.parent = root
    elif watts and kind == "tv_wall":
        light = lamp_light(coll, name + " light", (0, -0.35, prm.get("console_z", 0.32) - 0.05), watts,
                           prm.get("console", 1.9) * 0.9, kind="AREA")
        light.rotation_euler = (math.radians(180), 0, 0)
        light.parent = root
    elif watts and kind == "vanity":
        light = lamp_light(coll, name + " light", (0, prm.get("d", 0.5) / 2 - 0.15, 1.55), watts, 0.5, kind="AREA")
        light.rotation_euler = (math.radians(-90), 0, 0)
        light.parent = root
    elif watts:
        light = lamp_light(coll, name + " light", (0, 0, it.get("light_z", 0.5)), watts, 0.1)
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
    blackout = cfg.get("blackout_rooms", [])
    count = 0
    for lvl, L_ in HOUSE["levels"].items():
        rooms = room_polys(lvl)
        for o in L_["openings"]:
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
            layers = [("curtain_sheer", cfg.get("cover", 0.35), 0.0)]
            if any(k in room for k in blackout):
                layers.append(("curtain_linen", cfg.get("blackout_cover", 0.16), 0.08))
            for mat, cover, extra in layers:
                pw = width * cover + 0.15
                for side in (-1, 1):
                    p = Piece()
                    curtain(p, pw, ceil - fz, mat=mat, folds=0.11 if mat == "curtain_sheer" else 0.16,
                            amp=0.045 if mat == "curtain_sheer" else 0.05)
                    offs = side * (width / 2 + 0.15 - pw / 2 + (0.1 if extra else 0.0))
                    g = gap + extra
                    if along_x:
                        loc = (cx + offs, cy + sgn * g, fz)
                        rot = 0
                    else:
                        loc = (cx + sgn * g, cy + offs, fz)
                        rot = 90
                    p.finish(f"Curtain - {lvl} - {room} - {o['id']} {'L' if side < 0 else 'R'}"
                             f"{' blackout' if extra else ''}", coll, loc, rot)
                    count += 1
    return count


# =============================================================== main
def cameras(parent):
    for c in FURN.get("cameras", []):
        lvl = c["level"]
        z = FLOOR_Z[lvl]
        x, y = c["at"]
        tx, ty = c["look_at"]
        name = f"Camera - {lvl} - {c['room']}" + (f" ({c['n']})" if c.get("n") else "")
        cam = S.camera(bpy.context.scene, name, (x, y, z + c.get("h", 1.35)),
                       (tx, ty, z + c.get("look_h", 1.1)), c.get("lens", 16), parent)
        if "shift_x" in c:
            cam.data.shift_x = c["shift_x"]
        if "shift_y" in c:
            cam.data.shift_y = c["shift_y"]


def exterior_cameras(parent):
    """the exterior views come from design.json ("exterior_cameras"), so they follow the site; any other
    "Exterior - ..." camera in the file is left alone unless design.json marks the list as complete"""
    design = json.loads((S.ROOT3D / "source" / "design.json").read_text())
    cams = design.get("exterior_cameras") or []
    if not cams:
        return
    keep = {c["name"] for c in cams}
    for ob in list(bpy.data.objects):
        if ob.type == "CAMERA" and ob.name.startswith("Exterior - ") and ob.name not in keep and ob.library is None:
            bpy.data.objects.remove(ob, do_unlink=True)
    for c in cams:
        cam = S.camera(bpy.context.scene, c["name"], tuple(c["at"]), tuple(c["look_at"]), c.get("lens", 24), parent)
        cam["from_design_json"] = True


def main():
    scene = bpy.context.scene
    S.link_architecture(scene)
    register_materials()
    idc = bpy.data.collections.get("Interior design")
    old = bpy.data.collections.get(COLL_NAME)
    if old:
        for ob in list(old.all_objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        for ch in list(old.children_recursive):
            bpy.data.collections.remove(ch)
        bpy.data.collections.remove(old)
    for me in list(bpy.data.meshes):
        if me.users == 0:
            bpy.data.meshes.remove(me)
    for ld in list(bpy.data.lights):
        if ld.users == 0:
            bpy.data.lights.remove(ld)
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
        if it.get("skip"):
            continue
        room = it.get("room", "misc")
        key = f"{it['level']} - {room}"
        if key not in sub:
            sub[key] = bpy.data.collections.new(key)
            coll.children.link(sub[key])
        label = it.get("name") or it.get("asset") or it.get("make")
        name = f"{label} [{key}] #{i:03d}"
        try:
            ob = place_asset(it, sub[key], name) if "asset" in it else place_made(it, sub[key], name)
        except Exception as e:  # one broken line should not stop the build
            print(f"  ! item #{i} ({label}) failed: {e!r}")
            ob = None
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
    exterior_cameras(camc)
    for lib in list(bpy.data.libraries):  # drop asset libraries no longer instanced
        if lib.filepath.endswith("architecture.blend"):
            continue
        if not any(c.library == lib and c.users > 0 for c in bpy.data.collections):
            bpy.data.libraries.remove(lib)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile()
    print(f"FURNISHED {n} items, {nc} curtain panels -> {bpy.data.filepath}")


main()
