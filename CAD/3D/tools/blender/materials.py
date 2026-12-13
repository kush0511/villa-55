"""
Material catalogue for the villa model (procedural, no external textures needed).

Every material reads UVs laid out in metres (1 UV unit = 1 m), so tile sizes are real.
Add a material: write a function `m_<name>(nt)` that builds the node tree and returns the
BSDF output socket, then refer to <name> from design.json.
"""
import bpy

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


def rgba(c, a=1.0):
    return (c[0], c[1], c[2], a)


def uv(b):
    return b.n("ShaderNodeTexCoord").outputs["UV"]


def mapping(b, vec, scale=(1, 1, 1), rot=(0, 0, 0)):
    m = b.n("ShaderNodeMapping", Scale=scale, Rotation=rot)
    b.link(vec, m.inputs["Vector"])
    return m.outputs["Vector"]


def ramp(b, fac, stops):
    r = b.n("ShaderNodeValToRGB")
    els = r.color_ramp.elements
    while len(els) < len(stops):
        els.new(0.5)
    for el, (pos, col) in zip(els, stops):
        el.position, el.color = pos, rgba(col)
    b.link(fac, r.inputs["Fac"])
    return r.outputs["Color"]


def noise(b, vec, scale, detail=4.0, rough=0.5):
    nz = b.n("ShaderNodeTexNoise", Scale=scale, Detail=detail, Roughness=rough)
    b.link(vec, nz.inputs["Vector"])
    return nz.outputs["Fac"]


def bump(b, height, strength, dist=0.01):
    bp = b.n("ShaderNodeBump", Strength=strength, Distance=dist)
    b.link(height, bp.inputs["Height"])
    return bp.outputs["Normal"]


def principled(b, color, rough, metal=0.0, normal=None, coat=0.0, spec=0.5):
    p = b.n("ShaderNodeBsdfPrincipled", Roughness=rough, Metallic=metal)
    b.set(p, "Base Color", color if isinstance(color, bpy.types.NodeSocket) else rgba(color))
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


# ------------------------------------------------------------------ materials
def plain(color, rough, bump_scale=0.0, bump_strength=0.0, metal=0.0, coat=0.0):
    def f(b):
        nrm = bump(b, noise(b, uv(b), bump_scale), bump_strength) if bump_strength else None
        return principled(b, color, rough, metal, nrm, coat)
    return f


m_render_white = plain((0.83, 0.82, 0.79), 0.85, 60, 0.12)
m_paint_warm_white = plain((0.86, 0.84, 0.80), 0.9)
m_ceiling_white = plain((0.9, 0.9, 0.88), 0.95)
m_concrete = plain((0.46, 0.45, 0.43), 0.9, 30, 0.2)
m_steel_white = plain((0.86, 0.86, 0.85), 0.35, metal=0.3)
m_aluminium_dark = plain((0.045, 0.045, 0.05), 0.35, metal=0.8)
m_soil = plain((0.09, 0.06, 0.04), 1.0, 40, 0.5)
m_asphalt = plain((0.06, 0.06, 0.065), 0.9, 200, 0.3)


def m_terracotta_fluted(b):
    co = uv(b)
    wave = b.n("ShaderNodeTexWave", Scale=25.0, Distortion=0.0, Detail=0.0)
    wave.wave_type, wave.bands_direction = "BANDS", "X"
    wave.wave_profile = "SIN"
    b.link(co, wave.inputs["Vector"])
    var = noise(b, mapping(b, co, scale=(1, 0.15, 1)), 6.0)
    col = ramp(b, var, [(0.2, (0.40, 0.14, 0.06)), (0.8, (0.46, 0.17, 0.075))])
    return principled(b, col, 0.55, 0.1, bump(b, wave.outputs["Fac"], 0.8, 0.02))


m_terracotta_smooth = plain((0.42, 0.14, 0.06), 0.45, 20, 0.05, metal=0.15)


def m_stone_charcoal(b):
    co = uv(b)
    col = ramp(b, noise(b, co, 12, 8), [(0.35, (0.05, 0.05, 0.055)), (0.65, (0.11, 0.11, 0.115))])
    return principled(b, col, 0.65, normal=bump(b, noise(b, co, 80), 0.15))


def m_marble_floor(b):
    co = uv(b)
    warp = b.n("ShaderNodeTexWave", Scale=1.3, Distortion=9.0, Detail=6.0, **{"Detail Scale": 2.0})
    b.link(co, warp.inputs["Vector"])
    veins = ramp(b, warp.outputs["Fac"], [(0.0, (0.68, 0.68, 0.69)), (0.04, (0.86, 0.85, 0.83)), (1.0, (0.9, 0.89, 0.87))])
    tile, fac = bricks(b, co, 1.2, 0.6, 0.0015, c1=(1, 1, 1), c2=(0.97, 0.97, 0.97), mc=(0.6, 0.6, 0.6), offset=0.0)
    m = b.n("ShaderNodeMix", _data_type="RGBA", _blend_type="MULTIPLY")
    m.inputs["Factor"].default_value = 1.0
    b.link(veins, m.inputs[6]); b.link(tile, m.inputs[7])
    return principled(b, m.outputs[2], 0.1, coat=0.3, normal=bump(b, fac, 0.3, 0.002))


def planks(w, h, c1, c2, rough, grain=(0.6, 0.6, 0.6)):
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


m_wood_laminate = planks(1.2, 0.19, (0.42, 0.28, 0.17), (0.5, 0.34, 0.21), 0.4)
m_deck_wood = planks(1.5, 0.14, (0.3, 0.18, 0.1), (0.36, 0.22, 0.12), 0.7)
m_teak = planks(2.4, 0.12, (0.3, 0.16, 0.07), (0.34, 0.18, 0.08), 0.35)
m_door_veneer = planks(2.4, 0.3, (0.55, 0.4, 0.27), (0.58, 0.42, 0.28), 0.4)


def tiles(w, h, c1, c2, grout, rough):
    def f(b):
        col, fac = bricks(b, uv(b), w, h, 0.002, c1=c1, c2=c2, mc=grout, offset=0.0)
        return principled(b, col, rough, normal=bump(b, fac, 0.3, 0.002))
    return f


m_tile_bath_floor = tiles(0.6, 0.6, (0.32, 0.32, 0.31), (0.34, 0.34, 0.33), (0.2, 0.2, 0.2), 0.45)
m_tile_bath_wall = tiles(0.6, 1.2, (0.74, 0.73, 0.71), (0.76, 0.75, 0.73), (0.6, 0.6, 0.6), 0.2)
m_paver_stone = tiles(0.3, 0.15, (0.42, 0.41, 0.39), (0.48, 0.47, 0.44), (0.25, 0.25, 0.24), 0.85)


def greenery(c1, c2, scale, strength):
    def f(b):
        co = b.n("ShaderNodeTexCoord").outputs["Object"]
        v = b.n("ShaderNodeTexVoronoi", Scale=scale)
        b.link(co, v.inputs["Vector"])
        col = ramp(b, noise(b, co, scale / 3, 6), [(0.3, c1), (0.75, c2)])
        p = b.n("ShaderNodeBsdfPrincipled", Roughness=0.75)
        b.link(col, p.inputs["Base Color"])
        b.link(bump(b, v.outputs["Distance"], strength, 0.05), p.inputs["Normal"])
        b.set(p, "Subsurface Weight", 0.15)
        return p.outputs["BSDF"]
    return f


m_hedge = greenery((0.025, 0.07, 0.015), (0.07, 0.16, 0.035), 45, 1.0)
m_leaves = greenery((0.03, 0.09, 0.02), (0.1, 0.2, 0.04), 25, 0.8)
m_lawn = greenery((0.04, 0.11, 0.02), (0.09, 0.19, 0.04), 300, 0.4)
m_bark = plain((0.12, 0.09, 0.07), 0.9, 30, 0.4)


def m_glass(b):
    """clear architectural glass; transparent to shadow rays so sunlight enters rooms"""
    g = b.n("ShaderNodeBsdfPrincipled", Roughness=0.0, IOR=1.45)
    b.set(g, "Base Color", (0.95, 0.98, 0.97, 1))
    b.set(g, "Transmission Weight", 1.0)
    t = b.n("ShaderNodeBsdfTransparent")
    lp = b.n("ShaderNodeLightPath")
    mx = b.n("ShaderNodeMixShader")
    b.link(lp.outputs["Is Shadow Ray"], mx.inputs[0])
    b.link(g.outputs["BSDF"], mx.inputs[1])
    b.link(t.outputs["BSDF"], mx.inputs[2])
    return mx.outputs["Shader"]


# ------------------------------------------------------------------ furniture and soft furnishing
# (used by furnish.py; procedural, so nothing to download)
def fabric(color, rough=0.9, sheen=0.25, weave=900.0, strength=0.12):
    """woven upholstery: fine weave bump, soft sheen, slight colour mottling (object coords, metres)"""
    def f(b):
        co = b.n("ShaderNodeTexCoord").outputs["Object"]
        mott = noise(b, co, 6.0, 3)
        col = ramp(b, mott, [(0.3, tuple(c * 0.9 for c in color)), (0.7, color)])
        p = principled(b, col, rough, normal=bump(b, noise(b, co, weave, 2), strength, 0.002))
        node = p.node
        b.set(node, "Sheen Weight", sheen)
        b.set(node, "Sheen Roughness", 0.5)
        return p
    return f


m_fabric_linen = fabric((0.62, 0.58, 0.52))           # bedding, warm white linen
m_fabric_oat = fabric((0.30, 0.25, 0.19))             # living sectional (brochure: oatmeal/taupe)
m_fabric_taupe = fabric((0.16, 0.12, 0.09))           # headboards, bed base
m_fabric_cocoa = fabric((0.07, 0.034, 0.018), sheen=0.3)  # first-floor curved sofa (brochure: cocoa brown)
m_fabric_sage = fabric((0.15, 0.17, 0.12))            # accent cushions
m_fabric_grey = fabric((0.20, 0.20, 0.19))            # second-floor sofa
m_fabric_outdoor = fabric((0.82, 0.80, 0.76), rough=0.95, sheen=0.3)


def m_rug_wool(b):
    co = b.n("ShaderNodeTexCoord").outputs["Object"]
    big = noise(b, mapping(b, co, scale=(1, 1, 1)), 1.2, 6)
    col = ramp(b, big, [(0.35, (0.36, 0.32, 0.27)), (0.5, (0.45, 0.41, 0.35)), (0.65, (0.32, 0.29, 0.25))])
    p = principled(b, col, 1.0, normal=bump(b, noise(b, co, 400, 4), 0.5, 0.004))
    b.set(p.node, "Sheen Weight", 1.0)
    return p


def m_rug_charcoal(b):
    co = b.n("ShaderNodeTexCoord").outputs["Object"]
    col = ramp(b, noise(b, co, 2.0, 6), [(0.4, (0.09, 0.09, 0.09)), (0.6, (0.16, 0.15, 0.14))])
    p = principled(b, col, 1.0, normal=bump(b, noise(b, co, 400, 4), 0.5, 0.004))
    b.set(p.node, "Sheen Weight", 1.0)
    return p


def m_curtain_sheer(b):
    """white voile: light passes (and casts soft shadows), slightly translucent"""
    tr = b.n("ShaderNodeBsdfTranslucent")
    b.set(tr, "Color", (0.95, 0.94, 0.91, 1))
    df = b.n("ShaderNodeBsdfDiffuse")
    b.set(df, "Color", (0.9, 0.89, 0.86, 1))
    t = b.n("ShaderNodeBsdfTransparent")
    m1 = b.n("ShaderNodeMixShader")
    m1.inputs[0].default_value = 0.45
    b.link(df.outputs[0], m1.inputs[1]); b.link(tr.outputs[0], m1.inputs[2])
    m2 = b.n("ShaderNodeMixShader")
    m2.inputs[0].default_value = 0.55
    b.link(m1.outputs[0], m2.inputs[1]); b.link(t.outputs[0], m2.inputs[2])
    return m2.outputs[0]


m_walnut = planks(2.4, 0.16, (0.065, 0.032, 0.016), (0.085, 0.043, 0.022), 0.38, grain=(0.55, 0.5, 0.45))
m_oak_light = planks(2.4, 0.18, (0.55, 0.40, 0.26), (0.60, 0.44, 0.29), 0.42)
m_lacquer_white = plain((0.80, 0.79, 0.76), 0.3, coat=0.2)
m_lacquer_greige = plain((0.36, 0.32, 0.27), 0.35, coat=0.15)
m_matte_black = plain((0.02, 0.02, 0.02), 0.5)
m_black_glass = plain((0.005, 0.005, 0.006), 0.05, coat=1.0)
m_ceramic_white = plain((0.85, 0.85, 0.84), 0.08, coat=0.8)
m_brushed_brass = plain((0.62, 0.45, 0.2), 0.3, metal=1.0)
m_chrome = plain((0.8, 0.8, 0.8), 0.08, metal=1.0)
m_mirror = plain((0.92, 0.92, 0.92), 0.0, metal=1.0)


def m_quartz_white(b):
    co = uv(b)
    col = ramp(b, noise(b, co, 90, 2), [(0.4, (0.80, 0.79, 0.76)), (0.6, (0.86, 0.85, 0.82))])
    return principled(b, col, 0.12, coat=0.4)


def m_travertine(b):
    co = uv(b)
    w = b.n("ShaderNodeTexWave", Scale=3.0, Distortion=3.0, Detail=4.0)
    w.bands_direction = "X"
    b.link(co, w.inputs["Vector"])
    col = ramp(b, w.outputs["Fac"], [(0.2, (0.62, 0.55, 0.45)), (0.8, (0.72, 0.66, 0.56))])
    return principled(b, col, 0.45, normal=bump(b, noise(b, co, 120, 3), 0.2, 0.002))


def m_lamp_glow(b):
    e = b.n("ShaderNodeEmission", Strength=6.0)
    b.set(e, "Color", (1.0, 0.82, 0.6, 1))
    return e.outputs[0]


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
    return mat


def register(name, fn):
    """let other modules (furnish.py, arch_details.py, ...) add a material: fn(b) -> shader socket"""
    globals()["m_" + name] = fn


def catalogue():
    return sorted(k[2:] for k in globals() if k.startswith("m_"))
