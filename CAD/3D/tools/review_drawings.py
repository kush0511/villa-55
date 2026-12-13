#!/usr/bin/env python3
"""
Drawings and page fragments for the architecture review (site/review/).

    python3 CAD/3D/tools/review_drawings.py --out /tmp/review-svg   # just the SVG drawings
    python3 CAD/3D/tools/build_site.py                             # builds review.html with them

Inputs (read only):
  CAD/3D/source/house.json                 the developer's plan ("as drawn")
  CAD/3D/source/review/house_revised.json  the proposed internal layout (same schema as house.json)
  CAD/3D/source/review/review.json         orientation, furniture, callouts, Vastu rows, scores

Per floor it draws: the plan as drawn with numbered critique callouts and the plan revised with
numbered changes (new walls in terracotta, removed walls dashed), and a Vastu overlay of each: the
true-compass 8 directions / 16 zones from the plot centre, the house's own 3 x 3 grid and its centre
(Brahmasthan), rooms coloured by how well they fit. Everything is computed from the JSON, so a
change of orientation (review.json -> orientation) redraws every compass and zone.

Standard library only.
"""
import argparse
import html
import json
import math
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ROOT3D = HERE.parent
SRC = ROOT3D / "source"
LEVELS = ["ground", "first", "second"]
LEVEL_NAMES = {"ground": "Ground floor", "first": "First floor", "second": "Second floor"}
DIR8 = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
DIR16 = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
DIR_NAMES = {"N": "north", "NE": "north-east", "E": "east", "SE": "south-east", "S": "south",
             "SW": "south-west", "W": "west", "NW": "north-west"}
SHORT = {"Indoor Party Area /Lounge": "Lounge", "Outdoor Party Area/Lounge": "Terrace", "Study /Home Office": "Home office",
         "Walk In Closet": "Closet", "Lift Shaft": "Lift", "Laundry + Handwash": "Laundry", "Living Area": "Living",
         "Guest Bedroom": "Guest bedroom", "Elders' Bedroom": "Elders' bedroom", "Children's Suite": "Children's suite",
         "Master Bedroom": "Master bedroom", "Master Toilet": "Toilet", "Shared Toilet": "Shared toilet",
         "Powder Room": "Powder", "Entry Porch": "Porch", "Family Lounge": "Family lounge", "Pooja Unit": "Pooja",
         "Pooja Room": "Pooja", "Guest Suite": "Guest suite", "Bedroom-02": "Bedroom-02"}
SKIP_LABELS = {"Bay Window", "Planter", "Entry"}
S = 100.0  # SVG units per metre
FIT = {"yes": "Yes", "partial": "Partly", "no": "No"}

CSS = """
.rv-svg{font-family:system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
.rv-bg{fill:#fff}.rv-site{fill:#f2ede4}.rv-plot{fill:#fbf8f3;stroke:#b0603b;stroke-width:3;stroke-dasharray:18 10}
.rv-pave{fill:#ece6dc}.rv-floor{fill:#f4eee4}.rv-wall{fill:#2b2621}.rv-new{fill:#b0603b}
.rv-gone{fill:none;stroke:#c0392b;stroke-width:3;stroke-dasharray:8 6}
.rv-cut{fill:#f4eee4}.rv-win{stroke:#4f86b4;stroke-width:3;fill:none}.rv-glass{stroke:#4f86b4;stroke-width:5;fill:none}
.rv-door{stroke:#9c7b55;stroke-width:5;fill:none}.rv-door.rv-hl,.rv-glass.rv-hl,.rv-win.rv-hl{stroke:#b0603b}
.rv-main{stroke:#b0603b;stroke-width:9;fill:none}
.rv-tread{fill:none;stroke:#a3968a;stroke-width:1.6}.rv-step{fill:#ece6dc;stroke:#b5aa9c;stroke-width:1.5}
.rv-void{fill:#e4eef6;stroke:#4f86b4;stroke-width:2;stroke-dasharray:10 6}.rv-voidx{stroke:#9ab8d3;stroke-width:1.5}
.rv-wog{fill:#cfe3f1;stroke:#4f86b4;stroke-width:1.5}.rv-plant{fill:#dfe9d3;stroke:#9db58a;stroke-width:1.5}
.rv-terr{fill:#efe8dc;stroke:#b5aa9c;stroke-width:1.5}
.rv-f{fill:#fff;stroke:#8f8577;stroke-width:2}.rv-fd{fill:#e9e2d6;stroke:#8f8577;stroke-width:2}
.rv-fs{fill:#ddd3c4;stroke:#8f8577;stroke-width:2}.rv-fl{stroke:#8f8577;stroke-width:1.6;fill:none}
.rv-car{fill:none;stroke:#b5aa9c;stroke-width:2.5}.rv-tank{fill:none;stroke:#2b2621;stroke-width:2.5;stroke-dasharray:8 5}
.rv-arrow{stroke:#b0603b;stroke-width:4;fill:none}.rv-arrowh{fill:#b0603b}
.rv-lab{font-size:30px;font-weight:600;fill:#1c1915;text-anchor:middle;paint-order:stroke;stroke:#f4eee4;stroke-width:6px;stroke-linejoin:round}
.rv-size{font-size:22px;font-weight:400;fill:#6b6257}
.rv-small{font-size:22px;fill:#6b6257;text-anchor:middle}
.rv-site-lab{font-size:28px;fill:#8a7f72;text-anchor:middle;font-style:italic}
.rv-route{fill:none;stroke:#b0603b;stroke-width:6;stroke-dasharray:16 11;stroke-linecap:round;stroke-linejoin:round}
.rv-co circle{fill:#1c1915;stroke:#fff;stroke-width:5}.rv-co.rv-chg circle{fill:#b0603b}
.rv-co text{fill:#fff;font-size:34px;font-weight:700;text-anchor:middle;dominant-baseline:central}
.rv-sect0{fill:#d4b27c;fill-opacity:.10}.rv-sect1{fill:#ffffff;fill-opacity:0}
.rv-ray{stroke:#b0603b;stroke-width:2.5;stroke-opacity:.75}.rv-tick{stroke:#b0603b;stroke-width:2}
.rv-dir{font-size:30px;font-weight:700;fill:#b0603b;text-anchor:middle;dominant-baseline:central;paint-order:stroke;stroke:#fbf8f3;stroke-width:7px}
.rv-dir16{font-size:21px;font-weight:600;fill:#c48a6c;text-anchor:middle;dominant-baseline:central;paint-order:stroke;stroke:#fbf8f3;stroke-width:6px}
.rv-grid{fill:none;stroke:#4f6d8a;stroke-width:2.5;stroke-dasharray:12 8}.rv-gridlab{font-size:20px;fill:#4f6d8a;font-weight:600}
.rv-brahma{fill:#4f6d8a;fill-opacity:.09;stroke:#4f6d8a;stroke-width:2.5}
.rv-yes{fill:#3f8f5a;fill-opacity:.28;stroke:#3f8f5a;stroke-width:2}.rv-partial{fill:#d9a232;fill-opacity:.32;stroke:#c08a1f;stroke-width:2}
.rv-no{fill:#c0392b;fill-opacity:.26;stroke:#c0392b;stroke-width:2}
.rv-badge circle{stroke:#fff;stroke-width:4}.rv-badge.rv-yes circle{fill:#3f8f5a;fill-opacity:1}
.rv-badge.rv-partial circle{fill:#c08a1f;fill-opacity:1}.rv-badge.rv-no circle{fill:#c0392b;fill-opacity:1}
.rv-badge text{fill:#fff;font-size:30px;font-weight:700;text-anchor:middle;dominant-baseline:central;stroke:none}
.rv-faint .rv-wall{fill:#6f665c}.rv-faint .rv-lab{font-size:24px;fill:#5c544b}
.rv-centre{fill:#b0603b}.rv-compass circle{fill:#fff;stroke:#1c1915;stroke-width:2.5}
.rv-needle{fill:#b0603b;stroke:#1c1915;stroke-width:1.5}.rv-needle2{fill:#fff;stroke:#1c1915;stroke-width:1.5}.rv-compass text{font-size:30px;font-weight:700;text-anchor:middle;dominant-baseline:central;fill:#1c1915}
.rv-scale rect{stroke:#1c1915;stroke-width:1.5}.rv-scale text{font-size:22px;fill:#1c1915;text-anchor:middle}
"""


def esc(s):
    return html.escape(str(s), quote=True)


def num(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


# ------------------------------------------------------------------------------ orientation

class Orient:
    """True bearings for the plan. The door side (e.g. '-x') faces door_bearing_deg."""
    ORDER = ["+y", "+x", "-y", "-x"]  # clockwise seen from above (x right, y up)

    def __init__(self, cfg, plot_w, plot_d, envelope):
        k = self.ORDER.index(cfg.get("door_side", "-x"))
        self.by = (cfg.get("door_bearing_deg", 28) - 90 * k) % 360   # bearing of plan +y
        self.bx = (self.by + 90) % 360
        if cfg.get("centre") == "plot":
            self.centre = (plot_w / 2, plot_d / 2)
        else:
            self.centre = ((envelope[0] + envelope[2]) / 2, (envelope[1] + envelope[3]) / 2)
        self.n = self.vec(0)
        self.e = self.vec(90)
        self.env = envelope

    def vec(self, bearing):
        return (math.cos(math.radians(bearing - self.bx)), math.cos(math.radians(bearing - self.by)))

    def bearing(self, x, y, frm=None):
        cx, cy = frm or self.centre
        dx, dy = x - cx, y - cy
        return math.degrees(math.atan2(dx * self.e[0] + dy * self.e[1], dx * self.n[0] + dy * self.n[1])) % 360

    def axis_bearing(self, axis):
        return {"+y": self.by, "+x": self.bx, "-y": (self.by + 180) % 360, "-x": (self.bx + 180) % 360}[axis]

    @staticmethod
    def d8(b):
        return DIR8[int(((b + 22.5) % 360) // 45)]

    @staticmethod
    def d16(b):
        return DIR16[int(((b + 11.25) % 360) // 22.5)]

    def grid_zone(self, x, y):
        """Cell of the house's own 3 x 3 grid, reading the door side as north (Andhra practice for a skewed house)."""
        x0, y0, x1, y1 = self.env
        names = {}
        for ax in self.ORDER:
            names[ax] = DIR8[int(round(((self.axis_bearing(ax) - self.axis_bearing(self.door_axis())) % 360) / 45)) % 8]
        col = 0 if x < x0 + (x1 - x0) / 3 else (2 if x > x0 + 2 * (x1 - x0) / 3 else 1)
        row = 0 if y < y0 + (y1 - y0) / 3 else (2 if y > y0 + 2 * (y1 - y0) / 3 else 1)
        parts = []
        if col != 1:
            parts.append(names["-x" if col == 0 else "+x"])
        if row != 1:
            parts.append(names["-y" if row == 0 else "+y"])
        if not parts:
            return "centre"
        if len(parts) == 1:
            return parts[0]
        a, b = parts
        order = {"N": 0, "S": 0, "E": 1, "W": 1}
        return "".join(sorted([a, b], key=lambda d: order[d]))

    def door_axis(self):
        return next(ax for ax in self.ORDER if abs((self.axis_bearing(ax) - self.door_b) % 360) < 1e-6)

    def brahma(self):
        x0, y0, x1, y1 = self.env
        w, d = (x1 - x0) / 3, (y1 - y0) / 3
        return [x0 + w, y0 + d, x0 + 2 * w, y0 + 2 * d]


def make_orient(house, review):
    cfg = dict(review["orientation"], centre=review.get("vastu_centre", "envelope"))
    o = Orient(cfg, house["plot"]["width"], house["plot"]["depth"], review["envelope"])
    o.door_b = review["orientation"]["door_bearing_deg"] % 360
    return o


def facing_name(o, axis):
    b = o.axis_bearing(axis)
    return f"{o.d16(b)} ({round(b)}°)"


# ------------------------------------------------------------------------------ geometry helpers

class Canvas:
    def __init__(self, house, margin=1.0):
        self.W, self.D = house["plot"]["width"], house["plot"]["depth"]
        self.m = margin
        self.parts = []

    def X(self, x):
        return round(x * S, 1)

    def Y(self, y):
        return round(-y * S, 1)

    def add(self, s):
        self.parts.append(s)

    def rect(self, r, cls, extra=""):
        x0, y0, x1, y1 = r
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        self.add(f'<rect class="{cls}" x="{self.X(x0)}" y="{self.Y(y1)}" width="{round((x1 - x0) * S, 1)}" '
                 f'height="{round((y1 - y0) * S, 1)}"{extra}/>')

    def line(self, a, b, cls):
        self.add(f'<line class="{cls}" x1="{self.X(a[0])}" y1="{self.Y(a[1])}" x2="{self.X(b[0])}" y2="{self.Y(b[1])}"/>')

    def poly(self, pts, cls, closed=True):
        d = " ".join(f"{self.X(x)},{self.Y(y)}" for x, y in pts)
        tag = "polygon" if closed else "polyline"
        self.add(f'<{tag} class="{cls}" points="{d}"/>')

    def text(self, x, y, s, cls, extra=""):
        self.add(f'<text class="{cls}" x="{self.X(x)}" y="{self.Y(y)}"{extra}>{esc(s)}</text>')

    def svg(self, title, uid, wide=False):
        m = self.m
        x0, y0 = -m * S, -(self.D + m) * S
        w, h = (self.W + 2 * m) * S, (self.D + 2 * m) * S
        style = CSS.replace("\n", "")
        body = "".join(self.parts)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" class="rv-svg" id="{uid}" viewBox="{x0:.0f} {y0:.0f} {w:.0f} {h:.0f}" '
                f'role="img" aria-labelledby="{uid}-t"><title id="{uid}-t">{esc(title)}</title><style>{style}</style>'
                f'<rect class="rv-bg" x="{x0:.0f}" y="{y0:.0f}" width="{w:.0f}" height="{h:.0f}"/>{body}</svg>')


def rkey(r):
    return tuple(round(v, 3) for v in r)


def arrow(cv, a, b, head=0.16):
    cv.line(a, b, "rv-arrow")
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1
    ux, uy = dx / L, dy / L
    p1 = (b[0] - ux * head + uy * head * 0.6, b[1] - uy * head - ux * head * 0.6)
    p2 = (b[0] - ux * head - uy * head * 0.6, b[1] - uy * head + ux * head * 0.6)
    cv.poly([b, p1, p2], "rv-arrowh")


AX = {"+x": (1, 0), "-x": (-1, 0), "+y": (0, 1), "-y": (0, -1)}


# ------------------------------------------------------------------------------ plan drawing

def draw_site(cv, house, review):
    W, D = cv.W, cv.D
    cv.rect([-cv.m, -cv.m, W + cv.m, D + cv.m], "rv-site")
    cv.rect([0, 0, W, D], "rv-plot")
    for lab in review.get("site_labels", []):
        x, y = lab["at"]
        rot = lab.get("rot", 0)
        extra = f' transform="rotate({rot} {cv.X(x)} {cv.Y(y)})"' if rot else ""
        cv.text(x, y, lab["text"], "rv-site-lab", extra + ' dominant-baseline="central"')


def draw_level(cv, house, key, base=None, faint=False, furniture=None, labels=None, sizes=None, show_labels=True):
    """Floor, walls, openings, stair, voids. base = the as-drawn house (to mark what changed)."""
    lv = house["levels"][key]
    if faint:
        cv.add('<g class="rv-faint">')
    if key == "ground":
        for z in house.get("site_level_zones", []):
            cv.rect(z["rect"], "rv-pave")
        for st in house.get("porch_steps", []):
            cv.rect(st["rect"], "rv-step")
    for pg in lv.get("floor_outline", []):
        cv.poly(pg, "rv-floor")
    if key == "second" and house.get("second_floor", {}).get("terrace"):
        t = house["second_floor"]["terrace"]
        cv.rect(t["inner"], "rv-plant")
        cv.rect(t["planting_free"], "rv-terr")
    # voids and stair
    for v in house.get("voids", []):
        if key in v.get("through_levels", []):
            cv.rect(v["rect"], "rv-void")
            x0, y0, x1, y1 = v["rect"]
            cv.line((x0, y0), (x1, y1), "rv-voidx")
            cv.line((x0, y1), (x1, y0), "rv-voidx")
        elif key == "ground":
            cv.rect(v["rect"], "rv-void", ' style="fill:none"')
    if key == "second" and house.get("second_floor", {}).get("walk_on_glass"):
        cv.rect(house["second_floor"]["walk_on_glass"], "rv-wog")
    st = house.get("stair")
    if st:
        for t in st["treads"]:
            cv.poly(t, "rv-tread")
        if st.get("spine"):
            cv.rect(st["spine"], "rv-fd")
    # walls
    base_walls = {rkey(w) for w in base["levels"][key]["walls"]} if base else None
    for w in lv["walls"]:
        cls = "rv-wall"
        if base_walls is not None and rkey(w) not in base_walls:
            cls = "rv-new"
        cv.rect(w, cls)
    if base:
        mine = {rkey(w) for w in lv["walls"]}
        for w in base["levels"][key]["walls"]:
            if rkey(w) not in mine:
                cv.rect(w, "rv-gone")
    # openings: erase the wall, then draw the symbol
    base_ops = {o["id"]: rkey(o["rect"]) for o in base["levels"][key]["openings"]} if base else None
    for o in lv["openings"]:
        x0, y0, x1, y1 = o["rect"]
        changed = base_ops is not None and (o["id"] not in base_ops or base_ops[o["id"]] != rkey(o["rect"])
                                            or o.get("operable") is False)
        hl = " rv-hl" if changed else ""
        if o["kind"] in ("door", "main_door"):
            cv.rect(o["rect"], "rv-cut")
        if o["axis"] == "x":
            ym = (y0 + y1) / 2
            a, b = (x0, ym), (x1, ym)
        else:
            xm = (x0 + x1) / 2
            a, b = (xm, y0), (xm, y1)
        if o["kind"] == "main_door":
            cv.line(a, b, "rv-main")
        elif o["kind"] == "door":
            cv.line(a, b, "rv-door" + hl)
        elif o["kind"] == "glass":
            cv.line(a, b, "rv-glass" + hl)
        else:
            cv.rect(o["rect"], "rv-cut")
            off = 0.035
            if o["axis"] == "x":
                cv.line((x0, ym - off), (x1, ym - off), "rv-win" + hl)
                cv.line((x0, ym + off), (x1, ym + off), "rv-win" + hl)
            else:
                cv.line((xm - off, y0), (xm - off, y1), "rv-win" + hl)
                cv.line((xm + off, y0), (xm + off, y1), "rv-win" + hl)
    for f in furniture or []:
        draw_furniture(cv, f)
    if show_labels:
        for r in lv["rooms"]:
            if r["name"] in SKIP_LABELS:
                continue
            name = SHORT.get(r["name"], r["name"])
            x, y = r["at"]
            size = (sizes or {}).get(r["name"])
            lines = wrap(name)
            dy = 0.34
            y_top = y + (len(lines) - 1) * dy / 2 + (0.13 if size else 0)
            for i, ln in enumerate(lines):
                cv.text(x, y_top - i * dy, ln, "rv-lab", ' dominant-baseline="central"')
            if size:
                cv.text(x, y_top - len(lines) * dy + 0.06, size + (" m" if "m" not in size else ""), "rv-lab rv-size",
                        ' dominant-baseline="central"')
        if st and key == "ground":
            cv.text(3.75, 5.58, "Stair up", "rv-small", ' dominant-baseline="central"')
    if faint:
        cv.add("</g>")


def wrap(name):
    if len(name) <= 12 or " " not in name:
        return [name]
    words = name.split()
    best = None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        score = max(len(a), len(b))
        if best is None or score < best[0]:
            best = (score, [a, b])
    return best[1]


def draw_furniture(cv, f):
    t = f["t"]
    if "rect" in f:
        x0, y0, x1, y1 = f["rect"]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    else:
        cx, cy = f["at"]
    if t == "car":
        cv.add(f'<rect class="rv-car" x="{cv.X(x0)}" y="{cv.Y(y1)}" width="{round((x1 - x0) * S)}" height="{round((y1 - y0) * S)}" rx="38"/>')
        cv.rect([x0 + 0.25, y0 + 1.2, x1 - 0.25, y0 + 2.6], "rv-car")
    elif t == "bed":
        cv.rect(f["rect"], "rv-f")
        hx, hy = AX[f["head"]]
        band = 0.32
        if hx:
            r = [x1 - band, y0, x1, y1] if hx > 0 else [x0, y0, x0 + band, y1]
        else:
            r = [x0, y1 - band, x1, y1] if hy > 0 else [x0, y0, x1, y0 + band]
        cv.rect(r, "rv-fs")
    elif t == "hob":
        cv.rect(f["rect"], "rv-fd")
        for i in (0.25, 0.75):
            for j in (0.27, 0.73):
                px, py = x0 + (x1 - x0) * i, y0 + (y1 - y0) * j
                cv.add(f'<circle class="rv-fl" cx="{cv.X(px)}" cy="{cv.Y(py)}" r="9"/>')
        fx, fy = AX[f["face"]]
        sx, sy = cx - fx * 0.75, cy - fy * 0.75
        cv.add(f'<circle class="rv-arrowh" cx="{cv.X(sx)}" cy="{cv.Y(sy)}" r="9"/>')
        arrow(cv, (sx, sy), (cx - fx * 0.36, cy - fy * 0.36))
    elif t == "sink":
        cv.rect([cx - 0.25, cy - 0.2, cx + 0.25, cy + 0.2], "rv-f")
        cv.add(f'<circle class="rv-fl" cx="{cv.X(cx)}" cy="{cv.Y(cy)}" r="11"/>')
    elif t == "wc":
        fx, fy = AX.get(f.get("face", "+x"), (1, 0))
        rx, ry = (0.27, 0.19) if fx else (0.19, 0.27)
        cv.add(f'<ellipse class="rv-f" cx="{cv.X(cx + fx * 0.05)}" cy="{cv.Y(cy + fy * 0.05)}" rx="{rx * S:.0f}" ry="{ry * S:.0f}"/>')
    elif t == "pooja":
        cv.rect(f["rect"], "rv-fs")
        cv.add(f'<circle class="rv-arrowh" cx="{cv.X(cx)}" cy="{cv.Y(cy)}" r="8"/>')
        fx, fy = AX[f["face"]]  # the idols face this way; the worshipper faces the other way
        sx, sy = cx + fx * 0.95, cy + fy * 0.95
        cv.add(f'<circle class="rv-arrowh" cx="{cv.X(sx)}" cy="{cv.Y(sy)}" r="9"/>')
        arrow(cv, (sx, sy), (cx + fx * 0.45, cy + fy * 0.45))
    elif t == "desk":
        cv.rect(f["rect"], "rv-fd")
        fx, fy = AX[f["face"]]
        hw = abs(x1 - x0) / 2 if fx else abs(y1 - y0) / 2
        sx, sy = cx - fx * (hw + 0.35), cy - fy * (hw + 0.35)
        cv.add(f'<circle class="rv-f" cx="{cv.X(sx)}" cy="{cv.Y(sy)}" r="20"/>')
        arrow(cv, (sx, sy), (cx - fx * (hw + 0.02), cy - fy * (hw + 0.02)), head=0.12)
    elif t in ("table", "counter"):
        cv.rect(f["rect"], "rv-f" if t == "table" else "rv-fd")
    elif t == "sofa":
        cv.rect(f["rect"], "rv-fs")
    elif t in ("tall", "machine", "wardrobe", "cabinet"):
        cv.rect(f["rect"], "rv-fd")
        if t == "machine":
            cv.add(f'<circle class="rv-fl" cx="{cv.X(cx)}" cy="{cv.Y(cy)}" r="{min(x1 - x0, y1 - y0) * S * 0.32:.0f}"/>')
        else:
            cv.line((x0, y0), (x1, y1), "rv-fl")
    elif t == "shower":
        cv.rect(f["rect"], "rv-f")
        cv.line((x0, y0), (x1, y1), "rv-fl")
    elif t == "planter":
        cv.rect(f["rect"], "rv-plant")
    elif t == "tank":
        cv.rect(f["rect"], "rv-tank")
    if f.get("label") and t in ("table", "tall", "tank", "planter", "cabinet", "machine"):
        size = ' style="font-size:19px"' if t in ("tall", "cabinet", "machine") else ""
        cv.text(cx, cy, f["label"], "rv-small", ' dominant-baseline="central"' + size)


def draw_callouts(cv, callouts, change=False):
    for c in callouts:
        x, y = c["at"]
        cls = "rv-co rv-chg" if change else "rv-co"
        cv.add(f'<g class="{cls}"><circle cx="{cv.X(x)}" cy="{cv.Y(y)}" r="30"/>'
               f'<text x="{cv.X(x)}" y="{cv.Y(y)}">{esc(c["n"])}</text></g>')


def draw_route(cv, route):
    pts = route["pts"]
    cv.poly(pts, "rv-route", closed=False)
    a, b = pts[-2], pts[-1]
    arrow(cv, a, b, head=0.22)


def route_length(route):
    p = route["pts"]
    return sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))


def draw_compass(cv, o, at=None, r=0.4):
    """Compass needle: the filled half points to true north."""
    cx, cy = at or (cv.W + 0.5, -0.5)
    nx, ny = o.n
    px, py = -ny, nx
    w = r * 0.26
    tip = (cx + nx * r * 0.86, cy + ny * r * 0.86)
    tail = (cx - nx * r * 0.86, cy - ny * r * 0.86)
    left, right = (cx + px * w, cy + py * w), (cx - px * w, cy - py * w)
    cv.add('<g class="rv-compass">')
    cv.add(f'<circle cx="{cv.X(cx)}" cy="{cv.Y(cy)}" r="{r * S:.0f}"/>')
    cv.poly([tip, left, right], "rv-needle")
    cv.poly([tail, left, right], "rv-needle2")
    lx, ly = cx + nx * (r + 0.2), cy + ny * (r + 0.2)
    cv.add(f'<text x="{cv.X(lx)}" y="{cv.Y(ly)}">N</text>')
    cv.add("</g>")


def draw_scale(cv, at=(0.0, -0.62)):
    x, y = at
    cv.add('<g class="rv-scale">')
    for i in range(3):
        cls_fill = "#1c1915" if i % 2 == 0 else "#fff"
        cv.add(f'<rect x="{cv.X(x + i)}" y="{cv.Y(y + 0.05)}" width="{S:.0f}" height="10" fill="{cls_fill}"/>')
    for i in range(4):
        cv.add(f'<text x="{cv.X(x + i)}" y="{cv.Y(y - 0.2)}">{i if i < 3 else "3 m"}</text>')
    cv.add("</g>")


def draw_vastu(cv, o, rows, house):
    """Eight true-compass sectors from the plot centre, 16 direction labels, house grid and Brahmasthan."""
    cx, cy = o.centre
    W, D = cv.W, cv.D
    R = 30.0
    cv.add(f'<clipPath id="{cv.uid}-clip"><rect x="0" y="{cv.Y(D)}" width="{W * S:.0f}" height="{D * S:.0f}"/></clipPath>')
    for k in range(8):
        b0, b1 = k * 45 - 22.5, k * 45 + 22.5
        pts = [(cx, cy)]
        for i in range(9):
            b = b0 + (b1 - b0) * i / 8
            vx, vy = o.vec(b)
            pts.append((cx + vx * R, cy + vy * R))
        d = " ".join(f"{cv.X(x)},{cv.Y(y)}" for x, y in pts)
        cv.add(f'<polygon class="rv-sect{k % 2}" points="{d}" clip-path="url(#{cv.uid}-clip)"/>')
    for k in range(8):
        vx, vy = o.vec(k * 45 + 22.5)
        cv.add(f'<line class="rv-ray" x1="{cv.X(cx)}" y1="{cv.Y(cy)}" x2="{cv.X(cx + vx * R)}" y2="{cv.Y(cy + vy * R)}" '
               f'clip-path="url(#{cv.uid}-clip)"/>')
    # house grid and centre
    x0, y0, x1, y1 = o.env
    bx0, by0, bx1, by1 = o.brahma()
    cv.rect(o.env, "rv-grid")
    for xx in (bx0, bx1):
        cv.line((xx, y0), (xx, y1), "rv-grid")
    for yy in (by0, by1):
        cv.line((x0, yy), (x1, yy), "rv-grid")
    cv.rect(o.brahma(), "rv-brahma")
    return (cx, cy)


def draw_vastu_labels(cv, o):
    cx, cy = o.centre
    W, D = cv.W, cv.D
    inset = 0.34
    for k in range(16):
        b = k * 22.5
        vx, vy = o.vec(b)
        cand = []
        if vx > 1e-9:
            cand.append((W - inset - cx) / vx)
        if vx < -1e-9:
            cand.append((inset - cx) / vx)
        if vy > 1e-9:
            cand.append((D - inset - cy) / vy)
        if vy < -1e-9:
            cand.append((inset - cy) / vy)
        t = min(cand)
        px, py = cx + vx * t, cy + vy * t
        name = DIR16[k]
        cls = "rv-dir" if k % 2 == 0 else "rv-dir16"
        cv.text(px, py, name, cls)
    cv.add(f'<circle class="rv-centre" cx="{cv.X(cx)}" cy="{cv.Y(cy)}" r="9"/>')
    bx0, by0, bx1, by1 = o.brahma()
    cv.text((bx0 + bx1) / 2, by0 + 0.2, "centre (Brahmasthan)", "rv-gridlab", ' text-anchor="middle"')


def vastu_rows(o, rows):
    out = []
    for i, r in enumerate(rows, 1):
        x0, y0, x1, y1 = r["rect"]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        b = o.bearing(cx, cy)
        dist = math.dist((cx, cy), o.centre)
        out.append({**r, "i": i, "bearing": b, "d8": o.d8(b), "d16": o.d16(b), "grid": o.grid_zone(cx, cy),
                    "near_centre": dist < 1.6, "cx": cx, "cy": cy})
    return out


def draw_vastu_rooms(cv, rows):
    for r in rows:
        cv.rect(r["rect"], "rv-" + r["fit"])
    for r in rows:
        cv.add(f'<g class="rv-badge rv-{r["fit"]}"><circle cx="{cv.X(r["cx"])}" cy="{cv.Y(r["cy"])}" r="27"/>'
               f'<text x="{cv.X(r["cx"])}" y="{cv.Y(r["cy"])}">{r["i"]}</text></g>')


# ------------------------------------------------------------------------------ public API

def load():
    house = json.loads((SRC / "house.json").read_text(encoding="utf-8"))
    revised = json.loads((SRC / "review" / "house_revised.json").read_text(encoding="utf-8"))
    review = json.loads((SRC / "review" / "review.json").read_text(encoding="utf-8"))
    return house, revised, review


def drawings(house=None, revised=None, review=None):
    """{name: svg} for every floor: <floor>-as-drawn, <floor>-revised, <floor>-vastu-as-drawn, <floor>-vastu-revised."""
    if house is None:
        house, revised, review = load()
    o = make_orient(house, review)
    out = {}
    for key in LEVELS:
        for variant, h, base in (("as_drawn", house, None), ("revised", revised, house)):
            data = review["levels"][key][variant]
            name = f"{key}-{variant.replace('_', '-')}"
            cv = Canvas(house)
            cv.uid = "rv-" + name
            draw_site(cv, house, review)
            draw_level(cv, h, key, base=base, furniture=data.get("furniture"), sizes=data.get("sizes"))
            if data.get("route") and variant == "as_drawn":
                draw_route(cv, data["route"])
            draw_callouts(cv, data.get("callouts", []), change=(variant == "revised"))
            draw_compass(cv, o)
            draw_scale(cv)
            what = "as drawn by the developer, with review notes" if variant == "as_drawn" else "revised layout, changes numbered"
            out[name] = cv.svg(f"{LEVEL_NAMES[key]}: {what}", cv.uid)
            # Vastu overlay
            vname = f"{key}-vastu-{variant.replace('_', '-')}"
            cv = Canvas(house)
            cv.uid = "rv-" + vname
            draw_site(cv, house, review)
            rows = vastu_rows(o, review["vastu_rooms"][key][variant])
            draw_level(cv, h, key, base=None, faint=True, furniture=data.get("furniture"), show_labels=False)
            draw_vastu(cv, o, rows, h)
            draw_vastu_rooms(cv, rows)
            draw_vastu_labels(cv, o)
            draw_compass(cv, o)
            draw_scale(cv)
            label = "as drawn" if variant == "as_drawn" else "revised"
            out[vname] = cv.svg(f"{LEVEL_NAMES[key]} ({label}): Vastu zones on the true compass", cv.uid)
    return out


def checklist(review):
    rows = review["vastu_checklist"]["rows"]
    tw = sum(r["w"] for r in rows)
    a = sum(r["w"] * r["a"] for r in rows)
    r_ = sum(r["w"] * r["r"] for r in rows)
    lost_fixed = sum(r["w"] * (1 - r["r"]) for r in rows if r.get("fixed"))
    return {"rows": rows, "total": tw, "a": a, "r": r_, "a_pct": round(100 * a / tw), "r_pct": round(100 * r_ / tw),
            "lost_fixed": lost_fixed, "lost_choice": tw - r_ - lost_fixed}


def scores(review):
    rows = review["scores"]["rows"]
    a = sum(r["a"] for r in rows) / len(rows)
    r_ = sum(r["r"] for r in rows) / len(rows)
    ck = checklist(review)
    return {"rows": rows, "a": round(a, 1), "r": round(r_, 1),
            "vastu_a": round(ck["a_pct"] / 10, 1), "vastu_r": round(ck["r_pct"] / 10, 1)}


# ------------------------------------------------------------------------------ page fragments

def _fmt(v):
    return f"{v:.1f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def _pts(v):
    return {1: "full", 0.75: "most", 0.5: "half", 0.25: "a quarter", 0: "none"}.get(v, _fmt(v))


COST = {"low": "Low", "medium": "Medium", "high": "High"}


def _figure(name, alt, caption, img_url):
    u = esc(img_url(name))
    return (f'<figure class="rv-fig"><a href="{u}" target="_blank" rel="noopener" aria-label="{esc(alt)}, full size">'
            f'<img src="{u}" alt="{esc(alt)}" width="1267" height="1572" loading="lazy" decoding="async"></a>'
            f'<figcaption>{caption} <a href="{u}" target="_blank" rel="noopener">Open full size</a></figcaption></figure>')


def _switch(label_a, label_b):
    return (f'<div class="rv-switch" role="group" aria-label="Choose plan"><button type="button" data-show="a" aria-pressed="true">'
            f'{label_a}</button><button type="button" data-show="r" aria-pressed="false">{label_b}</button></div>')


def frag_scores(review):
    sc = scores(review)
    rows = []
    for r in sc["rows"]:
        rows.append(f'<li class="rv-score"><div class="rv-score-k">{esc(r["k"])}</div>'
                    f'<div class="rv-bars" aria-label="{_fmt(r["a"])} out of 10 as drawn, {_fmt(r["r"])} revised">'
                    f'<span class="rv-bar rv-bar-a" style="width:{r["a"] * 10:.0f}%"></span>'
                    f'<span class="rv-bar rv-bar-r" style="width:{r["r"] * 10:.0f}%"></span></div>'
                    f'<div class="rv-score-n"><b>{_fmt(r["a"])}</b><span>{_fmt(r["r"])}</span></div>'
                    f'<p class="rv-score-why">{esc(r["why"])}</p></li>')
    v = review["scores"]["vastu"]
    rows.append(f'<li class="rv-score rv-score-vastu"><div class="rv-score-k">{esc(v["k"])}</div>'
                f'<div class="rv-bars" aria-label="{_fmt(sc["vastu_a"])} out of 10 as drawn, {_fmt(sc["vastu_r"])} revised">'
                f'<span class="rv-bar rv-bar-a" style="width:{sc["vastu_a"] * 10:.0f}%"></span>'
                f'<span class="rv-bar rv-bar-r" style="width:{sc["vastu_r"] * 10:.0f}%"></span></div>'
                f'<div class="rv-score-n"><b>{_fmt(sc["vastu_a"])}</b><span>{_fmt(sc["vastu_r"])}</span></div>'
                f'<p class="rv-score-why">{esc(v["why"])} Not counted in the overall score.</p></li>')
    return "".join(rows)


def frag_floors(review, img_url):
    out = []
    for key in LEVELS:
        L = review["levels"][key]
        a, r = L["as_drawn"], L["revised"]
        found = "".join(f'<li><span class="rv-n">{c["n"]}</span><div><h4>{esc(c["title"])}</h4><p>{esc(c["text"])}</p></div></li>'
                        for c in a["callouts"])
        chg = "".join(f'<li><span class="rv-n rv-n-chg">{c["n"]}</span><div><h4>{esc(c["title"])} '
                      f'<span class="rv-cost rv-cost-{c["cost"]}">{COST[c["cost"]]} cost</span></h4><p>{esc(c["text"])}</p></div></li>'
                      for c in r["callouts"])
        ask = "".join(f"<li>{esc(q)}</li>" for q in L.get("ask", []))
        name = LEVEL_NAMES[key]
        out.append(
            f'<article class="rv-floor" id="floor-{key}"><h3>{name}</h3>{_switch("As drawn", "Revised")}'
            f'<div class="rv-cmp" data-show="a">'
            f'<div class="rv-col" data-v="a"><p class="rv-tag">As drawn</p>'
            + _figure(f"{key}-as-drawn", f"{name} as drawn by the developer, with numbered review notes",
                      "Developer's plan of 11 Feb 2026 redrawn from the model data. Numbers match the notes below.", img_url)
            + f'<ol class="rv-notes">{found}</ol></div>'
            f'<div class="rv-col" data-v="r"><p class="rv-tag rv-tag-r">Revised</p>'
            + _figure(f"{key}-revised", f"{name} revised, with numbered changes",
                      "New walls in terracotta, removed walls dashed red. The outer walls and windows do not change.", img_url)
            + f'<ol class="rv-notes">{chg}</ol>'
            + (f'<div class="rv-ask"><h4>Ask the developer</h4><ul>{ask}</ul></div>' if ask else "")
            + "</div></div></article>")
    return "".join(out)


def _vastu_table(o, rows, caption):
    body = []
    for r in vastu_rows(o, rows):
        body.append(f'<tr class="rv-fit-{r["fit"]}"><td class="rv-ti"><span class="rv-dot rv-dot-{r["fit"]}">{r["i"]}</span></td>'
                    f'<th scope="row">{esc(r["room"])}</th>'
                    f'<td data-h="Zone">{DIR_NAMES[r["d8"]]} <small>({r["d16"]}, {round(r["bearing"])}°)</small></td>'
                    f'<td data-h="Fits Vastu"><span class="rv-fit">{FIT[r["fit"]]}</span></td>'
                    f'<td data-h="Note">{esc(r["note"])}</td></tr>')
    return (f'<table class="rv-table"><caption>{esc(caption)}</caption><thead><tr><th scope="col">#</th><th scope="col">Room</th>'
            f'<th scope="col">Zone</th><th scope="col">Fits Vastu</th><th scope="col">Note</th></tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table>')


def frag_vastu(house, review, img_url):
    o = make_orient(house, review)
    out = []
    for key in LEVELS:
        name = LEVEL_NAMES[key]
        V = review["vastu_rooms"][key]
        out.append(
            f'<article class="rv-floor" id="vastu-{key}"><h3>{name}</h3>{_switch("As drawn", "Revised")}'
            f'<div class="rv-cmp" data-show="r">'
            f'<div class="rv-col" data-v="a"><p class="rv-tag">As drawn</p>'
            + _figure(f"{key}-vastu-as-drawn", f"{name} as drawn, with the true-compass Vastu zones",
                      "Green fits, amber partly fits, red does not.", img_url)
            + _vastu_table(o, V["as_drawn"], f"{name} as drawn, room by room") + "</div>"
            f'<div class="rv-col" data-v="r"><p class="rv-tag rv-tag-r">Revised</p>'
            + _figure(f"{key}-vastu-revised", f"{name} revised, with the true-compass Vastu zones",
                      "Green fits, amber partly fits, red does not.", img_url)
            + _vastu_table(o, V["revised"], f"{name} revised, room by room") + "</div>"
            "</div></article>")
    return "".join(out)


def frag_checklist(review):
    ck = checklist(review)
    rows = []
    for r in ck["rows"]:
        fixed = f' <small class="rv-fixed">Fixed: {esc(r["fixed"])}</small>' if r.get("fixed") and r["r"] < 1 else ""
        rows.append(f'<tr><th scope="row">{esc(r["c"])}</th><td data-h="Weight">{r["w"]}</td>'
                    f'<td data-h="As drawn">{_fmt(r["w"] * r["a"])}</td><td data-h="Revised"><b>{_fmt(r["w"] * r["r"])}</b></td>'
                    f'<td data-h="Why">{esc(r["why"])}{fixed}</td></tr>')
    rows.append(f'<tr class="rv-total"><th scope="row">Total</th><td data-h="Weight">{ck["total"]}</td>'
                f'<td data-h="As drawn">{_fmt(ck["a"])} ({ck["a_pct"]}%)</td><td data-h="Revised"><b>{_fmt(ck["r"])} ({ck["r_pct"]}%)</b></td>'
                f'<td data-h="Why">{_fmt(ck["lost_fixed"])} of the {_fmt(ck["total"] - ck["r"])} points still missing are fixed by the stair core, the skew or the site.</td></tr>')
    return (f'<table class="rv-table rv-check"><caption>The owner\'s 17-point Andhra Vastu checklist, in points</caption>'
            f'<thead><tr><th scope="col">Rule</th><th scope="col">Weight</th><th scope="col">As drawn</th><th scope="col">Revised</th>'
            f'<th scope="col">Why</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')


def frag_orient(house, review):
    o = make_orient(house, review)
    sides = [("-x", "Main door, porch and side road"), ("-y", "Street front: car porch, lounge glass, balcony, terrace"),
             ("+x", "Villa 56 side: dining glass, master bedroom"), ("+y", "Rear, backing on to Villa 44: living-room glass")]
    li = "".join(f'<li><b>{DIR_NAMES[o.d8(o.axis_bearing(ax))].capitalize()}</b> <span>{o.d16(o.axis_bearing(ax))}, '
                 f'{round(o.axis_bearing(ax))}°</span> {esc(t)}</li>' for ax, t in sides)
    return f'<ul class="rv-sides">{li}</ul>'


def render_page(template, img_url, house=None, revised=None, review=None):
    """Fill the {{RV:...}} placeholders of site/review/page.html."""
    if house is None:
        house, revised, review = load()
    sc, ck = scores(review), checklist(review)
    route = route_length(review["levels"]["ground"]["as_drawn"]["route"])
    vals = {
        "ARCH_A": _fmt(sc["a"]), "ARCH_R": _fmt(sc["r"]),
        "VASTU_A": str(ck["a_pct"]), "VASTU_R": str(ck["r_pct"]),
        "VASTU_PTS_A": _fmt(ck["a"]), "VASTU_PTS_R": _fmt(ck["r"]), "VASTU_TOTAL": str(ck["total"]),
        "VASTU_FIXED": _fmt(ck["lost_fixed"]), "VASTU_CHOICE": _fmt(ck["lost_choice"]),
        "ROUTE_M": str(round(route)),
        "DOOR_DEG": str(review["orientation"]["door_bearing_deg"]),
        "SCORES": frag_scores(review),
        "FLOORS": frag_floors(review, img_url),
        "VASTU_FLOORS": frag_vastu(house, review, img_url),
        "CHECKLIST": frag_checklist(review),
        "ORIENT": frag_orient(house, review),
    }
    for k, v in vals.items():
        template = template.replace("{{RV:" + k + "}}", v)
    left = sorted(set(re.findall(r"\{\{RV:[A-Z_]+\}\}", template)))
    if left:
        raise ValueError(f"unknown placeholders in the review page: {left}")
    return template


def write(out_dir, svgs=None):
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    svgs = svgs or drawings()
    written = []
    for name, s in svgs.items():
        p = out_dir / f"{name}.svg"
        p.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + s + "\n", encoding="utf-8")
        written.append(p)
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, help="folder for the SVG files")
    a = ap.parse_args(argv)
    house, revised, review = load()
    o = make_orient(house, review)
    files = write(a.out, drawings(house, revised, review))
    print(f"{len(files)} drawings -> {a.out}")
    print(f"orientation: door side {review['orientation']['door_side']} faces {o.door_b:.0f} deg; "
          + ", ".join(f"{ax} = {facing_name(o, ax)}" for ax in Orient.ORDER))
    for key in LEVELS:
        for variant in ("as_drawn", "revised"):
            for r in vastu_rows(o, review["vastu_rooms"][key][variant]):
                print(f"  {key:6} {variant:8} {r['i']:2} {r['room'][:34]:34} {r['bearing']:5.0f} {r['d8']:2} {r['d16']:3} grid {r['grid']:6} {r['fit']}")
    ck = checklist(review)
    sc = scores(review)
    print(f"Vastu checklist: as drawn {ck['a']:.1f}/{ck['total']} = {ck['a_pct']}%, revised {ck['r']:.1f} = {ck['r_pct']}% "
          f"(points still missing: {ck['lost_fixed']:.1f} fixed by facade/core/site, {ck['lost_choice']:.1f} by choice)")
    print(f"architecture: as drawn {sc['a']}/10, revised {sc['r']}/10")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
