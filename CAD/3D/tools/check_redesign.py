#!/usr/bin/env python3
"""
Independent checks for the Villa 55 interior redesign (CAD/3D/source/review/house_redesign.json).

    python3 CAD/3D/tools/check_redesign.py                      # redesign vs house.json
    python3 CAD/3D/tools/check_redesign.py --design FILE        # any file in the house.json schema
    python3 CAD/3D/tools/check_redesign.py --baseline           # run the same checks on the as-drawn plan
    python3 CAD/3D/tools/check_redesign.py --json out.json      # machine-readable results too

Everything is measured from the geometry, not from labels or declared sizes. Each level is rasterised at
2 cm: walls and openings are barriers, and every room is the connected free area around its label
point ("at"), clipped to the floor outline, minus voids and stair slab holes. So the areas and widths are
clear internal dimensions, and a room without walls or a door shows up as merged or unreachable.

Checks (FAIL = must fix, WARN = flag in the report, INFO = evidence):
  1. Facade: plot, floor outlines, porch steps, terrace and roof line identical; every opening that faces
     outside (outside the outline or onto an as-drawn outdoor room: porch, parking, balcony, passage,
     terrace) identical in kind, position, sill and head; the outer 0.12 m of every external wall still
     wall; no new opening or wall in the outside or outdoor areas.
     Owner's approval (14.12.2026, default): openings on walls facing +x or +y may be added, moved or
     removed (listed as INFO), and new doors may open onto the car porch (ground, x < 4.82, y < 4.95).
     Anything else facing -x or -y (street and park corner, main door, porch windows) must stay identical.
     --strict-facade restores the original rule (every facade opening identical).
  2. Rooms: every label point lies in a free cell; NBC 2016 / BBMP minimum areas and widths by room type;
     every room reachable through doors from the main door (ground) or the stair/lift (upper floors).
  3. Bedrooms: at least 4 qualifying bedrooms (enclosed, door, window to outside >= 1/10 floor area,
     >= 9.5 m2, clear width >= 2.4 m, not reached only through another bedroom).
  4. Stair(s): every floor linked; riser <= 0.19 (WARN > 0.165 for elderly residents), tread >= 0.25,
     2R+T 0.55-0.70, <= 12 risers per flight, landings >= flight width (FAIL) and >= 1.2 m (WARN: Annex B is
     accessibility, which 13.1.2 does not apply to private residences), clear width >= 1.0 m, no winders
     (elderly), headroom >= 2.2 m over every step, clear floor at the foot and the head, treads clear of walls.
  5. Lift: one shaft lining up on every floor (+-3 cm), clear shaft and car sizes for a wheelchair
     (car >= 1.10 x 1.40 m), a door >= 0.90 m on every floor opening onto circulation with a 1.5 m turning
     square in front, overhead noted.
  6. Wet areas: WC on G and F (S optional, owner update), bath beside each bedroom, no wet room over a kitchen or pooja (FAIL)
     or over a bedroom/living/dining (WARN), stacking ratio, every bath/WC with a wall open to external
     air (NBC 12.4.3(a), FAIL) or a ventilator >= 0.3 m2 (side >= 0.3 m, 12.4.3(f)) onto a declared
     design.vent_shafts shaft open to the sky (PASS if the shaft meets the 8.2.5(b) table, 1.2 m2 / 0.9 m up
     to 10 m; WARN for a one-slab ceiling duct straight to an open terrace), kitchen window.
  7. Ageing in place and daylight: door widths on the couple's route (>= 0.90 m), daylight (window or
     skylight) in every habitable room, window-to-floor ratios.
  9. Clearances: furniture and fixtures clear of walls, stairs, voids and the lift shaft; a clear
     0.75 m approach on both sides of every door and walk-through opening, free of furniture and walls
     (a 0.9 m clear stretch for wide openings); hinged doors need a clear leaf-swing square on one side;
     a new exterior door above the outside ground needs steps or a ramp drawn outside it (furniture "steps"
     or design.service_steps); a door's "opens_into" side must take a w x w leaf square; design.door_leaves
     limits a glazed screen's door to its leaf; under-stair furniture must sit below the soffit; glass with a
     low sill in front of a stair opening or void must be fixed and rated as a 1.0 m guard (or have its leaf
     away from it), and opening windows over a drop need a restrictor (WARN); a gate at the head of every
     upper descending flight; WC centreline >= 0.40 m from a side wall and >= 0.60 m clear in front (WARN);
     kitchen to dining by an open boundary or <= 2 doors, and the hob-to-dining-table walk (0.4 m body width);
     clear floor in front of fixtures (sink, hob, counter, machine 0.75 m; WC 0.60 m; thin screens count);
     sliding leaves park along a wall; a 0.75 m clear route inside each bedroom from the foot of either long side
     of the bed to the bedroom-side approach of every door towards its bath.
  8. Evidence for the scores: which room each facade opening serves, areas, circulation share, Vastu
     zone (house grid, door side = N) and true bearing of every room.

Norms used (the numbers live in NORMS below so they can be checked and changed):
  NBC 2016 Part 3 ("requirements of parts of buildings"): habitable room >= 9.5 m2 and width
  >= 2.4 m (one room), other habitable rooms >= 7.5 m2 / 2.1 m; kitchen >= 5.0 m2 / 1.8 m; bathroom
  >= 1.8 m2 / 1.2 m; WC >= 1.1 m2 / 0.9 m; combined bath + WC >= 2.8 m2 / 1.2 m; openings >= 1/10 of
  floor area. The BBMP Building Bye-laws 2003 set comparable residential minimums. These values are
  quoted from the codes as commonly applied; verify the clause text before relying on them for approval.
  NBC 2016 Part 4 (residential stairs): clear width >= 1.0 m, riser <= 190 mm, tread >= 250 mm,
  NBC 2016 Pt 3 12.18.1: <= 12 risers per flight; Annex B-6.3.1(e): landings >= 1.2 m in a one/two-family
  dwelling (advisory, see 13.1.2); 12.4.3(a)/(f) and 8.2.5(b): bath/WC ventilation; 12.11: guards and
  parapets 1.0-1.2 m; headroom >= 2.2 m. NBC 2016 Annex B / Harmonised Guidelines 2021: lift car
  >= 1.10 x 1.40 m, door >= 0.90 m. Standard library only.
"""
import argparse
import json
import math
import pathlib
import sys
from array import array
from collections import deque

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent / "source"
LEVELS = ["ground", "first", "second"]
RES = 0.02                     # raster cell, m
GX0, GY0, GX1, GY1 = -0.6, -0.6, 11.4, 14.4
W = int(round((GX1 - GX0) / RES))
H = int(round((GY1 - GY0) / RES))
CELL = RES * RES

NORMS = {
    "habitable_main": (9.5, 2.4),      # NBC 2016 Pt 3 / BBMP 2003: at least one habitable room
    "habitable_other": (7.5, 2.1),
    "bedroom": (9.5, 2.4),             # every bedroom held to the main-room minimum
    "kitchen": (5.0, 1.8),
    "bath": (2.8, 1.2),                # combined bath + WC
    "shower": (1.8, 1.2),
    "wc": (1.1, 0.9),
    "window_ratio": 0.10,              # openings >= 1/10 floor area
    "stair_width": 1.0, "riser_max": 0.19, "riser_elderly": 0.165, "tread_min": 0.25,
    "two_r_t": (0.55, 0.70), "risers_per_flight": 12, "landing_min": 1.2, "headroom": 2.2,
    "lift_car": (1.10, 1.40), "lift_door": 0.90, "lift_running_clearance": (0.30, 0.30),
    "route_door": 0.90,                # clear opening on the couple's route (main door, suite, bath, lift)
    "door_min": 0.75,
    "slab": 0.15, "roof_z": 9.51,
}

TYPE_WORDS = [  # first match wins; explicit room["type"] overrides
    ("lift", ["lift"]),
    ("stair", ["stair"]),
    ("void", ["void", "cut-out", "cutout", "light slot", "light well", "lightwell", "double-height", "double height"]),
    ("bay", ["bay window", "window seat"]),
    ("outdoor", ["balcony", "terrace", "porch", "parking", "planter", "outdoor", "deck", "garden", "yard", "court",
                 "passageway", "entry"]),
    ("store", ["closet", "wardrobe", "dress", "store", "linen", "shoe", "pantry", "storage"]),
    ("wc", ["powder", "wc"]),
    ("bath", ["toilet", "bath", "shower", "ensuite", "en-suite"]),
    ("utility", ["utility", "laundry", "wash", "service"]),
    ("kitchen", ["kitchen", "scullery"]),
    ("pooja", ["pooja", "puja", "prayer", "mandir", "meditation"]),
    ("study", ["study", "office", "library", "flex"]),
    ("bedroom", ["bedroom", "suite", "master", "guest room", "bed room"]),
    ("dining", ["dining"]),
    ("living", ["living", "lounge", "family", "sitting", "party", "den", "park room"]),
    ("circulation", ["foyer", "lobby", "hall", "corridor", "landing", "gallery", "vestibule"]),
]
PRIORITY = ["bedroom", "kitchen", "living", "dining", "study", "pooja", "bath", "wc", "utility", "circulation", "store",
            "bay", "lift", "stair", "void", "outdoor", "other"]
CONNECT = {"door", "main_door", "opening", "arch", "sliding_door", "glass_door", "lift_door"}
HABITABLE = {"bedroom", "living", "dining", "study", "kitchen"}
WET = {"bath", "wc"}
OUTDOOR_TYPES = {"outdoor"}


USE_ALIAS = {"foyer": "circulation", "hall": "circulation", "lobby": "circulation", "landing": "circulation",
             "corridor": "circulation", "passage": "circulation", "anteroom": "circulation",
             "slot": "void", "lightwell": "void", "light-well": "void", "court": "void",
             "porch": "outdoor", "parking": "outdoor", "balcony": "outdoor", "terrace": "outdoor", "planter": "outdoor",
             "deck": "outdoor", "garden": "outdoor", "lounge": "living", "family": "living", "office": "study",
             "dressing": "store", "closet": "store", "wardrobe": "store", "pantry": "store", "toilet": "bath",
             "powder": "wc", "laundry": "utility", "scullery": "kitchen", "puja": "pooja"}


def rtype(room):
    if room.get("type") or room.get("use"):
        t = (room.get("type") or room.get("use")).lower()
        return USE_ALIAS.get(t, t)
    n = room["name"].lower()
    for t, words in TYPE_WORDS:
        if any(w in n for w in words):
            return t
    return "other"


# ------------------------------------------------------------------------------ raster

def ci(x):
    return int(math.floor((x - GX0) / RES))


def cj(y):
    return int(math.floor((y - GY0) / RES))


def cx(i):
    return GX0 + (i + 0.5) * RES


def cy(j):
    return GY0 + (j + 0.5) * RES


def fill_rect(arr, r, val=1):
    x0, y0, x1, y1 = min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])
    i0, i1 = max(0, int(round((x0 - GX0) / RES))), min(W, int(round((x1 - GX0) / RES)))
    j0, j1 = max(0, int(round((y0 - GY0) / RES))), min(H, int(round((y1 - GY0) / RES)))
    if i1 <= i0:
        i1 = min(W, i0 + 1)
    if j1 <= j0:
        j1 = min(H, j0 + 1)
    row = bytes([val]) * (i1 - i0)
    for j in range(j0, j1):
        arr[j * W + i0:j * W + i1] = row


def rect_cells(r):
    x0, y0, x1, y1 = min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])
    i0, i1 = max(0, int(round((x0 - GX0) / RES))), min(W, int(round((x1 - GX0) / RES)))
    j0, j1 = max(0, int(round((y0 - GY0) / RES))), min(H, int(round((y1 - GY0) / RES)))
    return i0, j0, max(i1, i0 + 1), max(j1, j0 + 1)


def fill_poly(arr, pts, val=1):
    n = len(pts)
    for j in range(H):
        y = cy(j)
        xs = []
        for k in range(n):
            (xa, ya), (xb, yb) = pts[k], pts[(k + 1) % n]
            if (ya <= y < yb) or (yb <= y < ya):
                xs.append(xa + (y - ya) * (xb - xa) / (yb - ya))
        xs.sort()
        for a, b in zip(xs[0::2], xs[1::2]):
            i0, i1 = max(0, int(math.ceil((a - GX0) / RES - 0.5))), min(W, int(math.floor((b - GX0) / RES - 0.5)) + 1)
            if i1 > i0:
                arr[j * W + i0:j * W + i1] = bytes([val]) * (i1 - i0)


def poly_bbox(p):
    xs, ys = [q[0] for q in p], [q[1] for q in p]
    return [min(xs), min(ys), max(xs), max(ys)]


def is_rect(p):
    if len(p) != 4:
        return False
    xs = sorted(set(round(q[0], 3) for q in p))
    ys = sorted(set(round(q[1], 3) for q in p))
    return len(xs) == 2 and len(ys) == 2


def dilate(mask, r):
    """Chebyshev dilation of a 0/1 bytearray by r cells (separable running counts)."""
    tmp = bytearray(W * H)
    for j in range(H):
        base = j * W
        row = mask[base:base + W]
        pre = [0] * (W + 1)
        s = 0
        for i in range(W):
            s += row[i]
            pre[i + 1] = s
        for i in range(W):
            if pre[min(W, i + r + 1)] - pre[max(0, i - r)]:
                tmp[base + i] = 1
    out = bytearray(W * H)
    for i in range(W):
        col = tmp[i::W]
        pre = [0] * (H + 1)
        s = 0
        for j in range(H):
            s += col[j]
            pre[j + 1] = s
        for j in range(H):
            if pre[min(H, j + r + 1)] - pre[max(0, j - r)]:
                out[j * W + i] = 1
    return out


def close1(mask):
    """Morphological closing by one cell: fills one-cell cracks between touching rectangles."""
    d = dilate(mask, 1)
    inv = bytearray(1 - v for v in d)
    e = dilate(inv, 1)
    out = bytearray(1 - v for v in e)
    for k in range(W * H):          # never remove original barrier cells
        if mask[k]:
            out[k] = 1
    return out


class Level:
    """One floor of one house, rasterised."""

    def __init__(self, house, key):
        self.key = key
        self.d = house["levels"][key]
        self.z = self.d["floor_z"]
        self.inside = bytearray(W * H)
        for ring in self.d["floor_outline"]:
            fill_poly(self.inside, ring)
        self.wall = bytearray(W * H)
        for w in self.d["walls"]:
            fill_rect(self.wall, w)
        self.barrier = bytearray(self.wall)
        for o in self.d["openings"]:
            if not (o.get("in_ceiling") or o.get("axis") == "z"):     # ceiling louvres are not plan barriers
                fill_rect(self.barrier, o["rect"])
        # close hairline gaps (< 1 cell, e.g. a wall ending at 9.770 against one starting at 9.771)
        self.wall = close1(self.wall)
        self.barrier = close1(self.barrier)
        # holes in this floor: voids passing through it, and slab holes of stairs arriving here
        self.hole = bytearray(W * H)
        for v in house.get("voids", []):
            if key in v.get("through_levels", []):
                fill_rect(self.hole, v["rect"])
        for st in stairs_of(house):
            if st["from_levels"][1] == key:
                hole = st.get("slab_hole") or None
                if hole:
                    fill_poly(self.hole, hole)
                else:
                    for p in st["steps"]:
                        fill_poly(self.hole, p["poly"])
        self.label = array("i", [0]) * (W * H)
        self.sizes = {}
        self._label()

    def _label(self):
        """Label connected free cells inside the floor outline; walls, openings and the outline edge are barriers."""
        lab, bar, ins = self.label, self.barrier, self.inside
        n = 0
        self.open_edge = bytearray(W * H)    # inside cells touching outside space with no wall or opening
        for start in range(W * H):
            if bar[start] or lab[start] or not ins[start]:
                continue
            n += 1
            lab[start] = n
            q = deque([start])
            cnt = 0
            while q:
                k = q.popleft()
                cnt += 1
                i = k % W
                for nb in (k - 1 if i > 0 else -1, k + 1 if i < W - 1 else -1, k - W, k + W):
                    if not (0 <= nb < W * H) or bar[nb]:
                        continue
                    if not ins[nb]:
                        self.open_edge[k] = 1
                        continue
                    if not lab[nb]:
                        lab[nb] = n
                        q.append(nb)
            self.sizes[n] = cnt
        self.outside_labels = set()

    def label_at(self, x, y):
        i, j = ci(x), cj(y)
        if not (0 <= i < W and 0 <= j < H):
            return 0
        k = j * W + i
        if not self.barrier[k]:
            return self.label[k]
        for r in range(1, 4):        # label point a few cm inside a wall: look around
            for dj in range(-r, r + 1):
                for di in range(-r, r + 1):
                    kk = (j + dj) * W + (i + di)
                    if 0 <= kk < W * H and not self.barrier[kk]:
                        return -self.label[kk]   # negative = had to move
        return 0

    def region_cells(self, lab):
        return [k for k in range(W * H) if self.label[k] == lab]

    def labels_touching(self, rect, pad=3):
        i0, j0, i1, j1 = rect_cells(rect)
        out = {}
        for j in range(max(0, j0 - pad), min(H, j1 + pad)):
            for i in range(max(0, i0 - pad), min(W, i1 + pad)):
                l = self.label[j * W + i]
                if l and not self.barrier[j * W + i]:
                    out[l] = out.get(l, 0) + 1
        return out


def stairs_of(house):
    """Normalise to a list of {from_levels, risers, steps:[{poly, kind}], slab_hole, tread_thickness}."""
    raw = house.get("stairs")
    if raw is None:
        raw = [house["stair"]] if house.get("stair") else []
    out = []
    for s in raw:
        steps = []
        if s.get("steps"):
            for p in s["steps"]:
                steps.append({"poly": p["poly"] if isinstance(p, dict) else p,
                              "kind": (p.get("kind") if isinstance(p, dict) else None)})
        else:
            for p in s.get("treads", []):
                steps.append({"poly": p, "kind": None})
        for p in steps:
            if p["kind"] is None:
                if not is_rect(p["poly"]):
                    p["kind"] = "winder"
                else:
                    b = poly_bbox(p["poly"])
                    p["kind"] = "landing" if min(b[2] - b[0], b[3] - b[1]) >= 0.8 else "tread"
        out.append({"from_levels": s.get("from_levels", ["ground", "first"]), "risers": s["risers"], "steps": steps,
                    "slab_hole": s.get("slab_hole"), "tread_thickness": s.get("tread_thickness", 0.18),
                    "name": s.get("name", "-".join(s.get("from_levels", ["ground", "first"])))})
    return out


# ------------------------------------------------------------------------------ results

class Report:
    def __init__(self):
        self.items = []

    def add(self, section, status, msg, **data):
        self.items.append({"section": section, "status": status, "msg": msg, **data})

    def counts(self):
        c = {"PASS": 0, "WARN": 0, "FAIL": 0, "INFO": 0}
        for it in self.items:
            c[it["status"]] += 1
        return c

    def text(self, quiet=False):
        lines, sec = [], None
        for it in self.items:
            if quiet and it["status"] in ("PASS", "INFO"):
                continue
            if it["section"] != sec:
                sec = it["section"]
                lines.append(f"\n== {sec}")
            lines.append(f"  [{it['status']}] {it['msg']}")
        c = self.counts()
        lines.append(f"\nSUMMARY: {c['PASS']} pass, {c['WARN']} warn, {c['FAIL']} fail, {c['INFO']} info")
        return "\n".join(lines)


def near(a, b, tol=0.005):
    if a is None or b is None:
        return a == b
    if isinstance(a, list):
        return len(a) == len(b) and all(near(p, q, tol) for p, q in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tol
    return a == b


def side_of(o):
    x0, y0, x1, y1 = o["rect"]
    if o.get("axis") == "y":
        return "-x" if (x0 + x1) / 2 < 5.3 else "+x"
    return "-y" if (y0 + y1) / 2 < 7.0 else "+y"


def opening_area(o, heights):
    w = o.get("width_m") or max(abs(o["rect"][2] - o["rect"][0]), abs(o["rect"][3] - o["rect"][1]))
    head = o.get("head") if o.get("head") is not None else heights.get("door_head", 2.44)
    return w * max(0.0, head - (o.get("sill") or 0.0))


# ------------------------------------------------------------------------------ analysis of one house

class Analysis:
    def __init__(self, house):
        self.house = house
        self.lv = {k: Level(house, k) for k in LEVELS}
        self.rooms = {}      # level -> list of room dicts with region info
        for k in LEVELS:
            L = self.lv[k]
            out = []
            for r in L.d["rooms"]:
                lab = L.label_at(*r["at"])
                moved = lab < 0
                lab = abs(lab)
                out.append({"name": r["name"], "type": rtype(r), "at": r["at"], "label": lab, "moved": moved,
                            "raw": r})
            self.rooms[k] = out
        self._regions()

    def _regions(self):
        """Per level: region label -> stats (area net of holes, bbox, centroid, openings touching)."""
        self.reg = {}
        for k in LEVELS:
            L = self.lv[k]
            want = {r["label"] for r in self.rooms[k] if r["label"]}
            stats = {l: {"n": 0, "net": 0, "sx": 0.0, "sy": 0.0, "i0": W, "j0": H, "i1": 0, "j1": 0, "outside": 0}
                     for l in want}
            lab, inside, hole = L.label, L.inside, L.hole
            for kk in range(W * H):
                l = lab[kk]
                if l in stats:
                    s = stats[l]
                    i, j = kk % W, kk // W
                    s["n"] += 1
                    if L.open_edge[kk]:
                        s["outside"] += 1
                    if not hole[kk]:
                        s["net"] += 1
                    s["sx"] += i
                    s["sy"] += j
                    s["i0"], s["i1"] = min(s["i0"], i), max(s["i1"], i)
                    s["j0"], s["j1"] = min(s["j0"], j), max(s["j1"], j)
            for l, s in stats.items():
                s["area"] = s["net"] * CELL
                s["centroid"] = (cx(s["sx"] / max(1, s["n"])), cy(s["sy"] / max(1, s["n"])))
                s["bbox"] = [GX0 + s["i0"] * RES, GY0 + s["j0"] * RES, GX0 + (s["i1"] + 1) * RES, GY0 + (s["j1"] + 1) * RES]
                s["names"] = [r["name"] for r in self.rooms[k] if r["label"] == l]
                s["types"] = [r["type"] for r in self.rooms[k] if r["label"] == l]
                s["leaks"] = s["outside"] > 0
                s["type"] = min(s["types"], key=lambda t: PRIORITY.index(t) if t in PRIORITY else 99)
            # split shared regions between their label points (nearest label wins) for per-room areas
            by_lab = {}
            for idx, r in enumerate(self.rooms[k]):
                if r["label"]:
                    by_lab.setdefault(r["label"], []).append(idx)
            sub = array("h", [-1]) * (W * H)
            cnt = [0] * len(self.rooms[k])
            net = [0] * len(self.rooms[k])
            for kk in range(W * H):
                l = lab[kk]
                idxs = by_lab.get(l)
                if not idxs:
                    continue
                if len(idxs) == 1:
                    best = idxs[0]
                else:
                    x, y = cx(kk % W), cy(kk // W)
                    best = next((q for q in idxs for rc in (self.rooms[k][q]["raw"].get("rects") or [])
                                 if min(rc[0], rc[2]) <= x <= max(rc[0], rc[2]) and min(rc[1], rc[3]) <= y <= max(rc[1], rc[3])), None)
                    if best is None:
                        best = min(idxs, key=lambda q: (self.rooms[k][q]["at"][0] - x) ** 2 + (self.rooms[k][q]["at"][1] - y) ** 2)
                sub[kk] = best
                cnt[best] += 1        # gross: holes included, to compare with declared rects
                if not L.hole[kk]:
                    net[best] += 1    # net: floor you can stand on (no light-well, slot or stair opening)
            L.sub = sub
            for idx, r in enumerate(self.rooms[k]):
                r["sub_area"] = cnt[idx] * CELL
                r["net_area"] = net[idx] * CELL
            # openings -> regions
            ops = []
            for o in L.d["openings"]:
                t = L.labels_touching(o["rect"])
                labs = sorted(t, key=lambda q: -t[q])[:2]
                ops.append({"o": o, "labels": labs})
            for l, s in stats.items():
                s["openings"] = [p["o"] for p in ops if l in p["labels"]]
            self.reg[k] = stats
            L.ops = ops
            for p in ops:
                i0, j0, i1, j1 = rect_cells(p["o"]["rect"])
                subs = set()
                for j in range(max(0, j0 - 4), min(H, j1 + 4)):
                    for i in range(max(0, i0 - 4), min(W, i1 + 4)):
                        kk = j * W + i
                        if not L.barrier[kk] and L.sub[kk] >= 0:
                            subs.add(L.sub[kk])
                p["subs"] = subs
            for idx, r in enumerate(self.rooms[k]):
                r["own_openings"] = [p["o"] for p in ops if idx in p["subs"]]

    def region_of(self, k, room):
        return self.reg[k].get(room["label"])

    def min_width(self, k, lab):
        """Largest axis-aligned rectangle inside the region (net of holes): returns (w, d, area)."""
        L = self.lv[k]
        s = self.reg[k][lab]
        i0, i1, j0, j1 = s["i0"], s["i1"] + 1, s["j0"], s["j1"] + 1
        wdt = i1 - i0
        hist = [0] * wdt
        best = (0, 0, 0)
        for j in range(j0, j1):
            base = j * W
            for ii in range(wdt):
                kk = base + i0 + ii
                ok = L.label[kk] == lab and L.inside[kk] and not L.hole[kk]
                hist[ii] = hist[ii] + 1 if ok else 0
            stack = []
            for ii in range(wdt + 1):
                h = hist[ii] if ii < wdt else 0
                start = ii
                while stack and stack[-1][1] >= h:
                    st, hh = stack.pop()
                    a = hh * (ii - st)
                    if a > best[2]:
                        best = (ii - st, hh, a)
                    start = st
                stack.append((start, h))
        return best[0] * RES, best[1] * RES, best[2] * CELL

    def graph(self, k):
        """Region adjacency through openings (doors, glass doors, main door) on level k."""
        L = self.lv[k]
        g = {}
        for p in L.ops:
            o = p["o"]
            if len(p["labels"]) < 2:
                continue
            if o["kind"] not in CONNECT and not (o["kind"] == "glass" and o.get("_facade") and (o.get("sill") or 0) <= 0.2):
                continue
            a, b = p["labels"]
            g.setdefault(a, set()).add((b, o.get("id")))
            g.setdefault(b, set()).add((a, o.get("id")))
        return g


# ------------------------------------------------------------------------------ checks

PORCH_ZONE = (0.0, 0.0, 4.82, 4.95)      # car porch / parking, ground floor, outside the outline (house.json)
FREE_SIDES = {"+x", "+y"}                # owner-approved: openings here may change
DOOR_KINDS = {"door", "sliding_door", "glass_door", "service_door"}


def facing(A, k, o):
    """Which outside the opening faces, measured on the as-drawn plan: (set of sides, touches_porch)."""
    out, gap = outdoor_masks(A, k)
    x0, y0, x1, y1 = o["rect"]
    i0, j0, i1, j1 = rect_cells(o["rect"])
    sides, porch = set(), False
    probes = {"-x": [(i, j) for i in range(i0 - 8, i0) for j in range(j0, j1)],
              "+x": [(i, j) for i in range(i1, i1 + 8) for j in range(j0, j1)],
              "-y": [(i, j) for j in range(j0 - 8, j0) for i in range(i0, i1)],
              "+y": [(i, j) for j in range(j1, j1 + 8) for i in range(i0, i1)]}
    for d, cells in probes.items():
        for i, j in cells:
            if 0 <= i < W and 0 <= j < H and (out[j * W + i] or gap[j * W + i]):
                sides.add(d)
                px, py = cx(i), cy(j)
                if k == "ground" and PORCH_ZONE[0] <= px <= PORCH_ZONE[2] and PORCH_ZONE[1] <= py <= PORCH_ZONE[3] \
                        and not A.lv[k].inside[j * W + i]:
                    porch = True
                break
    if not sides:
        sides.add(side_of(o))
    return sides, porch


def check_facade(rep, base, des, A, D, strict=False):
    S = "1. Facade (fixed sides unchanged)"
    for key in ("plot", "porch_steps", "site_level_zones"):
        rep.add(S, "PASS" if near(base.get(key), des.get(key)) else "FAIL", f"{key} identical")
    hb, hd = base.get("heights", {}), des.get("heights", {})
    diff = [k for k in hb if not near(hb.get(k), hd.get(k))]
    rep.add(S, "PASS" if not diff else "WARN", "heights identical" if not diff else f"heights changed: {diff}")
    sb, sd = base.get("second_floor", {}), des.get("second_floor", {})
    for key in ("terrace", "roofed_until_y", "roofed_until_x"):
        rep.add(S, "PASS" if near(sb.get(key), sd.get(key)) else "FAIL", f"second_floor.{key} (terrace and roof line) identical")
    outdoor_names = {"Balcony", "Planter", "Parking", "Entry", "Entry Porch", "Passageway", "Outdoor Party Area/Lounge"}
    for k in LEVELS:
        Lb, Ld = A.lv[k], D.lv[k]
        same_outline = near(Lb.d["floor_outline"], Ld.d["floor_outline"], 0.001)
        rep.add(S, "PASS" if same_outline else "FAIL", f"{k}: floor outline identical")
        rep.add(S, "PASS" if near(Lb.z, Ld.z, 0.001) else "FAIL", f"{k}: floor level {Ld.z} identical")
        out, gap = outdoor_masks(A, k)
        near_out = dilate(out, 6)
        near_gap = dilate(gap, 10)
        skin = dilate(out, 4)
        missing = facade = added = filled = 0
        gbox = [99, 99, -99, -99]
        for kk in range(W * H):
            if Lb.wall[kk] and near_out[kk]:
                facade += 1
                if not Ld.barrier[kk]:
                    missing += 1
            if Ld.barrier[kk] and not Lb.barrier[kk] and Lb.inside[kk] and skin[kk]:
                if near_gap[kk]:
                    filled += 1
                    i, j = kk % W, kk // W
                    gbox = [min(gbox[0], cx(i)), min(gbox[1], cy(j)), max(gbox[2], cx(i)), max(gbox[3], cy(j))]
                else:
                    added += 1
        rep.add(S, "PASS" if missing * CELL <= 0.01 else "FAIL",
                f"{k}: outer 0.12 m of external walls kept ({facade * CELL:.2f} m2 checked, {missing * CELL:.3f} m2 missing)")
        rep.add(S, "PASS" if added * CELL <= 0.01 else "FAIL",
                f"{k}: no new walls or openings on the outer skin or in outdoor areas (porch, balcony, passage, terrace): "
                f"{added * CELL:.3f} m2 added")
        if filled:
            rep.add(S, "WARN", f"{k}: closes an as-drawn gap in the outline (house.json has no wall or opening there) "
                               f"around x {gbox[0]:.2f}-{gbox[2]:.2f}, y {gbox[1]:.2f}-{gbox[3]:.2f}: check it matches the drawing")
        fb = [o for o in Lb.d["openings"] if o.get("_facade")]
        dd = {o.get("id"): o for o in Ld.d["openings"]}
        bad, freed = [], []
        for o in fb:
            m = dd.get(o.get("id"))
            if m is None:
                m = next((q for q in Ld.d["openings"] if near(q["rect"], o["rect"])), None)
            ok = m is not None and m["kind"] == o["kind"] and near(m["rect"], o["rect"]) \
                and near(m.get("sill"), o.get("sill")) and near(m.get("head"), o.get("head"))
            if not ok:
                sides, _ = facing(A, k, o)
                if not strict and sides <= FREE_SIDES:
                    freed.append(f"{o.get('id')} ({'/'.join(sorted(sides))}, " + ("changed" if m else "removed") + ")")
                else:
                    bad.append(f"{o.get('id')} ({'/'.join(sorted(sides))})")
        fixed = [o for o in fb if strict or not facing(A, k, o)[0] <= FREE_SIDES]
        rep.add(S, "PASS" if not bad else "FAIL",
                f"{k}: {len(fixed)} fixed facade openings identical ({', '.join(o['id'] for o in fixed)})" if not bad
                else f"{k}: fixed (-x/-y) facade openings changed or missing: {bad}")
        if freed:
            rep.add(S, "INFO", f"{k}: owner-approved +x/+y facade changes: {freed}")
        fb_ids = {o.get("id") for o in fb}
        new, gapfill, added_ok, porch_ok = [], [], [], []
        for o in Ld.d["openings"]:
            if not o.get("_facade") or o.get("id") in fb_ids or any(near(o["rect"], q["rect"]) for q in fb):
                continue
            i0, j0, i1, j1 = rect_cells(o["rect"])
            cells = [j * W + i for j in range(max(0, j0), min(H, j1)) for i in range(max(0, i0), min(W, i1))]
            # a gap fill sits where house.json had neither wall nor opening, next to an open outline edge
            open_before = sum(1 for kk in cells if not Lb.barrier[kk]) > 0.5 * max(1, len(cells))
            in_gap = open_before and any(near_gap[kk] for kk in cells)
            if in_gap:
                gapfill.append(o.get("id"))
                continue
            sides, porch = facing(A, k, o)
            if not strict and sides <= FREE_SIDES:
                added_ok.append(f"{o.get('id')} {o['kind']} ({'/'.join(sorted(sides))})")
            elif not strict and porch and o["kind"] in DOOR_KINDS:
                porch_ok.append(f"{o.get('id')} {o['kind']} {o.get('width_m', 0):.2f} m")
            else:
                new.append(f"{o.get('id')} ({'/'.join(sorted(sides))}{', porch' if porch else ''})")
        rep.add(S, "PASS" if not new else "FAIL",
                f"{k}: no new openings in the fixed (-x/-y) facades" if not new
                else f"{k}: new openings in the fixed (-x/-y) facades: {new}")
        if added_ok:
            rep.add(S, "INFO", f"{k}: new owner-approved +x/+y openings: {added_ok}")
        if porch_ok:
            rep.add(S, "INFO", f"{k}: new owner-approved door(s) from the car porch: {porch_ok}")
        if gapfill:
            rep.add(S, "WARN", f"{k}: openings that close an as-drawn gap in the outline: {gapfill}")
    return


def check_rooms(rep, D):
    S = "2. Rooms, sizes and access"
    for k in LEVELS:
        for r in D.rooms[k]:
            if not r["label"]:
                if r["type"] == "outdoor":
                    rep.add(S, "INFO", f"{k}: '{r['name']}' lies outside the floor outline (outdoor)")
                else:
                    rep.add(S, "FAIL", f"{k}: label point of '{r['name']}' {r['at']} is inside a wall or outside the floor outline")
            elif r["moved"]:
                rep.add(S, "WARN", f"{k}: label point of '{r['name']}' sits on a wall; measured from the nearest free cell")
        for l, s in D.reg[k].items():
            t = s["type"]
            if t in OUTDOOR_TYPES | {"void"}:
                continue
            names = "+".join(s["names"])
            if s["leaks"]:
                rep.add(S, "FAIL", f"{k}: '{names}' is not enclosed: an edge of the floor plate has no wall or opening")
            w, d, _ = D.min_width(k, l)
            key = {"bedroom": "bedroom", "kitchen": "kitchen", "bath": "bath", "wc": "wc"}.get(t)
            if t in ("living", "dining", "study"):
                key = "habitable_other"
            if key:
                amin, wmin = NORMS[key]
                ok = s["area"] >= amin - 1e-6 and min(w, d) >= wmin - 1e-6
                if t == "bath" and not ok and s["area"] >= NORMS["shower"][0] and min(w, d) >= NORMS["shower"][1] - 1e-6:
                    st, note = "WARN", " (meets the bathroom-only minimum; WC must be elsewhere)"
                else:
                    st, note = ("PASS" if ok else "FAIL"), ""
                rep.add(S, st, f"{k}: {names}: {s['area']:.2f} m2, clear {min(w, d):.2f} x {max(w, d):.2f} m "
                               f"(min {amin} m2, width {wmin} m){note}", level=k, room=names, area=round(s["area"], 2),
                        width=round(min(w, d), 2))
            else:
                rep.add(S, "INFO", f"{k}: {names} ({t}): {s['area']:.2f} m2, largest clear rectangle {min(w, d):.2f} x {max(w, d):.2f} m",
                        level=k, room=names, area=round(s["area"], 2))
            if len(s["names"]) > 1:
                parts = [f"{r['name']} ~{r['net_area']:.1f}" + (f" (gross {r['sub_area']:.1f})" if r["sub_area"] - r["net_area"] > 0.05 else "")
                         for r in D.rooms[k] if r["label"] == l]
                rep.add(S, "INFO", f"{k}: open-plan split by declared rects, else nearest label point (m2 net of voids and "
                                   f"stair openings): " + ", ".join(parts))
        for r in D.rooms[k]:
            rects = r["raw"].get("rects")
            if rects and r["label"] and r["type"] not in ("stair", "void"):
                dec = sum(abs(q[2] - q[0]) * abs(q[3] - q[1]) for q in rects)
                meas = r["sub_area"]
                st = "PASS" if abs(dec - meas) <= 0.15 * max(dec, meas, 1e-6) + 0.2 else "WARN"
                rep.add(S, st, f"{k}: {r['name']}: declared {dec:.2f} m2 vs measured {meas:.2f} m2 (gross of holes)")
    # main habitable room rule
    big = max((D.reg[k][r["label"]]["area"] for k in LEVELS for r in D.rooms[k]
               if r["label"] and r["type"] in HABITABLE), default=0)
    rep.add(S, "PASS" if big >= 9.5 else "FAIL", f"at least one habitable room >= 9.5 m2 (largest {big:.1f} m2)")
    # reachability
    for k in LEVELS:
        g = D.graph(k)
        L = D.lv[k]
        starts = set()
        if k == "ground":
            for p in L.ops:
                if p["o"]["kind"] == "main_door":
                    starts |= set(p["labels"])
        for r in D.rooms[k]:
            if r["type"] == "lift" and r["label"]:
                starts.add(r["label"])
        for st in stairs_of(D.house):
            for lvl, pts in ((st["from_levels"][0], st["steps"][0]["poly"]), (st["from_levels"][1], st["steps"][-1]["poly"])):
                if lvl == k:
                    b = poly_bbox(pts)
                    starts |= set(L.labels_touching(b, pad=4))
        seen = set(starts)
        q = deque(starts)
        while q:
            a = q.popleft()
            for b, _ in g.get(a, ()):
                if b not in seen:
                    seen.add(b)
                    q.append(b)
        unreached = [r["name"] for r in D.rooms[k] if r["label"] and r["label"] not in seen
                     and r["type"] not in ("void", "lift", "bay") and r["name"] not in ("Planter",)]
        rep.add(S, "PASS" if not unreached else "FAIL",
                f"{k}: every room reachable through doors from the entrance/stair/lift" if not unreached
                else f"{k}: not reachable through any door: {unreached}")


def bedrooms(D):
    out = []
    for k in LEVELS:
        g = D.graph(k)
        for r in D.rooms[k]:
            if r["type"] != "bedroom" or not r["label"]:
                continue
            s = D.reg[k][r["label"]]
            others = [n for n, t in zip(s["names"], s["types"]) if n != r["name"] and t not in ("store", "bay", "study")]
            w, d, _ = D.min_width(k, r["label"])
            wins = [o for o in s["openings"] if o["kind"] in ("window", "glass") and (o.get("exterior") or o.get("_facade"))]
            win_area = sum(opening_area(o, D.house.get("heights", {})) for o in wins)
            doors = [(b, oid) for b, oid in g.get(r["label"], ())]
            reasons = []
            if others:
                reasons.append(f"shares open space with {others}")
            if s["leaks"]:
                reasons.append("not enclosed")
            if not doors:
                reasons.append("no door")
            if not wins:
                reasons.append("no window to the outside")
            elif win_area < NORMS["window_ratio"] * s["area"]:
                reasons.append(f"window {win_area:.2f} m2 < 1/10 of floor")
            if s["area"] < NORMS["bedroom"][0]:
                reasons.append(f"area {s['area']:.2f} < 9.5 m2")
            if min(w, d) < NORMS["bedroom"][1]:
                reasons.append(f"clear width {min(w, d):.2f} < 2.4 m")
            # reached only through another bedroom?
            bed_labels = {q["label"] for q in D.rooms[k] if q["type"] == "bedroom" and q["label"] != r["label"]}
            nb_types = set()
            for b, _ in doors:
                ts = D.reg[k].get(b, {}).get("types") if b in D.reg[k] else None
                nb_types.add("bedroom" if b in bed_labels else (ts[0] if ts else "other"))
            if doors and nb_types <= {"bedroom", "bath", "wc", "store"}:
                reasons.append("reached only through another bedroom or a bath")
            out.append({"level": k, "name": r["name"], "area": round(s["area"], 2), "width": round(min(w, d), 2),
                        "length": round(max(w, d), 2), "window_m2": round(win_area, 2),
                        "windows": [o.get("id") for o in wins], "ok": not reasons, "reasons": reasons,
                        "label": r["label"], "centroid": s["centroid"]})
    return out


def check_bedrooms(rep, D):
    S = "3. Bedrooms"
    beds = bedrooms(D)
    for b in beds:
        rep.add(S, "PASS" if b["ok"] else "FAIL",
                f"{b['level']}: {b['name']}: {b['area']} m2, clear {b['width']} x {b['length']} m, windows {b['windows']} "
                f"({b['window_m2']} m2)" + ("" if b["ok"] else f": NOT qualifying ({'; '.join(b['reasons'])})"))
    n = sum(b["ok"] for b in beds)
    rep.add(S, "PASS" if n >= 4 else "FAIL", f"{n} qualifying bedrooms (need 4)", count=n)
    return beds


def check_stairs(rep, D):
    S = "4. Stair"
    house = D.house
    sts = stairs_of(house)
    zs = {k: house["levels"][k]["floor_z"] for k in LEVELS}
    linked = {tuple(s["from_levels"]) for s in sts}
    for a, b in zip(LEVELS, LEVELS[1:]):
        rep.add(S, "PASS" if (a, b) in linked else "FAIL", f"a stair links {a} and {b}")
    allsteps = []   # (plan bbox, poly, top z, thickness, stair name)
    for s in sts:
        a, b = s["from_levels"]
        rise = (zs[b] - zs[a]) / s["risers"]
        for n, p in enumerate(s["steps"]):
            allsteps.append((poly_bbox(p["poly"]), p["poly"], zs[a] + (n + 1) * rise, s["tread_thickness"], s["name"]))
    for s in sts:
        a, b = s["from_levels"]
        name = s["name"]
        rise = (zs[b] - zs[a]) / s["risers"]
        steps = s["steps"]
        nsteps = len(steps)
        rep.add(S, "PASS" if nsteps == s["risers"] - 1 else "FAIL",
                f"{name}: {s['risers']} risers, {nsteps} treads and landings (need risers - 1)")
        rep.add(S, "PASS" if rise <= NORMS["riser_max"] else "FAIL", f"{name}: riser {rise * 1000:.0f} mm (max 190)")
        if rise > NORMS["riser_elderly"]:
            rep.add(S, "WARN", f"{name}: riser {rise * 1000:.0f} mm is steep for residents in their 60s (aim <= 165)")
        winders = [i for i, p in enumerate(steps) if p["kind"] == "winder"]
        rep.add(S, "PASS" if not winders else "FAIL",
                f"{name}: no winders" if not winders else f"{name}: {len(winders)} winders (unsafe for elderly residents; NBC discourages)")
        # flights: runs of rectangular treads separated by landings/winders
        flights, cur = [], []
        for p in steps:
            if p["kind"] == "tread":
                cur.append(p)
            else:
                if cur:
                    flights.append(cur)
                cur = []
        if cur:
            flights.append(cur)
        goings, widths = [], []
        for f in flights:
            bbs = [poly_bbox(p["poly"]) for p in f]
            if len(bbs) >= 2:
                dx = abs((bbs[-1][0] + bbs[-1][2]) - (bbs[0][0] + bbs[0][2]))
                dy = abs((bbs[-1][1] + bbs[-1][3]) - (bbs[0][1] + bbs[0][3]))
                along_x = dx > dy
            else:
                bb = bbs[0]
                along_x = (bb[2] - bb[0]) < (bb[3] - bb[1])
            for bb in bbs:
                goings.append((bb[2] - bb[0]) if along_x else (bb[3] - bb[1]))
                widths.append((bb[3] - bb[1]) if along_x else (bb[2] - bb[0]))
            rep.add(S, "PASS" if len(f) + 1 <= NORMS["risers_per_flight"] else "FAIL",
                    f"{name}: flight of {len(f) + 1} risers (max 12, NBC 2016 Pt 3 12.18.1.3)")
        if goings:
            g = min(goings)
            rep.add(S, "PASS" if g >= NORMS["tread_min"] - 1e-3 else "FAIL", f"{name}: tread going {g * 1000:.0f} mm (min 250)")
            lo, hi = NORMS["two_r_t"]
            v = 2 * rise + g
            rep.add(S, "PASS" if lo <= v <= hi else "FAIL", f"{name}: 2R+T = {v * 1000:.0f} mm (550-700)")
            wmin = min(widths)
            rep.add(S, "PASS" if wmin >= NORMS["stair_width"] - 1e-3 else "FAIL",
                    f"{name}: flight width {wmin:.2f} m (min 1.0 m, NBC 2016 Pt 4 residential)", width=round(wmin, 2))
        lands = [poly_bbox(p["poly"]) for p in steps if p["kind"] == "landing"]
        for bb in lands:
            dmin = min(bb[2] - bb[0], bb[3] - bb[1])
            need = max(min(widths) if widths else 1.0, NORMS["landing_min"])
            if dmin < min(widths or [1.0]) - 0.02:
                st = "FAIL"
            else:
                st = "PASS" if dmin >= need - 0.02 else "WARN"
            rep.add(S, st, f"{name}: landing {bb[2] - bb[0]:.2f} x {bb[3] - bb[1]:.2f} m (must be >= flight width; "
                           f"NBC Annex B-6.3.1(e) asks >= 1.2 m in a one/two-family dwelling, but 13.1.2 says the accessibility "
                           f"requirements do not apply to private residences: advisory here, with the lift as the accessible route)")
        # treads clear of walls on the lower floor
        La = D.lv[a]
        clash = 0
        for p in steps:
            m = bytearray(W * H)
            fill_poly(m, p["poly"])
            clash += sum(1 for kk in range(W * H) if m[kk] and La.wall[kk])
        rep.add(S, "PASS" if clash * CELL <= 0.02 else "FAIL", f"{name}: treads clear of {a}-floor walls ({clash * CELL:.3f} m2 overlap)")
        # headroom over every step
        worst = 99.0
        above = LEVELS[LEVELS.index(a) + 1:]
        for n, p in enumerate(steps):
            bb = poly_bbox(p["poly"])
            ztop = zs[a] + (n + 1) * rise
            worst = min(worst, NORMS["roof_z"] - NORMS["slab"] - ztop)
            i0, j0, i1, j1 = rect_cells([bb[0] + 0.05, bb[1] + 0.05, bb[2] - 0.05, bb[3] - 0.05])
            for lv in above:
                hole = D.lv[lv].hole
                if any(not hole[j * W + i] for j in range(j0, j1) for i in range(i0, i1)):
                    worst = min(worst, zs[lv] - NORMS["slab"] - ztop)
                    break
            for bb2, _, z2, th2, nm2 in allsteps:
                if z2 - th2 > ztop + 0.05 and bb2[0] < bb[2] - 0.05 and bb2[2] > bb[0] + 0.05 and bb2[1] < bb[3] - 0.05 and bb2[3] > bb[1] + 0.05:
                    worst = min(worst, z2 - th2 - ztop)
        rep.add(S, "PASS" if worst >= NORMS["headroom"] else "FAIL", f"{name}: least headroom over a step {worst:.2f} m (min 2.2)",
                headroom=round(worst, 2))
        # clear floor at the foot and at the head
        def clear_beyond(L, poly, prev_poly, ahead=True):
            bb, pb = poly_bbox(poly), poly_bbox(prev_poly)
            cxa, cya = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
            cxb, cyb = (pb[0] + pb[2]) / 2, (pb[1] + pb[3]) / 2
            dx, dy = cxa - cxb, cya - cyb
            n_ = math.hypot(dx, dy) or 1
            dx, dy = dx / n_, dy / n_
            half = max(bb[2] - bb[0], bb[3] - bb[1]) / 2
            ok = 0
            tot = 0
            for t in (0.25, 0.45, 0.65):
                for s_ in (-0.3, 0, 0.3):
                    px = cxa + dx * (t + abs(dx) * (bb[2] - bb[0]) / 2 + abs(dy) * (bb[3] - bb[1]) / 2 - t) + dx * t
                    py = cya + dy * (abs(dx) * (bb[2] - bb[0]) / 2 + abs(dy) * (bb[3] - bb[1]) / 2) + dy * t
                    px += -dy * s_ * half
                    py += dx * s_ * half
                    i, j = ci(px), cj(py)
                    tot += 1
                    kk = j * W + i
                    if 0 <= kk < W * H and not L.barrier[kk] and L.inside[kk] and not L.hole[kk]:
                        rt = D.rooms[L.key][L.sub[kk]]["type"] if L.sub[kk] >= 0 else "other"
                        if rt not in ("lift", "bath", "wc", "bedroom", "store", "void", "kitchen"):
                            ok += 1
            return ok, tot
        if nsteps >= 2:
            ok, tot = clear_beyond(D.lv[b], steps[-1]["poly"], steps[-2]["poly"])
            rep.add(S, "PASS" if ok == tot else "FAIL", f"{name}: clear floor beyond the top step on the {b} floor ({ok}/{tot} probe points)")
            ok, tot = clear_beyond(D.lv[a], steps[0]["poly"], steps[1]["poly"])
            rep.add(S, "PASS" if ok == tot else "FAIL", f"{name}: clear floor before the bottom step on the {a} floor ({ok}/{tot} probe points)")
        # direction of turn (Vastu: clockwise ascent)
        if nsteps >= 3:
            pts = [((poly_bbox(p["poly"])[0] + poly_bbox(p["poly"])[2]) / 2, (poly_bbox(p["poly"])[1] + poly_bbox(p["poly"])[3]) / 2) for p in steps]
            turn = 0.0
            for (x0, y0), (x1, y1), (x2, y2) in zip(pts, pts[1:], pts[2:]):
                turn += (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1)
            rep.add(S, "INFO", f"{name}: climbs {'clockwise' if turn < 0 else 'anticlockwise'} seen from above (plan is not mirrored)",
                    clockwise=turn < 0)


def lift_regions(D):
    out = {}
    for k in LEVELS:
        for r in D.rooms[k]:
            if r["type"] == "lift" and r["label"]:
                out[k] = (r, D.reg[k][r["label"]])
    return out


def check_lift(rep, D):
    S = "5. Lift"
    lr = lift_regions(D)
    for k in LEVELS:
        rep.add(S, "PASS" if k in lr else "FAIL", f"lift shaft on the {k} floor" + ("" if k in lr else ": missing"))
    if not lr:
        return
    boxes = {k: v[1]["bbox"] for k, v in lr.items()}
    ref = next(iter(boxes.values()))
    aligned = all(near(b, ref, 0.03) for b in boxes.values())
    rep.add(S, "PASS" if aligned else "FAIL", "shaft lines up on every floor (+-3 cm): " +
            ", ".join(f"{k} [{', '.join(f'{v:.2f}' for v in b)}]" for k, b in boxes.items()))
    k0 = next(iter(lr))
    sw, sd, _ = D.min_width(k0, lr[k0][0]["label"])
    sw, sd = min(sw, sd), max(sw, sd)
    spec = D.house.get("lift", {})
    car = spec.get("car")
    if car:
        cw, cd = min(car), max(car)
        src = "declared"
    else:
        cw, cd = sw - NORMS["lift_running_clearance"][0], sd - NORMS["lift_running_clearance"][1]
        src = "inferred (shaft minus 0.30 m each way)"
    rep.add(S, "INFO", f"clear shaft {sw:.2f} x {sd:.2f} m; car {cw:.2f} x {cd:.2f} m {src}", shaft=[round(sw, 2), round(sd, 2)])
    nc = NORMS["lift_car"]
    rep.add(S, "PASS" if cw >= nc[0] - 1e-3 and cd >= nc[1] - 1e-3 else "FAIL", f"car {cw:.2f} x {cd:.2f} m takes a wheelchair (min 1.10 x 1.40)")
    rc = NORMS["lift_running_clearance"]
    rep.add(S, "PASS" if sw >= cw + rc[0] - 0.02 and sd >= cd + rc[1] - 0.02 else "FAIL",
            f"shaft leaves running clearance round the car ({sw - cw:.2f} / {sd - cd:.2f} m, need ~0.30)")
    for k, (r, s) in lr.items():
        others = [n for n in s["names"] if n != r["name"]]
        if others or s["leaks"]:
            rep.add(S, "FAIL", f"{k}: shaft not enclosed (shares space with {others})")
        doors = [p for p in D.lv[k].ops if r["label"] in p["labels"] and p["o"]["kind"] in ("door", "lift_door", "opening")]
        if not doors:
            rep.add(S, "FAIL", f"{k}: no lift door")
            continue
        for p in doors:
            o = p["o"]
            other = [l for l in p["labels"] if l != r["label"]]
            to = D.reg[k].get(other[0], {}).get("names", ["?"]) if other and other[0] in D.reg[k] else ["(unlabelled space)"]
            tts = D.reg[k].get(other[0], {}).get("types", []) if other and other[0] in D.reg[k] else []
            ok_w = o.get("width_m", 0) >= NORMS["lift_door"] - 1e-3
            bad_to = set(tts) & {"bedroom", "bath", "wc", "store"}
            rep.add(S, "PASS" if ok_w and not bad_to else "FAIL",
                    f"{k}: lift door {o.get('id')} {o.get('width_m', 0):.2f} m (min 0.90) opens onto {'+'.join(to)}")
            # 1.5 x 1.5 m wheelchair turning space in front of the door (NBC 2016 Annex B)
            x0, y0, x1, y1 = o["rect"]
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            sb = s["bbox"]
            L = D.lv[k]
            if o.get("axis") == "x":
                sgn = 1 if my > (sb[1] + sb[3]) / 2 else -1
                ys = (max(y0, y1), max(y0, y1) + 1.5) if sgn > 0 else (min(y0, y1) - 1.5, min(y0, y1))
                sq = [mx - 0.75, ys[0], mx + 0.75, ys[1]]
            else:
                sgn = 1 if mx > (sb[0] + sb[2]) / 2 else -1
                xs = (max(x0, x1), max(x0, x1) + 1.5) if sgn > 0 else (min(x0, x1) - 1.5, min(x0, x1))
                sq = [xs[0], my - 0.75, xs[1], my + 0.75]
            i0, j0, i1, j1 = rect_cells(sq)
            tot = free = 0
            for j in range(j0, j1):
                for i in range(i0, i1):
                    kk = j * W + i
                    tot += 1
                    if L.inside[kk] and not L.barrier[kk] and not L.hole[kk]:
                        free += 1
            rep.add(S, "PASS" if free >= 0.97 * tot else "WARN",
                    f"{k}: 1.5 x 1.5 m turning space in front of the lift door: {100 * free / max(1, tot):.0f}% clear")
    top = max(D.house["levels"][k]["floor_z"] for k in lr)
    oh = NORMS["roof_z"] - top - NORMS["slab"]
    rep.add(S, "WARN" if oh < 3.2 else "PASS",
            f"overhead from the top landing to the roof soffit {oh:.2f} m: needs a low-overhead home lift (typ. 2.6-3.0 m), "
            "or a local upstand hidden behind the 0.9 m parapet; confirm with the lift supplier")
    rep.add(S, "INFO", f"pit: ground floor is {D.house['levels']['ground']['floor_z']:.2f} m above site; home lifts need a 0.1-0.3 m pit")


def check_wet(rep, D, beds):
    S = "6. Wet areas"
    dry_bad = {"kitchen": "FAIL", "pooja": "FAIL", "bedroom": "WARN", "living": "WARN", "dining": "WARN", "study": "WARN"}
    for k in LEVELS:
        wets = [r for r in D.rooms[k] if r["type"] in WET and r["label"]]
        rep.add(S, "PASS" if wets else ("WARN" if k == "second" else "FAIL"), f"{k}: has a WC ({', '.join(r['name'] for r in wets) or 'none'})")
    stacked = total = 0
    for lo, hi in zip(LEVELS, LEVELS[1:]):
        Lh, Ll = D.lv[hi], D.lv[lo]
        lo_type = {}
        for r in D.rooms[lo]:
            if r["label"]:
                lo_type.setdefault(r["label"], r["type"])
        for r in D.rooms[hi]:
            if r["type"] not in WET or not r["label"]:
                continue
            over = {}
            n = 0
            s = D.reg[hi][r["label"]]
            for j in range(cj(s["bbox"][1]), cj(s["bbox"][3]) + 1):
                for i in range(ci(s["bbox"][0]), ci(s["bbox"][2]) + 1):
                    kk = j * W + i
                    if Lh.label[kk] != r["label"]:
                        continue
                    n += 1
                    t = D.rooms[lo][Ll.sub[kk]]["type"] if (not Ll.barrier[kk] and Ll.sub[kk] >= 0) else "wall/other"
                    over[t] = over.get(t, 0) + 1
            total += n
            stacked += sum(v for t, v in over.items() if t in WET | {"utility", "store", "circulation", "outdoor", "wall/other", "stair", "lift"})
            for t, st in dry_bad.items():
                a = over.get(t, 0) * CELL
                if a > 0.3:
                    rep.add(S, st, f"{hi}: {r['name']} sits over a {t} below ({a:.2f} m2)")
            rep.add(S, "INFO", f"{hi}: {r['name']} over: " + ", ".join(f"{t} {v * CELL:.1f} m2" for t, v in sorted(over.items(), key=lambda q: -q[1])))
    if total:
        rep.add(S, "PASS" if stacked / total >= 0.6 else "WARN", f"upper-floor wet areas stacked over wet/service/circulation space: {100 * stacked / total:.0f}%",
                stacked_pct=round(100 * stacked / total))
    for k in LEVELS:
        for r in D.rooms[k]:
            if r["type"] in WET | {"kitchen", "utility"} and r["label"]:
                wins = [o["id"] for o in r["own_openings"] if o["kind"] in ("window", "glass") and o.get("_facade")]
                if r["type"] == "kitchen":
                    rep.add(S, "PASS" if wins else "FAIL", f"{k}: {r['name']} " +
                            (f"has its own window ({', '.join(wins)})" if wins else "has no window of its own (as-drawn problem)"))
                elif r["type"] in WET:
                    inner = [o["id"] for o in r["own_openings"]
                             if o["kind"] in ("window", "glass", "glass_door", "louvre") and not o.get("_facade")]
                    shaft = shaft_vent(D, k, r)
                    if wins:
                        big = [o["id"] for o in r["own_openings"] if o["id"] in wins and opening_ok_12_4_3f(o)]
                        rep.add(S, "PASS" if big else "WARN", f"{k}: {r['name']} has a window to external air ({', '.join(wins)})"
                                + ("" if big else ": none is >= 0.3 m2 with sides >= 0.3 m (NBC 12.4.3(f))"))
                    elif shaft:
                        st, msg = shaft
                        rep.add(S, st, f"{k}: {r['name']} ventilates to a shaft open to the sky: {msg} (NBC 12.4.3(a)/(f), 8.2.5(b))")
                    else:
                        tail = f" (borrowed light/air via {', '.join(inner)} does not satisfy it)" if inner else ""
                        rep.add(S, "FAIL", f"{k}: {r['name']} has no wall open to external air and no ventilation shaft: "
                                           f"NBC 2016 Pt 3 12.4.3(a)" + tail)
                else:
                    inner = [o["id"] for o in r["own_openings"]
                             if o["kind"] in ("window", "glass", "glass_door", "louvre") and not o.get("_facade")]
                    tail = f" (borrowed light/air via {', '.join(inner)})" if inner else ""
                    rep.add(S, "PASS" if wins else "WARN", f"{k}: {r['name']} " +
                            (f"has a window ({', '.join(wins)})" if wins else "has no window: needs a ducted exhaust" + tail))
    # main suite has its own bath
    for b in beds:
        if not b["ok"]:
            continue
        g = D.graph(b["level"])
        types = set()
        for l, _ in g.get(b["label"], ()):
            types |= set(D.reg[b["level"]].get(l, {}).get("types", []))
        # also: a bath through a dressing room or a small private anteroom off the bedroom
        for l, _ in g.get(b["label"], ()):
            rr = D.reg[b["level"]].get(l, {})
            if "store" in rr.get("types", []) or (rr.get("type") == "circulation" and rr.get("area", 99) < 4.0):
                for l2, _ in g.get(l, ()):
                    types |= set(D.reg[b["level"]].get(l2, {}).get("types", []))
        rep.add(S, "PASS" if types & WET else "WARN", f"{b['level']}: {b['name']} " + ("has an en-suite bath" if types & WET else "has no en-suite bath"))


SHAFT_MIN = (1.2, 0.9)     # NBC 2016 Pt 3 8.2.5(b) table, building height up to 10 m: shaft area m2, least side m
#                            (12 m: 2.8/1.2, 18 m: 4.0/1.5, 24 m: 5.4/1.8, 30 m: 8.0/2.4). Roof slab here is at +9.51 m.


def walk_dist(D, k, start, goal_rect, reach=0.45, g=0.05, body=0.20, only_label=None):
    """Shortest walking distance (m) on level k from point start to within `reach` of goal_rect, on a g-metre grid.
    Blocked: walls, window/glass openings, voids and stair holes, outside the outline, and furniture other than
    chairs, rugs and steps. Door-type openings are passable."""
    import heapq
    L = D.lv[k]
    nx, ny = int(round((ENV_X[1] - ENV_X[0]) / g)) + 1, int(round((ENV_Y[1] - ENV_Y[0]) / g)) + 1
    blk = bytearray(nx * ny)
    furn = [furn_rect(f) for f in L.d.get("furniture", []) if f["t"] not in ("chair", "rug", "mat", "steps", "ramp")]
    walk_ops = [o["rect"] for o in L.d["openings"] if o["kind"] in WALK_KINDS]
    for j in range(ny):
        for i in range(nx):
            x, y = ENV_X[0] + i * g, ENV_Y[0] + j * g
            ii, jj = ci(x), cj(y)
            if not (0 <= ii < W and 0 <= jj < H):
                blk[j * nx + i] = 1
                continue
            kk = jj * W + ii
            free = L.inside[kk] and not L.hole[kk] and not L.barrier[kk]
            if not free and L.inside[kk] and not L.hole[kk]:
                free = any(q[0] - 0.01 <= x <= q[2] + 0.01 and q[1] - 0.01 <= y <= q[3] + 0.01 for q in walk_ops)
            if free and any(q[0] < x < q[2] and q[1] < y < q[3] for q in furn):
                free = False
            if free and only_label is not None and L.label[kk] != only_label:
                free = False          # stay inside one room (no detour through other rooms and back)
            blk[j * nx + i] = 0 if free else 1
    # keep a body's half-width (0.25 m) clear of every obstacle: gaps under 0.5 m do not count as a route
    r = int(round(body / g))
    if r:
        tmp = bytearray(nx * ny)
        for j in range(ny):
            row = blk[j * nx:(j + 1) * nx]
            for i in range(nx):
                if row[i]:
                    for a in range(max(0, i - r), min(nx, i + r + 1)):
                        tmp[j * nx + a] = 1
        blk2 = bytearray(nx * ny)
        for i in range(nx):
            for j in range(ny):
                if tmp[j * nx + i]:
                    for b in range(max(0, j - r), min(ny, j + r + 1)):
                        blk2[b * nx + i] = 1
        blk = blk2
    gx0, gy0, gx1, gy1 = goal_rect[0] - reach, goal_rect[1] - reach, goal_rect[2] + reach, goal_rect[3] + reach
    si, sj = int(round((start[0] - ENV_X[0]) / g)), int(round((start[1] - ENV_Y[0]) / g))
    if not (0 <= si < nx and 0 <= sj < ny) or blk[sj * nx + si]:      # standing point inside a counter: nearest free cell
        r = int(0.8 / g)
        cand = [((a - si) ** 2 + (b - sj) ** 2, a, b) for a in range(si - r, si + r + 1) for b in range(sj - r, sj + r + 1)
                if 0 <= a < nx and 0 <= b < ny and not blk[b * nx + a]]
        if not cand:
            return None
        _, si, sj = min(cand)
    dist = {(si, sj): 0.0}
    pq = [(0.0, si, sj)]
    steps = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
    while pq:
        dd, i, j = heapq.heappop(pq)
        if dd > dist.get((i, j), 1e9):
            continue
        x, y = ENV_X[0] + i * g, ENV_Y[0] + j * g
        if gx0 <= x <= gx1 and gy0 <= y <= gy1:
            return dd * g
        for di, dj, w in steps:
            a, b = i + di, j + dj
            if 0 <= a < nx and 0 <= b < ny and not blk[b * nx + a]:
                if di and dj and (blk[j * nx + a] or blk[b * nx + i]):
                    continue
                nd = dd + w
                if nd < dist.get((a, b), 1e9):
                    dist[(a, b)] = nd
                    heapq.heappush(pq, (nd, a, b))
    return None


ENV_X, ENV_Y = (0.9197, 9.9201), (1.1994, 13.1168)


def opening_ok_12_4_3f(o):
    x0, y0, x1, y1 = o["rect"]
    w = o.get("width_m") or max(abs(x1 - x0), abs(y1 - y0))
    h = (o.get("head") or 2.1) - (o.get("sill") or 0.0)
    return w >= 0.3 and h >= 0.3 and w * h >= 0.3


def shaft_vent(D, k, r):
    """(status, message) if room r ventilates through a declared design.vent_shafts entry.
    A shaft either rises from the room's own ceiling ("serves": room name, or its rect lies over the room) or is reached
    through a wall ventilator (window/louvre touching the shaft rect). Ventilator: >= 0.3 m2, side >= 0.3 m (12.4.3(f)).
    Shaft: NBC 8.2.5(b) table asks >= 1.2 m2 and least side >= 0.9 m (building up to 10 m). A short ceiling duct that
    rises one slab straight to an open terrace is not the shaft that table describes; that case is WARN, not FAIL."""
    rects = r["raw"].get("rects") or []
    for sh in D.house.get("design", {}).get("vent_shafts", []):
        if k not in sh.get("levels", [k]) and sh.get("serves") != r["name"]:
            continue
        if sh.get("open_to_sky") is False:
            continue
        sr = sh["rect"]
        a = abs(sr[2] - sr[0]) * abs(sr[3] - sr[1])
        m = min(abs(sr[2] - sr[0]), abs(sr[3] - sr[1]))
        via, okf = None, False
        if sh.get("serves") == r["name"] or any(inter(sr, q) > 0.5 * a for q in rects):
            via, okf = "ceiling duct", a >= 0.3 - 1e-6 and m >= 0.3 - 1e-6
        else:
            for o in D.lv[k].d["openings"]:
                if o["kind"] not in ("window", "louvre", "vent", "glass"):
                    continue
                orc = o["rect"]
                grown = [orc[0] - 0.05, orc[1] - 0.05, orc[2] + 0.05, orc[3] + 0.05]
                if inter(grown, sr) > 0 and any(inter(grown, q) > 0 for q in rects):
                    via, okf = o.get("id"), opening_ok_12_4_3f(o)
                    break
        if via is None:
            continue
        # where does it come out? the level above must be open (outside the outline, or an outdoor room) at the rect
        order = list(D.lv.keys())
        top = None
        if k in order and order.index(k) + 1 < len(order):
            up = order[order.index(k) + 1]
            L2 = D.lv[up]
            cxm, cym = (sr[0] + sr[2]) / 2, (sr[1] + sr[3]) / 2
            lab = L2.label_at(cxm, cym)
            names = [q["name"] for q in D.rooms[up] if q["label"] == lab and lab]
            types = [q["type"] for q in D.rooms[up] if q["label"] == lab and lab]
            inside = 0 <= ci(cxm) < W and 0 <= cj(cym) < H and L2.inside[cj(cym) * W + ci(cxm)]
            if inside and not any(t in ("outdoor", "void") for t in types):
                top = f"comes up inside {', '.join(names) or 'an enclosed space'} on {up}"
        oks = a >= SHAFT_MIN[0] - 1e-6 and m >= SHAFT_MIN[1] - 1e-6
        short = via == "ceiling duct"
        msg = f"{via} into {sh.get('name', 'shaft')} {a:.2f} m2, least side {m:.2f} m"
        if top:
            return "FAIL", msg + f"; it {top}, not open air"
        if not okf:
            return "FAIL", msg + "; the ventilator is under 0.3 m2 or a side is under 0.3 m (12.4.3(f))"
        if oks:
            return "PASS", msg
        if short:
            return "WARN", msg + (f"; meets the 12.4.3(f) ventilator size, but is under the 8.2.5(b) shaft table "
                                  f"({SHAFT_MIN[0]} m2, {SHAFT_MIN[1]} m for buildings up to 10 m), which is written for shafts "
                                  f"rising through the building. A one-slab duct straight to an open terrace is the authority's "
                                  f"call: add a ducted extract fan as well")
        return "FAIL", msg + f"; NBC 8.2.5(b) needs >= {SHAFT_MIN[0]} m2 with least side >= {SHAFT_MIN[1]} m (building up to 10 m)"
    return None


WALK_KINDS = {"door", "main_door", "sliding_door", "glass_door", "opening", "arch", "lift_door", "service_door"}
FIXTURE_SIZE = {"wc": (0.38, 0.65), "sink": (0.50, 0.45), "machine": (0.60, 0.60)}   # width across, depth along face


def furn_rect(f):
    if f.get("rect"):
        r = f["rect"]
        return [min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])]
    x, y = f["at"]
    w, d = FIXTURE_SIZE.get(f["t"], (0.45, 0.45))
    if f.get("face") in ("-x", "+x"):
        return [x - d / 2, y - w / 2, x + d / 2, y + w / 2]
    if f.get("face") in ("-y", "+y"):
        return [x - w / 2, y - d / 2, x + w / 2, y + d / 2]
    return [x - w / 2, y - d / 2, x + w / 2, y + d / 2]


FRONT_CLEAR = {"sink": (0.75, 0.40), "hob": (0.75, 0.40), "machine": (0.75, 0.40), "counter": (0.75, 0.60),
               "wc": (0.60, 0.34)}    # (clear depth in front, working width), after the review's fixtures.py


FURN_H = {"tall": 2.1, "wardrobe": 2.1, "fridge": 1.8, "cabinet": 0.9, "counter": 0.9, "desk": 0.75, "table": 0.75,
          "bed": 0.55, "sofa": 0.85, "planter": 0.6, "machine": 0.9, "wc": 0.8, "sink": 0.9, "shower": 2.1, "hob": 0.9,
          "pooja": 1.8}


def furn_height(f):
    if f.get("h"):
        return f["h"]
    lab = (f.get("label") or "").lower()
    if "low" in lab:
        return 0.9
    return FURN_H.get(f["t"], 0.9)


def inter(a, b):
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return (x1 - x0) * (y1 - y0) if x1 > x0 and y1 > y0 else 0.0


def fname(f):
    return f.get("label") or f["t"]


def check_clearances(rep, D):
    S = "9. Furniture and door clearances"
    stairs = stairs_of(D.house)
    lift_rects = {}
    for k in LEVELS:
        lift_rects[k] = [q for r in D.lv[k].d["rooms"] if (r.get("use") or r.get("type")) == "lift" for q in r.get("rects") or []]
    for k in LEVELS:
        L = D.lv[k]
        walls = [[min(w[0], w[2]), min(w[1], w[3]), max(w[0], w[2]), max(w[1], w[3])] for w in L.d["walls"]]
        furn = [(f, furn_rect(f)) for f in L.d.get("furniture", []) if f["t"] not in ("car",) or k == "ground"]
        blockers = []
        soffits = []          # (rect, soffit height above this floor) for the flight rising from this level
        for st in stairs:
            if st["from_levels"][0] == k:
                rh = st.get("riser_h") or 0.16
                for i, p in enumerate(st["steps"]):
                    soffits.append((poly_bbox(p["poly"]), (i + 1) * rh - (st.get("tread_thickness") or 0.18)))
            if st["from_levels"][1] == k:
                hole = st.get("slab_hole")
                if hole:
                    blockers.append(("stair opening " + st["name"], poly_bbox(hole)))
        walkon_top = set()    # voids capped with walk-on glass at this level: a floor here, not a drop
        for v in D.house.get("voids", []):
            if k in v.get("through_levels", []):
                blockers.append(("void " + v.get("name", ""), v["rect"]))
                if "walk-on" in (v.get("skylight_on") or "").lower() and v["through_levels"][-1] == k:
                    walkon_top.add("void " + v.get("name", ""))
        blockers += [("lift shaft", q) for q in lift_rects[k]]
        bad = []
        for f, fr in furn:
            if f["t"] in ("car",):
                continue
            fh = furn_height(f)
            for sr, sz in soffits:
                if inter(fr, sr) > 0.01 and sz < fh:
                    bad.append(f"{fname(f)} {[round(v, 2) for v in fr]} (about {fh:.1f} m high) under a stair soffit at {sz:.2f} m")
                    break
            a = sum(inter(fr, w) for w in walls)
            if a > 0.01:
                bad.append(f"{fname(f)} {[round(v, 2) for v in fr]} overlaps walls by {a:.3f} m2")
            for nm, br in blockers:
                b = inter(fr, br)
                if b > 0.01 and not (f["t"] == "planter" and nm.startswith("void")):
                    bad.append(f"{fname(f)} {[round(v, 2) for v in fr]} sits in the {nm} ({b:.2f} m2)")
        rep.add(S, "PASS" if not bad else "FAIL",
                f"{k}: furniture and fixtures clear of walls, stairs, voids and the lift shaft" if not bad
                else f"{k}: furniture/fixture clashes: " + "; ".join(bad))
        # clear floor in front of fixtures (after the adversarial review's fixtures.py): sink, hob, counter and
        # machine 0.75 m deep, WC 0.60 m. A fixture set into a counter is measured from the counter's front edge,
        # and its front is the counter's open long side. A window of the fixture's working width (WC 0.34 m,
        # sink/hob/machine 0.40 m, counter 0.60 m) slides along the front; it passes if some position is clear
        # (obstacles may take up to 2% of the zone: shoulder-height overlaps of a counter corner).
        fx_furn = [(g, r2) for g, r2 in furn if g["t"] not in ("shower", "rug", "mat", "chair", "car", "steps")]
        for f, fr in furn:
            if f["t"] not in FRONT_CLEAR:
                continue
            req, win = FRONT_CLEAR[f["t"]]
            area_f = (fr[2] - fr[0]) * (fr[3] - fr[1])
            host = None
            if f["t"] != "counter":
                host = next((r2 for g, r2 in furn if g is not f and g["t"] in ("counter", "cabinet")
                             and inter(r2, fr) > 0.5 * area_f), None)
            shape = host or fr
            long_x = (shape[2] - shape[0]) >= (shape[3] - shape[1]) - 1e-6
            sq = abs((shape[2] - shape[0]) - (shape[3] - shape[1])) < 0.02
            if f["t"] == "wc":                       # the bowl projects along its long axis
                long_x = (fr[2] - fr[0]) >= (fr[3] - fr[1])
                cands = ["-x", "+x"] if long_x else ["-y", "+y"]
            elif sq:
                cands = ["-x", "+x", "-y", "+y"]
            else:
                cands = ["-y", "+y"] if long_x else ["-x", "+x"]
            obst = [r2 for g, r2 in fx_furn if g is not f and r2 is not host] + walls + \
                   [br for nm, br in blockers if not nm.startswith("void") or nm not in walkon_top]
            best = (0.0, None)
            for sd in cands:
                ax_y = sd[1] == "y"                  # zone grows along y
                lat0, lat1 = (fr[0], fr[2]) if ax_y else (fr[1], fr[3])
                lat0, lat1 = lat0 + 0.02, lat1 - 0.02
                w_ = min(win, lat1 - lat0)
                if sd == "-y":
                    e0 = min(fr[1], host[1]) if host else fr[1]
                elif sd == "+y":
                    e0 = max(fr[3], host[3]) if host else fr[3]
                elif sd == "-x":
                    e0 = min(fr[0], host[0]) if host else fr[0]
                else:
                    e0 = max(fr[2], host[2]) if host else fr[2]
                sg = -1 if sd[0] == "-" else 1
                pos = lat0
                while pos + w_ <= lat1 + 1e-9:
                    dep = 0.0
                    for kk_ in range(1, int(round(req * 100)) + 6):
                        d_ = kk_ / 100
                        a0, a1 = sorted((e0 + sg * 0.01, e0 + sg * d_))
                        z_ = [pos, a0, pos + w_, a1] if ax_y else [a0, pos, a1, pos + w_]
                        if sum(inter(z_, q) for q in obst) > 0.02 * w_ * d_ + 1e-4:
                            break
                        dep = d_
                    if dep > best[0]:
                        best = (dep, sd)
                    pos += 0.05
                    if best[0] >= req:
                        break
                if best[0] >= req:
                    break
            nm_ = fname(f)
            ok = best[0] >= req - 0.02
            rep.add(S, "PASS" if ok else "FAIL",
                    f"{k}: {nm_} {[round(v, 2) for v in fr]}: {best[0]:.2f} m clear in front"
                    + (f" (best side {best[1]})" if best[1] else "") + f" (>= {req:.2f} m over a {win:.2f} m working width)")
        # sliding doors: the leaf must park beside the opening on one face, along a wall, clear of furniture and
        # other openings (or in a declared pocket: "pocket": true, inside a wall)
        for o in L.d["openings"]:
            if o["kind"] != "sliding_door" or o.get("exterior"):
                continue
            x0, y0, x1, y1 = o["rect"]
            ax_x = (o.get("axis") == "x") if o.get("axis") in ("x", "y") else (x1 - x0) >= (y1 - y0)
            w_ = (x1 - x0) if ax_x else (y1 - y0)
            opts = []
            for side in (-1, 1):
                for face in (("pocket",) if o.get("pocket") else ("face-", "face+")):
                    if ax_x:
                        a0, a1 = (x0 - w_, x0) if side < 0 else (x1, x1 + w_)
                        z_ = {"face-": [a0, y0 - 0.08, a1, y0], "face+": [a0, y1, a1, y1 + 0.08],
                              "pocket": [a0, y0 + 0.01, a1, y1 - 0.01]}[face]
                        pocket = [a0, y0 + 0.01, a1, y1 - 0.01]
                    else:
                        a0, a1 = (y0 - w_, y0) if side < 0 else (y1, y1 + w_)
                        z_ = {"face-": [x0 - 0.08, a0, x0, a1], "face+": [x1, a0, x1 + 0.08, a1],
                              "pocket": [x0 + 0.01, a0, x1 - 0.01, a1]}[face]
                        pocket = [x0 + 0.01, a0, x1 - 0.01, a1]
                    hitf = sorted({fname(g) for g, r2 in furn if g["t"] not in ("rug", "mat") and inter(z_, r2) > 0.002})
                    hito = [p_["id"] for p_ in L.d["openings"] if p_ is not o and inter(z_, p_["rect"]) > 0.0005]
                    pa = max(1e-9, (pocket[2] - pocket[0]) * (pocket[3] - pocket[1]))
                    cov = min(1.0, sum(inter(pocket, wv) for wv in walls) / pa)
                    bad_ = hitf + hito + ([] if cov >= 0.95 else [f"only {100 * cov:.0f}% wall behind the leaf"])
                    lab_ = f"{'-' if side < 0 else '+'}{'x' if ax_x else 'y'} {face}"
                    opts.append((len(bad_), lab_, bad_))
            opts.sort(key=lambda t: t[0])
            nb, lab_, bad_ = opts[0]
            rep.add(S, "PASS" if nb == 0 else "FAIL",
                    f"{k}: {o.get('id')} sliding door {w_:.2f} m parks clear ({lab_}, along a wall)" if nb == 0
                    else f"{k}: {o.get('id')} sliding door {w_:.2f} m has nowhere to park: best option {lab_} is blocked by "
                         + ", ".join(bad_) + "; make it hinged, a pocket door, or clear a wall beside it")
        # WC: centreline >= 0.40 m from a side wall or fixture, >= 0.60 m clear in front (common practice; the
        # NBC accessible-WC figure is 0.45-0.50 m to the side wall)
        for f, fr in furn:
            if f["t"] != "wc" or f.get("face") not in ("-x", "+x", "-y", "+y"):
                continue
            others = walls + [r2 for g, r2 in furn if g is not f and g["t"] not in ("shower", "rug", "mat")]
            fx = f["face"][1] == "x"
            sgn = 1 if f["face"][0] == "+" else -1
            cxw, cyw = (fr[0] + fr[2]) / 2, (fr[1] + fr[3]) / 2

            def ray(x, y, dx, dy, lim=1.2):
                t = 0.0
                while t < lim:
                    t += 0.01
                    px, py = x + dx * t, y + dy * t
                    if any(q[0] <= px <= q[2] and q[1] <= py <= q[3] for q in others):
                        return t
                return lim
            if fx:
                side_d = min(ray(cxw, cyw, 0, 1), ray(cxw, cyw, 0, -1))
                front = ray(fr[2] if sgn > 0 else fr[0], cyw, sgn, 0)
            else:
                side_d = min(ray(cxw, cyw, 1, 0), ray(cxw, cyw, -1, 0))
                front = ray(cxw, fr[3] if sgn > 0 else fr[1], 0, sgn)
            room_n = next((q["name"] for q in D.rooms[k] if q["label"] and q["label"] == L.label_at(cxw, cyw)), "?")
            ok = side_d >= 0.40 - 0.005 and front >= 0.60 - 0.005
            rep.add(S, "PASS" if ok else "WARN",
                    f"{k}: {room_n} WC centreline {side_d:.2f} m from the nearest side wall or fixture (>= 0.40), "
                    f"{front:.2f} m clear in front (>= 0.60)")
        # doors
        for o in L.d["openings"]:
            x0, y0, x1, y1 = o["rect"]
            leaf = D.house.get("design", {}).get("door_leaves", {}).get(o.get("id"))
            if o.get("in_ceiling") or o.get("axis") == "z":
                continue
            walk = o["kind"] in WALK_KINDS or bool(leaf)
            # glass low enough to fall through, beside a stair opening or void: fixed and rated as a 1.0 m guard?
            if o["kind"] in ("glass", "glass_door", "sliding_door", "window") and (o.get("sill") or 0) < 1.0:
                ax_ = (o.get("axis") == "x") if o.get("axis") in ("x", "y") else (x1 - x0) >= (y1 - y0)
                fronts = ([[x0 + 0.05, y0 - 0.6, x1 - 0.05, y0], [x0 + 0.05, y1, x1 - 0.05, y1 + 0.6]] if ax_
                          else [[x0 - 0.6, y0 + 0.05, x0, y1 - 0.05], [x1, y0 + 0.05, x1 + 0.6, y1 - 0.05]])
                near = [nm for nm, br in blockers if (nm.startswith("stair opening") or nm.startswith("void"))
                        and nm not in walkon_top and any(inter(z_, br) > 0.05 for z_ in fronts)]
                if near:
                    gh = (o.get("guard_h") or 0) >= 1.0 - 1e-6
                    lf = D.house.get("design", {}).get("door_leaves", {}).get(o.get("id"))
                    leaf_clear = bool(lf) and not any(inter([min(lf[0], lf[2]) - 0.3, min(lf[1], lf[3]) - 0.3,
                                                             max(lf[0], lf[2]) + 0.3, max(lf[1], lf[3]) + 0.3], br) > 0.01
                                                       for nm, br in blockers if nm == near[0])
                    sill = o.get("sill") or 0
                    if o.get("operable") is False and gh:
                        st, why = "PASS", "fixed, rated as a 1.0 m guard"
                    elif leaf_clear and gh:
                        st, why = "PASS", "the opening leaf is away from it and the fixed part is rated as a 1.0 m guard"
                    elif o["kind"] == "window" and sill >= 0.85 and o.get("restrictor"):
                        st, why = "PASS", "opening window over a drop with a restrictor (opening limited to 100 mm)"
                    elif o["kind"] == "window" and sill >= 0.85:
                        st, why = "WARN", "an opening window over a drop: fit a restrictor, or a rail to 1.0 m"
                    else:
                        st, why = "FAIL", ("glass you can walk into beside a drop: make the part beside it fixed "
                                           "(operable: false, or a door_leaves leaf away from it) and rated as a 1.0 m guard")
                    rep.add(S, st, f"{k}: {o.get('id')} ({o['kind']}, sill {sill:.2f} m) beside the {near[0]}: {why} "
                                   f"(guards >= 1.0 m by analogy with NBC 2016 Pt 3 12.11)")
                    if o["kind"] == "glass" and o.get("operable") is False:
                        continue
            if o["kind"] == "glass" and o.get("operable") is False and not leaf:
                continue
            if o["kind"] == "glass" and (o.get("sill") or 0) <= 0.2:
                mx, my = (x0 + x1) / 2, (y0 + y1) / 2
                ax = (o.get("axis") == "x") if o.get("axis") in ("x", "y") else (x1 - x0) >= (y1 - y0)
                pts = [(mx, y0 - 0.4), (mx, y1 + 0.4)] if ax else [(x0 - 0.4, my), (x1 + 0.4, my)]
                # a full-height glass panel is a door only if it opens onto a walkable outdoor room
                names = set()
                for q in pts:
                    lab = L.label_at(*q)
                    names |= {r["name"].lower() for r in D.rooms[k] if r["label"] == lab and lab}
                walk = any(w in n for n in names for w in ("balcony", "terrace", "passage", "deck", "outdoor", "porch"))
            if not walk:
                continue
            if leaf:                      # only the opening leaf of a mostly fixed glazed screen is a door
                x0, y0, x1, y1 = min(leaf[0], leaf[2]), min(leaf[1], leaf[3]), max(leaf[0], leaf[2]), max(leaf[1], leaf[3])
            along_x = (o.get("axis") == "x") if o.get("axis") in ("x", "y") else (x1 - x0) >= (y1 - y0)
            wdt = (x1 - x0) if along_x else (y1 - y0)
            dep = 0.75
            e = 0.03
            need = min(wdt - 2 * e, 0.84)
            best = None
            pos = 0.0
            step = 0.05
            while True:
                s0 = (x0 if along_x else y0) + e + pos
                s1 = s0 + need
                if s1 > (x1 if along_x else y1) - e + 1e-9:
                    break
                if along_x:
                    zones = {"-y": [s0, y0 - dep, s1, y0 - 0.02], "+y": [s0, y1 + 0.02, s1, y1 + dep]}
                else:
                    zones = {"-x": [x0 - dep, s0, x0 - 0.02, s1], "+x": [x1 + 0.02, s0, x1 + dep, s1]}
                hits = []
                for sd, z in zones.items():
                    for f, fr in furn:
                        if f["t"] in ("steps", "ramp", "platform_lift", "rug", "mat"):
                            continue          # the approach itself, or loose floor cover
                        a = inter(z, fr)
                        if a > 0.02:
                            hits.append(f"{sd}: {fname(f)} {a:.2f} m2")
                    for wv in walls:
                        a = inter(z, wv)
                        if a > 0.01:
                            hits.append(f"{sd}: wall {[round(v, 2) for v in wv]}")
                    for nm, br in blockers:
                        if nm.startswith("stair") and inter(z, br) > 0.02:
                            hits.append(f"{sd}: {nm} step")
                if best is None or len(hits) < len(best):
                    best = hits
                if not hits:
                    break
                pos += step
            if best is None:
                continue
            nm = f"{k}: {o.get('id')} {o['kind']} {wdt:.2f} m"
            if best:
                # a door that only gives maintenance access into a light slot / court / void is WARN, not FAIL
                into = (o.get("opens_into") or o.get("near") or "").lower()
                maint = any(w in into for w in ("slot", "lightwell", "light well", "court", "shaft"))
                rep.add(S, "WARN" if maint else "FAIL",
                        f"{nm}: no clear 0.75 m approach on both sides: " + "; ".join(sorted(set(best)))
                        + (" (maintenance access into a light slot)" if maint else ""))
            # hinged leaf: a clear w x w square on the side it opens into ("opens_into": room name), else on either side
            if o["kind"] in ("door", "main_door", "service_door"):
                into = o.get("opens_into")
                sides = (("-y", y0 - wdt, y0 - 0.02), ("+y", y1 + 0.02, y1 + wdt)) if along_x \
                    else (("-x", x0 - wdt, x0 - 0.02), ("+x", x1 + 0.02, x1 + wdt))
                res = {}
                for sd in sides:
                    z = [x0 + e, sd[1], x1 - e, sd[2]] if along_x else [sd[1], y0 + e, sd[2], y1 - e]
                    hit = [fname(f) for f, fr in furn if inter(z, fr) > 0.02] + \
                          ["wall" for wv in walls if inter(z, wv) > 0.01]
                    mx, my = (z[0] + z[2]) / 2, (z[1] + z[3]) / 2
                    lab = L.label_at(mx, my)
                    rn = {q["name"] for q in D.rooms[k] if q["label"] == lab and lab}
                    res[sd[0]] = (hit, rn)
                if into:
                    side = next((sd for sd, (_, rn) in res.items() if into in rn), None)
                    if side is None:
                        rep.add(S, "WARN", f"{nm}: opens_into '{into}' is on neither side of the door")
                    else:
                        hit = res[side][0]
                        rep.add(S, "PASS" if not hit else "FAIL",
                                f"{nm}: leaf swings into {into} clear" if not hit
                                else f"{nm}: leaf swinging into {into} hits " + ", ".join(sorted(set(hit))))
                elif not best:
                    ok_side = any(not h for h, _ in res.values())
                    rep.add(S, "PASS" if ok_side else "WARN",
                            f"{nm}: leaf can swing clear on at least one side (no opens_into given)" if ok_side
                            else f"{nm}: no side has a clear {wdt:.2f} m square for the door leaf; make it sliding or re-hang it")
        # gate at the head of a descending flight on upper floors (lift door faces it)
        if k != LEVELS[0]:
            gates = [gt for gt in D.house.get("design", {}).get("stair_gates", []) if gt.get("level") == k]
            arrives = any(st["from_levels"][1] == k or st["from_levels"][0] == k for st in stairs)
            if arrives:
                rep.add(S, "PASS" if gates else "WARN",
                        f"{k}: self-closing gate at the head of the descending flight ({gates[0]['rect']})" if gates
                        else f"{k}: no gate at the head of the descending flight (lift door faces it): add a self-closing gate")
        # kitchen to dining: an open boundary (same region) or a short door route
        kits = [r for r in D.rooms[k] if r["type"] == "kitchen" and r["label"]]
        dins = [r for r in D.rooms[k] if r["label"] and ("dining" in r["name"].lower() or r["type"] == "dining")]
        if kits and dins:
            g = D.graph(k)
            kr, dr = kits[0], dins[0]
            if kr["label"] == dr["label"]:
                rep.add(S, "PASS", f"{k}: kitchen to dining: open plan (no wall or door between {kr['name']} and {dr['name']})")
            else:
                prev = {kr["label"]: None}
                q = deque([kr["label"]])
                while q:
                    a = q.popleft()
                    for b, oid in g.get(a, ()):
                        if b not in prev:
                            prev[b] = (a, oid)
                            q.append(b)
                if dr["label"] in prev:
                    path, n = [], dr["label"]
                    while prev[n]:
                        path.append(prev[n][1])
                        n = prev[n][0]
                    rep.add(S, "PASS" if len(path) <= 2 else "WARN",
                            f"{k}: kitchen to dining through {len(path)} door(s): {', '.join(reversed(path))}")
                else:
                    rep.add(S, "FAIL", f"{k}: kitchen does not connect to the dining")
        # bed to en-suite: a route at least 0.75 m wide (walls and furniture) from beside each bed, on either long
        # side, to every door leading from the bedroom towards its bath (direct, or through a small lobby)
        regs = D.reg[k]
        pair = {}
        for p_ in L.ops:
            o_ = p_["o"]
            if len(p_["labels"]) == 2 and (o_["kind"] in WALK_KINDS):
                a_, b_ = p_["labels"]
                pair.setdefault(a_, []).append((b_, o_))
                pair.setdefault(b_, []).append((a_, o_))

        def towards_bath(lab):
            rg = regs.get(lab, {})
            if any(t in ("bath", "wc") for t in rg.get("types", [])):
                return True
            if rg.get("type") == "circulation" and rg.get("area", 99) < 4.0:
                return any(any(t in ("bath", "wc") for t in regs.get(b_, {}).get("types", [])) for b_, _ in pair.get(lab, []))
            return False
        for r in D.rooms[k]:
            if r["type"] != "bedroom" or not r["label"]:
                continue
            beds = [f for f in L.d.get("furniture", []) if f["t"] == "bed"
                    and L.label_at(*[(c0 + c1) / 2 for c0, c1 in zip(furn_rect(f)[:2], furn_rect(f)[2:])]) == r["label"]]
            doors_ = [o_ for b_, o_ in pair.get(r["label"], []) if towards_bath(b_)]
            for bd in beds:
                br_ = furn_rect(bd)
                # start where a sleeper leaves the bed: at the foot corner of either long side (the bedside strip
                # itself only needs the usual 0.6 m; the 0.75 m applies from there to the door)
                hd = bd.get("head")
                if hd in ("-x", "+x"):
                    lx = True
                elif hd in ("-y", "+y"):
                    lx = False
                else:
                    lx = (br_[2] - br_[0]) >= (br_[3] - br_[1])
                if lx:
                    feet = [br_[0]] if hd == "+x" else [br_[2]] if hd == "-x" else [br_[0], br_[2]]
                    starts = [(fx_, br_[1] - 0.30) for fx_ in feet] + [(fx_, br_[3] + 0.30) for fx_ in feet]
                else:
                    feet = [br_[1]] if hd == "+y" else [br_[3]] if hd == "-y" else [br_[1], br_[3]]
                    starts = [(br_[0] - 0.30, fy_) for fy_ in feet] + [(br_[2] + 0.30, fy_) for fy_ in feet]
                for o_ in doors_:
                    # goal: the 0.75 m deep approach zone on the bedroom side of the door (not the far side)
                    q0, q1, q2, q3 = o_["rect"]
                    ax_ = (o_.get("axis") == "x") if o_.get("axis") in ("x", "y") else (q2 - q0) >= (q3 - q1)
                    zs = ([[q0, q1 - 0.75, q2, q1], [q0, q3, q2, q3 + 0.75]] if ax_ else [[q0 - 0.75, q1, q0, q3], [q2, q1, q2 + 0.75, q3]])
                    goal = next((z for z in zs if L.label_at((z[0] + z[2]) / 2, (z[1] + z[3]) / 2) == r["label"]), zs[0])
                    best_ = None
                    for st_ in starts:
                        d_ = walk_dist(D, k, st_, goal, reach=0.0, body=0.375, only_label=r["label"])
                        if d_ is not None and (best_ is None or d_ < best_):
                            best_ = d_
                    rep.add(S, "PASS" if best_ is not None else "FAIL",
                            f"{k}: {r['name']}: a 0.75 m clear route from beside the bed to {o_.get('id')} ({best_:.1f} m)"
                            if best_ is not None else
                            f"{k}: {r['name']}: no 0.75 m clear route from the foot of either long side of the bed {[round(v, 2) for v in br_]} "
                            f"to {o_.get('id')} (furniture or walls pinch it)")
        # hob to dining table walking distance
        hobs = [f for f in L.d.get("furniture", []) if f["t"] == "hob"]
        tabs = [f for f in L.d.get("furniture", []) if f["t"] == "table" and "dining" in (f.get("label") or "").lower()]
        if hobs and tabs:
            h_ = hobs[0]
            hr = furn_rect(h_)
            fc = h_.get("face") or "+y"
            off = {"+y": (0, -1), "-y": (0, 1), "+x": (-1, 0), "-x": (1, 0)}[fc]
            cxh, cyh = (hr[0] + hr[2]) / 2, (hr[1] + hr[3]) / 2
            hw = (hr[3] - hr[1]) / 2 if fc[1] == "y" else (hr[2] - hr[0]) / 2
            st_ = (cxh + off[0] * (hw + 0.30), cyh + off[1] * (hw + 0.30))
            dwalk = walk_dist(D, k, st_, furn_rect(tabs[0]))
            if dwalk is None:
                rep.add(S, "FAIL", f"{k}: no walking route from the hob to the dining table")
            else:
                rep.add(S, "PASS" if dwalk <= 6.0 else "WARN",
                        f"{k}: hob to dining table: about {dwalk:.1f} m on foot (cook's standing point to within 0.45 m of "
                        f"the table, round furniture, through doors, keeping a 0.4 m body width clear; <= 6 m reads as a short serving route)")
        # new exterior doors above outside ground
        if k == "ground":
            base_ids = set()
            try:
                base_ids = {q["id"] for q in D._base_ground_openings}
            except AttributeError:
                pass
            z = L.z
            for o in L.d["openings"]:
                if o["kind"] in ("door", "service_door", "sliding_door", "glass_door") and o.get("exterior") \
                        and o.get("id") not in base_ids and z > 0.15:
                    x0, y0, x1, y1 = o["rect"]
                    along_x = (x1 - x0) >= (y1 - y0)
                    zones = ([x0, y0 - 1.2, x1, y0], [x0, y1, x1, y1 + 1.2]) if along_x else ([x0 - 1.2, y0, x0, y1], [x1, y0, x1 + 1.2, y1])
                    stepish = [furn_rect(f) for f in L.d.get("furniture", []) if f["t"] in ("steps", "ramp", "platform_lift")]
                    ss = D.house.get("design", {}).get("service_steps")
                    for it in (ss if isinstance(ss, list) else [ss] if ss else []):
                        for key in ("landing", "rect"):
                            if isinstance(it, dict) and it.get(key):
                                stepish.append(it[key])
                        for st_ in (it.get("steps", []) if isinstance(it, dict) else []):
                            stepish.append(st_["rect"] if isinstance(st_, dict) else st_)
                    has = any(inter(zz, sr) > 0.05 for zz in zones for sr in stepish)
                    rep.add(S, "PASS" if has else "FAIL",
                            f"ground: exterior door {o.get('id')} is {z:.2f} m above the outside ground: "
                            + ("steps/ramp drawn outside it" if has else "no steps, ramp or platform lift drawn outside it"))
    return


def check_ageing_daylight(rep, D, beds):
    S = "7. Ageing in place and daylight"
    spec = D.house.get("design", {})
    main = spec.get("main_suite")
    mains = [b for b in beds if (main and b["name"] == main) or (not main and any(w in b["name"].lower() for w in ("master", "owner", "main")))]
    if not mains:
        rep.add(S, "WARN", "main suite not identified (set design.main_suite in the JSON)")
    for b in mains:
        k = b["level"]
        g = D.graph(k)
        ids = set()
        for l, oid in g.get(b["label"], ()):
            ids.add(oid)
            if set(D.reg[k].get(l, {}).get("types", [])) & (WET | {"store"}):
                for l2, oid2 in g.get(l, ()):
                    if set(D.reg[k].get(l2, {}).get("types", [])) & WET:
                        ids.add(oid2)
        for o in D.lv[k].d["openings"]:
            if o.get("id") in ids:
                ok = o.get("width_m", 0) >= NORMS["route_door"] - 1e-3
                rep.add(S, "PASS" if ok else "FAIL", f"{k}: {b['name']} route door {o['id']} {o.get('width_m', 0):.2f} m (min 0.90)")
        rep.add(S, "INFO", f"main suite: {b['name']} on the {k} floor")
    for o in D.lv["ground"].d["openings"]:
        if o["kind"] == "main_door":
            rep.add(S, "PASS" if o.get("width_m", 0) >= NORMS["route_door"] else "FAIL", f"main door {o.get('width_m', 0):.2f} m")
    for k in LEVELS:
        for o in D.lv[k].d["openings"]:
            if o["kind"] == "door" and o.get("width_m", 1) < NORMS["door_min"] - 1e-3:
                rep.add(S, "WARN", f"{k}: door {o.get('id')} only {o.get('width_m'):.2f} m wide")
    # daylight
    sky = []
    for v in D.house.get("voids", []):
        if v.get("skylight_on"):
            sky.append(v)
    hts = D.house.get("heights", {})
    for k in LEVELS:
        for r in D.rooms[k]:
            if r["type"] not in HABITABLE | {"pooja"} or not r["label"]:
                continue
            s = D.reg[k][r["label"]]
            own = [o for o in r["own_openings"] if o["kind"] in ("window", "glass", "door", "main_door") and o.get("_facade")]
            reg = [o for o in s["openings"] if o["kind"] in ("window", "glass") and o.get("_facade")]
            area = sum(opening_area(o, hts) for o in own if o["kind"] in ("window", "glass"))
            lit_by = []
            for v in sky:
                tl = v.get("through_levels", [])
                if k in tl or (tl and LEVELS.index(k) == LEVELS.index(tl[0]) - 1):
                    i0, j0, i1, j1 = rect_cells(v["rect"])
                    L = D.lv[k]
                    idx = D.rooms[k].index(r)
                    if any(L.sub[j * W + i] == idx for j in range(max(0, j0 - 8), min(H, j1 + 8))
                           for i in range(max(0, i0 - 8), min(W, i1 + 8))):
                        lit_by.append(v.get("name", "skylight"))
            base = r["sub_area"] or s["area"]
            ratio = area / base if base else 0
            if (own and ratio >= NORMS["window_ratio"]) or lit_by:
                st = "PASS"
            elif own or reg:
                st = "WARN"
            else:
                st = "FAIL" if r["type"] != "pooja" else "WARN"
            how = f"own windows {[o['id'] for o in own]} ({area:.2f} m2, {100 * ratio:.0f}% of its ~{base:.1f} m2)"
            if not own and reg:
                how += f"; borrows light from the open plan via {[o['id'] for o in reg]}"
            rep.add(S, st, f"{k}: {r['name']}: {how}" + (f", skylight via {lit_by}" if lit_by else ""),
                    level=k, room=r["name"], window_pct=round(100 * ratio))


def evidence(rep, A, D, orient):
    S = "8. Evidence for the scores"
    for k in LEVELS:
        for tag, X in (("as drawn", A), ("redesign", D)):
            L = X.lv[k]
            rows = []
            for p in L.ops:
                o = p["o"]
                if not (o.get("exterior") or o.get("_facade")):
                    continue
                names = [X.rooms[k][q]["name"] for q in sorted(p.get("subs", ())) if X.rooms[k][q]["type"] not in OUTDOOR_TYPES]
                rows.append(f"{o['id']} ({side_of(o)}, {o.get('width_m', 0):.2f} m) -> {'/'.join(names) or '-'}")
            rep.add(S, "INFO", f"{k} {tag}: facade openings serve: " + "; ".join(rows))
        for tag, X in (("as drawn", A), ("redesign", D)):
            tot = circ = store = 0.0
            seen = set()
            for r in X.rooms[k]:
                if not r["label"] or r["label"] in seen or r["type"] in OUTDOOR_TYPES:
                    continue
                seen.add(r["label"])
                a = X.reg[k][r["label"]]["area"]
                tot += a
                ts = X.reg[k][r["label"]]["types"]
                if all(t in ("circulation", "stair") for t in ts):
                    circ += a
                if all(t == "store" for t in ts):
                    store += a
            rep.add(S, "INFO", f"{k} {tag}: labelled indoor area {tot:.1f} m2, separate circulation {circ:.1f} m2, separate storage {store:.1f} m2",
                    level=k, variant=tag, area=round(tot, 1), circulation=round(circ, 1), storage=round(store, 1))
    if orient:
        for k in LEVELS:
            rows = []
            for r in D.rooms[k]:
                if not r["label"] or r["type"] in ("void",):
                    continue
                c = D.reg[k][r["label"]]["centroid"] if len(D.reg[k][r["label"]]["names"]) == 1 else tuple(r["at"])
                b = orient.bearing(*c)
                rows.append(f"{r['name']} grid {orient.grid_zone(*c)} / true {orient.d16(b)} {b:.0f}")
            rep.add(S, "INFO", f"{k} Vastu zones (redesign, region centroid or label point): " + "; ".join(rows))
        gridname = {"-x": "N", "+y": "E", "+x": "S", "-y": "W"}
        for k in LEVELS:
            rows = []
            for f in D.house["levels"][k].get("furniture", []):
                if f.get("t") not in ("hob", "sink", "pooja", "bed", "wc", "tank"):
                    continue
                if "rect" in f:
                    c = ((f["rect"][0] + f["rect"][2]) / 2, (f["rect"][1] + f["rect"][3]) / 2)
                else:
                    c = tuple(f["at"])
                b = orient.bearing(*c)
                extra = ""
                if f.get("face") and f["t"] == "pooja":
                    opp = {"-x": "+x", "+x": "-x", "-y": "+y", "+y": "-y"}[f["face"]]
                    extra = (f", idols face {gridname[f['face']]}, worshipper faces {gridname[opp]} "
                             f"(true {orient.d16(orient.axis_bearing(opp))})")
                elif f.get("face"):
                    extra = f", user faces {gridname.get(f['face'], f['face'])} (true {orient.d16(orient.axis_bearing(f['face']))})"
                if f.get("head"):
                    extra = f", head to {gridname.get(f['head'], f['head'])} (true {orient.d16(orient.axis_bearing(f['head']))})"
                rows.append(f"{f['t']}{' ' + f['label'] if f.get('label') else ''} at ({c[0]:.2f}, {c[1]:.2f}) grid {orient.grid_zone(*c)} / true {orient.d16(b)}{extra}")
            if rows:
                rep.add(S, "INFO", f"{k} Vastu fixtures: " + "; ".join(rows))
        # what sits above the hob and the pooja
        for f_lvl in LEVELS[:-1]:
            up = LEVELS[LEVELS.index(f_lvl) + 1]
            Lu = D.lv[up]
            for f in D.house["levels"][f_lvl].get("furniture", []):
                if f.get("t") not in ("hob", "pooja"):
                    continue
                r = f.get("rect") or [f["at"][0] - 0.3, f["at"][1] - 0.3, f["at"][0] + 0.3, f["at"][1] + 0.3]
                i0, j0, i1, j1 = rect_cells(r)
                over = {}
                for j in range(j0, j1):
                    for i in range(i0, i1):
                        kk = j * W + i
                        t = D.rooms[up][Lu.sub[kk]]["type"] if (not Lu.barrier[kk] and Lu.sub[kk] >= 0) else "wall/void"
                        over[t] = over.get(t, 0) + 1
                wet = sum(v for t, v in over.items() if t in WET)
                rep.add(S, "FAIL" if wet else "PASS", f"{f_lvl} {f['t']}: above it on the {up} floor: " +
                        ", ".join(f"{t} {100 * v / max(1, sum(over.values())):.0f}%" for t, v in sorted(over.items(), key=lambda q: -q[1])))


OUTDOOR_NAMES = {"Balcony", "Planter", "Parking", "Entry", "Entry Porch", "Passageway", "Outdoor Party Area/Lounge"}


def outdoor_masks(A, k):
    """As-drawn (out, gap): out = outside the outline or in an outdoor room; gap = open outline edge of an indoor room."""
    Lb = A.lv[k]
    if hasattr(Lb, "_masks"):
        return Lb._masks
    olabs = {r["label"] for r in A.rooms[k] if r["name"] in OUTDOOR_NAMES or r["type"] == "outdoor"}
    out = bytearray(W * H)
    gap = bytearray(W * H)
    for kk in range(W * H):
        if not Lb.inside[kk] or (Lb.label[kk] in olabs and not Lb.barrier[kk]):
            out[kk] = 1
        elif Lb.open_edge[kk]:
            gap[kk] = 1
    Lb._masks = (out, gap)
    return Lb._masks


def mark_facade(A, D):
    """Tag every opening that faces outside: exterior flag, or touching outside/outdoor space as drawn."""
    for X in (A, D):
        for k in LEVELS:
            Lb = A.lv[k]
            out, gap = outdoor_masks(A, k)
            for o in X.lv[k].d["openings"]:
                i0, j0, i1, j1 = rect_cells(o["rect"])
                hit = False
                for j in range(max(0, j0 - 3), min(H, j1 + 3)):
                    for i in range(max(0, i0 - 3), min(W, i1 + 3)):
                        kk = j * W + i
                        if (out[kk] or gap[kk]) and not Lb.barrier[kk]:
                            hit = True
                            break
                    if hit:
                        break
                o["_facade"] = hit or bool(o.get("exterior"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default=str(SRC / "house.json"))
    ap.add_argument("--design", default=str(SRC / "review" / "house_redesign.json"))
    ap.add_argument("--baseline", action="store_true", help="check the as-drawn plan itself")
    ap.add_argument("--json", help="write results here")
    ap.add_argument("--quiet", action="store_true", help="print only WARN and FAIL")
    ap.add_argument("--strict-facade", action="store_true",
                    help="original rule: every facade opening identical (ignores the owner's +x/+y and porch-door approval)")
    a = ap.parse_args(argv)
    base = json.loads(pathlib.Path(a.base).read_text(encoding="utf-8"))
    dpath = a.base if a.baseline else a.design
    if not pathlib.Path(dpath).exists():
        print(f"no design file at {dpath}", file=sys.stderr)
        return 2
    des = json.loads(pathlib.Path(dpath).read_text(encoding="utf-8"))
    A = Analysis(base)
    D = A if a.baseline else Analysis(des)
    mark_facade(A, D)
    D._regions()
    if D is not A:
        A._regions()
    orient = None
    try:
        sys.path.insert(0, str(HERE))
        import review_drawings as rd
        review = json.loads((SRC / "review" / "review.json").read_text(encoding="utf-8"))
        orient = rd.make_orient(base, review)
    except Exception as e:  # pragma: no cover
        print(f"(orientation helper unavailable: {e})", file=sys.stderr)
    rep = Report()
    check_facade(rep, base, des, A, D, strict=a.strict_facade)
    check_rooms(rep, D)
    beds = check_bedrooms(rep, D)
    check_stairs(rep, D)
    check_lift(rep, D)
    check_wet(rep, D, beds)
    check_ageing_daylight(rep, D, beds)
    D._base_ground_openings = base["levels"]["ground"]["openings"]
    check_clearances(rep, D)
    evidence(rep, A, D, orient)
    print(f"check_redesign: {dpath} against {a.base}")
    print(rep.text(a.quiet))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps({"design": dpath, "base": a.base, "counts": rep.counts(), "items": rep.items},
                                                   indent=1, default=str), encoding="utf-8")
    return 1 if rep.counts()["FAIL"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
