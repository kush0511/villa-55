# West Villa (35' x 45') – editable CAD plans

Rebuilt from `35X45_WEST VILLA_UPDATED PLANS_11.02.2026.pdf` (architect: 2+ Design Collective,
developer: Mersuri Developers, issue dated 11.02.2026).

| File | Sheet |
|---|---|
| `WestVilla_01_GroundFloor.dxf` | 1 – Ground floor plan |
| `WestVilla_02_FirstFloor.dxf` | 2 – First floor plan |
| `WestVilla_03_SecondFloor_Option1.dxf` | 3 – Second floor, option 1 (study / home office) |
| `WestVilla_04_SecondFloor_Option2.dxf` | 3 – Second floor, option 2 (bar counter) |
| `WestVilla_05_SecondFloor_Option3.dxf` | 3 – Second floor, option 3 (helper's room + toilet) |
| `WestVilla_06_SecondFloor_Option4.dxf` | 3 – Second floor, option 4 (home office + toilet) |

**Keep the `images/` folder next to the DXF files.** It holds the soft wall shadows from the
original rendering; the DXFs link to it by relative path.

## How these were made, and how faithful they are

The developer's PDF is vector output from the architect's CAD software, not a scan, and it still
carries the architect's own layer names. So nothing was traced by hand:

* Every line, arc, curve and fill in the PDF was converted 1:1 into DXF geometry (LINE,
  LWPOLYLINE with true arcs, SPLINE, solid HATCH), keeping its colour, line weight,
  transparency and draw order.
* Every visible text is a real, editable TEXT entity in the original font (Century Gothic).
* The title block and sheet frame are in a paper-space layout called **A3 SHEET**, with a
  viewport onto the model. Plotting that layout to A3 reproduces the PDF sheet.
* `preview/*_compare.png` shows original | rebuilt | difference for every sheet.
  `preview/*_plot.png` is a plot of each DXF. The remaining pixel differences are
  anti-aliasing plus a sub-point page-rounding offset in the preview renderer.

## Units and coordinates (real scale)

* **Model space is in real inches.** Units are set to Architectural, so distances read as
  feet-inches (e.g. `10'-4"`).
* **Origin (0,0) = bottom-left corner of the 35' x 45' property line, as drawn.** The plot is
  420" wide (35') and 540" tall (45').
* Each sheet was calibrated separately from its dashed property line. The PDF is marked
  "NTS", and the first-floor sheet is printed about 1.4 % smaller than the others. After
  calibration, all six files share the same origin: the lift shaft and study line up within
  about 1/4" from floor to floor. You can therefore overlay or stack the floors directly
  (XREF / INSERT at 0,0), e.g. for a 3D model.
* The layout viewport scale is about 1:43.9 (first floor about 1:44.5). Those are just what the
  PDF sheet happens to use; the model itself is 1:1.

## Layers

The architect's layer names are kept (prefixes such as `P-1002$0$` from bound xrefs were
stripped). Four extra layers make editing easier:

| Layer | What's on it |
|---|---|
| **A-WALL** | **Cut walls**: closed outlines of every wall. Edit walls here. Each outline is a closed polyline, ready for 3D extrusion. (In the original these were spread over `P-WALLP-EL1`, `A-WALLP-EL1` and `0`.) |
| A-FLOOR-TONE | Light-grey floor tone (from layer 0) |
| L-PLANTING | Grass dots, hedge and landscape texture (from layer 0) |
| A-WHITE-MASK | White masks and highlights, including car bodies (from layer 0) |
| A-DETAIL-MISC | Other leftover linework from layer 0 |
| P-DOORWIN | Doors and windows |
| P-STAIRS, P-SLABLINEH | Stairs; slab edge / cut-out lines |
| P-SYM-FURN, P-SYM-FURN01 | Furniture |
| P-SYM-PLUMB, C-PLUMBING | Sanitary fixtures |
| P-HATCH, P-WALLO-EL3 | Floor finishes / tile grids, wall elevation lines |
| P-TXT-ROOM | Room names and sizes |
| P-SITEBOUNDARY | Property line |
| P-PEOPLE, P-SYM-TREE, P-H-LANDSCAPE | Scale figures, trees, landscape |
| Z-SHADOW-IMAGES | Raster wall shadows (from `images/`) |
| Z-VIEWPORT | Layout viewport frame (does not plot) |
| TITLE BLOCK | Title block (paper space) |

Each layer's *description* field lists the original layer names it came from.

**For a clean working base**, freeze `L-PLANTING`, `P-H-LANDSCAPE`, `P-SYM-TREE`, `P-PEOPLE`,
`P-PEOPLE HATCH`, `A-WHITE-MASK`, `A-FLOOR-TONE` and `Z-SHADOW-IMAGES`. That leaves walls,
doors, windows, stairs, fixtures, furniture and room labels.

## Opening and editing

* Any DXF-capable CAD program works: AutoCAD / AutoCAD LT, BricsCAD, DraftSight, or the free
  LibreCAD, QCAD and FreeCAD. The files are DXF R2018 and pass ezdxf's audit with no errors.
* The Century Gothic fonts (GOTHIC*.TTF) ship with Windows/Office. Without them the CAD
  program substitutes a font and the text spacing will differ slightly.
* Need DWG? Open the DXF in AutoCAD/BricsCAD and Save As DWG, or batch-convert with the free
  ODA File Converter.
* Each file is 20–26 MB, because the landscape texture alone is about 16,000 tiny strokes per
  sheet. Freezing `L-PLANTING` makes panning much faster.

## Towards 3D later

* `A-WALL` gives closed wall outlines on a shared origin. Extrude them by the floor-to-floor
  height, using the figure from the developer's sections, which are not in this PDF set.
* SketchUp (Import → DXF, units = inches), Blender (DXF importer) and FreeCAD
  (Draft → Upgrade → Extrude) can all use these files directly.
* Orientation note from `V55 Unofficial Custom Directions.pdf`: for Villa 55 the main door
  faces 28° east of north. The main door opens on the corner (side-road) side, so the street
  front faces WNW (298°). That's relevant for sun studies; it is not drawn on these sheets.

## Room-size audit

See [DIMENSION_AUDIT.md](DIMENSION_AUDIT.md). Every printed room size on the ground floor,
first floor and second floor Option 1 was checked against the drawn geometry. Seven items are
worth raising with the developer (living-room width, three wrong metric figures, the
terrace's usable size, the first-floor lounge width, balcony depth and the lift shaft).
Options 2–4 were not reviewed.

A leftover label that is buried under the floor fill in the PDF (Option 1 sheet) sits on the
frozen layer `Z-HIDDEN-IN-ORIGINAL`.

## Re-running the conversion

```
python tools/pdf_to_dxf.py "../35X45_WEST VILLA_UPDATED PLANS_11.02.2026.pdf" .
python tools/render_compare.py "../35X45_WEST VILLA_UPDATED PLANS_11.02.2026.pdf" .
```

Requires Python 3 with `pymupdf`, `ezdxf`, `fonttools`, `numpy` and `pillow`. The same script
should also work on the East Villa set (`Archive/East villa/...pdf`) after the `SHEETS` list is
adjusted. `tools/conversion_report.json` records the scale and entity/layer counts of each sheet.

## 3D model

`3D/` holds a Blender model of the ground floor, first floor and second floor Option 1, built from
these drawings and the brochure's facade, with exterior renders, per-room renders, a 360° walkthrough
(`3D/open_tour.bat`) and an interior-design file (`3D/interior.blend`). The architecture is stored as
editable text (`3D/source/house.json`, `3D/source/design.json`); `3D/build.bat` regenerates
everything after a change. See [3D/README.md](3D/README.md).
