"""
Shared scene setup: link the architecture, daylight from design.json, render settings, and
camera helpers. Used by setup_interior.py (once), furnish.py (cameras) and render.py (every render).

Daylight: a Poly Haven "pure sky" HDRI (assets/hdri, CC0) gives the sky dome. Its own sun is cut out
of the image and replaced by a sun lamp placed from design.json (date, time, latitude, north angle),
and the sky is rotated so its bright side matches the lamp. The lamp gives crisp, clean sun patches
that sample well through windows; the HDRI gives a natural, uneven sky and cloud reflections.
If the HDRI files are missing (assets not downloaded) a Nishita sky texture is used instead.
Override the sky with the environment variable VILLA_HDRI=<poly haven name>.
"""
import bpy
import json
import math
import os
import pathlib
import sys
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent
ROOT3D = HERE.parent.parent
sys.path.insert(0, str(HERE / ("_pylib" if sys.platform == "win32" else "_pylib_" + sys.platform)))
ARCH = ROOT3D / "architecture.blend"
HDRI_DIR = ROOT3D / "assets" / "hdri"
DESIGN = lambda: json.loads((ROOT3D / "source" / "design.json").read_text())  # noqa: E731

# ---- daylight tuning (one place) -----------------------------------------------------------------
DAY_SKIES = ("kloofendal_48d_partly_cloudy_puresky", "syferfontein_18d_clear_puresky",
             "kloofendal_38d_partly_cloudy_puresky", "rustig_koppie_puresky")
DUSK_SKIES = ("qwantani_dusk_2_puresky",)
# Light scale: the sun lamp is SUN_IRRADIANCE W/m2 (= full tropical sun, ~100 000 lux, so 1 W/m2 is
# ~800 lux). The fittings in Interior details (cove area lights 6 W/m, 7-12 W spots, LED strips with
# emission 14) and the furniture lamps are judged against it: by day they add about a third of the
# light in a room (warm accents) and daylight dominates, as in the brochure renders. render.py
# meters each interior shot; exteriors use the fixed exposure in LOOKS (it follows this value).
SUN_IRRADIANCE = 120.0  # sun lamp strength (W/m2, direct normal) in full daylight
SUN_TO_SKY = 4.0       # sun (direct normal) : sky (on a horizontal plane). Clear day ~5-8, hazy ~3
SUN_ANGLE_DEG = 1.2    # apparent sun size: 0.53 is the real sun; a little larger softens shadow edges
SKY_HAZE = 0.6           # 0 = the sky photo as is; 1 = much paler, hazier sky as seen by the camera (not the light)
DUSK_SKY_IRRADIANCE = 0.03  # horizontal sky irradiance in the blue hour (W/m2 on the same scale)


# --------------------------------------------------------------------------- library
def link_architecture(scene):
    """link (not append) the Architecture collection, so rebuilds show up automatically"""
    if "Architecture" in bpy.data.collections and bpy.data.collections["Architecture"].library:
        coll = bpy.data.collections["Architecture"]
    else:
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


def _hdri_file(names):
    want = os.environ.get("VILLA_HDRI")
    for n in ((want,) if want else ()) + tuple(names):
        hits = sorted(HDRI_DIR.glob(f"{n}_*.hdr")) + sorted(HDRI_DIR.glob(f"{n}_*.exr"))
        if hits:
            return hits[-1]
    return None


def analyse_hdri(img):
    """find the HDRI's sun and its sky brightness (equirectangular, Blender's convention).
    Returns dict: u (sun column 0..1), el (sun elevation, deg), cap (luminance above which a pixel is
    'sun'), sky (horizontal irradiance of the sky with the sun removed), sun (removed direct normal)."""
    import numpy as np
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)[:, :, :3]
    k = 4 if (w % 4 == 0 and h % 4 == 0) else 1
    a = a.reshape(h // k, k, w // k, k, 3).mean(axis=(1, 3))
    H, W = a.shape[:2]
    lum = a @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    el = ((np.arange(H) + 0.5) / H - 0.5) * math.pi          # pixel row 0 is the bottom of the image
    dom = (2 * math.pi / W) * (math.pi / H) * np.cos(el)       # solid angle of one pixel per row
    iy, ix = np.unravel_index(int(np.argmax(lum)), lum.shape)
    up = el > 0
    cap = float(np.percentile(lum[up], 99.0)) * 1.5
    sky = float((np.minimum(lum, cap) * (np.sin(np.maximum(el, 0)) * dom)[:, None]).sum())
    sun = float((np.maximum(lum - cap, 0) * dom[:, None]).sum())
    return {"u": (ix + 0.5) / W, "el": math.degrees(el[iy]), "cap": cap, "sky": sky, "sun": sun}


def sun_temperature(el):
    """colour temperature of direct sunlight by elevation (K): warm near the horizon"""
    return 2600 + 3200 * min(1.0, max(0.0, (el - 1) / 35)) ** 0.7


def _nishita(nt, el, az_plan):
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
    return sky.outputs["Color"], (0.055 * SUN_IRRADIANCE if el > 3 else 0.02)


def daylight(scene, time_override=None, sky=None):
    """sky + sun from design.json. time_override 'HH:MM'. sky: 'day' | 'dusk' | None (by sun height).
    Returns (azimuth, elevation) of the sun in degrees."""
    s = DESIGN()["sun"]
    t = (time_override or s["time"]).replace(" ", "T")
    when = datetime.fromisoformat(t if "T" in t else f"{s['date']}T{t}")  # "HH:MM" or "YYYY-MM-DDTHH:MM"
    az, el = solar_position(s["latitude"], s["longitude"], when)
    # plan +y is the top of the sheet; true north lies north_angle clockwise from it, so a direction at
    # azimuth az lies (az + north_angle) clockwise from +y
    az_plan = math.radians(az + s.get("north_angle_deg", 0))
    mode = sky or ("day" if el > 4 else "dusk")
    world = bpy.data.worlds.get("Daylight") or bpy.data.worlds.new("Daylight")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    # sun lamp: light travels from the sun towards the ground
    lamp = bpy.data.objects.get("Sun (design.json)")
    if lamp is None:
        lamp = bpy.data.objects.new("Sun (design.json)", bpy.data.lights.new("Sun (design.json)", "SUN"))
        scene.collection.objects.link(lamp)
    from mathutils import Vector
    sx, sy = math.sin(az_plan), math.cos(az_plan)
    ce, se = math.cos(math.radians(el)), math.sin(math.radians(el))
    lamp.rotation_mode = "XYZ"
    lamp.rotation_euler = Vector((-sx * ce, -sy * ce, -se)).to_track_quat("-Z", "Y").to_euler()
    ld = lamp.data
    ld.angle = math.radians(SUN_ANGLE_DEG)
    ld.color = (1.0, 1.0, 1.0)
    if hasattr(ld, "use_temperature"):
        ld.use_temperature, ld.temperature = True, sun_temperature(el)
    else:
        ld.color = (1.0, 0.93, 0.84) if el > 20 else (1.0, 0.82, 0.62)
    # sun fades in over the first degrees above the horizon (and is gone at dusk)
    fade = min(1.0, max(0.0, (el - 1.0) / 8.0))
    ld.energy = SUN_IRRADIANCE * fade
    lamp.hide_render = ld.energy <= 0.0
    try:
        ld.cycles.max_bounces = 1024
    except Exception:
        pass

    f = _hdri_file(DAY_SKIES if mode == "day" else DUSK_SKIES)
    if f is None:
        col, strength = _nishita(nt, el, az_plan)
        nt.links.new(col, bg.inputs["Color"])
        bg.inputs["Strength"].default_value = strength
        world["sky"] = "nishita"
        return az, el
    img = bpy.data.images.load(str(f), check_existing=True)
    info = analyse_hdri(img)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = img
    env.interpolation = "Cubic" if mode == "day" else "Linear"
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    # rotate the sky so its sun lies at the lamp's azimuth. Cycles' equirectangular lookup:
    # u = 0.5 - atan2(y, x) / 2pi; the mapping node rotates the lookup direction by r about z.
    theta_hdri = (0.5 - info["u"]) * 2 * math.pi
    theta_sun = math.pi / 2 - az_plan
    mp.inputs["Rotation"].default_value = (0.0, 0.0, theta_hdri - theta_sun)
    # cut the HDRI's own sun out (the lamp replaces it)
    cut = nt.nodes.new("ShaderNodeVectorMath")
    cut.operation = "MINIMUM"
    cut.inputs[1].default_value = (info["cap"],) * 3
    nt.links.new(env.outputs["Color"], cut.inputs[0])
    # normalise the sky: day = sun / SUN_TO_SKY on a horizontal plane; dusk = a fixed dim blue hour
    target = SUN_IRRADIANCE / SUN_TO_SKY if mode == "day" else DUSK_SKY_IRRADIANCE
    if mode == "day" and el < 12:   # late afternoon: the sky darkens with the sun
        target *= 0.45 + 0.55 * max(0.0, el - 4) / 8
    k = target / max(info["sky"], 1e-4)
    bg.inputs["Strength"].default_value = k
    # below the horizon a "pure sky" HDRI is a blurred mirror of the clouds; put distant, sunlit
    # countryside there instead (albedo ~0.2, slightly green), fading into the horizon haze
    e_ground = SUN_IRRADIANCE * fade * max(0.0, se) + target
    gl = 0.2 * e_ground / math.pi / k
    gcol = nt.nodes.new("ShaderNodeRGB")
    gcol.outputs[0].default_value = (gl * 0.85, gl * 0.95, gl * 0.75, 1.0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.interpolation_type = "SMOOTHSTEP"
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = -0.25, 0.0
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(mr.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(cut.outputs["Vector"], mix.inputs["A"])
    nt.links.new(gcol.outputs[0], mix.inputs["B"])
    sky_col = mix.outputs["Result"]
    if mode == "day" and SKY_HAZE > 0:
        # what the camera sees directly (not the light): a clear sky photo looks deep navy away from the sun;
        # Bengaluru's sky (and the brochure's) is paler. Desaturate/brighten camera rays only.
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 1.0 - 0.6 * SKY_HAZE
        hsv.inputs["Value"].default_value = 1.0 + 0.9 * SKY_HAZE
        nt.links.new(sky_col, hsv.inputs["Color"])
        lp = nt.nodes.new("ShaderNodeLightPath")
        cm = nt.nodes.new("ShaderNodeMix")
        cm.data_type = "RGBA"
        nt.links.new(lp.outputs["Is Camera Ray"], cm.inputs["Factor"])
        nt.links.new(sky_col, cm.inputs["A"])
        nt.links.new(hsv.outputs["Color"], cm.inputs["B"])
        sky_col = cm.outputs["Result"]
    nt.links.new(sky_col, bg.inputs["Color"])
    world["sky"] = f.stem
    print(f"sky: {f.name} (HDRI sun at {info['el']:.0f} deg, rotated to azimuth {az:.0f}), "
          f"sun lamp {ld.energy:.2f} W/m2 at {el:.1f} deg")
    return az, el


# --------------------------------------------------------------------------- render settings
QUALITY = {
    #           samples  noise   min  max-bounces diffuse glossy transmission
    "preview": (24,      0.06,   0,   8,          3,      3,     8),
    "draft":   (64,      0.04,   16,  12,         4,      4,     12),
    "final":   (512,     0.012,  64,  16,         6,      6,     16),
    "pano":    (384,     0.015,  64,  16,         6,      6,     16),
}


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
    spp, noise, smin, mb, db, gb, tb = QUALITY.get(quality, QUALITY["draft"])
    c.samples = spp
    c.use_adaptive_sampling = True
    c.adaptive_threshold = noise
    c.adaptive_min_samples = smin
    c.time_limit = 0
    # denoise with albedo + normal guides, so texture detail and edges survive
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    for attr, val in (("denoising_input_passes", "RGB_ALBEDO_NORMAL"), ("denoising_prefilter", "ACCURATE"),
                      ("denoising_quality", "HIGH" if quality in ("final", "pano") else "BALANCED"),
                      ("denoising_use_gpu", False)):  # CPU OIDN: never fails on a busy GPU
        try:
            setattr(c, attr, val)
        except Exception:
            pass
    # light paths: enough diffuse bounces for daylight to fill rooms; enough transmission for
    # double glazing + sheers; transparent for leaves/alpha cards
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces = mb, db, gb, tb
    c.transparent_max_bounces = 16
    c.volume_bounces = 0
    c.caustics_reflective = c.caustics_refractive = False
    c.blur_glossy = 1.0
    c.sample_clamp_direct = 0.0
    c.sample_clamp_indirect = 8.0      # kills fireflies from sun bouncing off glossy surfaces
    try:
        c.use_light_tree = True        # many small lamps (furniture, downlights, coves) sample well
    except Exception:
        pass
    # memory (the landscape has ~370k plant instances; 24 GB is shared with the system): tiles,
    # textures capped at 2k for big frames, and no persistent data for final/pano. Quick
    # qualities keep the scene in memory between the meter pass and the render (faster).
    big = quality in ("final", "pano")
    c.use_auto_tile, c.tile_size = True, 1024
    c.texture_limit_render = "2048" if big else "OFF"
    scene.render.use_persistent_data = not big
    scene.render.film_transparent = False
    scene.render.filter_size = 1.2 if quality in ("final", "pano") else 1.5
    look(scene, "exterior")
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 92


# per category: AgX look, exposure (EV), white balance (K: the light that should look white).
# Interiors and panoramas are metered per shot in render.py; their exposure here is a start value.
LOOKS = {
    "exterior": ("AgX - Medium High Contrast", math.log2(12.0 / SUN_IRRADIANCE) - 1.7, 6000),
    "dusk":     ("AgX - Medium High Contrast", 4.5, 5600),
    "interior": ("AgX - Base Contrast", 0.0, 5600),
    "pano":     ("AgX - Base Contrast", 0.0, 5600),
}


def look(scene, category):
    lk, ev, kelvin = LOOKS[category]
    vs = scene.view_settings
    vs.view_transform = "AgX"
    for name in (lk, "AgX - Base Contrast", "None"):
        try:
            vs.look = name
            break
        except Exception:
            continue
    vs.exposure, vs.gamma = ev, 1.0
    try:
        vs.use_curve_mapping = False
        vs.use_white_balance = True
        vs.white_balance_temperature, vs.white_balance_tint = kelvin, 0.0
    except Exception:
        pass
    return vs


# --------------------------------------------------------------------------- cameras
LEVEL_LIMIT_DEG = 20.0   # cameras tilted less than this are levelled (two-point perspective)


def level_camera(cam, fwd=None):
    """architectural photographer's camera: verticals stay vertical. A tilted camera is turned level
    and its lens shifted so the same point stays at the same place in the frame (a tilt-shift lens).
    Steep views (aerials) keep their tilt; so does a camera with the custom property keep_tilt.
    Safe to call repeatedly (a level camera is left as it is)."""
    if cam.type != "CAMERA" or cam.data.type != "PERSP" or cam.get("keep_tilt"):
        return cam
    from mathutils import Euler, Vector
    mw = cam.matrix_world.copy()
    if fwd is None:
        fwd = mw.to_quaternion() @ Vector((0.0, 0.0, -1.0))
    fwd = Vector(fwd).normalized()
    alpha = math.asin(max(-1.0, min(1.0, fwd.z)))
    if abs(math.degrees(alpha)) > LEVEL_LIMIT_DEG or abs(alpha) < 1e-4:
        return cam
    yaw = math.atan2(fwd.y, fwd.x) - math.pi / 2
    if cam.parent is not None:
        cam.parent = None
        cam.location = mw.translation
    cam.rotation_mode = "XYZ"
    cam.rotation_euler = Euler((math.pi / 2, 0.0, yaw), "XYZ")
    cd = cam.data
    cd.sensor_fit = "AUTO"
    # shift is in units of the larger frame side (the width for our 16:9 and 2:1 frames)
    cd.shift_y = cd.shift_y + cd.lens * math.tan(alpha) / cd.sensor_width
    return cam


def camera(scene, name, loc, target, lens=24.0, coll=None, pano=False):
    cam = bpy.data.objects.get(name)
    if cam is None:
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        (coll or scene.collection).objects.link(cam)
    cam.location = loc
    from mathutils import Vector
    d = Vector(target) - Vector(loc)
    cam.rotation_mode = "XYZ"
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cd = cam.data
    cd.lens = lens
    cd.clip_start = 0.05
    cd.sensor_width = 36
    cd.shift_x = cd.shift_y = 0.0
    if pano:
        cd.type = "PANO"
        try:
            cd.panorama_type = "EQUIRECTANGULAR"
        except Exception:
            cd.cycles.panorama_type = "EQUIRECTANGULAR"
        cam.rotation_euler = (math.radians(90), 0, 0)  # image centre looks north (+y)
    else:
        cd.type = "PERSP"
        cam["look_at"] = list(target)
        level_camera(cam, d)
    return cam
