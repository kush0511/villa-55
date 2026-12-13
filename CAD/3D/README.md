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
| `assets/` | Poly Haven CC0 models (furniture, plants, decor), PBR textures and sky HDRIs, downloaded by `tools/fetch_assets.py` (lists: `tools/assets_manifest*.json`); not in git (~1.6 GB) | – |

## Everyday use

Double-click, or run from a terminal in this folder. On a Mac use `./build.sh` with the same arguments
(it also installs shapely for Blender's Python and downloads the Poly Haven models the first time):

| Command | Does |
|---|---|
| `build.bat` | Rebuild the model and the furnishing from the JSON (about 5 s). |
| `build.bat exterior` | + exterior stills (draft, ~1 min) |
| `build.bat interiors` | + one still per room (draft, ~3 min) |
| `build.bat tour` | + 360° panoramas and the walkthrough page (draft, ~20 min) |
| `build.bat all final` | Everything at final quality: 1920×1080 stills, 4096×2048 panoramas. Slow (several hours on an M4 Pro GPU): start it and leave it. |
| `open_tour.bat` | Opens the walkthrough in your browser. Close the black window when done. |
| `open_interior.bat` | Opens `interior.blend` in Blender. |
| `open_tour.command`, `open_interior.command` | The same on a Mac (double-click in Finder). |

Draft renders are for checking; use `final` for the pictures you keep. `preview` (640×360, a few seconds) is for
quick looks at one camera: `blender -b interior.blend -P tools/blender/render.py -- "Camera - ground - Living Area" preview`.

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
- `planters`, `box_frames`, `glass_balustrades`, `pergolas`, `site.frontage_beds`: positions and sizes. The
  `landscape` section chooses the Poly Haven plant models used for hedges, creepers, vines and the lawn.
- `sun`: date and time of day for the lighting (20 May, 16:00: afternoon sun on the street front).
  `north_angle_deg` is 242: the main door faces 28° east of north (the V55 directions sheet) and opens on the corner
  (x = 0) side, so the street front faces WNW (298°), the rear ESE (118°) and the Villa 56 side SSW (208°). The
  street front gets sun only in the afternoon, the corner side only in the morning.
- `site`: the neighbourhood, laid out from the brochure master plan (p.11). Villa 55 is the east end of the row
  55–64, a **corner plot**: the side road runs along its x = 0 side (`site.corner`), with a tree-lined verge, the
  hedged service yard, the open STRR land, Carnelian Park and the clubhouse beyond (`site.context`). Villa 44 backs
  straight onto it; 87/86/… face it across the street; 45–52 sit across the side road (`site.neighbours`). The
  neighbours are copies of this villa's exterior; distances are read off the master plan to about ±1 m.
- `exterior_cameras`: the exterior views (street, corner, side road, two aerials, terrace); rebuilt on every build.
- Materials are defined in `tools/blender/materials.py` (render_white, terracotta_fluted, marble_floor,
  wood_laminate, teak, …): Poly Haven PBR textures with per-tile variation, and a procedural fallback when the
  textures are not downloaded. Any name from that list can be used in design.json.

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
- Lighting is daylight through the windows (a Poly Haven sky HDRI plus a sun lamp at the design.json time), with
  the cove LEDs, downlights and lamps as warm accents. Each shot is metered for its own exposure.
- Dimensions: *N* panel → Item shows sizes; units are metres.

## Furniture (`source/furniture.json`)

The layout follows the furniture drawn on the developer plans. The styling follows the brochure interiors
(pp.29–35): rich and layered, lived-in but tidy. The main rooms are:

- **Living room**: low taupe sectional with mixed cushions and a knit throw on a marbled rug; charcoal stone and
  brass coffee table under a petal pendant; terracotta and black abstract art with a brass picture light; walnut
  slatted TV wall with a floating lit console; bonsai on a glass-and-marble plinth; a palm in a fluted walnut
  planter.
- **Dining and kitchen**: six upholstered chairs round a walnut table with a disc pendant cluster, flowers and
  candles. The kitchen is styled with stools, a fruit bowl, canisters, herbs, a kettle and a board.
- **First-floor lounge**: cocoa curved sofa, travertine table, pebble ottoman, mid-century lounge chair with a
  footstool, gold flower wall sculpture and a ficus standard.
- **Second-floor lounge**: grey sofa with a chaise, and a walnut bar with LED shelves of bottles and glasses
  against a terracotta back.
- **Bedrooms**: layered beds with a draped duvet, throw, shams and cushions; art above the bed; lamps, books and
  plants; a reading chair; sheer curtains plus linen blackout panels.
- **Bathrooms**: walnut vanities with vessel basins and backlit mirrors, towels, soap and plants.
- **Terrace**: white outdoor sofa, teak table, lanterns and warm string lights under the pergola.

Each item is one line:

- `{"asset": "mid_century_lounge_chair", "at": [x, y], "face": [x, y]}` adds a free **Poly Haven** model (CC0).
  It is linked from `assets/models/`, not copied, so interior.blend stays small. To add a model, put its Poly Haven
  id in `tools/assets_manifest.json` and run `python tools/fetch_assets.py models`.
- `{"make": "bed", "rect": [x0, y0, x1, y1], "front": "N", ...}` adds a piece built by `tools/blender/furnish.py`.
  Any other keys are passed to the maker (fabric, colours, sizes). The makers (see `MAKERS` in furnish.py) are:
  - seating: `sofa` (modules joined into sectionals with `arms_side` and `backs_side`; pillows, throw; plinth, leg
    or outdoor frame base), `curved_sofa` (center, r, depth, from/to degrees), `armchair`, `lounge_ottoman`,
    `pouf`, `footstool`, `dining_chair`, `task_chair`, `bar_stool`.
  - tables and storage: `coffee_table` (rounded, pebble, brass), `side_table`, `table`, `outdoor_table`,
    `bistro_set`, `desk`, `sideboard` (fluted), `shelf`, `floating_shelf`, `bench`, `box`, `nightstand`,
    `wardrobe`, `counter` (sink, hob, wall units, tall unit), `bar`.
  - beds and floors: `bed` (draped duvet, throw, pillows, shams, cushions), `rug` (rect, round, organic).
  - walls: `tv`, `tv_wall`, `panel`, `pooja`, `art` (procedural canvases `art_warm_shapes`, `art_blush`,
    `art_still_life`, `art_mountain`, `art_swirl`, `art_cloud`, `art_ochre`), `picture_light`, `mirror_round`,
    `flower_wall`, `screen_box`. Wall pieces take `at` on the wall face.
  - decor: `books` (row or stack), `vase`, `branches`, `bouquet`, `tray`, `candle`, `bottle`, `glass`,
    `fruit_bowl`, `kettle`, `canisters`, `utensil_crock`, `chopping_board`, `lantern`, `string_lights`,
    `notebook`, `laptop`, `monitor`.
  - plants: `plant` with `kind` areca, ficus, olive, bonsai, snake, herb or leafy, and `pot_style` fluted_walnut,
    fluted_concrete, fluted_black, round, bowl, cylinder_concrete, terracotta, black or glass_box (a bonsai
    plinth). Pots get a soil top, with optional pebbles. `plant_asset` puts a Poly Haven plant in the pot instead.
  - lights: `table_lamp`, `floor_lamp`, `arc_lamp`, `desk_lamp`, `pendant_discs`, `pendant_petals`,
    `pendant_drum`, `projector`. Pendants hang from the ceiling.
  - bathroom: `vanity`, `wc`, `towel_rail`, `folded_towels`, `soap`, `diffuser`, `bath_mat`.
- `front` (N/S/E/W) is the side a piece faces. `rot` (degrees) or `face` (a point) turns it freely. `z` lifts it,
  for example a vase on a table. `hang: true` hangs an asset from the ceiling. `light` (watts) adds a warm light
  that suits the piece: a bulb in a lamp, a downlight under a pendant, an area light for a picture light or under a
  console. `seed` changes a plant's or a piece's random variation.
- `curtains`: sheers are added automatically to every exterior window or glass wall at least 1 m wide in a
  living room or bedroom. `skip` lists openings to leave bare. Rooms in `blackout_rooms` also get linen panels
  stacked at the sides.
- `cameras`: one per room for `build.bat interiors`, named `Camera - <level> - <room>`. `"n": 2` adds a second
  view, `Camera - <level> - <room> (2)`.

The materials for the furniture come from `tools/blender/materials.py`. furnish.py registers any it needs that
are not there (fabrics, rugs, leaves, glass, brass, art) with `materials.register`. Colours are linear values, so
keep them darker than they look on screen.

## The walkthrough (`tour/`)

`build.bat tour` places 360° viewpoints at eye height (1.6 m), one to three per room, clear of furniture, renders an equirectangular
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
- Architecture review tab (`review.html`, linked from the navigation): an audit of the internal plan,
  a revised internal layout and a Vastu check. Page template, CSS and JS are in `site/review/`; the
  drawings (plans with callouts, before/after, true-compass Vastu zones) are SVG written by
  `tools/review_drawings.py` (stdlib) from `source/house.json`, `source/review/house_revised.json`
  (same schema, revised internal walls and doors only) and `source/review/review.json` (callouts,
  furniture, scores, Vastu rows). `python3 CAD/3D/tools/review_drawings.py --out /tmp/rv` writes just
  the SVGs and prints each room's compass bearing. The review takes the orientation from the owner's
  directions sheet (main door, plan -x, faces 28°, so the street faces WNW), which differs from
  `design.json` (`north_angle_deg` 152, street = 28°); `review.json` -> `orientation` sets it.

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
- Orientation from the V55 directions sheet: the main door (corner side) faces 28° east of north; the street
  front faces WNW (298°).
- Interior details (false ceilings with LED coves, downlights, skirting, doors, lift doors, stair rail, shower glass,
  pebble court) are generated by `tools/blender/arch_details.py` into Architecture → *Interior details*.
- Neighbouring villas are copies of this villa's facade. Their positions, the roads, the service yard, the open
  land and the clubhouse follow the brochure master plan; the clubhouse is a simple massing of its brochure photo,
  and the service yard's height is a guess (single storey).
- Furniture positions are read off the plan drawings to about ±5 cm; sizes are standard (king bed 1.8 × 2.2 m,
  wardrobes 2.4 m high, counters 0.9 m).
