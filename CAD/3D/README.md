# Villa 55 – 3D model (Blender)

A Blender model of West Villa 55 (35' × 45'), built **from the developer's plans** (Option 1 for the
second floor), plus interior design on top, exterior renders and a 360° walkthrough.

Everything is driven from two plain-text files, so architecture changes are made in one place and
the whole model, renders and tour are regenerated.

## Folder

| Path | What it is | Edit it? |
|---|---|---|
| `source/house.json` | The architecture: walls, doors/windows, rooms, levels, stair, terrace. Metres, origin at the plot's south-west corner (street side, bottom-left of the drawing); x runs along the 35' side, y along the 45' side. | **Yes**, for layout changes |
| `source/design.json` | The look: facade finishes, which walls are terracotta, floor finish per room, planters, pergola, glass railings, trees, sun date/time. | **Yes**, for facade/finish changes |
| `source/furniture.json` | Furniture, rugs, curtains and the interior cameras, room by room (see "Furniture" below). | **Yes**, to move or swap furniture |
| `source/plans/*.png` | The drawings, used as an underlay inside Blender. | No |
| `architecture.blend` | Generated model. **Rebuilt from scratch each time: never edit it.** | No |
| `interior.blend` | **Your interior-design file.** It links the architecture in, so rebuilds show up here and your furniture, lights and cameras stay. | **Yes** – this is where ID happens |
| `renders/` | Stills: `exterior/`, `interiors/`, `views/` | – |
| `tour/index.html` | 360° walkthrough (open with `open_tour.bat`) | – |
| `tools/` | The scripts (see "How it works") | Only to change behaviour |
| `assets/` | Poly Haven CC0 models (furniture, plants, decor), downloaded by `tools/fetch_assets.py`; not in git (~1.3 GB) | – |

## Everyday use

Double-click, or run from a terminal in this folder. On a Mac use `./build.sh` with the same arguments
(it also installs shapely for Blender's Python and downloads the Poly Haven models the first time):

| Command | Does |
|---|---|
| `build.bat` | Rebuild the model and the furnishing from the JSON (about 5 s). |
| `build.bat exterior` | + exterior stills (draft, ~1 min) |
| `build.bat interiors` | + one still per room (draft, ~3 min) |
| `build.bat tour` | + 360° panoramas and the walkthrough page (draft, ~20 min) |
| `build.bat all final` | Everything at final quality. Slow (an hour or more): start it and leave it. |
| `open_tour.bat` | Opens the walkthrough in your browser. Close the black window when done. |
| `open_interior.bat` | Opens `interior.blend` in Blender. |
| `open_tour.command`, `open_interior.command` | The same on a Mac (double-click in Finder). |

Draft renders are for checking; use `final` for the pictures you keep.

## Changing the architecture

1. Edit `source/house.json` (or ask Claude to: "move the guest bedroom door 600 mm east", "make the
   lounge window full height", "remove the wall between dining and kitchen").
   - A wall is a rectangle `[x0, y0, x1, y1]` in metres. Walls run through doors and windows; an
     opening cuts the wall between its `sill` and `head` heights (metres above the floor;
     `head: null` = up to the ceiling).
   - Rooms are just a name at a point (`at`); the room's floor is whatever area that point falls in.
2. Run `build.bat` (and a render). Open `interior.blend`: the change is already there.

If the developer issues new drawings, `tools/extract_house.py` re-reads the PDF; it refuses to
overwrite `house.json` unless you pass `--force`, because hand edits would be lost.

## Changing the facade and finishes (`source/design.json`)

- `wall_finish_rules`: which outside wall faces get terracotta fluting, charcoal stone, etc.
  A rule picks faces by floor, a plan region `[x0, y0, x1, y1]` and the direction the face looks
  (`N/S/E/W`; S is the street). Inside rules pick walls by room (e.g. bathroom tiles).
- `floor_finishes`: floor material by room name (first match wins; `*` = everything else).
- `planters`, `box_frames`, `glass_balustrades`, `pergolas`, `site.trees`/`shrubs`: positions and sizes.
- `sun`: date and time of day for the lighting. `north_angle_deg` is **0 until we know which way the
  villa faces** – set it to the angle of true north measured clockwise from the top of the drawing.
- Materials are defined in `tools/blender/materials.py`: 24 of them (render_white, terracotta_fluted,
  marble_floor, wood_laminate, teak, …). Any name from that list can be used in design.json.

## Interior design in Blender (`interior.blend`)

Collections you will see:

- **Architecture** (linked, greyed in the outliner) – walls, floors, ceilings, stair, facade, site.
  Every floor and ceiling is its own object, named `Floor - First floor - Suite-01` etc.
  The plan drawings sit on each floor as `Plan underlay - …` (visible while you work, hidden in renders).
  `Room markers` are empties at each room label with the room's area and outline.
- **Interior design → Furnishing (furniture.json)** – generated from `source/furniture.json` on every build. Do not
  edit it in Blender (it is rebuilt); change the JSON instead, or copy a piece out into Furniture.
- **Interior design → Furniture / Lighting / Decor / Curtains and soft furnishing** – put your own hand-placed work here.
- **Cameras** – the exterior views. Add your own; a camera named `Camera - <room name>`
  (e.g. `Camera - Living Area`) replaces the automatic one for that room in `build.bat interiors`.

Tips:

- To change a material on one room only (say, a different floor in Bedroom-02), select its floor in the
  viewport and use *Object → Library Override → Make → Selected & Content*, then change the material.
  For a permanent finish change, edit `design.json` instead so it survives rebuilds.
- Furniture: *File → Append* from any .blend, or *File → Import* (glTF/FBX/OBJ) from a model library.
- If you add any lights to *Lighting*, the automatic per-room ceiling lights used for renders are switched off.
- Dimensions: *N* panel → Item shows sizes; units are metres.

## Furniture (`source/furniture.json`)

Layout follows the furniture drawn on the developer plans; style follows the brochure interiors (pp.32–34):
marble floors and warm white walls, a low oatmeal sectional with a fluted walnut feature wall in the living room,
a cocoa curved sofa with a marble table and a mid-century lounge chair in the first-floor lounge, upholstered
beds in taupe and linen, walnut and greige lacquer joinery, quartz counters, floor-to-ceiling sheer curtains,
and a white outdoor sofa with a teak table under the terrace pergola.

Each item is one line:

- `{"asset": "mid_century_lounge_chair", "at": [x, y], "face": [x, y]}` – a free **Poly Haven** model (CC0).
  Linked from `assets/models/`, not copied, so interior.blend stays small. Add a model by putting its Poly Haven
  id in `tools/assets_manifest.json` and running `python tools/fetch_assets.py models`.
- `{"make": "bed", "rect": [x0, y0, x1, y1], "front": "N"}` – a piece built by `tools/blender/furnish.py`
  for things Poly Haven has no modern version of: `sofa`, `curved_sofa`, `bed`, `nightstand`, `wardrobe`,
  `counter` (sink, hob, wall units, tall unit), `desk`, `table`, `round_table`, `box`, `tv`, `rug`, `vanity`, `wc`,
  `shelf`, `panel` (fluted wall), `table_lamp`, `floor_lamp`.
- `front` (N/S/E/W) is the side a piece faces; `rot` (degrees) or `face` (a point) turn it freely; `z` lifts it
  (a vase on a table); `hang: true` hangs it from the ceiling; `light` (watts) adds a warm bulb.
- `curtains`: sheers are added automatically to every exterior window or glass wall at least 1 m wide in a
  living room or bedroom; `skip` lists openings to leave bare.
- `cameras`: one per room for `build.bat interiors` (named `Camera - <level> - <room>`).

Materials for the furniture (fabrics, rugs, sheer, walnut, lacquer, quartz, travertine, brass…) are in
`tools/blender/materials.py` like the rest; colours are linear values, so keep them darker than they look on screen.

## The walkthrough (`tour/`)

`build.bat tour` puts a 360° camera at eye height (1.55 m) in each room, renders an equirectangular
panorama, and `tools/make_tour.py` writes `tour/index.html` (no Blender needed; plain Python 3) with:

- white circles: walk to another spot you can see from here (walls block, doors/glass don't),
- gold circles: the stairs to the floor above/below,
- a minimap with your position and view direction, a floor switcher and a room list.

Because furniture lives in `interior.blend`, re-running `build.bat tour` shows the current ID scheme.

## Website

A static website for the owner (hero, 360° walkthrough with minimap, gallery, floor plans,
specifications) is generated from the same files: `tour/tour.json` + `tour/panos/`, `renders/`,
`source/house.json` and `source/plans/`. Page sources are in `site/` at the repository root; the
viewer (`tour/lib/villa-tour.js`, `villa-tour.css`, Pannellum, MIT) is shared with the local tour.

```
python3 CAD/3D/tools/build_site.py                      # -> site/dist (git-ignored)
python3 -m http.server 8000 --bind 127.0.0.1 --directory site/dist   # http://127.0.0.1:8000
python3 CAD/3D/tools/build_site.py --out ../villa55-site  # self-contained folder for any static host
```

- Standard-library Python; images are resized with Pillow, macOS `sips` or ImageMagick if present
  (otherwise copied). Unchanged images are not re-encoded on the next build.
- Panoramas: `panos/<id>.jpg` as rendered (capped at 4096 px), plus a 1024 px preview shown at
  once, a 2048 px copy for slow connections and a card thumbnail.
- Re-rendered images keep their file names; links carry a content hash, so browsers refresh them.
- Walking hotspots, stairs and the minimap are computed by `tools/make_tour.py` (also stdlib):
  links follow walking routes through doorways, and a viewpoint's optional `"heading"` (degrees
  clockwise from north = +y, the pano's centre) sets its initial view direction.
- Deep links: `#tour/<viewpoint id>`. The site is marked `noindex` (personal, unlisted).
- `.github/workflows/pages.yml` builds and publishes it with GitHub Pages on pushes to `main` and
  `realism-pass` (enable *Settings → Pages → Source: GitHub Actions* first).

## How it works

```
PDF plans --tools/extract_house.py--> source/house.json --+
                                       source/design.json -+--tools/blender/build_architecture.py--> architecture.blend
                                                                                                        | (linked)
   source/furniture.json --tools/blender/furnish.py--> interior.blend (furniture, lights, cameras) <-+
                                                              |
                                          tools/blender/render.py --> renders/*.jpg, tour/panos/*.jpg
                                                                   tools/make_tour.py --> tour/index.html
```

- Blender 5.3. Cycles uses the first GPU it finds: Metal (Mac), OptiX/CUDA (NVIDIA), HIP (AMD) or oneAPI (Intel Arc).
  On Windows Blender is expected at `C:\Program Files\Blender Foundation\Blender 5.3`; on a Mac, `blender` on the PATH
  or `/Applications/Blender.app`.
- `tools/blender/_pylib` holds `shapely` (2D geometry) for Blender's Python on Windows; `build.sh` installs the
  macOS/Linux build into `tools/blender/_pylib_<platform>` (not in git).
- `tools/plan_reader.py` reads the plan PDF; `extract_house.py` uses it.

## Accuracy and assumptions

- Plan geometry is taken from the PDF vectors; room sizes were checked against the printed
  dimensions (see `../DIMENSION_AUDIT.md`).
- Floor levels from the brochure section: ground +0.38 m, first +3.42, second +6.47, roof +9.51 m;
  19 risers per floor. Slab 150 mm; doors 2.44 m (8 ft) high.
- Window sills are standard guesses (0.9 m; ventilators 1.5 m; wide openings to the floor) – the plans
  do not give elevations. Correct any in `house.json`.
- Facade treatment follows the brochure renders (terracotta fluting at the car porch and entry, the
  terracotta frame around the first-floor glass corner, hedge planters, white pergola on the terrace).
  The brochure shows a typical villa, so details may differ on site.
- Orientation (north) and neighbouring villas are not known yet: north is assumed to be the top of
  the drawing and neighbours are left out (`site.neighbours` in design.json).
- Materials are procedural (no image textures yet), except the Poly Haven models, which bring their own.
- Furniture positions are read off the plan drawings to about ±5 cm; sizes are standard (king bed 1.8 × 2.2 m,
  wardrobes 2.4 m high, counters 0.9 m). Bathrooms have simple fixtures only; the shower glass is not modelled.
