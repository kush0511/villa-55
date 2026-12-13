"""
One-time import: architect's PDF plans -> source/house.json (the editable house definition).

    python tools/extract_house.py            # refuses to overwrite an existing house.json
    python tools/extract_house.py --force    # re-import from the PDF (loses manual edits)

After the import, house.json is the source of truth. Edit it (walls, openings, heights,
facade) and rebuild in Blender with build.bat.

Units in house.json: metres. Plan origin = south-west corner of the 35' x 45' plot
(x = east along the 35' side, y = north along the 45' side), z up from the road/site level.
"""
import json
import math
import pathlib
import sys

import pymupdf
from shapely.geometry import Polygon, box, mapping
from shapely.ops import unary_union

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plan_reader as P  # noqa: E402

OUT = HERE.parent / "source" / "house.json"
PLANS = HERE.parent / "source" / "plans"
M = 0.0254  # inch -> metre

# Levels from the brochure section drawing (Antelopes Brochure p.30): 0.38 / 3.42 / 6.47 / 9.51 m
LEVEL_Z = {"ground": 0.38, "first": 3.42, "second": 6.47, "roof": 9.51}
LEVELS = [("ground", "Ground floor", 0), ("first", "First floor", 1),
          ("second", "Second floor (Option 1)", 2)]


def r4(v):
    return round(v * M, 4)


def rects_of_pieces(g, axis):
    raw = sorted(c[axis] for ring in [g.exterior, *g.interiors] for c in ring.coords)
    out, xs = [], []
    for v in raw:
        if not xs or v - xs[-1] > 1e-4:
            xs.append(v)
    for a, b in zip(xs, xs[1:]):
        strip = box(a, -1e4, b, 1e4) if axis == 0 else box(-1e4, a, 1e4, b)
        part = g.intersection(strip)
        for h in getattr(part, "geoms", [part]):
            if h.geom_type == "Polygon" and h.area > 1e-4:
                out.append(h.bounds)
    return out


def rects_of(poly):
    """Split an orthogonal polygon into rectangles (fewest of the two sweep directions)."""
    def sweep(p, axis):
        raw = sorted(c[axis] for ring in [p.exterior, *p.interiors] for c in ring.coords)
        xs = []
        for v in raw:  # exact vertex coordinates, near-duplicates collapsed
            if not xs or v - xs[-1] > 1e-4:
                xs.append(v)
        rects = []
        for a, b in zip(xs, xs[1:]):
            strip = box(a, -1e4, b, 1e4) if axis == 0 else box(-1e4, a, 1e4, b)
            part = p.intersection(strip)
            for g in getattr(part, "geoms", [part]):
                if g.geom_type != "Polygon" or g.area < 1e-4:
                    continue
                x0, y0, x1, y1 = g.bounds
                if g.area < 0.97 * (x1 - x0) * (y1 - y0):
                    # pieces joined by a sliver: split along the strip's own direction
                    rects += [r for r in rects_of_pieces(g, 1 - axis)]
                else:
                    rects.append((x0, y0, x1, y1))
        # merge neighbours with the same cross-section
        rects.sort()
        merged = True
        while merged:
            merged = False
            for i in range(len(rects)):
                for j in range(len(rects)):
                    if i == j:
                        continue
                    a, b = rects[i], rects[j]
                    if axis == 0 and abs(a[2] - b[0]) < 1e-3 and abs(a[1] - b[1]) < 1e-3 and abs(a[3] - b[3]) < 1e-3:
                        rects[i] = (a[0], a[1], b[2], a[3]); rects.pop(j); merged = True; break
                    if axis == 1 and abs(a[3] - b[1]) < 1e-3 and abs(a[0] - b[0]) < 1e-3 and abs(a[2] - b[2]) < 1e-3:
                        rects[i] = (a[0], a[1], a[2], b[3]); rects.pop(j); merged = True; break
                if merged:
                    break
        return rects
    a, b = sweep(poly, 0), sweep(poly, 1)
    return a if len(a) <= len(b) else b


def is_orthogonal(poly):
    for ring in [poly.exterior, *poly.interiors]:
        c = list(ring.coords)
        for (x0, y0), (x1, y1) in zip(c, c[1:]):
            if abs(x0 - x1) > 0.05 and abs(y0 - y1) > 0.05:
                return False
    return True


def room_labels(lv):
    """red room-name text (not dimensions) with its position in inches; skips labels the
    architect left buried under the floor fill"""
    page, T = lv.page, lv.T
    tone = [(d["seqno"], pymupdf.Rect(d["rect"])) for d in lv.drawings
            if "f" in d["type"] and d.get("fill") is not None
            and tuple(round(v * 255) for v in d["fill"]) == (240, 240, 240)]
    spans = []
    for t in page.get_texttrace():
        if t["type"] == 3:
            continue
        r, g, b = (round(v * 255) for v in t["color"][:3])
        txt = "".join(chr(c[0]) for c in t["chars"]).strip()
        if not (r > 150 and g < 40 and b < 40) or not txt or "'" in txt or '"' in txt or "(" in txt:
            continue
        rect = pymupdf.Rect(t["bbox"])
        if rect.y0 > 1080 or any(s > t["seqno"] and rr.contains(rect) for s, rr in tone):
            continue
        spans.append([txt, rect])
    spans.sort(key=lambda s: (s[1].y0, s[1].x0))
    out, used = [], set()
    for i, (t, r) in enumerate(spans):
        if i in used:
            continue
        for j in range(i + 1, len(spans)):
            t2, r2 = spans[j]
            if j not in used and abs((r2.x0 + r2.x1) / 2 - (r.x0 + r.x1) / 2) < 45 and -2 < r2.y0 - r.y1 < 10:
                t, r = f"{t} {t2}", r | r2
                used.add(j)
        x, y = T((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        name = " ".join(t.replace("\xad", "-").replace("/ ", "/").split()).title().replace("Wardobe", "Wardrobe").replace(" -0", "-0")
        out.append({"name": name, "at": [r4(x), r4(y)]})
    return out


def main():
    if OUT.exists() and "--force" not in sys.argv:
        sys.exit(f"{OUT} exists; pass --force to re-import from the PDF (manual edits are lost)")
    pdf = pymupdf.open(P.PDF)
    house = {
        "about": "West Villa 35'x45', Villa 55, Merusri Antelopes. Generated from the architect's "
                 "plans (11.02.2026) by tools/extract_house.py, then edited by hand. Units: metres.",
        "plot": {"width": r4(420), "depth": r4(540)},
        "levels": {},
        "heights": {
            "slab": 0.15, "door_head": 2.44, "window_head": 2.44, "window_sill": 0.90,
            "vent_sill": 1.50, "roof_parapet": 0.90, "terrace_parapet": 1.05,
            "planter": 0.45, "compound_wall": 1.50, "false_ceiling_drop": 0.0,
        },
        "notes": {
            "levels": "Finished floor levels from the brochure section: GF +0.38, FF +3.42, SF +6.47, roof +9.51 m.",
            "door_head": "Spec: 8-ft high main and internal doors.",
            "stair": "19 risers per floor (3.04 m / 19 = 0.16 m), treads numbered on the plans.",
        },
    }
    for key, name, pn in LEVELS:
        lv = P.Level(pdf, name, pn)
        T = lv.T
        # walls closed through doors/windows (openings cut them again in Blender)
        cut = [o for o in lv.openings if o["kind"] != "opening"]
        full = unary_union([lv.walls] + [o["poly"] for o in cut])
        walls, polys = [], []
        for g in getattr(full, "geoms", [full]):
            # a few window jambs have 1" chamfers; the rectangles square them off
            walls += [[r4(a), r4(b), r4(c), r4(d)] for a, b, c, d in rects_of(g)]
        rooms = room_labels(lv)
        H = house["heights"]

        def near_rooms(poly):
            from shapely.geometry import Point
            c = poly.centroid
            d = sorted(rooms, key=lambda r: Point(r["at"][0] / M, r["at"][1] / M).distance(c))
            return [r["name"] for r in d[:2]]

        openings = []
        def add_opening(kind, poly, axis, exterior, sill, head, note=""):
            x0, y0, x1, y1 = poly.bounds
            n = sum(1 for o in openings if o["kind"] == kind) + 1
            openings.append({"id": f"{key[0].upper()}-{kind[0].upper()}{n:02d}", "kind": kind,
                             "rect": [r4(x0), r4(y0), r4(x1), r4(y1)], "axis": axis,
                             "sill": sill, "head": head, "exterior": bool(exterior),
                             "width_m": r4(max(x1 - x0, y1 - y0)),
                             "near": note or " / ".join(near_rooms(poly))})
        for o in lv.openings:
            k, w = o["kind"], o["length"] * M
            if k == "opening":
                continue  # open-plan gap: nothing to build
            if k in ("door", "glass"):
                sill, head = 0.0, H["door_head"]
            elif w <= 0.77:
                sill, head = H["vent_sill"], H["window_head"]      # toilet ventilator
            elif w >= 1.83:
                sill, head = 0.0, H["window_head"]                 # floor-length glazing
            else:
                sill, head = H["window_sill"], H["window_head"]
            if k == "door" and o.get("exterior"):
                k = "main_door" if key == "ground" else "door"
            add_opening(k, o["poly"], o["axis"], o.get("exterior"), sill, head)
        # glazing the architect drew without wall lines: a slim wall that the glass replaces
        for run in P.GLASS_RUNS.get(pn, []):
            pts = [T(*q) for q in run]
            for (ax_, ay_), (bx_, by_) in zip(pts, pts[1:]):
                seg = box(min(ax_, bx_) - 2, min(ay_, by_) - 2, max(ax_, bx_) + 2, max(ay_, by_) + 2)
                walls.append([r4(v) for v in seg.bounds])
                add_opening("glass", seg, "x" if abs(bx_ - ax_) > abs(by_ - ay_) else "y", True,
                            0.0, None, "glazed corner (drawn without walls)")
        # thin bars under the second-floor south glazing: glass over a low sill
        sb = P.SILL_BAND.get(pn)
        if sb:
            band = P.rect_in(T, (sb["x"][0], sb["y"][0], sb["x"][1], sb["y"][1]))
            for g in getattr(lv.walls, "geoms", [lv.walls]):
                x0, y0, x1, y1 = g.bounds
                if g.intersects(band) and min(x1 - x0, y1 - y0) <= 8 and max(x1 - x0, y1 - y0) >= 60:
                    add_opening("glass", g, "x" if x1 - x0 > y1 - y0 else "y", True,
                                sb["height"] * M * 0 + 0.15, H["door_head"], "sliding glass over 150 mm sill")
        for o in openings:   # the door between the entry porch and the foyer is the main door
            if o["kind"] == "door" and "Foyer" in o["near"] and "Entry Porch" in o["near"]:
                o["kind"], o["id"] = "main_door", "G-MAIN"
        plate = lv.plate
        level = {
            "name": name, "floor_z": LEVEL_Z[key],
            "walls": walls, "openings": openings,
            "floor_outline": [[[r4(x), r4(y)] for x, y in g.exterior.coords[:-1]]
                              for g in getattr(plate, "geoms", [plate])],
            "rooms": rooms,
            "plan_image": f"plans/{key}.png",
            "plan_image_extent": [0, 0, r4(420), r4(540)],
        }
        house["levels"][key] = level
        PLANS.mkdir(parents=True, exist_ok=True)
        P.plan_texture(lv.page, lv.cal, dpi=200).save(PLANS / f"{key}.png")
        print(f"{key}: {len(walls)} wall rects, "
              f"{len(openings)} openings, {len(level['rooms'])} room labels")

    ST = P.Level(pdf, "x", 1).T  # stair is read off the first-floor sheet
    cells = [[[r4(x), r4(y)] for x, y in c.exterior.coords[:-1]] for c, n in P.stair_cells(ST)]
    hole = P.stair_hole(ST)
    sp = P.rect_in(ST, P.STAIR_SPINE).bounds
    house["stair"] = {
        "risers": 19, "treads": cells, "spine": [r4(v) for v in sp],
        "slab_hole": [[r4(x), r4(y)] for x, y in hole.exterior.coords[:-1]],
        "from_levels": ["ground", "first"], "tread_thickness": 0.18, "rail_height": 0.9,
    }
    cut0 = P.rect_in(P.Level(pdf, "x", 0).T, P.CUTOUT[0]).bounds
    house["voids"] = [
        {"name": "Double-height cut-out / skylight over dining", "rect": [r4(v) for v in cut0],
         "through_levels": ["first", "second"], "skylight_on": "roof"},
    ]
    sfT = P.Level(pdf, "x", 2).T
    house["second_floor"] = {
        "walk_on_glass": [r4(v) for v in P.rect_in(sfT, P.SF_SKYLIGHT_GLASS).bounds],
        "terrace": {k: [r4(v) for v in P.rect_in(sfT, r).bounds] for k, r in P.SF_TERRACE.items()},
        "roofed_until_y": r4(sfT(0, P.SF_ENCLOSED_LIMIT["max_y"])[1]),
        "roofed_until_x": r4(sfT(P.SF_ENCLOSED_LIMIT["max_x"], 0)[0]),
    }
    gT = P.Level(pdf, "x", 0).T
    # entry steps (3 risers, ground floor sheet): treads 01, 02 and the porch landing
    steps = [(623.8, 575.0), (575.0, 527.0), (527.0, 469.6)]
    house["porch_steps"] = [{"rect": [r4(v) for v in P.rect_in(gT, (88.2, b, 190.2, a)).bounds],
                             "top_z": round(0.38 * (i + 1) / 3, 3)} for i, (a, b) in enumerate(steps)]
    # parts of the ground-floor plate that sit at site level, not on the plinth
    house["site_level_zones"] = [{"name": "Parking and entry walk",
                                  "rect": [0.0, 0.0, r4(P.rect_in(gT, (393.6, 623.8, 393.6, 623.8)).bounds[0]),
                                           r4(P.rect_in(gT, (88.2, 623.8, 88.2, 623.8)).bounds[1])]}]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(house, indent=1))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
