#!/usr/bin/env python3
"""
Build CAD/3D/source/review/house_redesign.json: the team's interior redesign of West Villa 55 (architects A, B, C).

    python3 CAD/3D/tools/redesign_build.py          # writes CAD/3D/source/review/house_redesign.json

House.json schema, plan metres, origin at the plot's SW drawing corner, y = 0 at the street.
- Envelope and facade: every exterior wall and every exterior opening is copied verbatim from
  CAD/3D/source/house.json (wall index lists below; F-G01, S-G01 and S-W04 kept too). Where an interior
  wall that we drop also formed part of the outer skin, a short patch piece keeps the skin closed.
- Interior: new walls are continuous, with doors laid over them as openings (the house.json convention).
- Extras over house.json: rooms carry `use` and `rects`; per-level `furniture` (review.json format);
  top-level `stairs` (one per storey, steps in climbing order), `lift`, `voids`, `design`.

Only reads house.json; never writes it. Standard library only.
"""
import copy
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent / "source"
OUT = SRC / "review" / "house_redesign.json"
OPTION = None   # None: the team design; "S": the owner's Option S (see option_s)

# ---------------------------------------------------------------- facade walls kept from house.json (by index)
KEEP = {
    "ground": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 15, 21, 22, 24, 27, 28, 29, 32] + list(range(35, 50)),
    "first": [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 13, 14, 15]
             + [i for i in range(22, 57) if i not in (32, 34, 36)]
             + [58] + list(range(63, 70)) + list(range(73, 86)),
    "second": list(range(0, 15)) + list(range(22, 27)) + list(range(31, 47)),
}
# pieces of dropped walls that sit in the outer skin, kept so the envelope stays closed
PATCH = {
    "ground": [[6.446, 12.966, 6.596, 13.117], [2.72, 4.951, 2.871, 5.099]],
    "first": [[6.17, 0.6, 6.321, 2.249], [7.521, 12.966, 7.67, 13.115]],
    "second": [[7.82, 12.967, 7.97, 13.116]],
}
# interior openings of house.json kept as they are (they face the balcony / passage)
KEEP_OPEN = {"F-G01", "S-G01", "S-W04", "G-MAIN"}

H = 2.44  # door and window head, as house.json


def door(id_, rect, axis, w=None, kind="door", sill=0.0, head=H, near=""):
    x0, y0, x1, y1 = rect
    width = w if w is not None else round(abs((x1 - x0) if axis == "x" else (y1 - y0)), 3)
    return {"id": id_, "kind": kind, "rect": [round(v, 3) for v in rect], "axis": axis, "sill": sill, "head": head,
            "exterior": False, "width_m": width, "near": near}


def ext(id_, rect, axis, kind="window", sill=0.9, head=H, near=""):
    """A new exterior opening (v5, owner-approved: +x/+y windows and one porch service door)."""
    o = door(id_, rect, axis, kind=kind, sill=sill, head=head, near=near)
    o["exterior"] = True
    o["new_v5"] = True
    return o


def room(name, at, use, rects, outdoor=False):
    r = {"name": name, "at": at, "use": use, "rects": [[round(v, 3) for v in r] for r in rects]}
    if outdoor:
        r["type"] = "outdoor"   # check_redesign.py: outdoor rooms are not held to indoor rules
    return r


def grow(w, d=0.02):
    """Extend a wall by d at both ends of its length so it overlaps the wall it meets (no raster gaps)."""
    x0, y0, x1, y1 = w
    if x1 - x0 >= y1 - y0:
        return [x0 - d, y0, x1 + d, y1]
    return [x0, y0 - d, x1, y1 + d]


# ---------------------------------------------------------------- the core (stair, lift) shared by all floors
LANE_A = (7.72, 8.72)      # +x lane: flight 1, climbs -y
LANE_B = (6.62, 7.62)      # -x lane: flight 2, climbs +y
WELL = (7.63, 7.71)        # 80 mm stringer wall / balustrade in the 100 mm well
HL = (5.10, 6.10)          # half-landing, at the -y end
FOOT_Y = 8.62              # flight 1 starts here (top of riser 1 is the tread y 8.34-8.62)
TREAD = 0.28
HEAD_Y = HL[1] + 8 * TREAD  # 8.34: flight 2 arrives here
LIFT_OUT = [5.76, 9.85, 7.66, 11.95]
LIFT_CLR = [5.91, 10.00, 7.51, 11.80]
LIFT_DOOR = [6.26, 9.85, 7.16, 10.00]


def stair_steps():
    steps = []
    for i in range(9):  # flight 1, risers 1-9 land on these treads
        y1 = FOOT_Y - i * TREAD
        y0 = y1 - TREAD
        steps.append({"poly": [[LANE_A[0], y0], [LANE_A[1], y0], [LANE_A[1], y1], [LANE_A[0], y1]], "kind": "tread"})
    steps.append({"poly": [[LANE_B[0], HL[0]], [LANE_A[1], HL[0]], [LANE_A[1], HL[1]], [LANE_B[0], HL[1]]],
                  "kind": "landing"})  # riser 10
    for j in range(8):  # flight 2, risers 11-18; riser 19 lands on the floor above
        y0 = HL[1] + j * TREAD
        y1 = y0 + TREAD
        steps.append({"poly": [[LANE_B[0], y0], [LANE_B[1], y0], [LANE_B[1], y1], [LANE_B[0], y1]], "kind": "tread"})
    for s in steps:
        s["poly"] = [[round(x, 3), round(y, 3)] for x, y in s["poly"]]
    return steps


SLAB_HOLE = [[LANE_B[0], HL[0]], [LANE_A[1], HL[0]], [LANE_A[1], FOOT_Y], [LANE_B[1], FOOT_Y],
             [LANE_B[1], HEAD_Y], [LANE_B[0], HEAD_Y]]


def lift_walls():
    x0, y0, x1, y1 = LIFT_OUT
    return [[x0, y0, x1, LIFT_CLR[1]],          # -y wall (door side)
            [x0, y0, LIFT_CLR[0], y1],          # -x wall
            [LIFT_CLR[2], y0, x1, y1],          # +x wall
            [x0, LIFT_CLR[3], x1, y1]]          # +y wall


# ---------------------------------------------------------------- ground floor
def ground():
    walls = [
        # foyer screened from the living room; pooja in the NE corner of the living room
        [1.67, 8.851, 3.47, 8.999],
        [2.12, 8.999, 2.22, 10.95], [1.07, 10.85, 2.22, 10.95],
        # living/dining | scullery strip, continuous with the lift's -x wall
        [5.76, 11.95, 5.91, 12.966],
        # kitchen's -y wall (landing side); the kitchen's pantry niche ends the light slot at y 8.47-8.62
        [7.66, 9.85, 8.87, 10.00],
        [8.87, 8.47, 9.77, 8.62],
        # guest wing: north wall; bath | anteroom with the WC niche under G-W04; anteroom | bedroom
        [4.97, 4.951, 9.77, 5.099],
        [5.60, 3.30, 6.77, 3.45], [5.60, 3.30, 5.75, 4.15], [4.97, 4.15, 5.75, 4.30],
        [6.77, 1.35, 6.92, 4.951],
        # stair: stringer wall in the well (from the half-landing on), wall to the light slot
        [WELL[0], HL[1], WELL[1], FOOT_Y],
        [8.72, 5.099, 8.87, 9.85],
    ] + lift_walls()
    ops = [
        door("G-D1", [2.12, 9.30, 2.22, 10.20], "y", kind="opening", near="Pooja"),
        door("G-D2", [5.76, 12.02, 5.91, 12.92], "y", kind="sliding_door", near="Kitchen scullery"),
        door("G-D3", [7.75, 9.85, 8.65, 10.00], "x", near="Kitchen"),
        door("G-D4", [5.30, 4.951, 6.20, 5.099], "x", near="Guest anteroom"),
        door("G-D5", [5.76, 3.30, 6.70, 3.45], "x", kind="sliding_door", near="Guest bath"),
        door("G-D6", [6.77, 3.90, 6.92, 4.80], "y", near="Guest bedroom"),
        door("G-L1", LIFT_DOOR, "x", kind="door", near="Lift"),
        door("G-D7", [8.95, 8.47, 9.70, 8.62], "x", kind="glass_door", near="Light slot (from the kitchen pantry)"),
        door("G-I1", [8.72, 5.70, 8.87, 8.40], "y", kind="window", sill=0.9, near="stair: borrowed light from the slot"),
        # v5, owner-approved facade freedoms
        ext("G-D8", [3.85, 4.951, 4.75, 5.099], "x", kind="door", sill=0.0,
            near="porch service door: car porch -> hall -> landing -> kitchen, by-passing the main door and living room"),
        ext("G-W08", [9.77, 11.15, 9.92, 11.88], "y", sill=1.05, head=2.10,
            near="Kitchen: +x window over the counter, between the external piers; external louvre (SSW sun)"),
        ext("G-W09", [6.05, 12.966, 7.50, 13.117], "x", sill=1.05, head=2.10,
            near="Scullery / utility: +y window over the sink; cross-ventilation with G-W05 and G-W08"),
    ]
    rooms = [
        room("Foyer", [2.60, 7.90], "foyer", [[1.82, 5.10, 3.47, 8.85]]),
        room("Hall (Brahmasthan)", [4.70, 6.90], "hall", [[3.47, 5.10, 6.62, 8.85]]),
        room("Living + dining", [3.40, 11.60], "living", [[2.22, 9.00, 5.76, 12.966], [1.07, 10.95, 2.22, 12.966]]),
        room("Pooja", [1.60, 9.90], "pooja", [[1.07, 9.00, 2.12, 10.85]]),
        room("Stair and lift landing", [7.10, 9.30], "circulation", [[5.76, 8.85, 8.72, 9.85], [6.62, 7.40, 7.63, 8.85]]),
        room("Stair", [8.22, 7.00], "stair", [[LANE_A[0], HL[0], LANE_A[1], FOOT_Y], [LANE_B[0], HL[0], WELL[0], 7.40]]),
        # the under-stair store is open-fronted joinery (see furniture), not a room: walls under the treads would
        # clash with the flight, and a store label in the open hall would put the lift door "onto a store"
        room("Lift", [6.75, 10.90], "lift", [LIFT_CLR]),
        room("Kitchen", [8.70, 11.20], "kitchen", [[7.66, 10.00, 9.77, 12.966], [8.87, 8.62, 9.77, 10.00],
                                                   [5.91, 11.95, 7.66, 12.966]]),
        room("Light slot", [9.30, 7.40], "slot", [[8.87, 5.10, 9.77, 8.47]]),
        room("Guest anteroom", [6.20, 4.40], "circulation", [[5.75, 3.45, 6.77, 4.30], [4.97, 4.30, 6.77, 4.951]]),
        room("Guest bath (dual-use)", [5.90, 2.30], "bath", [[4.97, 1.35, 6.77, 3.30], [4.97, 3.30, 5.60, 4.15]]),
        room("Guest bedroom", [8.30, 3.20], "bedroom", [[6.92, 1.35, 9.77, 4.951]]),
        room("Entry Porch", [0.8103, 8.2785], "porch", [], outdoor=True),
        room("Entry", [0.8738, 4.5814], "porch", [], outdoor=True),
        room("Parking", [3.6942, 3.6557], "parking", [], outdoor=True),
    ]
    furn = [
        {"t": "car", "rect": [0.55, 0.25, 2.35, 4.75]}, {"t": "car", "rect": [2.75, 0.25, 4.55, 4.75]},
        {"t": "cabinet", "rect": [1.85, 5.15, 2.25, 6.95], "label": "shoes"},
        {"t": "tall", "rect": [3.42, 7.55, 3.52, 8.85], "label": "jaali screen"},
        {"t": "pooja", "rect": [1.12, 10.42, 2.07, 10.84], "face": "-y"},
        {"t": "sofa", "rect": [1.12, 11.10, 1.70, 12.90]},
        {"t": "sofa", "rect": [1.80, 12.35, 3.60, 12.92]},
        {"t": "table", "rect": [2.00, 11.30, 2.90, 12.10]},
        {"t": "table", "rect": [4.20, 9.95, 5.10, 11.85], "label": "dining 6"},
        {"t": "counter", "rect": [9.17, 10.75, 9.77, 12.966]},
        {"t": "counter", "rect": [7.66, 12.366, 9.17, 12.966]},
        {"t": "tall", "rect": [9.17, 10.05, 9.77, 10.72], "label": "fridge"},
        {"t": "hob", "rect": [8.90, 12.40, 9.70, 12.94], "face": "+y"},
        {"t": "sink", "at": [8.05, 12.67]},
        {"t": "counter", "rect": [5.94, 12.366, 7.66, 12.966]},
        {"t": "sink", "at": [6.60, 12.67]},
        {"t": "tall", "rect": [9.17, 8.67, 9.75, 9.95], "label": "pantry"},
        {"t": "cabinet", "rect": [LANE_B[0] + 0.02, 5.15, WELL[0] - 0.02, 6.90], "label": "low store"},
        {"t": "tall", "rect": [LANE_B[0] + 0.02, 6.90, WELL[0] - 0.02, 8.30], "label": "shelving"},
        {"t": "planter", "rect": [9.40, 5.15, 9.75, 8.42], "label": "green wall"},
        {"t": "bed", "rect": [7.75, 2.40, 9.75, 4.20], "head": "+x"},
        {"t": "wardrobe", "rect": [6.95, 1.40, 7.55, 3.40]},
        {"t": "wc", "at": [5.30, 3.75], "face": "+x"},
        {"t": "sink", "at": [5.25, 2.80]},
        {"t": "shower", "rect": [5.75, 1.40, 6.74, 2.45]},
    ]
    return walls, ops, rooms, furn


# ---------------------------------------------------------------- first floor (the couple's floor)
def first():
    walls = [
        # v5 main suite: the bath moves west into the back of the lounge's front zone (no glass there), freeing the
        # 3.5 m deep fin zone for the bedroom; the Park Lounge keeps the glazed park corner.
        # Acoustic 230 mm wall: lounge | bath, stair | bedroom
        [2.40, 4.87, 9.77, 5.10],
        [3.806, 1.35, 3.956, 2.90],          # Park Lounge | bedroom (solid, acoustic)
        [2.40, 2.90, 4.90, 3.00],            # Park Lounge | bath (frosted clerestory F-I2), bedroom | bath
        [2.40, 3.00, 2.50, 4.87],            # Park Lounge | bath
        [4.80, 3.00, 4.90, 4.87],            # bath | bedroom (sliding door F-D1)
        # dressing in the slot strip, slot wall; the slot void ends at y 8.60 where the study's F-W08 strip begins
        [8.72, 5.10, 8.87, 6.816], [8.87, 6.665, 9.77, 6.816],
        [8.72, 6.816, 8.87, 10.00], [8.87, 8.45, 9.77, 8.60],
        # stair balustrades
        [6.47, 5.10, 6.62, HEAD_Y], [WELL[0], HL[1], WELL[1], FOOT_Y],
        # lounge | bedroom 3, bedroom 3 | landing
        [1.069, 8.85, 5.76, 9.00], [5.61, 8.85, 5.76, 10.00],
        # bath 3 (behind F-W05)
        [4.36, 10.85, 5.76, 11.00], [4.36, 10.85, 4.46, 13.353], [5.76, 11.95, 5.91, 12.966],
        # study (over the kitchen: dry) | landing
        [7.66, 9.85, 8.87, 10.00],
    ] + lift_walls()
    ops = [
        door("F-D1", [4.80, 3.00, 4.90, 3.90], "y", kind="sliding_door", near="Main bath"),
        door("F-D2", [5.55, 4.87, 6.45, 5.10], "x", near="Main bedroom"),
        door("F-D3", [8.87, 4.87, 9.77, 5.10], "x", kind="opening", near="Dressing"),
        door("F-D4", [4.75, 8.85, 5.65, 9.00], "x", near="Bedroom 3"),
        door("F-D5", [4.60, 10.85, 5.50, 11.00], "x", near="Bath 3"),
        door("F-D6", [8.72, 8.80, 8.87, 9.70], "y", near="Study"),
        door("F-L1", LIFT_DOOR, "x", near="Lift"),
        door("F-I1", [8.95, 8.45, 9.70, 8.60], "x", kind="window", sill=0.9, near="study: borrowed light from the slot"),
        door("F-I2", [2.60, 2.90, 3.70, 3.00], "x", kind="window", sill=1.8, head=2.1,
             near="Main bath: frosted clerestory borrowing light from the Park Lounge's glazed corner"),
        ext("F-W11", [9.771, 3.20, 9.919, 4.40], "y", sill=1.5, head=2.30,
            near="Main bedroom: high +x window for cross-ventilation; deep reveal or louvre against SSW sun"),
    ]
    rooms = [
        room("Park Lounge", [2.40, 6.80], "lounge", [[0.86, 1.35, 3.806, 2.90], [1.069, 2.90, 2.40, 5.10],
                                                     [1.069, 5.10, 6.47, 8.85]]),
        room("Stair and lift landing", [7.10, 9.30], "circulation", [[5.76, HEAD_Y, 8.72, 9.85]]),
        room("Stair", [8.22, 7.00], "stair", [[LANE_B[0], HL[0], LANE_A[1], FOOT_Y]]),
        room("Lift", [6.75, 10.90], "lift", [LIFT_CLR]),
        room("Main bedroom", [5.50, 2.10], "bedroom", [[3.956, 1.35, 6.17, 2.90], [4.90, 2.90, 6.17, 4.87],
                                                       [6.17, 2.249, 9.77, 4.87]]),
        room("Main bath", [3.60, 3.90], "bath", [[2.50, 3.00, 4.80, 4.87]]),
        room("Dressing", [9.30, 5.90], "store", [[8.87, 5.10, 9.77, 6.665]]),
        room("Light slot", [9.30, 7.70], "void", [[8.87, 6.816, 9.77, 8.45]]),
        room("Bedroom 3", [3.00, 11.50], "bedroom", [[1.069, 9.00, 4.36, 12.966], [4.36, 9.00, 5.61, 10.85],
                                                     [1.802, 12.966, 4.36, 13.353]]),
        room("Bath 3", [5.10, 12.00], "bath", [[4.46, 11.00, 5.76, 12.966], [4.46, 12.966, 5.714, 13.353]]),
        room("Study", [9.00, 11.50], "study", [[7.66, 10.00, 9.77, 12.966], [8.87, 8.60, 9.77, 10.00],
                                               [5.91, 11.95, 7.66, 12.966]]),
        room("Balcony", [7.5641, 1.6848], "balcony", [], outdoor=True),
        room("Planter", [9.3517, 1.7018], "balcony", [], outdoor=True),
    ]
    furn = [
        {"t": "bed", "rect": [7.25, 2.87, 9.05, 4.85], "head": "+y"},
        {"t": "wardrobe", "rect": [4.92, 3.95, 5.50, 4.85]},
        {"t": "wardrobe", "rect": [6.50, 4.27, 7.20, 4.85]},
        {"t": "wardrobe", "rect": [9.17, 5.15, 9.75, 6.62]},
        {"t": "shower", "rect": [2.52, 3.80, 3.55, 4.85]},
        {"t": "wc", "at": [4.50, 4.55], "face": "-x"},
        {"t": "sink", "at": [2.85, 3.25], "label": "wall-hung, knee space"},
        {"t": "sofa", "rect": [1.15, 1.45, 3.10, 2.00], "label": "window seat"},
        {"t": "table", "rect": [1.40, 2.20, 2.10, 2.80]},
        {"t": "sofa", "rect": [1.12, 3.20, 1.70, 4.70], "label": "chaise, facing the corner glass"},
        {"t": "sofa", "rect": [3.10, 5.70, 3.65, 7.90]},
        {"t": "table", "rect": [2.00, 6.20, 2.80, 7.40]},
        {"t": "desk", "rect": [1.12, 7.70, 1.72, 8.75], "face": "-x"},
        {"t": "cabinet", "rect": [2.70, 8.30, 4.00, 8.84], "label": "tea pantry"},
        {"t": "bed", "rect": [2.45, 10.95, 4.25, 12.95], "head": "+y"},
        {"t": "wardrobe", "rect": [1.12, 10.95, 1.72, 12.90]},
        {"t": "wc", "at": [4.80, 11.45], "face": "+x"},
        {"t": "shower", "rect": [5.00, 12.15, 5.82, 12.95]},
        {"t": "sink", "at": [5.50, 11.35]},
        {"t": "desk", "rect": [9.17, 8.70, 9.75, 9.90], "face": "+x"},
        {"t": "cabinet", "rect": [7.70, 10.03, 8.84, 10.48], "label": "books"},
        {"t": "sofa", "rect": [9.15, 11.40, 9.73, 12.90]},
        {"t": "cabinet", "rect": [6.00, 12.36, 7.60, 12.94], "label": "linen"},
    ]
    if OPTION == "S":
        return option_s(walls, ops, rooms, furn)
    return walls, ops, rooms, furn


# Option S (for the owner to choose, not the team design): the main suite takes the whole street front, including
# the glazed park corner; the Park Lounge shrinks to the back of the floor (F-W03 only). Only the first floor differs.
S_SUITE_WALLS = [[1.069, 4.87, 9.77, 5.10], [1.069, 2.90, 3.956, 3.00], [3.806, 3.00, 3.956, 4.87]]


def option_s(walls, ops, rooms, furn):
    m_walls = [[2.40, 4.87, 9.77, 5.10], [3.806, 1.35, 3.956, 2.90], [2.40, 2.90, 4.90, 3.00],
               [2.40, 3.00, 2.50, 4.87], [4.80, 3.00, 4.90, 4.87]]
    walls = [w for w in walls if w not in m_walls] + S_SUITE_WALLS
    ops = [o for o in ops if o["id"] not in ("F-D1", "F-I2")] + [
        door("F-D1", [3.806, 3.25, 3.956, 4.15], "y", kind="sliding_door", near="Main bath"),
        door("F-I2", [1.25, 2.90, 3.70, 3.00], "x", kind="window", sill=1.8, head=2.1,
             near="Main bath: frosted clerestory borrowing light from the bedroom's glazed park corner"),
    ]
    rooms = [r for r in rooms if r["name"] not in ("Park Lounge", "Main bedroom", "Main bath")] + [
        room("Family lounge", [2.40, 6.80], "lounge", [[1.069, 5.10, 6.47, 8.85]]),
        room("Main bedroom", [5.00, 2.40], "bedroom", [[0.86, 1.35, 3.806, 2.90], [3.806, 1.35, 6.17, 4.87],
                                                       [6.17, 2.249, 9.77, 4.87]]),
        room("Main bath", [2.40, 3.90], "bath", [[1.069, 3.00, 3.806, 4.87]]),
    ]
    suite_m = {"bed", "wardrobe", "shower", "wc", "sink"}
    keep = [f for f in furn if not (f["t"] in suite_m and (f.get("rect") or [f.get("at", [9, 9])[0]] * 4)[0] < 7.3
                                    and (f.get("rect") or [0, f.get("at", [0, 9])[1]] * 2)[1] < 5.0)]
    keep = [f for f in keep if f.get("label") not in ("window seat", "chaise, facing the corner glass")
            and not (f["t"] == "table" and f["rect"][1] < 3.0)]
    furn = keep + [
        {"t": "bed", "rect": [7.25, 2.87, 9.05, 4.85], "head": "+y"},
        {"t": "wardrobe", "rect": [6.50, 4.27, 7.20, 4.85]},
        {"t": "wardrobe", "rect": [3.98, 4.25, 5.45, 4.85]},
        {"t": "sofa", "rect": [1.15, 1.45, 2.45, 2.05], "label": "armchairs"},
        {"t": "table", "rect": [2.70, 1.55, 3.30, 2.15]},
        {"t": "shower", "rect": [1.10, 3.05, 2.20, 4.82]},
        {"t": "wc", "at": [3.50, 4.55], "face": "-x"},
        {"t": "sink", "at": [2.70, 3.25]},
    ]
    return walls, ops, rooms, furn


# ---------------------------------------------------------------- second floor
def second():
    walls = [
        # close the as-drawn gap in the outline at x 0.92, y 7.20-8.85 (S-W06 sits in it)
        [0.919, 7.20, 1.069, 8.851], [0.919, 7.20, 1.67, 7.35],
        # stair balustrades and the cap at the end of the flight-1 hole
        [6.47, 5.10, 6.62, HEAD_Y], [WELL[0], HL[1], WELL[1], FOOT_Y], [WELL[0], FOOT_Y, 8.72, FOOT_Y + 0.10],
        # party lounge | bedroom 4, bedroom 4 | landing
        [1.069, 8.85, 5.76, 9.00], [5.61, 8.85, 5.76, 10.00],
        # shared vestibule: lounge -> vestibule -> Bath 4 (dual-use) or Bedroom 4 (lockable)
        [4.36, 9.00, 4.51, 10.85],
        # bath 4 (behind S-W02)
        [4.36, 10.85, 5.76, 11.00], [4.36, 10.85, 4.46, 13.355], [5.76, 11.95, 5.91, 12.967],
        # bar pantry | landing
        [7.66, 9.85, 8.72, 10.00],
    ] + lift_walls()
    ops = [
        {"id": "S-W06", "kind": "window", "rect": [0.919, 7.35, 1.069, 8.851], "axis": "y", "sill": 0.9, "head": H,
         "exterior": True, "width_m": 1.501,
         "near": "closes the as-drawn gap in the outline (house.json has no wall here); match the elevation"},
        door("S-D1", [4.62, 8.85, 5.52, 9.00], "x", near="Bath 4 vestibule"),
        door("S-D5", [4.36, 9.40, 4.51, 10.30], "y", near="Bedroom 4"),
        door("S-D2", [4.60, 10.85, 5.50, 11.00], "x", near="Bath 4"),
        door("S-D3", [7.76, 9.85, 8.66, 10.00], "x", near="Laundry, bar pantry and store"),
        door("S-L1", LIFT_DOOR, "x", near="Lift"),
    ]
    rooms = [
        room("Party lounge", [3.60, 6.60], "lounge", [[1.82, 5.10, 6.47, 7.35], [1.069, 7.35, 6.47, 8.85]]),
        room("Stair and lift landing", [7.10, 9.30], "circulation", [[5.76, HEAD_Y, 8.72, 9.85]]),
        room("Stair", [8.22, 7.00], "stair", [[LANE_B[0], HL[0], LANE_A[1], FOOT_Y]]),
        room("Lift", [6.75, 10.90], "lift", [LIFT_CLR]),
        room("Bedroom 4", [3.00, 11.50], "bedroom", [[1.069, 9.00, 4.36, 12.967], [1.802, 12.967, 4.36, 13.355]]),
        room("Bath 4 vestibule", [5.06, 9.90], "circulation", [[4.51, 9.00, 5.61, 10.85]]),
        room("Bath 4", [5.10, 12.00], "bath", [[4.46, 11.00, 5.76, 12.967], [4.46, 12.967, 5.713, 13.355]]),
        room("Laundry, bar pantry and store", [9.00, 11.80], "store",
             [[7.66, 10.566, 9.771, 12.967], [7.66, 10.00, 8.719, 10.566], [5.91, 11.95, 7.66, 12.967]]),
        room("Passageway", [9.3674, 6.2145], "terrace", [], outdoor=True),
        room("Outdoor Party Area/Lounge", [4.9825, 3.5695], "terrace", [], outdoor=True),
    ]
    furn = [
        {"t": "sofa", "rect": [1.15, 7.45, 1.70, 8.80]},
        {"t": "sofa", "rect": [1.90, 5.20, 3.90, 5.75]},
        {"t": "table", "rect": [2.30, 6.20, 3.40, 7.00]},
        {"t": "counter", "rect": [5.90, 7.10, 6.45, 8.30]},
        {"t": "bed", "rect": [2.45, 10.95, 4.25, 12.95], "head": "+y"},
        {"t": "wardrobe", "rect": [1.12, 10.95, 1.72, 12.90]},
        {"t": "wc", "at": [4.80, 11.45], "face": "+x"},
        {"t": "shower", "rect": [5.00, 12.15, 5.82, 12.95]},
        {"t": "sink", "at": [5.50, 11.35]},
        {"t": "counter", "rect": [9.17, 10.70, 9.75, 12.90]},
        {"t": "machine", "rect": [9.17, 12.30, 9.75, 12.90], "label": "washer"},
        {"t": "sink", "at": [9.46, 11.40]},
        {"t": "cabinet", "rect": [6.00, 12.36, 7.60, 12.94], "label": "terrace store"},
    ]
    return walls, ops, rooms, furn


# ---------------------------------------------------------------- assemble
def build():
    base = json.loads((SRC / "house.json").read_text(encoding="utf-8"))
    out = {k: copy.deepcopy(v) for k, v in base.items() if k not in ("levels", "stair", "voids")}
    out["about"] = ("West Villa 55 interior redesign by architects A, B and C (team review, 2D only). House.json "
                    "schema; exterior walls and openings copied verbatim from house.json. Built by "
                    "CAD/3D/tools/redesign_build.py.")
    out["levels"] = {}
    makers = {"ground": ground, "first": first, "second": second}
    for k in ("ground", "first", "second"):
        L = base["levels"][k]
        walls, ops, rooms, furn = makers[k]()
        kept = [L["walls"][i] for i in KEEP[k]] + PATCH[k]
        kept_ops = [o for o in L["openings"] if o.get("exterior") or o["id"] in KEEP_OPEN]
        lv = {key: copy.deepcopy(val) for key, val in L.items() if key not in ("walls", "openings", "rooms")}
        lv["walls"] = kept + [[round(v, 3) for v in grow(w)] for w in walls]
        lv["openings"] = kept_ops + ops
        lv["rooms"] = rooms
        lv["furniture"] = furn
        out["levels"][k] = lv

    steps = stair_steps()
    hole = [[round(x, 3), round(y, 3)] for x, y in SLAB_HOLE]
    zs = {k: base["levels"][k]["floor_z"] for k in ("ground", "first", "second")}
    out["stairs"] = []
    for a, b in (("ground", "first"), ("first", "second")):
        out["stairs"].append({
            "name": f"{a}-{b}", "from_levels": [a, b], "risers": 19,
            "riser_h": round((zs[b] - zs[a]) / 19, 4), "tread": TREAD, "clear_width": 1.0,
            "steps": copy.deepcopy(steps), "slab_hole": hole, "tread_thickness": 0.18, "rail_height": 0.9,
            "turn": "clockwise ascent: up the +x lane towards the street, half-landing, back up the -x lane",
        })
    out["stair"] = {  # house.json-style copy of the ground-first flight for older tools
        "risers": 19, "treads": [s["poly"] for s in steps], "spine": [WELL[0], HL[1], WELL[1], FOOT_Y],
        "slab_hole": hole, "from_levels": ["ground", "first"], "tread_thickness": 0.18, "rail_height": 0.9,
    }
    out["lift"] = {
        "shaft": LIFT_CLR, "shaft_outer": LIFT_OUT, "car": [1.10, 1.40], "door_side": "-y", "door_w": 0.90,
        "door_rect": LIFT_DOOR, "levels": ["ground", "first", "second"],
        "note": "Machine-room-less home lift, wheelchair car 1.10 x 1.40 m, 0.90 m door on every floor onto the "
                "stair-and-lift landing. Overhead above the second floor is about 2.9 m: confirm with the supplier "
                "or allow a low roof upstand (hidden by the 0.9 m parapet).",
    }
    out["voids"] = [
        {"name": "Light slot (walk-on glass passage above)", "rect": [8.87, 6.816, 9.77, 8.45],
         "through_levels": ["first", "second"], "skylight_on": "second floor walk-on glass passage"},
        {"name": "Walk-on glass over the study", "rect": [8.87, 8.60, 9.77, 9.93],
         "through_levels": ["second"], "skylight_on": "second floor walk-on glass passage (rooflight to the F study)"},
        {"name": "Brahmasthan light-well", "rect": [4.10, 5.80, 5.30, 8.00], "through_levels": ["first"],
         "skylight_on": "second floor walk-on glass; roof lantern above"},
    ]
    out["design"] = {
        "main_suite": "Main bedroom",
        "main_suite_level": "first",
        "bedrooms": [["ground", "Guest bedroom"], ["first", "Main bedroom"], ["first", "Bedroom 3"],
                     ["second", "Bedroom 4"]],
        "roof_lights": [
            {"name": "Brahmasthan lantern", "rect": [4.10, 5.80, 5.30, 8.00], "level": "roof",
             "glazing": "vertical glazing on the faces towards true N and NE (the -x side); insulated opaque top; "
                        "opening vents for stack ventilation",
             "upstand_max": 0.6, "curb": 0.3},
        ],
        "roof_services": [
            {"t": "tank", "rect": [6.90, 5.30, 8.50, 6.60], "level": "roof",
             "note": "Low-profile overhead tank (about 1.6 x 1.3 x 0.85 m, ~1,600 L) on the slab over the stair, in the S/SW; "
                     "kept under the 0.9 m roof parapet so the street roof profile is unchanged"},
            {"t": "solar", "rect": [6.90, 6.90, 8.60, 8.50], "level": "roof",
             "note": "Solar water heater, low tilt, S/SW, beside the tank and under the parapet line"},
        ],
        "lofts": [
            {"level": "ground", "over": "Guest bath (dual-use)", "rect": [4.97, 1.35, 6.77, 3.30], "z": 2.1},
            {"level": "ground", "over": "Guest anteroom", "rect": [4.97, 3.45, 6.77, 4.951], "z": 2.1},
            {"level": "first", "over": "Main bath", "rect": [2.50, 3.00, 4.80, 4.87], "z": 2.1},
            {"level": "first", "over": "Dressing", "rect": [8.87, 5.10, 9.77, 6.665], "z": 2.1},
            {"level": "first", "over": "Bath 3", "rect": [4.46, 11.00, 5.76, 12.966], "z": 2.1},
            {"level": "second", "over": "Bath 4", "rect": [4.46, 11.00, 5.76, 12.967], "z": 2.1},
            {"level": "second", "over": "Bath 4 vestibule", "rect": [4.51, 9.00, 5.61, 10.85], "z": 2.1},
        ],
        "walk_on_glass": [{"level": "second", "rect": [4.10, 5.80, 5.30, 8.00], "over": "Brahmasthan light-well"}],
        "notes": [
            "Couple's day on the first floor: Park Lounge on the glazed park corner, main suite (bed in the SW, "
            "bedroom widened into the 3.5 m deep fin zone), study, tea pantry; the lift joins it to the "
            "ground-floor kitchen, living and pooja.",
            "v5 (owner-approved facade freedoms): porch service door G-D8 into the hall; kitchen +x window G-W08; "
            "scullery +y window G-W09; main bedroom +x window F-W11. The -y and -x facades are unchanged.",
            "Ground-floor fallback: the guest bedroom, anteroom and kerb-free dual-use bath become the couple's "
            "suite if they can no longer use the lift.",
            "Nothing wet sits over the kitchen or the pooja. Baths 3 and 4 sit over the living + dining: sunk, tanked "
            "slab with an accessible soffit trap.",
        ],
    }
    return out


def main():
    global OPTION
    import sys
    dest = OUT
    if "--option" in sys.argv:
        OPTION = sys.argv[sys.argv.index("--option") + 1]
        dest = OUT.with_name(f"house_redesign_option_{OPTION}.json")
    out = build()
    if OPTION:
        out["design"]["option"] = OPTION
        out["about"] += f" OPTION {OPTION}: an alternative for the owner, not the team design (see DESIGN.md)."
    dest.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    n = {k: (len(v["walls"]), len(v["openings"]), len(v["rooms"])) for k, v in out["levels"].items()}
    print(f"wrote {dest.relative_to(HERE.parent.parent.parent)}: walls/openings/rooms per level {n}")


if __name__ == "__main__":
    main()
