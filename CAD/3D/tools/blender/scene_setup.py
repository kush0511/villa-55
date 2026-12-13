"""
Shared scene setup: link the architecture, daylight from design.json, render settings, and
camera helpers. Used by setup_interior.py (once) and render.py (every render).
"""
import bpy
import json
import math
import pathlib
import sys
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent
ROOT3D = HERE.parent.parent
sys.path.insert(0, str(HERE / ("_pylib" if sys.platform == "win32" else "_pylib_" + sys.platform)))
ARCH = ROOT3D / "architecture.blend"
DESIGN = lambda: json.loads((ROOT3D / "source" / "design.json").read_text())  # noqa: E731


# --------------------------------------------------------------------------- library
def link_architecture(scene):
    """link (not append) the Architecture collection, so rebuilds show up automatically"""
    if "Architecture" in bpy.data.collections and bpy.data.collections["Architecture"].library:
        coll = bpy.data.collections["Architecture"]
    else:
        rel = bpy.path.relpath(str(ARCH)) if bpy.data.filepath else str(ARCH)
        with bpy.data.libraries.load(str(ARCH), link=True, relative=True) as (src, dst):
            dst.collections = ["Architecture"]
        coll = dst.collections[0]
    if coll.name not in scene.collection.children:
        scene.collection.children.link(coll)
    return coll


# --------------------------------------------------------------------------- sun
def solar_position(lat, lon, when, tz=5.5):
    """NOAA approximation: returns (azimuth from north clockwise, elevation) in degrees"""
    doy = when.timetuple().tm_yday
    hour = when.hour + when.minute / 60
    g = 2 * math.pi / 365 * (doy - 1 + (hour - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    tst = hour * 60 + eqt + 4 * lon - 60 * tz
    ha = math.radians(tst / 4 - 180)
    la = math.radians(lat)
    cz = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)
    zen = math.acos(max(-1, min(1, cz)))
    az = math.degrees(math.atan2(math.sin(ha), math.cos(ha) * math.sin(la) - math.tan(decl) * math.cos(la))) + 180
    return az % 360, 90 - math.degrees(zen)


def daylight(scene, time_override=None):
    s = DESIGN()["sun"]
    t = time_override or s["time"]
    when = datetime.fromisoformat(f"{s['date']}T{t}")
    az, el = solar_position(s["latitude"], s["longitude"], when)
    # plan +y is the top of the sheet; north_angle rotates true north clockwise from it
    az_plan = math.radians(az - s.get("north_angle_deg", 0))
    world = bpy.data.worlds.get("Daylight") or bpy.data.worlds.new("Daylight")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    sky = nt.nodes.new("ShaderNodeTexSky")
    types = [e.identifier for e in sky.bl_rna.properties["sky_type"].enum_items]
    for want in ("NISHITA", "MULTIPLE_SCATTERING", "SINGLE_SCATTERING", "HOSEK_WILKIE"):
        if want in types:
            sky.sky_type = want
            break
    for attr, val in (("sun_disc", False), ("sun_elevation", math.radians(max(el, 1))),
                      ("sun_rotation", math.pi / 2 - az_plan + math.pi), ("altitude", 900.0),
                      ("air_density", 1.0), ("dust_density", 1.5)):
        if hasattr(sky, attr):
            try:
                setattr(sky, attr, val)
            except Exception:
                pass
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.25
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    # a sun lamp for crisp shadows (the sky gives the ambient light)
    lamp = bpy.data.objects.get("Sun (design.json)")
    if lamp is None:
        lamp = bpy.data.objects.new("Sun (design.json)", bpy.data.lights.new("Sun (design.json)", "SUN"))
        scene.collection.objects.link(lamp)
    lamp.data.energy = 4.5 if el > 5 else 0.5
    lamp.data.angle = math.radians(0.6)
    lamp.data.color = (1.0, 0.96, 0.9)
    # light travels from the sun towards the ground: direction = -(sun vector)
    sx, sy = math.sin(az_plan), math.cos(az_plan)
    lamp.rotation_euler = (math.radians(90 - el), 0, math.atan2(sx, -sy) + math.pi)
    lamp.rotation_mode = "XYZ"
    from mathutils import Vector
    d = Vector((-sx * math.cos(math.radians(el)), -sy * math.cos(math.radians(el)), -math.sin(math.radians(el))))
    lamp.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return az, el


# --------------------------------------------------------------------------- render settings
def render_settings(scene, quality="final"):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    scene.cycles.device = "CPU"
    # first GPU backend this machine has: Metal (Mac), OptiX/CUDA (NVIDIA), HIP (AMD), oneAPI (Intel Arc)
    for backend in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
        except Exception:
            continue
        gpus = [d for d in prefs.devices if d.type == backend]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == backend
            scene.cycles.device = "GPU"
            print("Cycles device:", backend, ", ".join(d.name for d in gpus))
            break
    c = scene.cycles
    c.samples = {"preview": 24, "draft": 48, "final": 256, "pano": 192}[quality]
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.02
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces = 12, 5, 4, 12
    c.caustics_reflective = c.caustics_refractive = False
    c.blur_glossy = 1.0
    try:
        c.use_light_tree = True
    except Exception:
        pass
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Base Contrast"
    except Exception:
        pass
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 92
    scene.render.film_transparent = False


# --------------------------------------------------------------------------- cameras
def camera(scene, name, loc, target, lens=24.0, coll=None, pano=False):
    cam = bpy.data.objects.get(name)
    if cam is None:
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        (coll or scene.collection).objects.link(cam)
    cam.location = loc
    from mathutils import Vector
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cd = cam.data
    cd.lens = lens
    cd.clip_start = 0.05
    cd.sensor_width = 36
    if pano:
        cd.type = "PANO"
        try:
            cd.panorama_type = "EQUIRECTANGULAR"
        except Exception:
            cd.cycles.panorama_type = "EQUIRECTANGULAR"
        cam.rotation_euler = (math.radians(90), 0, 0)  # image centre looks north (+y)
    else:
        cd.type = "PERSP"
        cd.shift_y = 0.0
    return cam
