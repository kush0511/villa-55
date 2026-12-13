"""
Material catalogue for the villa model.

Every architectural material reads UVs laid out in metres (1 UV unit = 1 m), so tile and plank sizes
are real. Soft furnishings (fabrics, rugs, leather) and some objects use Object coordinates (metres) with
box projection, so they also work on imported models.

Photoreal detail comes from Poly Haven CC0 textures (tools/assets_manifest_textures.json, fetched with
`python tools/fetch_assets.py textures` into assets/textures/). The textures only supply grain, weave and
surface relief: colours are set here, in LINEAR values, so the look is controlled in one place. Every
material has a procedural fallback, so the pipeline still runs if the textures were not downloaded.

Tiles, planks and slabs are laid out here (not baked into a texture): each tile/plank gets its own random
offset into the texture, a small tint and roughness change, and real joints, so nothing visibly repeats.

Add a material: write a function `m_<name>(b)` that builds the node tree and returns the shader output
socket, then refer to <name> from design.json / furniture.json; or call register(name, fn) from another
module.
"""
import json
import os
import pathlib

import bpy

HERE = pathlib.Path(__file__).resolve().parent
ROOT3D = HERE.parent.parent
TEXDIR = ROOT3D / "assets" / "textures"
RES = "2k"


def _texture_ids():
    """catalogue/role name -> Poly Haven id, from assets_manifest.json + assets_manifest_*.json"""
    out = {}
    tools = ROOT3D / "tools"
    for f in [tools / "assets_manifest.json", *sorted(tools.glob("assets_manifest_*.json"))]:
        try:
            out.update(json.loads(f.read_text()).get("textures", {}))
        except (OSError, ValueError):
            pass
    return out


TEX_IDS = _texture_ids()
# real-world size of one texture tile (m) and the direction the grain runs in the image ("u" across, "v" down)
TEX_INFO = {
    "painted_plaster_wall": (2.0, "u"), "white_plaster_02": (1.0, "u"), "concrete_floor_02": (2.0, "u"),
    "asphalt_02": (3.0, "u"), "leafy_grass": (2.0, "u"), "brown_mud_leaves_01": (1.3, "u"),
    "bark_brown_02": (1.0, "v"), "oak_veneer_01": (1.83, "v"), "black_walnut_veneer_02": (1.0, "u"),
    "teak_veneer": (1.0, "u"), "sapele_veneer": (0.5, "v"), "rough_linen": (0.27, "u"),
    "velour_velvet": (0.28, "u"), "curly_teddy_natural": (0.33, "u"), "leather_white": (0.3, "u"),
    "terry_cloth": (0.36, "u"),
}
_MEAN = {}  # image path -> mean linear luminance (so a texture can be used as a pure grain multiplier)


# ------------------------------------------------------------------ node helpers
class NB:
    def __init__(self, nt):
        self.nt, self.x = nt, -1200

    def n(self, kind, **inputs):
        node = self.nt.nodes.new(kind)
        node.location = (self.x, len(self.nt.nodes) * -40)
        self.x += 120
        for k, v in inputs.items():
            if k.startswith("_"):
                setattr(node, k[1:], v)
            else:
                self.set(node, k, v)
        return node

    def set(self, node, name, v):
        sock = node.inputs[name]
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        else:
            sock.default_value = v

    def link(self, a, b):
        self.nt.links.new(a, b)


def is_sock(v):
    return isinstance(v, bpy.types.NodeSocket)


def rgba(c, a=1.0):
    return (c[0], c[1], c[2], a)


def uv(b):
    return b.n("ShaderNodeTexCoord").outputs["UV"]


def obj(b):
    return b.n("ShaderNodeTexCoord").outputs["Object"]


def mapping(b, vec, scale=(1, 1, 1), rot=(0, 0, 0), loc=(0, 0, 0)):
    m = b.n("ShaderNodeMapping", Scale=scale, Rotation=rot, Location=loc)
    b.link(vec, m.inputs["Vector"])
    return m.outputs["Vector"]


def ramp(b, fac, stops, interp="LINEAR"):
    r = b.n("ShaderNodeValToRGB")
    r.color_ramp.interpolation = interp
    els = r.color_ramp.elements
    while len(els) < len(stops):
        els.new(0.5)
    for el, (pos, col) in zip(els, stops):
        el.position, el.color = pos, rgba(col)
    b.link(fac, r.inputs["Fac"])
    return r.outputs["Color"]


def noise(b, vec, scale, detail=4.0, rough=0.5, distortion=0.0, kind="FBM", out="Fac"):
    nz = b.n("ShaderNodeTexNoise", Scale=scale, Detail=detail, Roughness=rough, Distortion=distortion)
    nz.noise_type = kind
    b.link(vec, nz.inputs["Vector"])
    return nz.outputs["Color" if out == "Color" else 0]


def bump(b, height, strength, dist=0.01, normal=None):
    bp = b.n("ShaderNodeBump", Strength=strength, Distance=dist)
    b.link(height, bp.inputs["Height"])
    if normal is not None:
        b.link(normal, bp.inputs["Normal"])
    return bp.outputs["Normal"]


def principled(b, color, rough, metal=0.0, normal=None, coat=0.0, spec=0.5):
    p = b.n("ShaderNodeBsdfPrincipled", Roughness=rough, Metallic=metal)
    b.set(p, "Base Color", color if is_sock(color) else rgba(color))
    if normal is not None:
        b.link(normal, p.inputs["Normal"])
    if coat:
        b.set(p, "Coat Weight", coat)
    b.set(p, "Specular IOR Level", spec)
    return p.outputs["BSDF"]


def bricks(b, vec, w, h, mortar=0.002, c1=(0.8, 0.8, 0.8), c2=(0.7, 0.7, 0.7), mc=(0.3, 0.3, 0.3), offset=0.5):
    """running-bond tiles/planks w x h metres; returns (color, mortar-fac)"""
    br = b.n("ShaderNodeTexBrick", Scale=1.0, **{"Mortar Size": mortar, "Brick Width": w, "Row Height": h,
                                                 "Mortar Smooth": 0.1})
    br.offset = offset
    b.set(br, "Color1", rgba(c1)); b.set(br, "Color2", rgba(c2)); b.set(br, "Mortar", rgba(mc))
    b.link(vec, br.inputs["Vector"])
    return br.outputs["Color"], br.outputs["Fac"]


def mth(b, op, a, c=None, d=None, clamp=False):
    """Math node; operands are sockets or numbers"""
    n = b.n("ShaderNodeMath")
    n.operation, n.use_clamp = op, clamp
    for i, v in enumerate((a, c, d)):
        if v is None:
            continue
        if is_sock(v):
            b.link(v, n.inputs[i])
        else:
            n.inputs[i].default_value = v
    return n.outputs[0]


def vm(b, op, a, c=None, scale=None):
    """Vector math node"""
    n = b.n("ShaderNodeVectorMath")
    n.operation = op
    for i, v in ((0, a), (1, c), (3, scale)):
        if v is None:
            continue
        if is_sock(v):
            b.link(v, n.inputs[i])
        else:
            n.inputs[i].default_value = v if i == 3 else tuple(v)
    return n.outputs[1 if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else 0]


def sep(b, vec):
    n = b.n("ShaderNodeSeparateXYZ")
    b.link(vec, n.inputs[0])
    return n.outputs[0], n.outputs[1], n.outputs[2]


def comb(b, x, y, z=0.0):
    n = b.n("ShaderNodeCombineXYZ")
    for i, v in enumerate((x, y, z)):
        if is_sock(v):
            b.link(v, n.inputs[i])
        else:
            n.inputs[i].default_value = v
    return n.outputs[0]


def sepc(b, col):
    n = b.n("ShaderNodeSeparateColor")
    b.link(col, n.inputs[0])
    return n.outputs[0], n.outputs[1], n.outputs[2]


def white(b, vec):
    n = b.n("ShaderNodeTexWhiteNoise")
    n.noise_dimensions = "3D"
    b.link(vec, n.inputs["Vector"])
    return n.outputs["Color"]


def remap(b, x, a, c, lo=0.0, hi=1.0, smooth=False, clamp=True):
    n = b.n("ShaderNodeMapRange")
    n.interpolation_type = "SMOOTHSTEP" if smooth else "LINEAR"
    n.clamp = clamp
    if is_sock(x):
        b.link(x, n.inputs[0])
    else:
        n.inputs[0].default_value = x
    for i, v in ((1, a), (2, c), (3, lo), (4, hi)):
        if is_sock(v):
            b.link(v, n.inputs[i])
        else:
            n.inputs[i].default_value = v
    return n.outputs[0]


def mix(b, fac, a, c, blend="MIX", kind="RGBA"):
    """Mix node; kind RGBA (colours), FLOAT or VECTOR"""
    m = b.n("ShaderNodeMix")
    m.data_type, m.blend_type = kind, blend
    ia, ib, io = {"FLOAT": (2, 3, 0), "VECTOR": (4, 5, 1), "RGBA": (6, 7, 2)}[kind]
    if is_sock(fac):
        b.link(fac, m.inputs[0])
    else:
        m.inputs[0].default_value = fac
    for i, v in ((ia, a), (ib, c)):
        if is_sock(v):
            b.link(v, m.inputs[i])
        else:
            m.inputs[i].default_value = rgba(v) if kind == "RGBA" else (tuple(v) if kind == "VECTOR" else v)
    return m.outputs[io]


def scale_col(b, col, f):
    """colour (socket or tuple) times a float (socket or number) -> colour socket"""
    return mix(b, 1.0, col, (f, f, f) if not is_sock(f) else _grey(b, f), "MULTIPLY")


def _grey(b, f):
    n = b.n("ShaderNodeCombineColor")
    for i in range(3):
        b.link(f, n.inputs[i])
    return n.outputs[0]


def mix_shader(b, fac, s1, s2):
    m = b.n("ShaderNodeMixShader")
    if is_sock(fac):
        b.link(fac, m.inputs[0])
    else:
        m.inputs[0].default_value = fac
    b.link(s1, m.inputs[1]); b.link(s2, m.inputs[2])
    return m.outputs[0]


def geo_normal_z(b):
    """|world normal z| (1 on floors/tops, 0 on walls)"""
    g = b.n("ShaderNodeNewGeometry")
    _, _, z = sep(b, g.outputs["Normal"])
    return mth(b, "ABSOLUTE", z)


def grain_uv(b, co=None):
    """metre UVs with u along the grain: grain runs vertically on vertical faces (doors, panels, fronts)"""
    co = co or uv(b)
    vert = mth(b, "LESS_THAN", geo_normal_z(b), 0.5)
    u, v, _ = sep(b, co)
    return comb(b, mix(b, vert, u, v, kind="FLOAT"), mix(b, vert, v, u, kind="FLOAT"))


# ------------------------------------------------------------------ cells: tiles, planks, slabs
class Cells:
    pass


def cells(b, vec, w, h, stagger=None, seed=0.0):
    """w (along u) x h (along v) metre cells. stagger: None = random per row (planks), else row offset fraction.
    Returns lu, lv (metres inside the cell), rnd (random colour per cell), r/g/bl (its channels), edge (metres
    to the nearest joint)."""
    c = Cells()
    u, v, _ = sep(b, vec)
    row = mth(b, "FLOOR", mth(b, "DIVIDE", v, h))
    if stagger is None:
        off = mth(b, "MULTIPLY", sepc(b, white(b, comb(b, row, seed + 0.37, 11.1)))[0], w)
    elif stagger:
        off = mth(b, "MULTIPLY", mth(b, "FRACT", mth(b, "MULTIPLY", row, stagger)), w)
    else:
        off = None
    us = mth(b, "ADD", u, off) if off is not None else u
    col = mth(b, "FLOOR", mth(b, "DIVIDE", us, w))
    c.lu = mth(b, "SUBTRACT", us, mth(b, "MULTIPLY", col, w))
    c.lv = mth(b, "SUBTRACT", v, mth(b, "MULTIPLY", row, h))
    c.rnd = white(b, comb(b, col, row, seed))
    c.r, c.g, c.bl = sepc(b, c.rnd)
    eu = mth(b, "MINIMUM", c.lu, mth(b, "SUBTRACT", w, c.lu))
    ev = mth(b, "MINIMUM", c.lv, mth(b, "SUBTRACT", h, c.lv))
    c.edge_u, c.edge_v = eu, ev
    c.edge = mth(b, "MINIMUM", eu, ev)
    c.w, c.h = w, h
    return c


def joint(b, edge, width):
    """0 in the joint, 1 on the face, with a small rounded arris"""
    return remap(b, edge, width * 0.5, width * 1.6, 0.0, 1.0, smooth=True)


def cell_tex_vec(b, c, size, axis="u", stretch=1.0, rot90=False, flip=True):
    """texture coordinates for one cell: random offset (and flip / quarter turn) per cell.
    The texture's `axis` is aligned with the cell's u (plank length); stretch > 1 lengthens the grain."""
    lu, lv = c.lu, c.lv
    if rot90:  # square tiles: random quarter turn
        s = mth(b, "GREATER_THAN", c.bl, 0.5)
        lu, lv = mix(b, s, c.lu, c.lv, kind="FLOAT"), mix(b, s, c.lv, c.lu, kind="FLOAT")
    if flip:
        s = mth(b, "GREATER_THAN", c.g, 0.5)
        lu = mix(b, s, lu, mth(b, "MULTIPLY", lu, -1.0), kind="FLOAT")
    a = mth(b, "DIVIDE", mth(b, "ADD", lu, mth(b, "MULTIPLY", c.r, 37.7)), size * stretch)
    q = mth(b, "DIVIDE", mth(b, "ADD", lv, mth(b, "MULTIPLY", c.g, 23.3)), size)
    return comb(b, a, q) if axis == "u" else comb(b, q, a)


# ------------------------------------------------------------------ image textures (optional)
def tex_id(key):
    return TEX_IDS.get(key)


def _relative_ok():
    if os.environ.get("VILLA_TEX_ABSOLUTE"):
        return False
    fp = bpy.data.filepath
    return not fp or pathlib.Path(fp).resolve().parent == ROOT3D.resolve()


def image(asset, kind):
    """bpy image assets/textures/<asset>/<asset>_<kind>_2k.jpg, or None if not downloaded"""
    if not asset or os.environ.get("VILLA_NO_TEXTURES"):  # VILLA_NO_TEXTURES=1: test the procedural fallbacks
        return None
    p = TEXDIR / asset / f"{asset}_{kind}_{RES}.jpg"
    if not p.is_file():
        return None
    name = p.name
    img = next((im for im in bpy.data.images if im.library is None and im.name == name), None)
    if img is None:
        img = bpy.data.images.load(str(p), check_existing=False)
        img.name = name
        if kind != "diff":
            img.colorspace_settings.name = "Non-Color"
        if kind == "diff":
            _MEAN[str(p)] = _mean_luminance(img)
        if _relative_ok():  # blends live in CAD/3D, so the path survives moving the folder (or Windows)
            img.filepath = "//" + p.relative_to(ROOT3D).as_posix()
    elif kind == "diff" and str(p) not in _MEAN:  # image already in the file (e.g. furnish.py re-run)
        _MEAN[str(p)] = _mean_luminance(img)
    return img


def _mean_luminance(img):
    try:
        import numpy as np
        w, h = img.size
        a = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(a)
        s = a.reshape(-1, 4)[::31, :3]
        lin = np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)
        return max(float((lin @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)).mean()), 1e-3)
    except Exception:
        return 0.25


def tex(b, asset, kind, vec, box=False):
    img = image(asset, kind)
    if img is None:
        return None
    n = b.n("ShaderNodeTexImage")
    n.image = img
    if box:
        n.projection, n.projection_blend = "BOX", 0.3
    b.link(vec, n.inputs["Vector"])
    return n


def grain_of(b, asset, vec, contrast=1.0, box=False):
    """luminance of the diffuse map normalised to mean 1 (a pure 'grain' multiplier), or None"""
    t = tex(b, asset, "diff", vec, box)
    if t is None:
        return None
    m = _MEAN.get(str(TEXDIR / asset / f"{asset}_diff_{RES}.jpg"), 0.25)
    bw = b.n("ShaderNodeRGBToBW")
    b.link(t.outputs["Color"], bw.inputs[0])
    g = mth(b, "DIVIDE", bw.outputs[0], m)
    return mth(b, "POWER", g, contrast) if contrast != 1.0 else g


def nmap(b, asset, vec, strength):
    t = tex(b, asset, "nor_gl", vec)
    if t is None:
        return None
    n = b.n("ShaderNodeNormalMap", Strength=strength)
    b.link(t.outputs["Color"], n.inputs["Color"])
    return n.outputs["Normal"]


def rough_of(b, asset, vec, lo, hi, box=False):
    t = tex(b, asset, "rough", vec, box)
    if t is None:
        return None
    return remap(b, t.outputs["Color"], 0.0, 1.0, lo, hi)


def anti_tile(b, asset, kind, co, size, mask_scale=0.4):
    """sample a texture twice (second copy rotated and shifted) and blend with a noise mask: no visible repeat.
    Returns colour socket or None."""
    v1 = mapping(b, co, scale=(1 / size, 1 / size, 1 / size))
    v2 = mapping(b, co, scale=(1 / size, 1 / size, 1 / size), rot=(0, 0, 0.83), loc=(0.37, 0.71, 0))
    t1, t2 = tex(b, asset, kind, v1), tex(b, asset, kind, v2)
    if t1 is None:
        return None
    m = remap(b, noise(b, co, mask_scale, 2), 0.42, 0.58, smooth=True)
    return mix(b, m, t1.outputs["Color"], t2.outputs["Color"])


def anti_tile_grain(b, asset, co, size, contrast=1.0):
    c = anti_tile(b, asset, "diff", co, size)
    if c is None:
        return None
    m = _MEAN.get(str(TEXDIR / asset / f"{asset}_diff_{RES}.jpg"), 0.25)
    bw = b.n("ShaderNodeRGBToBW")
    b.link(c, bw.inputs[0])
    g = mth(b, "DIVIDE", bw.outputs[0], m)
    return mth(b, "POWER", g, contrast) if contrast != 1.0 else g


def anti_tile_normal(b, asset, co, size, strength):
    c = anti_tile(b, asset, "nor_gl", co, size)
    if c is None:
        return None
    n = b.n("ShaderNodeNormalMap", Strength=strength)
    b.link(c, n.inputs["Color"])
    return n.outputs["Normal"]


def either(sock, fallback):
    """sock if a texture was available, else fallback() (sockets must not be tested with `or`)"""
    return sock if sock is not None else fallback()


def tinted(b, color, g):
    """target colour x grain (grain None = plain colour)"""
    if g is None:
        return color if is_sock(color) else rgba(color)
    return scale_col(b, color, g)


# ------------------------------------------------------------------ generic builders (also used by other modules)
def plain(color, rough, bump_scale=0.0, bump_strength=0.0, metal=0.0, coat=0.0):
    def f(b):
        nrm = bump(b, noise(b, uv(b), bump_scale), bump_strength) if bump_strength else None
        return principled(b, color, rough, metal, nrm, coat)
    return f


def planks(w, h, c1, c2, rough, grain=(0.6, 0.6, 0.6)):
    """legacy procedural planks (kept for other modules); catalogue woods use wood() below"""
    def f(b):
        co = uv(b)
        col, fac = bricks(b, co, w, h, 0.0012, c1=c1, c2=c2, mc=(0.05, 0.04, 0.03), offset=0.37)
        g = b.n("ShaderNodeTexWave", Scale=12.0, Distortion=6.0, Detail=4.0)
        g.bands_direction = "Y"
        b.link(mapping(b, co, scale=(1, 18, 1)), g.inputs["Vector"])
        gr = ramp(b, g.outputs["Fac"], [(0.0, grain), (1.0, (1, 1, 1))])
        m = b.n("ShaderNodeMix", _data_type="RGBA", _blend_type="MULTIPLY")
        m.inputs["Factor"].default_value = 0.35
        b.link(col, m.inputs[6]); b.link(gr, m.inputs[7])
        return principled(b, m.outputs[2], rough, normal=bump(b, fac, 0.4, 0.002))
    return f


def tiles(w, h, c1, c2, grout, rough):
    """legacy procedural tiles (kept for other modules)"""
    def f(b):
        col, fac = bricks(b, uv(b), w, h, 0.002, c1=c1, c2=c2, mc=grout, offset=0.0)
        return principled(b, col, rough, normal=bump(b, fac, 0.3, 0.002))
    return f


def _seamless(b, co):
    """one continuous 'cell' covering everything (no joints, no per-board offsets)"""
    c = Cells()
    c.lu, c.lv, _ = sep(b, co)
    c.r, c.g, c.bl = 0.31, 0.27, 0.5
    c.edge = c.edge_u = c.edge_v = 1.0
    return c


def wood(key, color, rough, length, width, gap=0.0, contrast=1.0, vary=0.08, stretch=1.0, vertical=True,
         gap_color=0.25, nstrength=0.35, spec=0.5, coat=0.0, warm=(1.06, 0.97, 0.9), seamless=False):
    """wood boards/veneer leaves `length` (along the grain) x `width`, real grain from a Poly Haven veneer.
    vertical=True: grain runs up the vertical faces (doors, panelling, cabinet fronts).
    seamless=True: one continuous veneer (flush doors, jambs): no leaf joints or per-leaf tone changes."""
    def f(b):
        co = grain_uv(b) if vertical else uv(b)
        c = _seamless(b, co) if seamless else cells(b, co, length, width, stagger=None, seed=sum(map(ord, key)) % 97)
        asset = tex_id(key)
        size, axis = TEX_INFO.get(asset, (1.0, "u"))
        tv = cell_tex_vec(b, c, size, axis, stretch=stretch)
        # per-board tint: brightness +-vary, a little warmer/cooler
        warm_c = tuple(x * y for x, y in zip(color, warm))
        base = mix(b, c.bl, color, warm_c)
        base = scale_col(b, base, remap(b, c.r, 0, 1, 1 - vary, 1 + vary))
        g = grain_of(b, asset, tv, contrast)
        if g is None:  # procedural grain along the board
            a, q, _ = sep(b, tv)
            gv = comb(b, mth(b, "MULTIPLY", a, 0.08) if axis == "u" else q,
                      q if axis == "u" else mth(b, "MULTIPLY", a, 0.08), c.r)
            wv = b.n("ShaderNodeTexWave", Scale=9.0, Distortion=5.0, Detail=4.0)
            wv.bands_direction = "Y" if axis == "u" else "X"
            b.link(gv, wv.inputs["Vector"])
            g = remap(b, wv.outputs[1], 0, 1, 1 - 0.25 * contrast, 1 + 0.15 * contrast)
        col = scale_col(b, base, g)
        nrm = nmap(b, asset, tv, nstrength)
        rr = rough_of(b, asset, tv, rough * 0.8, rough * 1.25)
        rr = rr if rr is not None else rough
        rr = mth(b, "MULTIPLY", rr, remap(b, c.g, 0, 1, 0.9, 1.1)) if is_sock(rr) and not seamless else rr
        if gap > 0:
            jm = joint(b, c.edge, gap)
            gc = gap_color if isinstance(gap_color, tuple) else None
            col = mix(b, jm, gc if gc else scale_col(b, base, gap_color), col)
            nrm = bump(b, jm, 0.6, gap * 0.6, normal=nrm)
        return principled(b, col, rr, normal=nrm, coat=coat, spec=spec)
    return f


def fabric(color, rough=0.9, sheen=0.25, weave=900.0, strength=0.12, key="fabric_weave", contrast=0.35,
           spec=0.25, sheen_tint=None):
    """woven upholstery: real weave relief (box-projected Object coords, metres), soft sheen, slight mottling.
    Colours are linear: keep them darker than they look on screen."""
    def f(b):
        co = obj(b)
        mott = noise(b, co, 4.0, 3)
        col = ramp(b, mott, [(0.3, tuple(c * 0.9 for c in color)), (0.7, color)])
        # slubs / yarn irregularity at 1-3 cm: what reads as "fabric" from a few metres away
        slub = noise(b, mapping(b, co, scale=(1.0, 1.0, 6.0)), 40.0, 3)
        col = scale_col(b, col, remap(b, slub, 0.3, 0.7, 0.93, 1.05))
        asset = tex_id(key)
        size = TEX_INFO.get(asset, (0.3, "u"))[0]
        tv = mapping(b, co, scale=(1 / size, 1 / size, 1 / size))
        t = tex(b, asset, "diff", tv, box=True)
        if t is not None:
            m = _MEAN.get(str(TEXDIR / asset / f"{asset}_diff_{RES}.jpg"), 0.25)
            bw = b.n("ShaderNodeRGBToBW")
            b.link(t.outputs["Color"], bw.inputs[0])
            g = mth(b, "DIVIDE", bw.outputs[0], m)
            col = scale_col(b, col, mth(b, "POWER", g, contrast))
            nrm = bump(b, g, strength * 2.5, 0.0015)
        else:
            nrm = bump(b, noise(b, co, weave, 2), strength, 0.002)
        nrm = bump(b, slub, 0.15, 0.003, normal=nrm)
        p = principled(b, col, rough, normal=nrm, spec=spec)
        b.set(p.node, "Sheen Weight", sheen)
        b.set(p.node, "Sheen Roughness", 0.45)
        # dyed fibres: the sheen carries the fabric's own hue, so colours stay rich at grazing angles
        st = sheen_tint or tuple(0.35 + 0.65 * c / max(max(color), 1e-3) for c in color)
        b.set(p.node, "Sheen Tint", rgba(st))
        return p
    return f


def _leaf_layer(b, co, scale, seed):
    """round-ish leaves scattered at `scale` per metre: (mask 0..1, random colour per leaf)"""
    vo = b.n("ShaderNodeTexVoronoi", Scale=scale, Randomness=1.0)
    b.link(mapping(b, co, loc=(seed, seed * 1.3, seed * 0.7)), vo.inputs["Vector"])
    mask = remap(b, vo.outputs["Distance"], 0.6, 0.42, smooth=True)
    return mask, vo.outputs["Color"]


def greenery(c1, c2, scale, strength, c3=None):
    """foliage fallback (real plant models replace it where available): overlapping leaves over a darker
    interior, clump shading for volume, colour variation and some translucency. World coordinates, so
    scaled or displaced primitives do not stretch it."""
    def f(b):
        co = b.n("ShaderNodeNewGeometry").outputs["Position"]
        m1, r1 = _leaf_layer(b, co, scale, 0.0)
        m2, r2 = _leaf_layer(b, co, scale * 1.6, 3.1)
        clump = noise(b, co, scale / 9.0, 4, 0.6)
        shade = remap(b, clump, 0.35, 0.65, 0.35, 1.1)                # sun-facing clumps vs. hollows
        base = ramp(b, noise(b, co, scale / 25.0, 3), [(0.3, c1), (0.7, c2)])
        leafc = scale_col(b, base, remap(b, sepc(b, r1)[0], 0, 1, 0.75, 1.2))
        if c3:  # a few young, lighter leaves
            leafc = mix(b, mth(b, "GREATER_THAN", sepc(b, r1)[1], 0.88), leafc, c3)
        leafc2 = scale_col(b, base, remap(b, sepc(b, r2)[0], 0, 1, 0.55, 0.9))
        deep = scale_col(b, base, 0.3)
        col = mix(b, m2, deep, leafc2)
        col = mix(b, m1, col, leafc)
        col = scale_col(b, col, shade)
        h = mth(b, "ADD", mth(b, "MAXIMUM", m1, mth(b, "MULTIPLY", m2, 0.6)), mth(b, "MULTIPLY", clump, 0.6))
        p = b.n("ShaderNodeBsdfPrincipled", Roughness=0.62)
        b.link(col, p.inputs["Base Color"])
        b.set(p, "Specular IOR Level", 0.3)
        b.link(bump(b, h, strength, 0.03), p.inputs["Normal"])
        tr = b.n("ShaderNodeBsdfTranslucent")
        b.link(scale_col(b, col, 0.9), tr.inputs["Color"])
        return mix_shader(b, 0.15, p.outputs[0], tr.outputs[0])
    return f


# ================================================================== catalogue
# ------------------------------------------------------------------ walls, ceilings, render
def painted(color, rough, key, nstrength, contrast, mottle=0.03):
    """paint / render on plaster: real surface relief from a plaster scan, colour set here"""
    def f(b):
        co = uv(b)
        asset = tex_id(key)
        size = TEX_INFO.get(asset, (2.0, "u"))[0]
        g = anti_tile_grain(b, asset, co, size, contrast)
        big = remap(b, noise(b, co, 0.6, 3), 0.3, 0.7, 1 - mottle, 1 + mottle)  # roller / trowel unevenness
        col = scale_col(b, tinted(b, color, g), big)
        nrm = anti_tile_normal(b, asset, co, size, nstrength)
        if nrm is None:
            nrm = bump(b, noise(b, co, 90, 3), nstrength * 0.4, 0.002)
        rr = anti_tile(b, asset, "rough", co, size)
        rr = remap(b, rr, 0, 1, rough - 0.1, rough + 0.08) if rr is not None else rough
        return principled(b, col, rr, normal=nrm, spec=0.4)
    return f


m_paint_warm_white = painted((0.74, 0.72, 0.66), 0.88, "paint_warm_white", 0.12, 0.08)
m_ceiling_white = painted((0.80, 0.80, 0.77), 0.93, "ceiling_white", 0.06, 0.05)
m_render_white = painted((0.70, 0.69, 0.66), 0.88, "render_white", 0.4, 0.15, mottle=0.03)


def m_concrete(b):
    co = uv(b)
    asset = tex_id("concrete")
    g = anti_tile_grain(b, asset, co, 2.0, 0.6)
    col = tinted(b, (0.32, 0.31, 0.29), g)
    nrm = either(anti_tile_normal(b, asset, co, 2.0, 0.6), lambda: bump(b, noise(b, co, 30), 0.2))
    return principled(b, col, 0.85, normal=nrm, spec=0.4)


m_steel_white = plain((0.75, 0.75, 0.73), 0.38)   # white powder-coated steel (pergola, railings)
m_aluminium_dark = plain((0.035, 0.035, 0.038), 0.4, 300, 0.03, metal=0.5)  # dark window frames


def m_soil(b):
    co = uv(b)
    asset = tex_id("soil")
    c = anti_tile(b, asset, "diff", co, TEX_INFO.get(asset, (1.3,))[0])
    if c is None:
        return plain((0.09, 0.06, 0.04), 1.0, 40, 0.5)(b)
    col = scale_col(b, c, 0.75)
    nrm = anti_tile_normal(b, asset, co, 1.3, 1.0)
    return principled(b, col, 0.92, normal=nrm, spec=0.3)


def m_soil_dark(b):
    """dark, moist potting soil / mulch"""
    co = uv(b)
    asset = tex_id("soil")
    g = anti_tile_grain(b, asset, co, 1.3, 1.3)
    col = tinted(b, (0.035, 0.025, 0.018), g)
    nrm = either(anti_tile_normal(b, asset, co, 1.3, 1.0), lambda: bump(b, noise(b, co, 40, 6), 0.6))
    return principled(b, col, 0.75, normal=nrm, spec=0.4)


def m_asphalt(b):
    co = uv(b)
    asset = tex_id("asphalt")
    g = anti_tile_grain(b, asset, co, 3.0, 0.9)
    patch = remap(b, noise(b, co, 0.15, 3), 0.3, 0.7, 0.85, 1.12)
    col = scale_col(b, tinted(b, (0.06, 0.06, 0.062), g), patch)
    nrm = either(anti_tile_normal(b, asset, co, 3.0, 0.8), lambda: bump(b, noise(b, co, 200), 0.3))
    rr = anti_tile(b, asset, "rough", co, 3.0)
    rr = remap(b, rr, 0, 1, 0.75, 0.95) if rr is not None else 0.88
    return principled(b, col, rr, normal=nrm, spec=0.4)


# ------------------------------------------------------------------ terracotta and stone cladding
TERRACOTTA = (0.25, 0.072, 0.04)


def _terracotta(b, boards):
    co = uv(b)
    asset = tex_id("terracotta_grain")
    if boards:  # vertical boards 150 mm wide with 6 mm V-joints, faces slightly crowned
        c = cells(b, co, 0.15, 3.0, stagger=0.0, seed=5)
        vary = remap(b, c.r, 0, 1, 0.94, 1.05)
        hue = mth(b, "MULTIPLY", c.g, 0.5)
    else:       # large smooth panels 1.2 x 2.4
        c = cells(b, co, 1.2, 2.4, stagger=0.0, seed=6)
        vary = remap(b, c.r, 0, 1, 0.94, 1.05)
        hue = c.g
    base = mix(b, hue, TERRACOTTA, (0.29, 0.095, 0.048))
    # fired-clay clouding across the facade (not per board, so it does not read as timber)
    mott = remap(b, noise(b, comb(b, sep(b, co)[0], mth(b, "MULTIPLY", sep(b, co)[1], 0.5), 0.0), 0.8, 4), 0.3, 0.7, 0.9, 1.08)
    g = anti_tile_grain(b, asset, co, 2.0, 0.35)
    col = scale_col(b, scale_col(b, tinted(b, base, g), vary), mott)
    nrm = anti_tile_normal(b, asset, co, 2.0, 0.25)
    if boards:
        jm = joint(b, c.edge_u, 0.006)
        crown = mth(b, "SINE", mth(b, "MULTIPLY", c.lu, 3.14159 / 0.15))
        h = mth(b, "MULTIPLY", jm, remap(b, crown, 0, 1, 0.85, 1.0))
        col = mix(b, jm, scale_col(b, base, 0.35), col)
        nrm = bump(b, h, 1.0, 0.004, normal=nrm)
    else:
        jm = joint(b, c.edge, 0.004)
        col = mix(b, jm, scale_col(b, base, 0.4), col)
        nrm = bump(b, jm, 0.6, 0.002, normal=nrm)
    return principled(b, col, remap(b, mott, 0.9, 1.08, 0.72, 0.6), normal=nrm, spec=0.45)


def m_terracotta_fluted(b):
    return _terracotta(b, True)


def m_terracotta_smooth(b):
    return _terracotta(b, False)


def m_stone_charcoal(b):
    """flamed charcoal granite cladding, 1.2 x 0.6 panels"""
    co = uv(b)
    c = cells(b, co, 1.2, 0.6, stagger=0.5, seed=7)
    asset = tex_id("stone_charcoal")
    g = grain_of(b, asset, cell_tex_vec(b, c, 2.0, flip=True), 1.1)
    if g is None:
        g = remap(b, noise(b, co, 40, 8), 0.35, 0.65, 0.7, 1.3)
    speck = b.n("ShaderNodeTexVoronoi", Scale=400.0)
    b.link(co, speck.inputs["Vector"])
    sp = mth(b, "GREATER_THAN", sepc(b, speck.outputs["Color"])[0], 0.93)
    base = scale_col(b, (0.055, 0.055, 0.058), remap(b, c.r, 0, 1, 0.92, 1.08))
    col = mix(b, mth(b, "MULTIPLY", sp, 0.5), tinted(b, base, g), (0.16, 0.16, 0.16))
    jm = joint(b, c.edge, 0.004)
    col = mix(b, jm, (0.02, 0.02, 0.02), col)
    nrm = bump(b, mth(b, "MULTIPLY", jm, remap(b, noise(b, co, 150, 3), 0, 1, 0.97, 1.0)), 0.5, 0.004)
    return principled(b, col, 0.7, normal=nrm, spec=0.45)


# ------------------------------------------------------------------ stone floors and counters
def _veins(b, p, scale, width, detail=6.0, warp=0.6):
    """thin, wandering veins (0..1) from a domain-warped noise field"""
    w = noise(b, p, scale * 0.6, 3, out="Color")
    q = vm(b, "ADD", p, vm(b, "SCALE", vm(b, "SUBTRACT", w, (0.5, 0.5, 0.5)), scale=warp / scale * 2.0))
    n = noise(b, q, scale, detail, 0.55)
    ridge = mth(b, "ABSOLUTE", mth(b, "SUBTRACT", n, 0.5))
    return remap(b, ridge, width, 0.0, 0.0, 1.0, smooth=True)


def m_marble_floor(b):
    """polished white engineered marble, 1.2 x 1.2 slabs, soft grey veining and fine speckle, glossy"""
    co = uv(b)
    c = cells(b, co, 1.2, 1.2, stagger=0.0, seed=1)
    p = comb(b, mth(b, "ADD", c.lu, mth(b, "MULTIPLY", c.r, 40.0)), mth(b, "ADD", c.lv, mth(b, "MULTIPLY", c.g, 40.0)),
             mth(b, "MULTIPLY", c.bl, 10.0))
    base = scale_col(b, (0.76, 0.75, 0.72), remap(b, c.bl, 0, 1, 0.975, 1.02))
    cloud = remap(b, noise(b, p, 1.6, 5), 0.3, 0.7, 0.93, 1.02)
    col = scale_col(b, base, cloud)
    major = _veins(b, p, 0.55, 0.02, 3, warp=1.3)
    soft = _veins(b, p, 0.55, 0.09, 3, warp=1.3)
    fine = _veins(b, mapping(b, p, loc=(3.1, 7.7, 1.3)), 1.6, 0.006, 5, warp=0.8)
    col = mix(b, mth(b, "MULTIPLY", soft, 0.12), col, (0.55, 0.55, 0.55))
    col = mix(b, mth(b, "MULTIPLY", major, 0.4), col, (0.42, 0.42, 0.43))
    col = mix(b, mth(b, "MULTIPLY", fine, 0.18), col, (0.48, 0.48, 0.48))
    vo = b.n("ShaderNodeTexVoronoi", Scale=260.0)  # aggregate speckle of engineered marble
    b.link(p, vo.inputs["Vector"])
    sr = sepc(b, vo.outputs["Color"])[0]
    col = mix(b, mth(b, "MULTIPLY", mth(b, "GREATER_THAN", sr, 0.94), 0.45), col, (0.33, 0.33, 0.33))
    jm = joint(b, c.edge, 0.0016)
    col = mix(b, jm, (0.42, 0.41, 0.39), col)
    # polish: low roughness with faint wear/smudges so reflections are clear but not CG-perfect
    rr = anti_tile(b, tex_id("marble_floor"), "rough", co, 2.0)
    rr = remap(b, rr, 0.3, 0.8, 0.02, 0.08) if rr is not None else remap(b, noise(b, co, 3, 4), 0.3, 0.7, 0.02, 0.07)
    rr = mix(b, jm, 0.4, rr, kind="FLOAT")
    nrm = bump(b, jm, 0.25, 0.0015)
    p = principled(b, col, rr, normal=nrm, spec=0.5)
    b.link(nrm, p.node.inputs["Coat Normal"])
    b.set(p.node, "Coat Weight", 0.3)  # polished / sealed: crisp reflections like the brochure renders
    b.set(p.node, "Coat Roughness", 0.03)
    return p


def m_quartz_white(b):
    """engineered stone (quartz) counter: white with fine grey and beige grains, polished"""
    co = uv(b)
    base = scale_col(b, (0.78, 0.77, 0.74), remap(b, noise(b, co, 2.0, 3), 0.3, 0.7, 0.97, 1.02))
    vo = b.n("ShaderNodeTexVoronoi", Scale=180.0)
    b.link(co, vo.inputs["Vector"])
    r, g, _ = sepc(b, vo.outputs["Color"])
    col = mix(b, mth(b, "MULTIPLY", mth(b, "GREATER_THAN", r, 0.86), 0.5), base, (0.45, 0.44, 0.42))
    col = mix(b, mth(b, "MULTIPLY", mth(b, "GREATER_THAN", g, 0.93), 0.5), col, (0.62, 0.55, 0.45))
    return principled(b, col, remap(b, noise(b, co, 5, 3), 0.3, 0.7, 0.06, 0.12), spec=0.5)


def m_travertine(b):
    """honed vein-cut travertine: warm beige bands and small filled pores"""
    co = uv(b)
    u, v, _ = sep(b, co)
    p = comb(b, mth(b, "MULTIPLY", u, 0.25), v, 0.0)
    band = noise(b, mapping(b, p, scale=(1, 6, 1)), 2.0, 6, 0.6, distortion=0.4)
    col = ramp(b, band, [(0.3, (0.44, 0.37, 0.27)), (0.5, (0.56, 0.49, 0.38)), (0.7, (0.62, 0.56, 0.45))])
    pv = b.n("ShaderNodeTexVoronoi", Scale=55.0)
    b.link(mapping(b, co, scale=(0.35, 1.0, 1.0)), pv.inputs["Vector"])
    pr = sepc(b, pv.outputs["Color"])[0]
    pore = mth(b, "MULTIPLY", mth(b, "GREATER_THAN", pr, 0.8),
               mth(b, "LESS_THAN", pv.outputs["Distance"], 0.25))
    col = mix(b, mth(b, "MULTIPLY", pore, 0.6), col, (0.30, 0.25, 0.18))
    return principled(b, col, mix(b, pore, 0.32, 0.6, kind="FLOAT"),
                      normal=bump(b, mth(b, "SUBTRACT", 1.0, pore), 0.15, 0.002), spec=0.5)


def m_terrazzo(b):
    """polished terrazzo: off-white cement with grey, black, beige and white chips"""
    co = uv(b)
    base = scale_col(b, (0.62, 0.60, 0.56), remap(b, noise(b, co, 3, 3), 0.3, 0.7, 0.97, 1.03))
    col = base
    for scale, frac, size in ((150.0, 0.95, 0.3), (50.0, 0.6, 0.3)):
        vo = b.n("ShaderNodeTexVoronoi", Scale=scale)
        b.link(co, vo.inputs["Vector"])
        r, g, bl = sepc(b, vo.outputs["Color"])
        chip = mth(b, "MULTIPLY", mth(b, "LESS_THAN", r, frac),
                   mth(b, "LESS_THAN", vo.outputs["Distance"], mth(b, "ADD", size * 0.6, mth(b, "MULTIPLY", g, size))))
        cc = ramp(b, bl, [(0.0, (0.05, 0.05, 0.05)), (0.12, (0.30, 0.29, 0.27)), (0.45, (0.48, 0.42, 0.33)),
                          (0.7, (0.80, 0.79, 0.77))], interp="CONSTANT")
        col = mix(b, chip, col, cc)
    return principled(b, col, 0.09, spec=0.5)


def _dark_stone(b, w, h, rough, base=(0.085, 0.08, 0.074)):
    """dark grey stone-look porcelain with fine white veins (master bath brochure render)"""
    co = uv(b)
    c = cells(b, co, w, h, stagger=0.0, seed=3)
    p = comb(b, mth(b, "ADD", c.lu, mth(b, "MULTIPLY", c.r, 40.0)), mth(b, "ADD", c.lv, mth(b, "MULTIPLY", c.g, 40.0)),
             mth(b, "MULTIPLY", c.bl, 10.0))
    asset = tex_id("tile_bath_floor")
    g = grain_of(b, asset, cell_tex_vec(b, c, 2.0, rot90=True), 0.3)
    col = scale_col(b, tinted(b, base, g), remap(b, noise(b, p, 2.0, 4), 0.3, 0.7, 0.88, 1.1))
    v1 = _veins(b, p, 0.55, 0.005, 2, warp=1.6)
    v2 = _veins(b, mapping(b, p, loc=(5.0, 2.0, 1.0)), 1.3, 0.003, 3, warp=1.2)
    v3 = _veins(b, p, 0.55, 0.04, 2, warp=1.6)
    col = mix(b, mth(b, "MULTIPLY", v3, 0.12), col, (0.16, 0.155, 0.15))
    col = mix(b, mth(b, "MULTIPLY", v1, 0.25), col, (0.34, 0.33, 0.31))
    col = mix(b, mth(b, "MULTIPLY", v2, 0.2), col, (0.26, 0.25, 0.24))
    jm = joint(b, c.edge, 0.002)
    col = mix(b, jm, (0.05, 0.05, 0.05), col)
    rr = remap(b, noise(b, p, 4, 3), 0.3, 0.7, rough * 0.8, rough * 1.2)
    return principled(b, col, mix(b, jm, 0.6, rr, kind="FLOAT"), normal=bump(b, jm, 0.4, 0.002), spec=0.5)


def m_tile_bath_floor(b):
    return _dark_stone(b, 0.6, 0.6, 0.38)


def m_stone_dark_tile(b):
    return _dark_stone(b, 0.6, 1.2, 0.22)


def m_tile_bath_wall(b):
    """light warm-grey stone-look tiles, 0.6 x 1.2 (vertical), fine speckle"""
    co = uv(b)
    c = cells(b, co, 0.6, 1.2, stagger=0.0, seed=4)
    asset = tex_id("tile_bath_wall")
    g = grain_of(b, asset, cell_tex_vec(b, c, 1.2, rot90=False), 0.2)
    base = scale_col(b, (0.55, 0.52, 0.47), remap(b, c.r, 0, 1, 0.96, 1.04))
    col = tinted(b, base, g)
    vo = b.n("ShaderNodeTexVoronoi", Scale=300.0)
    b.link(co, vo.inputs["Vector"])
    col = mix(b, mth(b, "MULTIPLY", mth(b, "GREATER_THAN", sepc(b, vo.outputs["Color"])[0], 0.9), 0.4), col,
              (0.25, 0.24, 0.22))
    jm = joint(b, c.edge, 0.002)
    col = mix(b, jm, (0.3, 0.29, 0.27), col)
    return principled(b, col, mix(b, jm, 0.6, 0.3, kind="FLOAT"), normal=bump(b, jm, 0.35, 0.002), spec=0.5)


# ------------------------------------------------------------------ wood
m_wood_laminate = wood("wood_laminate", (0.46, 0.31, 0.18), 0.42, 1.22, 0.195, gap=0.0016, contrast=1.1,
                       vary=0.1, vertical=False, gap_color=0.3, nstrength=0.25)
m_oak_light = wood("oak_light", (0.46, 0.31, 0.17), 0.45, 2.4, 0.2, contrast=1.0, vary=0.05)
m_walnut = wood("walnut", (0.15, 0.07, 0.035), 0.4, 2.4, 0.18, contrast=1.25, vary=0.06, stretch=1.4)
m_teak = wood("teak", (0.22, 0.105, 0.045), 0.38, 2.4, 0.16, contrast=1.15, vary=0.07, stretch=1.3)
# flush doors / jambs: one seamless vertical-grain sapele-type veneer (no plank seams)
m_door_veneer = wood("door_veneer", (0.22, 0.10, 0.048), 0.4, 2.6, 0.3, contrast=1.2, vary=0.0, stretch=1.6,
                     seamless=True)
# balcony/terrace deck (wood-finish anti-skid tiles in the spec: 1.2 x 0.2 planks, 3 mm joints, matt)
m_deck_wood = wood("deck_wood", (0.20, 0.12, 0.065), 0.72, 1.2, 0.2, gap=0.003, contrast=1.1, vary=0.12,
                   vertical=False, gap_color=(0.07, 0.06, 0.05), nstrength=0.5, spec=0.4, warm=(1.0, 0.92, 0.85))


def m_wood_slat_walnut(b):
    """vertical walnut slats (TV wall / feature panelling): 45 mm slats, 15 mm dark recess between them"""
    co = grain_uv(b)
    pitch = 0.06
    c = cells(b, comb(b, sep(b, co)[1], sep(b, co)[0]), pitch, 2.4, stagger=0.0, seed=9)  # u across slats
    asset = tex_id("walnut")
    size, axis = TEX_INFO.get(asset, (1.0, "u"))
    # grain along the slat: the slat's length is the cell's v
    a = mth(b, "DIVIDE", mth(b, "ADD", c.lv, mth(b, "MULTIPLY", c.r, 37.0)), size * 1.4)
    q = mth(b, "DIVIDE", mth(b, "ADD", c.lu, mth(b, "MULTIPLY", c.g, 23.0)), size)
    tv = comb(b, a, q) if axis == "u" else comb(b, q, a)
    color = (0.15, 0.07, 0.035)
    base = scale_col(b, color, remap(b, c.r, 0, 1, 0.9, 1.1))
    g = grain_of(b, asset, tv, 1.25)
    if g is None:
        g = remap(b, noise(b, comb(b, mth(b, "MULTIPLY", c.lv, 0.1), mth(b, "MULTIPLY", c.lu, 8.0), c.r), 6, 4),
                  0.3, 0.7, 0.8, 1.2)
    col = scale_col(b, base, g)
    slat = remap(b, c.edge_u, 0.0065, 0.0085, 0.0, 1.0, smooth=True)  # 15 mm gap between 45 mm slats
    col = mix(b, slat, (0.008, 0.005, 0.003), col)
    nrm = nmap(b, asset, tv, 0.3)
    nrm = bump(b, slat, 1.0, 0.01, normal=nrm)
    return principled(b, col, mix(b, slat, 0.8, 0.4, kind="FLOAT"), normal=nrm)


# ------------------------------------------------------------------ exterior hard landscape
def m_paver_stone(b):
    """light grey concrete pavers 300 x 150, running bond, strong per-paver tone variation (brochure street)"""
    co = uv(b)
    c = cells(b, co, 0.3, 0.15, stagger=0.5, seed=2)
    asset = tex_id("paver_stone")
    g = grain_of(b, asset, cell_tex_vec(b, c, 2.0, rot90=False), 0.4)
    tone = remap(b, c.r, 0, 1, 0.8, 1.12)
    base = mix(b, c.g, (0.46, 0.45, 0.43), (0.42, 0.42, 0.415))
    col = scale_col(b, tinted(b, base, g), tone)
    col = scale_col(b, col, remap(b, noise(b, co, 0.3, 3), 0.3, 0.7, 0.9, 1.06))  # weathering
    jm = joint(b, c.edge, 0.004)
    col = mix(b, jm, (0.12, 0.115, 0.11), col)
    nrm = nmap(b, asset, cell_tex_vec(b, c, 2.0, rot90=False), 0.5)
    nrm = bump(b, jm, 0.8, 0.004, normal=nrm)
    return principled(b, col, remap(b, c.bl, 0, 1, 0.78, 0.9), normal=nrm, spec=0.4)


def _pebble_layer(b, co, scale, seed):
    """one layer of rounded, slightly elongated stones: (height 0..1, random colour)"""
    vo = b.n("ShaderNodeTexVoronoi", Scale=scale, Randomness=0.85)
    b.link(mapping(b, co, loc=(seed, seed * 0.7, seed * 0.3)), vo.inputs["Vector"])
    r = sepc(b, vo.outputs["Color"])[2]
    rad = remap(b, r, 0, 1, 0.55, 0.72)
    q = mth(b, "DIVIDE", vo.outputs["Distance"], rad)
    h = mth(b, "SQRT", mth(b, "MAXIMUM", mth(b, "SUBTRACT", 1.0, mth(b, "MULTIPLY", q, q)), 0.0))
    return h, vo.outputs["Color"]


def m_pebbles_white(b):
    """white / cream / pale grey river pebbles, for real pebble geometry (one mesh island per stone, as built
    by arch_details.pebble_court): colour per stone, fine mineral speckle, tumbled semi-matt surface"""
    geo = b.n("ShaderNodeNewGeometry")
    rnd = geo.outputs["Random Per Island"]
    col = ramp(b, rnd, [(0.0, (0.72, 0.71, 0.68)), (0.35, (0.64, 0.60, 0.53)), (0.6, (0.56, 0.56, 0.55)),
                        (0.85, (0.45, 0.44, 0.42)), (0.95, (0.30, 0.29, 0.28))], interp="CONSTANT")
    co = obj(b)
    col = scale_col(b, col, remap(b, noise(b, co, 120.0, 3), 0.3, 0.7, 0.88, 1.06))
    vo = b.n("ShaderNodeTexVoronoi", Scale=900.0)
    b.link(co, vo.inputs["Vector"])
    col = mix(b, mth(b, "MULTIPLY", mth(b, "GREATER_THAN", sepc(b, vo.outputs["Color"])[0], 0.9), 0.4), col,
              (0.25, 0.24, 0.23))
    rr = remap(b, rnd, 0, 1, 0.32, 0.5)
    return principled(b, col, rr, normal=bump(b, noise(b, co, 300, 3), 0.12, 0.002), spec=0.5)


def m_pebbles_white_flat(b):
    """a flat bed of white river pebbles 40-80 mm painted on a plane (metre UVs): rounded stones over gravel"""
    co = mapping(b, uv(b), scale=(1.0, 1.35, 1.0))
    h1, c1 = _pebble_layer(b, co, 14.0, 0.0)
    h2, c2 = _pebble_layer(b, co, 26.0, 5.3)
    h2 = mth(b, "MULTIPLY", h2, 0.55)
    top = mth(b, "GREATER_THAN", h1, h2)
    h = mth(b, "MAXIMUM", h1, h2)
    rc = mix(b, top, c2, c1)
    r, g, _ = sepc(b, rc)
    col = ramp(b, r, [(0.0, (0.70, 0.69, 0.66)), (0.4, (0.62, 0.58, 0.51)), (0.7, (0.53, 0.53, 0.52)),
                      (0.9, (0.40, 0.39, 0.37))], interp="CONSTANT")
    col = scale_col(b, col, remap(b, noise(b, mapping(b, co, scale=(60, 60, 60)), 1.0, 3), 0.3, 0.7, 0.9, 1.05))
    col = scale_col(b, col, remap(b, h, 0.0, 0.6, 0.55, 1.0))      # contact shadow towards the edges
    col = mix(b, remap(b, h, 0.0, 0.08, smooth=True), (0.03, 0.03, 0.028), col)
    return principled(b, col, remap(b, g, 0, 1, 0.3, 0.5), normal=bump(b, h, 1.0, 0.025), spec=0.5)


def m_lawn(b):
    """mown lawn: green palette over real leaf/grass relief (landscape models may replace it)"""
    co = uv(b)
    asset = tex_id("lawn")
    size = TEX_INFO.get(asset, (2.0,))[0]
    g = anti_tile_grain(b, asset, co, size, 0.9)
    blade = noise(b, mapping(b, co, scale=(1, 1, 1)), 160, 2)
    col = ramp(b, noise(b, co, 0.35, 4), [(0.3, (0.035, 0.075, 0.016)), (0.5, (0.05, 0.11, 0.022)),
                                         (0.7, (0.075, 0.13, 0.03))])
    col = scale_col(b, col, remap(b, blade, 0.3, 0.7, 0.7, 1.2))
    if g is not None:
        col = scale_col(b, col, g)
        nrm = anti_tile_normal(b, asset, co, size, 0.8)
    else:
        nrm = bump(b, blade, 0.5, 0.01)
    return principled(b, col, 0.9, normal=nrm, spec=0.15)


m_hedge = greenery((0.022, 0.06, 0.013), (0.06, 0.14, 0.03), 60, 0.8, c3=(0.12, 0.2, 0.04))
m_leaves = greenery((0.03, 0.085, 0.018), (0.09, 0.18, 0.035), 25, 0.7, c3=(0.15, 0.22, 0.05))


def m_bark(b):
    co = obj(b)
    asset = tex_id("bark")
    t = tex(b, asset, "diff", mapping(b, co, scale=(1, 1, 1)), box=True)
    if t is None:
        return plain((0.12, 0.09, 0.07), 0.9, 30, 0.4)(b)
    m = _MEAN.get(str(TEXDIR / asset / f"{asset}_diff_{RES}.jpg"), 0.25)
    bw = b.n("ShaderNodeRGBToBW")
    b.link(t.outputs["Color"], bw.inputs[0])
    g = mth(b, "DIVIDE", bw.outputs[0], m)
    return principled(b, scale_col(b, t.outputs["Color"], 0.8), 0.85, normal=bump(b, g, 0.8, 0.01), spec=0.3)


def m_planter_fluted_concrete(b):
    """precast concrete planter with vertical flutes (40 mm pitch); expects metre UVs with u around the pot"""
    co = uv(b)
    u, v, _ = sep(b, co)
    asset = tex_id("concrete")
    g = anti_tile_grain(b, asset, co, 2.0, 0.45)
    col = tinted(b, (0.32, 0.31, 0.29), g)
    fl = mth(b, "ABSOLUTE", mth(b, "SINE", mth(b, "MULTIPLY", u, 3.14159 / 0.04)))
    col = scale_col(b, col, remap(b, fl, 0, 1, 0.88, 1.0))
    nrm = anti_tile_normal(b, asset, co, 2.0, 0.5)
    return principled(b, col, 0.85, normal=bump(b, fl, 0.8, 0.01, normal=nrm), spec=0.4)


# ------------------------------------------------------------------ glass, metal, emissive
def _clear_glass(b, tint, edge_tint, rough=0.0, shadow_transparency=1.0):
    """architectural glass (IOR 1.52): faint green at grazing angles; transparent to shadow rays so sun enters"""
    lw = b.n("ShaderNodeLayerWeight", Blend=0.5)
    edge = mth(b, "POWER", lw.outputs["Facing"], 2.0)
    col = mix(b, edge, tint, edge_tint)
    g = b.n("ShaderNodeBsdfPrincipled", Roughness=rough, IOR=1.52)
    b.link(col, g.inputs["Base Color"])
    b.set(g, "Transmission Weight", 1.0)
    t = b.n("ShaderNodeBsdfTransparent")
    b.link(col, t.inputs["Color"])
    lp = b.n("ShaderNodeLightPath")
    fac = lp.outputs["Is Shadow Ray"] if shadow_transparency >= 1 else \
        mth(b, "MULTIPLY", lp.outputs["Is Shadow Ray"], shadow_transparency)
    return mix_shader(b, fac, g.outputs["BSDF"], t.outputs["BSDF"])


def m_glass(b):
    return _clear_glass(b, (0.97, 0.99, 0.98), (0.70, 0.86, 0.80))


def m_glass_shower(b):
    return _clear_glass(b, (0.98, 0.99, 0.985), (0.80, 0.90, 0.86))


def m_glass_frosted(b):
    """acid-etched glass: light passes, view does not"""
    return _clear_glass(b, (0.92, 0.94, 0.93), (0.80, 0.88, 0.85), rough=0.35, shadow_transparency=0.7)


def m_mirror(b):
    return principled(b, (0.90, 0.90, 0.88), 0.0, 1.0)


def _metal(color, rough, aniso=0.0, streak=0.0):
    """metal; streak > 0 adds vertical brushing lines (along object z: lift doors, fittings)"""
    def f(b):
        rr = rough
        nrm = None
        if streak:
            co = mapping(b, obj(b), scale=(600.0, 600.0, 4.0))
            s = noise(b, co, 1.0, 3)
            rr = remap(b, s, 0.3, 0.7, rough * 0.75, rough * 1.3)
            nrm = bump(b, s, streak, 0.0005)
        p = principled(b, color, rr, 1.0, nrm)
        if aniso:
            b.set(p.node, "Anisotropic", aniso)
        return p
    return f


m_brushed_brass = _metal((0.86, 0.63, 0.32), 0.28, 0.5, 0.08)
m_steel_brushed = _metal((0.56, 0.56, 0.56), 0.26, 0.6, 0.1)
m_chrome = _metal((0.62, 0.63, 0.64), 0.04)


def m_black_metal(b):
    """black powder-coated metal: satin, fine orange-peel"""
    return principled(b, (0.018, 0.018, 0.019), 0.45, normal=bump(b, noise(b, obj(b), 500, 2), 0.04, 0.001))


def m_led_warm(b):
    """warm-white LED strip / cove light, about 3000 K"""
    bb = b.n("ShaderNodeBlackbody", Temperature=3000.0)
    e = b.n("ShaderNodeEmission", Strength=14.0)  # tuned with the 9-15 mm cove strips in arch_details.py
    b.link(bb.outputs[0], e.inputs["Color"])
    return e.outputs[0]


def m_lamp_glow(b):
    bb = b.n("ShaderNodeBlackbody", Temperature=2700.0)
    e = b.n("ShaderNodeEmission", Strength=6.0)
    b.link(bb.outputs[0], e.inputs["Color"])
    return e.outputs[0]


# ------------------------------------------------------------------ furniture and soft furnishing
m_fabric_linen = fabric((0.58, 0.54, 0.48))                     # bedding, warm white linen
m_fabric_oat = fabric((0.30, 0.23, 0.155))                      # living sectional (brochure: oatmeal/taupe)
m_fabric_taupe = fabric((0.15, 0.11, 0.08))                     # headboards, bed base
m_fabric_cocoa = fabric((0.075, 0.035, 0.019), sheen=0.3)       # first-floor curved sofa (brochure: cocoa)
m_fabric_sage = fabric((0.14, 0.16, 0.11))                      # accent cushions
m_fabric_grey = fabric((0.19, 0.19, 0.18))                      # second-floor sofa
m_fabric_outdoor = fabric((0.74, 0.72, 0.68), rough=0.95, sheen=0.3)
m_fabric_boucle = fabric((0.62, 0.59, 0.53), rough=1.0, sheen=0.35, key="fabric_boucle", contrast=0.6,
                         strength=0.35)
m_fabric_velvet_rust = fabric((0.22, 0.055, 0.022), rough=0.75, sheen=0.9, key="fabric_velvet_rust",
                              contrast=0.25, strength=0.05, sheen_tint=(1.0, 0.55, 0.4))
m_towel_white = fabric((0.72, 0.71, 0.68), rough=1.0, sheen=0.5, key="towel_white", contrast=0.8, strength=0.8)


def _leather(color, rough):
    def f(b):
        co = obj(b)
        asset = tex_id("leather")
        size = TEX_INFO.get(asset, (0.3,))[0]
        tv = mapping(b, co, scale=(1 / size, 1 / size, 1 / size))
        g = grain_of(b, asset, tv, 1.0, box=True)
        col = ramp(b, noise(b, co, 3.0, 3), [(0.3, tuple(x * 0.8 for x in color)), (0.7, color)])
        crease = noise(b, co, 18.0, 4, distortion=0.5)  # soft creases and wear
        col = scale_col(b, col, remap(b, crease, 0.3, 0.7, 0.9, 1.06))
        if g is not None:
            col = scale_col(b, col, mth(b, "POWER", g, 0.5))
            nrm = bump(b, g, 0.6, 0.001)
            nrm = bump(b, crease, 0.2, 0.004, normal=nrm)
            rr = either(rough_of(b, asset, tv, rough * 0.8, rough * 1.2, box=True), lambda: rough)
        else:
            nrm = bump(b, noise(b, co, 600, 3), 0.1, 0.0008)
            rr = rough
        p = principled(b, col, rr, normal=nrm, spec=0.5)
        b.set(p.node, "Sheen Weight", 0.1)
        return p
    return f


m_leather_tan = _leather((0.30, 0.13, 0.05), 0.42)
m_leather_black = _leather((0.012, 0.011, 0.010), 0.35)


def _rug(base, dark, light, pile=0.5):
    def f(b):
        co = obj(b)
        w = noise(b, co, 0.9, 3, out="Color")
        q = vm(b, "ADD", co, vm(b, "SCALE", vm(b, "SUBTRACT", w, (0.5, 0.5, 0.5)), scale=0.8))
        cloud = noise(b, q, 1.1, 6, 0.6)
        col = ramp(b, cloud, [(0.35, dark), (0.5, base), (0.62, base), (0.72, light)])
        lines = _veins(b, q, 0.8, 0.012, 3, warp=0.5)  # abstract light swirl lines (brochure rugs)
        col = mix(b, mth(b, "MULTIPLY", lines, 0.4), col, light)
        asset = tex_id("fabric_boucle")
        size = TEX_INFO.get(asset, (0.33,))[0] * 0.5
        g = grain_of(b, asset, mapping(b, co, scale=(1 / size,) * 3), 0.5, box=True)
        if g is not None:
            col = scale_col(b, col, g)
            nrm = bump(b, g, pile, 0.003)
        else:
            nrm = bump(b, noise(b, co, 400, 4), pile, 0.004)
        p = principled(b, col, 1.0, normal=nrm, spec=0.2)
        b.set(p.node, "Sheen Weight", 0.8)
        b.set(p.node, "Sheen Roughness", 0.5)
        return p
    return f


m_rug_wool = _rug((0.36, 0.35, 0.33), (0.22, 0.215, 0.205), (0.52, 0.51, 0.49))
m_rug_charcoal = _rug((0.09, 0.09, 0.088), (0.055, 0.055, 0.054), (0.16, 0.155, 0.15))


def m_curtain_sheer(b):
    """white voile: thin, light passes (and casts soft shadows), slightly translucent, faint weave"""
    co = obj(b)
    weave = noise(b, mapping(b, co, scale=(1, 1, 30)), 400, 1)
    dens = remap(b, noise(b, mapping(b, co, scale=(6, 6, 0.3)), 2.0, 2), 0.3, 0.7, 0.4, 0.55)  # weave density
    tr = b.n("ShaderNodeBsdfTranslucent")
    b.set(tr, "Color", (0.92, 0.91, 0.88, 1))
    df = b.n("ShaderNodeBsdfDiffuse")
    b.set(df, "Color", (0.86, 0.85, 0.82, 1))
    b.link(bump(b, weave, 0.05, 0.0005), df.inputs["Normal"])
    t = b.n("ShaderNodeBsdfTransparent")
    m1 = mix_shader(b, 0.5, df.outputs[0], tr.outputs[0])
    return mix_shader(b, mth(b, "SUBTRACT", 1.0, dens), m1, t.outputs[0])


m_lacquer_white = plain((0.75, 0.74, 0.71), 0.28, coat=0.2)
m_lacquer_greige = plain((0.33, 0.29, 0.245), 0.32, coat=0.15)
m_matte_black = plain((0.02, 0.02, 0.02), 0.5)
m_black_glass = plain((0.005, 0.005, 0.006), 0.03, coat=1.0)
m_ceramic_white = plain((0.80, 0.80, 0.78), 0.05)


def m_paper_book(b):
    """book block edge: off-white pages, fine lines across the thickness"""
    co = obj(b)
    wv = b.n("ShaderNodeTexWave", Scale=900.0, Distortion=2.0, Detail=1.0)
    wv.bands_direction = "Z"
    b.link(co, wv.inputs["Vector"])
    col = ramp(b, wv.outputs[1], [(0.0, (0.48, 0.45, 0.38)), (0.5, (0.70, 0.67, 0.58))])
    return principled(b, col, 0.8, normal=bump(b, wv.outputs[1], 0.1, 0.0003), spec=0.3)


def _canvas_art(bg, palette):
    """abstract painted canvas: soft background wash, a few big flat colour shapes, canvas weave"""
    def f(b):
        co = uv(b)
        wash = noise(b, co, 1.2, 3)
        col = scale_col(b, bg, remap(b, wash, 0.3, 0.7, 0.93, 1.04))
        p = vm(b, "ADD", co, vm(b, "SCALE", noise(b, co, 1.5, 2, out="Color"), scale=0.25))
        for i, (sc, thr, pal) in enumerate(((1.4, 0.55, palette[:2]), (2.6, 0.72, palette[2:]))):
            vo = b.n("ShaderNodeTexVoronoi", Scale=sc)
            b.link(mapping(b, p, loc=(i * 3.7, i * 1.3, 0)), vo.inputs["Vector"])
            r, g, _ = sepc(b, vo.outputs["Color"])
            shape = mth(b, "MULTIPLY", mth(b, "GREATER_THAN", r, thr),
                        remap(b, vo.outputs["Distance"], 0.34, 0.3, 0, 1))
            col = mix(b, shape, col, mix(b, mth(b, "GREATER_THAN", g, 0.5), pal[0], pal[1]))
        asset = tex_id("fabric_weave")
        g = grain_of(b, asset, mapping(b, co, scale=(1 / 0.27,) * 3), 0.3)
        if g is not None:
            col = scale_col(b, col, g)
            nrm = bump(b, g, 0.15, 0.0005)
        else:
            nrm = bump(b, noise(b, co, 800, 2), 0.05, 0.0005)
        return principled(b, col, 0.75, normal=nrm, spec=0.35)
    return f


m_canvas_art_warm = _canvas_art((0.70, 0.66, 0.58), [(0.45, 0.30, 0.09), (0.30, 0.07, 0.03),
                                                     (0.015, 0.02, 0.05), (0.55, 0.45, 0.33)])
m_canvas_art_cool = _canvas_art((0.66, 0.66, 0.64), [(0.10, 0.14, 0.20), (0.32, 0.36, 0.38),
                                                     (0.02, 0.02, 0.025), (0.50, 0.40, 0.30)])


# ------------------------------------------------------------------ public API
def get(name):
    """material by catalogue name (created on first use)"""
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    fn = globals().get("m_" + name)
    if fn is None:
        raise KeyError(f"unknown material '{name}' (see tools/blender/materials.py)")
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    nt = mat.node_tree
    for nd in list(nt.nodes):
        nt.nodes.remove(nd)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    sock = fn(NB(nt))
    nt.links.new(sock, out.inputs["Surface"])
    mat.use_fake_user = False
    if name.startswith(("glass", "curtain")):
        try:  # Cycles: thin surfaces, let shadows through
            mat.cycles.use_transparent_shadow = True
        except Exception:
            pass
    return mat


def register(name, fn):
    """let other modules (furnish.py, arch_details.py, ...) add a material: fn(b) -> shader socket"""
    globals()["m_" + name] = fn


def catalogue():
    return sorted(k[2:] for k in globals() if k.startswith("m_"))
