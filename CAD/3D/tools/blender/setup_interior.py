"""
Create interior.blend (run once; it refuses to overwrite your work).

    blender -b -P tools/blender/setup_interior.py            # create
    blender -b -P tools/blender/setup_interior.py -- --force # start over (loses furniture etc.)

interior.blend links the Architecture collection from architecture.blend. Rebuilding the
architecture changes what you see here, and your furniture, lights and cameras stay put.
"""
import bpy
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scene_setup as S  # noqa: E402

OUT = S.ROOT3D / "interior.blend"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if OUT.exists() and "--force" not in argv:
    sys.exit(f"{OUT} already exists (pass -- --force to recreate it)")

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = "Villa"
scene.unit_settings.system = "METRIC"
# save first so the library path is stored relative to this file
bpy.ops.wm.save_as_mainfile(filepath=str(OUT))
S.link_architecture(scene)

def coll(name, parent=None):
    c = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(c)
    return c

idc = coll("Interior design")
for n in ("Furniture", "Lighting", "Decor", "Curtains and soft furnishing"):
    coll(n, idc)
cams = coll("Cameras")
coll("Tour points")

W, D = 10.668, 13.716
S.camera(scene, "Exterior - street view", (W / 2 + 2.2, -8.0, 1.6), (W / 2 - 0.3, 3.0, 4.0), 18, cams)
S.camera(scene, "Exterior - aerial south-west", (-11.0, -13.0, 15.0), (W / 2, D / 2 - 1, 3.5), 28, cams)
S.camera(scene, "Exterior - aerial south-east", (W + 11.0, -13.0, 15.0), (W / 2, D / 2 - 1, 3.5), 28, cams)
S.camera(scene, "Exterior - rear north-east", (W + 9.0, D + 11.0, 9.0), (W / 2, D / 2, 4.0), 24, cams)
S.camera(scene, "Exterior - terrace", (8.6, 2.6, 6.47 + 1.6), (1.5, 4.2, 6.47 + 1.4), 18, cams)
scene.camera = bpy.data.objects["Exterior - street view"]
S.daylight(scene)
S.render_settings(scene, "draft")
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
bpy.ops.wm.save_as_mainfile(filepath=str(OUT), relative_remap=True)
print("CREATED", OUT)
