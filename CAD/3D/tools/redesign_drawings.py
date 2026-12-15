#!/usr/bin/env python3
"""
2D drawings for the Villa 55 redesign (team A/B/C), generated from data.

    python3 CAD/3D/tools/redesign_drawings.py            # writes CAD/3D/source/review/redesign/*.svg
    python3 CAD/3D/tools/redesign_drawings.py --out DIR

Inputs (read only):
  CAD/3D/source/house.json                    the developer's plan ("as drawn")
  CAD/3D/source/review/house_redesign.json    the redesign (house.json schema + room rects/use, lift, stair extras)
  CAD/3D/source/review/review.json            orientation, site labels, as-drawn furniture and sizes
  CAD/3D/source/review/redesign_notes.json    callouts and captions for these drawings (optional)

Outputs:
  <level>.svg        as drawn | redesign, side by side; room names, sizes and areas; numbered callouts with notes
  <level>-vastu.svg  the redesign on the true compass (8 sectors from the house centre, 3 x 3 grid, Brahmasthan)
  core.svg           the stair and lift on every floor (plan crops) and a section with risers, headroom and lift stops
  views.svg          site plan: what the first-floor glass looks at (park, clubhouse, open land) and over what
  light.svg          daylight: every habitable room's exterior glass, plus the light-well/slot and roof lights
  rooms.csv          room schedule (level, room, use, area, clear width) for the redesign

Reuses the drawing helpers of review_drawings.py (imported, not edited). Standard library only.
"""
import argparse
import csv
import io
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import review_drawings as rd  # noqa: E402

SRC = rd.SRC
REVIEW = SRC / "review"
OUT = REVIEW / "redesign"
S = rd.S
LEVELS = rd.LEVELS
LEVEL_NAMES = rd.LEVEL_NAMES

USE_FILL = {
    "bedroom": "#e9d9c4", "living": "#f3e3b8", "lounge": "#f3e3b8", "dining": "#f1dfb0", "study": "#eadfc9",
    "kitchen": "#f2cfb5", "utility": "#ead7c9", "pooja": "#f6d7a1",
    "bath": "#cfe0ea", "wc": "#cfe0ea", "closet": "#e3ddd3", "store": "#e3ddd3",
    "foyer": "#ece6dc", "hall": "#ece6dc", "stair": "#e0d8cc", "lift": "#cfc6b8",
    "slot": "#dfe9d3", "court": "#dfe9d3", "balcony": "#e6efdc", "terrace": "#e6efdc", "porch": "#ece6dc",
    "parking": "#ece6dc",
}
USE_GROUP = [("Bedrooms", "#e9d9c4", ("bedroom",)),
             ("Living, dining, lounge", "#f3e3b8", ("living", "lounge", "dining", "study")),
             ("Kitchen, utility, pooja", "#f2cfb5", ("kitchen", "utility", "pooja")),
             ("Baths and WCs", "#cfe0ea", ("bath", "wc")),
             ("Halls, stair, lift, storage", "#ece6dc", ("foyer", "hall", "stair", "lift", "closet", "store")),
             ("Green: light slot, court, balcony", "#dfe9d3", ("slot", "court", "balcony", "terrace"))]

EXTRA_CSS = """
.rd-title{font-size:44px;font-weight:700;fill:#1c1915}.rd-sub{font-size:26px;fill:#6b6257}
.rd-note-n{font-size:26px;font-weight:700;fill:#fff}.rd-note{font-size:24px;fill:#1c1915}.rd-note b{font-weight:700}
.rd-noteh{font-size:24px;font-weight:700;fill:#1c1915}
.rd-lift{fill:#cfc6b8;stroke:#2b2621;stroke-width:3}.rd-liftx{stroke:#2b2621;stroke-width:1.5}
.rd-car{fill:none;stroke:#2b2621;stroke-width:2;stroke-dasharray:6 4}
.rd-lab{font-size:27px;font-weight:600;fill:#1c1915;text-anchor:middle;dominant-baseline:central;paint-order:stroke;stroke:#fbf8f3;stroke-width:6px;stroke-linejoin:round}
.rd-area{font-size:21px;fill:#5c544b;text-anchor:middle;dominant-baseline:central;paint-order:stroke;stroke:#fbf8f3;stroke-width:5px}
.rd-zone{font-size:19px;fill:#4f6d8a;text-anchor:middle;dominant-baseline:central;font-weight:600;paint-order:stroke;stroke:#fbf8f3;stroke-width:5px}
.rd-legend text{font-size:22px;fill:#1c1915;dominant-baseline:central}.rd-legend rect{stroke:#8f8577;stroke-width:1.5}
.rd-sec-slab{fill:#2b2621}.rd-sec-floor{stroke:#8f8577;stroke-width:2;stroke-dasharray:8 6}
.rd-sec-stair{fill:#e0d8cc;stroke:#2b2621;stroke-width:2}.rd-sec-head{stroke:#3f8f5a;stroke-width:3;stroke-dasharray:10 6;fill:none}
.rd-sec-lift{fill:#cfc6b8;stroke:#2b2621;stroke-width:2.5}.rd-sec-car{fill:#fff;stroke:#2b2621;stroke-width:2}
.rd-sec-t{font-size:24px;fill:#1c1915}.rd-sec-ts{font-size:20px;fill:#6b6257}
.rd-dim{stroke:#b0603b;stroke-width:2}.rd-dimt{font-size:22px;fill:#b0603b;font-weight:600}
.rd-park{fill:#cfe3c0;stroke:#7ea36a;stroke-width:2}.rd-club{fill:#d8d2e6;stroke:#7d6fa3;stroke-width:2}
.rd-yard{fill:#e2dcd2;stroke:#a3968a;stroke-width:1.5}.rd-hedge{fill:#9db58a}.rd-road{fill:#e8e4de}
.rd-cone{fill:#b0603b;fill-opacity:.10;stroke:#b0603b;stroke-width:1.5;stroke-opacity:.6}
.rd-ray{stroke:#b0603b;stroke-width:2;stroke-dasharray:10 6}.rd-sun{stroke:#d9a232;stroke-width:5;fill:none}
.rd-sunh{fill:#d9a232}.rd-house{fill:#f4eee4;stroke:#2b2621;stroke-width:2}
.rd-sitelab{font-size:26px;fill:#4b443c;text-anchor:middle;dominant-baseline:central;font-style:italic}
.rd-light{fill:#ffe9a6;fill-opacity:.55;stroke:#d9a232;stroke-width:2}
.rd-shaft{fill:#d7e7f2;stroke:#2b2621;stroke-width:2.5}.rd-shaft2{fill:none;stroke:#2b2621;stroke-width:2.5}.rd-shaftc{fill:#d7e7f2;fill-opacity:.45;stroke:#4f86b4;stroke-width:2.5;stroke-dasharray:10 6}.rd-screen{fill:#4f86b4;stroke:#4f86b4;stroke-width:4}.rd-stack{fill:#6f665c;stroke:#2b2621;stroke-width:2}.rd-gate{fill:none;stroke:#b0603b;stroke-width:4}.rd-ladder{fill:#e9e2d6;stroke:#2b2621;stroke-width:2;stroke-dasharray:6 4}
.rd-wog{fill:#cfe3f1;stroke:#4f86b4;stroke-width:2}.rd-skyl{fill:none;stroke:#4f86b4;stroke-width:3;stroke-dasharray:4 4}
"""
CSS = (rd.CSS + EXTRA_CSS).replace("\n", "")


# ------------------------------------------------------------------------------ data

def load_json(p):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def load(red_path=None):
    house = load_json(SRC / "house.json")
    red = load_json(red_path or (REVIEW / "house_redesign.json"))
    review = load_json(REVIEW / "review.json")
    notes = load_json(REVIEW / "redesign_notes.json") or {}
    if red is None:
        raise SystemExit("house_redesign.json not found: nothing to draw yet")
    return house, red, review, notes


def union_area(rects):
    """Exact area of a union of axis-aligned rectangles (coordinate compression)."""
    rs = [(min(a, c), min(b, d), max(a, c), max(b, d)) for a, b, c, d in rects]
    xs = sorted({v for r in rs for v in (r[0], r[2])})
    ys = sorted({v for r in rs for v in (r[1], r[3])})
    area = 0.0
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            cx, cy = (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2
            if any(r[0] <= cx <= r[2] and r[1] <= cy <= r[3] for r in rs):
                area += (xs[i + 1] - xs[i]) * (ys[j + 1] - ys[j])
    return area


def bbox(rects):
    return [min(min(r[0], r[2]) for r in rects), min(min(r[1], r[3]) for r in rects),
            max(max(r[0], r[2]) for r in rects), max(max(r[1], r[3]) for r in rects)]


def room_rects(room):
    if room.get("rects"):
        return room["rects"]
    if room.get("rect"):
        return [room["rect"]]
    return []


def guess_use(name):
    n = name.lower()
    for key, use in (("bed", "bedroom"), ("suite", "bedroom"), ("bath", "bath"), ("toilet", "bath"), ("wc", "wc"),
                     ("powder", "wc"), ("kitchen", "kitchen"), ("utility", "utility"), ("scullery", "utility"),
                     ("living", "living"), ("lounge", "lounge"), ("dining", "dining"), ("study", "study"),
                     ("office", "study"), ("pooja", "pooja"), ("foyer", "foyer"), ("hall", "hall"), ("lobby", "hall"),
                     ("landing", "hall"), ("store", "store"), ("closet", "closet"), ("dress", "closet"),
                     ("wardrobe", "closet"), ("balcony", "balcony"), ("terrace", "terrace"), ("lift", "lift"),
                     ("stair", "stair"), ("slot", "slot"), ("court", "court"), ("well", "court"), ("porch", "porch"),
                     ("parking", "parking")):
        if key in n:
            return use
    return None


def room_use(room):
    return room.get("use") or guess_use(room["name"])


def clear_width(rects):
    """Smallest side of the largest rectangle: a simple, conservative 'clear width'."""
    if not rects:
        return 0.0
    big = max(rects, key=lambda r: abs((r[2] - r[0]) * (r[3] - r[1])))
    return min(abs(big[2] - big[0]), abs(big[3] - big[1]))


def label_point(room):
    if room.get("at"):
        return room["at"]
    rs = room_rects(room)
    big = max(rs, key=lambda r: abs((r[2] - r[0]) * (r[3] - r[1])))
    return [(big[0] + big[2]) / 2, (big[1] + big[3]) / 2]


def fmt_dims(rects):
    if len(rects) == 1:
        r = rects[0]
        return f"{abs(r[2] - r[0]):.2f} × {abs(r[3] - r[1]):.2f}"
    return None


# ------------------------------------------------------------------------------ measured values (one source)

_MEASURED = {}


def measured(h):
    """Room areas and stair headroom as check_redesign.py measures them (2 cm raster of the drawn walls), so the
    drawings, the checker and the text all quote the same numbers. Area = floor inside the walls, net of voids and
    stair openings. Returns {"area": {(level, name): m2}, "headroom": {flight name: m}}; empty if the checker is absent."""
    k = json.dumps(h, sort_keys=True)
    if k in _MEASURED:
        return _MEASURED[k]
    out = {"area": {}, "headroom": {}}
    try:
        import check_redesign as C
    except Exception:  # pragma: no cover
        _MEASURED[k] = out
        return out
    D = C.Analysis(h)
    for key in LEVELS:
        L = D.lv[key]
        cnt = {}
        for kk in range(C.W * C.H):
            q = L.sub[kk]
            if q >= 0 and not L.hole[kk]:
                cnt[q] = cnt.get(q, 0) + 1
        per_region = {}
        for r in D.rooms[key]:
            if r["label"]:
                per_region[r["label"]] = per_region.get(r["label"], 0) + 1
        for i, r in enumerate(D.rooms[key]):
            if r["label"]:
                out["area"][(key, r["name"])] = cnt.get(i, 0) * C.CELL
                if per_region[r["label"]] > 1:
                    out.setdefault("open", set()).add((key, r["name"]))
    rep = C.Report()
    try:
        C.check_stairs(rep, D)
    except Exception:  # pragma: no cover
        pass
    for it in rep.items:
        if "headroom" in it:
            out["headroom"][it["msg"].split(":")[0]] = it["headroom"]
    _MEASURED[k] = out
    return out


def room_area(h, key, room):
    if room_use(room) == "stair":
        return union_area(room_rects(room))  # footprint: net of its own opening it would read 0
    a = measured(h)["area"].get((key, room["name"]))
    return a if a is not None else union_area(room_rects(room))


# ------------------------------------------------------------------------------ svg composition

class Doc:
    """An SVG made of panels (nested <svg> with their own viewBox) and free text, in px."""

    def __init__(self, width, title, uid):
        self.w = width
        self.h = 0
        self.parts = []
        self.title = title
        self.uid = uid

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, cls, extra=""):
        self.add(f'<text class="{cls}" x="{x:.0f}" y="{y:.0f}"{extra}>{rd.esc(s)}</text>')

    def panel(self, cv_parts, vb, x, y, w):
        """Place canvas parts (plan coordinates in SVG units) showing viewBox vb=[x0,y0,x1,y1] in metres."""
        x0, y0, x1, y1 = vb
        vx, vy = x0 * S, -y1 * S
        vw, vh = (x1 - x0) * S, (y1 - y0) * S
        h = w * vh / vw
        self.add(f'<svg x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" viewBox="{vx:.0f} {vy:.0f} {vw:.0f} {vh:.0f}" '
                 f'overflow="hidden">{"".join(cv_parts)}</svg>')
        return h

    def svg(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" class="rv-svg" id="{self.uid}" viewBox="0 0 {self.w:.0f} {self.h:.0f}" '
                f'role="img" aria-labelledby="{self.uid}-t"><title id="{self.uid}-t">{rd.esc(self.title)}</title>'
                f'<style>{CSS}</style><rect class="rv-bg" x="0" y="0" width="{self.w:.0f}" height="{self.h:.0f}"/>'
                f'{"".join(self.parts)}</svg>\n')


def wrap_text(s, n):
    words, lines, cur = s.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


def notes_block(doc, items, x, y, width, change=True):
    """Numbered notes under the plans; returns the new y."""
    if not items:
        return y
    col_w = (width - 40) / 2
    per_col = math.ceil(len(items) / 2)
    ys = [y, y]
    for i, c in enumerate(items):
        col = 0 if i < per_col else 1
        cx = x + col * (col_w + 40)
        cy = ys[col]
        fill = "#b0603b" if change else "#1c1915"
        doc.add(f'<circle cx="{cx + 22:.0f}" cy="{cy + 6:.0f}" r="20" fill="{fill}"/>')
        doc.text(cx + 22, cy + 7, str(c["n"]), "rd-note-n", ' text-anchor="middle" dominant-baseline="central"')
        doc.text(cx + 56, cy + 14, c.get("title", ""), "rd-noteh")
        cy += 44
        for ln in wrap_text(c.get("text", ""), int(col_w / 13.5)):
            doc.text(cx + 56, cy, ln, "rd-note")
            cy += 31
        ys[col] = cy + 18
    return max(ys)


def legend(doc, x, y):
    doc.add('<g class="rd-legend">')
    cx = x
    for name, fill, _ in USE_GROUP:
        doc.add(f'<rect x="{cx:.0f}" y="{y - 13:.0f}" width="26" height="26" fill="{fill}"/>')
        doc.text(cx + 36, y, name, "")
        cx += 36 + 12.2 * len(name) + 40
    doc.add("</g>")


# ------------------------------------------------------------------------------ plan layers

def short_labels(furniture):
    """Plan labels for furniture: the item's "short" if given, else its label up to the first bracket, comma or
    semicolon; anything longer than 16 characters keeps its first two words. Details stay in the JSON."""
    import re
    out = []
    for f in furniture or []:
        lab = f.get("short") or f.get("label")
        if lab and not f.get("short"):
            lab = re.split(r"[(;,]", lab)[0].strip()
            if len(lab) > 16:
                lab = " ".join(lab.split()[:2])
            if f.get("rect"):
                w = abs(f["rect"][2] - f["rect"][0])
                if len(lab) > 12 and len(lab) * 0.5 * 22 / S > w + 0.2 and " " in lab:
                    lab = lab.split()[-1]
        out.append(dict(f, label=lab) if lab else f)
    return out


def draw_room_tints(cv, lv):
    for r in lv.get("rooms", []):
        fill = USE_FILL.get(room_use(r) or "", None)
        if not fill:
            continue
        for rect in room_rects(r):
            cv.rect(rect, "", f' style="fill:{fill};stroke:none"')


def draw_lift(cv, red, key):
    lift = red.get("lift")
    if not lift or key not in lift.get("levels", LEVELS):
        return
    x0, y0, x1, y1 = lift["shaft"]
    cv.rect(lift["shaft"], "rd-lift")
    cv.line((x0, y0), (x1, y1), "rd-liftx")
    cv.line((x0, y1), (x1, y0), "rd-liftx")
    car = lift.get("car")
    if car:
        cw, cd = car
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if (x1 - x0) >= (y1 - y0) and cw < cd:  # put the car's long side along the shaft's long side
            cw, cd = cd, cw
        cv.rect([cx - cw / 2, cy - cd / 2, cx + cw / 2, cy + cd / 2], "rd-car")


def label_fits(x, y, lines, clip, size=27):
    """True if a label centred at (x, y) (metres) lies inside clip [x0, y0, x1, y1] (metres)."""
    if not clip:
        return True
    w = max(len(ln) for ln in lines) * 0.57 * size / S
    h = (len(lines) + 2) * 0.3
    return clip[0] <= x - w / 2 and x + w / 2 <= clip[2] and clip[1] <= y - h / 2 and y + h / 2 <= clip[3]


def draw_room_labels(cv, h, key, o=None, zones=False, clip=None, label_at=None):
    """Room name, size and measured area (net of voids, from check_redesign). Stairs get their size only.
    label_at: {room name: [x, y]} overrides from redesign_notes.json, to keep labels off furniture and callouts.
    clip: drop labels that would be cut by a cropped panel."""
    lv = h["levels"][key]
    for r in lv.get("rooms", []):
        if r["name"] in rd.SKIP_LABELS:
            continue
        rs = room_rects(r)
        ov = (label_at or {}).get(r["name"])
        x, y = ov[:2] if ov else label_point(r)
        name = ov[2] if ov and len(ov) > 2 else rd.SHORT.get(r["name"], r["name"])
        lines = name.split("\n") if "\n" in name else rd.wrap(name)
        if not label_fits(x, y, lines, clip):
            continue
        small = rs and (union_area(rs) < 3.0 or r.get("use") in ("slot", "void"))
        stair = (r.get("use") or guess_use(r["name"])) == "stair" and "landing" not in r["name"].lower()
        dy = 0.3
        extra = 2 if rs and not small else 0
        top = y + (len(lines) - 1 + extra) * dy / 2
        for i, ln in enumerate(lines):
            cv.text(x, top - i * dy, ln, "rd-lab", ' style="font-size:22px"' if small else "")
        if rs and not small:
            a = room_area(h, key, r)
            dims = fmt_dims(rs)
            yy = top - len(lines) * dy
            if stair:
                if dims:
                    cv.text(x, yy, dims + " m", "rd-area")
            else:
                tilde = "~" if (key, r["name"]) in measured(h).get("open", set()) else ""
                if dims:
                    cv.text(x, yy, dims + " m", "rd-area")
                    cv.text(x, yy - dy * 0.85, f"{tilde}{a:.1f} m²", "rd-area")
                else:
                    cv.text(x, yy, f"{tilde}{a:.1f} m²", "rd-area")
        if zones and o is not None and rs:
            b = bbox(rs)
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            bear = o.bearing(cx, cy)
            cv.text(x, top + dy * 0.9, f"{o.d8(bear)} {round(bear)}° · grid {o.grid_zone(cx, cy)}", "rd-zone")


def plan_canvas(house, h, key, review, base=None, furniture=None, sizes=None, labels="as_drawn", o=None,
                zones=False, faint=False, clip=None, label_at=None):
    cv = rd.Canvas(house)
    cv.uid = f"rd-{key}"
    rd.draw_site(cv, house, review)
    lv = h["levels"][key]
    if labels == "redesign":
        # floor first, then room tints, then the plan without its floor (draw_level would paint over the tints)
        if key == "ground":
            for z in h.get("site_level_zones", []):
                cv.rect(z["rect"], "rv-pave")
        for pg in lv.get("floor_outline", []):
            cv.poly(pg, "rv-floor")
        draw_room_tints(cv, lv)
        h2 = dict(h)
        h2["levels"] = dict(h["levels"])
        h2["levels"][key] = dict(lv, floor_outline=[])
        h2["site_level_zones"] = []
        if h.get("stairs"):
            draw_stairs(cv, h, key)
            h2["stair"] = None
        else:
            h2["stair"] = stair_for_level(h, key)
        rd.draw_level(cv, h2, key, base=base, furniture=short_labels(furniture), show_labels=False, faint=faint)
        draw_lift(cv, h, key)
        draw_steps(cv, h, key)
        draw_room_labels(cv, h, key, o=o, zones=zones, clip=clip, label_at=label_at)
    else:
        rd.draw_level(cv, h, key, base=None, furniture=furniture, sizes=sizes, faint=faint)
    return cv


def draw_stairs(cv, h, key):
    """stairs[] in the checker's format: draw the flight going up from this level, else the one arriving here."""
    sts = h.get("stairs") or []
    mine = [st for st in sts if (st.get("from_levels") or ["ground", "first"])[0] == key]
    if not mine:
        mine = [st for st in sts if (st.get("from_levels") or ["ground", "first"])[1] == key]
    for st in mine:
        steps = st.get("steps") or []
        for i, stp in enumerate(steps):
            poly = stp["poly"] if isinstance(stp, dict) else stp
            kind = stp.get("kind") if isinstance(stp, dict) else None
            cv.poly(poly, "rv-step" if kind == "landing" else "rv-tread")
        if steps:
            first = steps[0]["poly"] if isinstance(steps[0], dict) else steps[0]
            cx = sum(p[0] for p in first) / len(first)
            cy = sum(p[1] for p in first) / len(first)
            up = (st.get("from_levels") or ["ground"])[0] == key
            cv.text(cx, cy, "UP" if up else "", "rv-small", ' dominant-baseline="central" style="font-weight:700"')


def stair_for_level(h, key):
    st = h.get("stair")
    if not st:
        return None
    lv_list = st.get("levels") or st.get("from_levels")
    if lv_list and key not in lv_list:
        return None
    return st


# ------------------------------------------------------------------------------ drawings

def facade_changes(house, red, key):
    """Exterior openings in the redesign that are new or moved against house.json (owner-approved +x/+y windows, porch door)."""
    base = {o["id"]: o for o in house["levels"][key].get("openings", [])}
    out = []
    for o in red["levels"][key].get("openings", []):
        outdoor = any(w in (o.get("near") or "").lower() for w in ("porch", "parking", "balcony", "terrace", "passage"))
        if not (o.get("exterior") or outdoor):
            continue
        b = base.get(o["id"])
        if b is None or any(abs(u - v) > 0.01 for u, v in zip(b["rect"], o["rect"])) or b.get("kind") != o.get("kind"):
            out.append(o)
    return out


def draw_facade_changes(cv, ops):
    for o in ops:
        x0, y0, x1, y1 = o["rect"]
        pad = 0.12
        cv.add(f'<rect x="{cv.X(x0 - pad):.1f}" y="{cv.Y(y1 + pad):.1f}" width="{(x1 - x0 + 2 * pad) * rd.S:.1f}" '
               f'height="{(y1 - y0 + 2 * pad) * rd.S:.1f}" fill="none" stroke="#b0603b" stroke-width="5" stroke-dasharray="10 6"/>')
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        cv.text(cx, cy + 0.32 if y1 < 6 else cy - 0.32, f"new {o['id']}", "rd-zone")


def label_overrides(notes, key, field="label_at"):
    lv = (notes.get("levels", {}) or {}).get(key, {}) or {}
    return {**(lv.get("label_at") or {}), **(lv.get(field) or {})}


def as_list(v):
    if not v:
        return []
    return v if isinstance(v, list) else [v]


def centre(it):
    if it.get("rect"):
        x0, y0, x1, y1 = it["rect"]
        return (x0 + x1) / 2, (y0 + y1) / 2
    pts = it["poly"]
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def shape(cv, it, cls):
    if it.get("rect"):
        cv.rect(it["rect"], cls)
    else:
        cv.poly(it["poly"], cls)


def draw_steps(cv, h, key):
    """Outside steps (porch_steps in the JSON: the front steps and any service-door steps) with a riser count and
    the height they climb, so every exterior door above the ground shows how it is reached."""
    des = h.get("design") or {}
    for wg in as_list(des.get("walk_on_glass")):
        if wg.get("level") == key and wg.get("rect"):
            cv.rect(wg["rect"], "rv-wog")
    for g in as_list(des.get("stair_gates")):
        if g.get("level", key) == key and (g.get("rect") or g.get("poly")):
            shape(cv, g, "rd-gate")
    for vs in as_list(des.get("vent_shafts")):
        if key in (vs.get("levels") or ["first", "second"]) and (vs.get("rect") or vs.get("poly")):
            # first floor: the shaft is over the bath ceiling (dashed, as above the cut); second: the rooflight box
            shape(cv, vs, "rd-shaftc" if key == "first" else "rd-shaft")
            c = centre(vs)
            lab = (vs.get("short") or "shaft above") if key == "first" else "rooflight box"
            cv.text(c[0], c[1], lab, "rv-small", ' dominant-baseline="central" style="font-size:18px;font-weight:600"')
    for f in h["levels"][key].get("furniture", []):
        if f.get("t") == "screen" and f.get("rect"):
            cv.rect(f["rect"], "rd-screen")
    for f in h["levels"][key].get("furniture", []):
        if f.get("t") == "stack" and f.get("rect"):
            cv.rect(f["rect"], "rd-stack")
            x0, y0, x1, y1 = f["rect"]
            cv.text((x0 + x1) / 2, y0 - 0.16, f.get("short") or "soil stack", "rv-small",
                    ' dominant-baseline="central" style="font-size:18px;font-weight:600"')
    for ra in as_list(des.get("roof_access")):
        if ra.get("level", "second") == key and (ra.get("rect") or ra.get("poly")):
            shape(cv, ra, "rd-ladder")
            c = centre(ra)
            cv.text(c[0], c[1], ra.get("short") or "roof ladder", "rv-small", ' dominant-baseline="central" style="font-weight:600"')
    if key != "ground":
        return
    sts = list(h.get("porch_steps") or [])
    for st in as_list(des.get("service_steps")):
        if st.get("rect"):
            sts.append({"serves": "G-D8", **st})
        for sub in st.get("steps") or []:
            sts.append({"serves": st.get("serves", "G-D8"), **(sub if isinstance(sub, dict) else {"rect": sub})})
    groups = {}
    for st in sts:
        groups.setdefault(st.get("serves", "main door"), []).append(st)
    for name, g in groups.items():
        for st in g:
            cv.rect(st["rect"], "rv-tread")
        top = max(st.get("top_z", 0) for st in g)
        xs = [v for st in g for v in (st["rect"][0], st["rect"][2])]
        ys = [v for st in g for v in (st["rect"][1], st["rect"][3])]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        lab = g[0].get("short") or f"{len(g)} risers, +{top:.2f}"
        at = g[0].get("short_at") or ([cx, min(ys) - 0.22] if name != "main door" else [cx, cy])
        cv.text(at[0], at[1], lab, "rv-small", ' dominant-baseline="central" style="font-size:18px;font-weight:600;fill:#4b443c"')


def compare_svg(house, red, review, notes, key):
    o = rd.make_orient(house, review)
    data = review["levels"][key]["as_drawn"]
    left = plan_canvas(house, house, key, review, furniture=data.get("furniture"), sizes=data.get("sizes"))
    rd.draw_compass(left, o)
    rd.draw_scale(left)
    lv = red["levels"][key]
    right = plan_canvas(house, red, key, review, base=None, furniture=lv.get("furniture"), labels="redesign",
                        label_at=label_overrides(notes, key))
    calls = (notes.get("levels", {}).get(key, {}) or {}).get("callouts", [])
    fch = facade_changes(house, red, key)
    draw_facade_changes(right, fch)
    rd.draw_callouts(right, calls, change=True)
    rd.draw_compass(right, o)
    rd.draw_scale(right)
    W, D, m = house["plot"]["width"], house["plot"]["depth"], 1.0
    vb = [-m, -m, W + m, D + m]
    pw = 1000
    doc = Doc(2 * pw + 60, f"{LEVEL_NAMES[key]}: as drawn and redesign", f"rd-{key}")
    doc.text(20, 56, f"{LEVEL_NAMES[key]}", "rd-title")
    sub = (notes.get("levels", {}).get(key, {}) or {}).get("caption", "")
    if fch:
        std = ("Left: the developer's plan as drawn. Right: the redesign. Street and corner facades unchanged; "
               "dashed boxes mark the owner-approved new openings (" + ", ".join(o["id"] for o in fch) + ").")
    else:
        std = "Left: the developer's plan as drawn. Right: the redesign. Exterior walls and every facade opening are unchanged."
    y = 96
    for ln in wrap_text(sub or std, int((2 * pw + 20) / 14)):  # 26 px text: about 13-14 px per character
        doc.text(20, y, ln, "rd-sub")
        y += 34
    note = ("Areas (check_redesign.py): enclosed rooms are measured inside the walls, net of voids and stair openings; "
            "~ marks a zone of an open plan, the checker's split of one open region by its declared zones.")
    if fch:
        note = "Dashed boxes mark the owner-approved new openings: " + ", ".join(o["id"] for o in fch) + ". " + note
    for ln in wrap_text(note, int((2 * pw + 20) / 11)):
        doc.text(20, y, ln, "rd-sub", ' style="font-size:20px"')
        y += 28
    top = y + 20
    doc.text(20, top, "As drawn (developer, 11.02.2026)", "rd-noteh")
    doc.text(pw + 80, top, "Redesign (team A/B/C)", "rd-noteh")
    h = doc.panel(left.parts, vb, 20, top + 15, pw)
    doc.panel(right.parts, vb, pw + 40, top + 15, pw)
    y = top + 15 + h + 40
    legend(doc, 30, y)
    y = notes_block(doc, calls, 30, y + 50, 2 * pw)
    doc.h = y + 30
    return doc.svg()


def vastu_svg(house, red, review, notes, key):
    o = rd.make_orient(house, review)
    lv = red["levels"][key]
    cv = rd.Canvas(house)
    cv.uid = f"rd-vastu-{key}"
    rd.draw_site(cv, house, review)
    if key == "ground":
        for z in red.get("site_level_zones", []):
            cv.rect(z["rect"], "rv-pave")
    for pg in lv.get("floor_outline", []):
        cv.poly(pg, "rv-floor")
    draw_room_tints(cv, lv)
    h2 = dict(red)
    h2["levels"] = dict(red["levels"])
    h2["levels"][key] = dict(lv, floor_outline=[])
    h2["site_level_zones"] = []
    if red.get("stairs"):
        draw_stairs(cv, red, key)
        h2["stair"] = None
    else:
        h2["stair"] = stair_for_level(red, key)
    rd.draw_level(cv, h2, key, furniture=short_labels(lv.get("furniture")), show_labels=False, faint=True)
    draw_lift(cv, red, key)
    rows = (notes.get("vastu_rooms", {}) or {}).get(key, [])
    vrows = rd.vastu_rows(o, rows) if rows else []
    rd.draw_vastu(cv, o, vrows, red)
    if vrows:
        rd.draw_vastu_rooms(cv, vrows)
    draw_steps(cv, red, key)
    draw_room_labels(cv, red, key, o=o, zones=True, label_at=label_overrides(notes, key, "vastu_label_at"))
    rd.draw_vastu_labels(cv, o)
    rd.draw_compass(cv, o)
    rd.draw_scale(cv)
    W, D, m = house["plot"]["width"], house["plot"]["depth"], 1.0
    doc = Doc(1100, f"{LEVEL_NAMES[key]} redesign on the true compass", f"rd-vastu-{key}")
    doc.text(20, 56, f"{LEVEL_NAMES[key]}: Vastu zones (redesign)", "rd-title")
    doc.text(20, 96, "Sectors from the house centre on the true compass. Dashed blue: the house's 3 × 3 grid; shaded: Brahmasthan.",
             "rd-sub", ' style="font-size:20px"')
    doc.text(20, 126, "Each room shows its true direction and bearing from the centre, then its cell of the house grid.", "rd-sub",
             ' style="font-size:20px"')
    h = doc.panel(cv.parts, [-m, -m, W + m, D + m], 50, 150, 1000)
    y = 150 + h + 30
    if vrows:
        items = [{"n": r["i"], "title": f'{r["room"]}: {rd.FIT[r["fit"]]} ({o.d8(r["bearing"])}, grid {r["grid"]})',
                  "text": r.get("note", "")} for r in vrows]
        y = notes_block(doc, items, 30, y + 10, 1040, change=False)
    doc.h = y + 20
    return doc.svg()


# ------------------------------------------------------------------------------ core

def cull_text(parts, vb, fs=22):
    """Drop single <text> elements that a cropped panel would cut (e.g. furniture labels at the crop edge)."""
    import re
    x0, x1 = vb[0] * S, vb[2] * S
    y0, y1 = -vb[3] * S, -vb[1] * S
    out = []
    for p in parts:
        m = re.fullmatch(r'<text([^>]*)>([^<]*)</text>', p.strip())
        if m:
            at = dict(re.findall(r'(\w[\w-]*)="([^"]*)"', m.group(1)))
            try:
                x, y = float(at.get("x", 0)), float(at.get("y", 0))
            except ValueError:
                out.append(p)
                continue
            fsz = float(re.search(r"font-size:(\d+)", at.get("style", "")).group(1)) if "font-size" in at.get("style", "") else fs
            w = len(m.group(2)) * 0.55 * fsz
            anchor = at.get("text-anchor", "middle")
            lo = x - w / 2 if anchor == "middle" else (x - w if anchor == "end" else x)
            if lo < x0 or lo + w > x1 or y < y0 or y > y1:
                continue
        out.append(p)
    return out


def core_svg(house, red, review, notes):
    st, lift = red.get("stair") or {}, red.get("lift") or {}
    rects = []
    for s_ in red.get("stairs") or []:
        for stp in s_.get("steps") or []:
            poly = stp["poly"] if isinstance(stp, dict) else stp
            rects.append([min(p[0] for p in poly), min(p[1] for p in poly), max(p[0] for p in poly), max(p[1] for p in poly)])
        st = {**s_, **st} if not st else st
    for t in st.get("treads", []):
        xs = [p[0] for p in t]
        ys = [p[1] for p in t]
        rects.append([min(xs), min(ys), max(xs), max(ys)])
    if lift.get("shaft"):
        rects.append(lift["shaft"])
    if not rects:
        return None
    b = bbox(rects)
    vb = [b[0] - 1.6, b[1] - 1.2, b[2] + 1.6, b[3] + 1.2]
    pw = 560
    doc = Doc(3 * pw + 80, "Stair and lift: plans on every floor and a section", "rd-core")
    doc.text(20, 56, "Stair and lift core", "rd-title")
    doc.text(20, 96, (notes.get("core", {}) or {}).get("caption", "The same stair and lift on every floor; section below."),
             "rd-sub")
    o = rd.make_orient(house, review)
    hmax = 0
    for i, key in enumerate(LEVELS):
        cv = plan_canvas(house, red, key, review, base=None, furniture=red["levels"][key].get("furniture"),
                         labels="redesign", clip=vb, label_at=label_overrides(notes, key))
        x = 20 + i * (pw + 20)
        doc.text(x, 150, LEVEL_NAMES[key], "rd-noteh")
        h = doc.panel(cull_text(cv.parts, vb), vb, x, 165, pw)
        hmax = max(hmax, h)
    y = 165 + hmax + 40
    y = section(doc, red, 20, y, 3 * pw + 40)
    facts = core_facts(red)
    for ln in facts:
        doc.text(40, y, ln, "rd-note")
        y += 32
    doc.h = y + 30
    return doc.svg()


def stair_info(red):
    info = dict(red.get("stair") or {})
    for s_ in red.get("stairs") or []:
        for k, v in s_.items():
            if k not in ("steps", "slab_hole", "treads") and k not in info:
                info[k] = v
    return info


def core_facts(red):
    st, lift = stair_info(red), red.get("lift") or {}
    out = []
    R, T = st.get("riser_h"), st.get("tread")
    if R and T:
        out.append(f"Stair: {st.get('risers')} risers of {R * 1000:.0f} mm per floor, treads {T * 1000:.0f} mm, "
                   f"2R + T = {(2 * R + T) * 1000:.0f} mm (comfortable range 550–700), clear width {st.get('clear_width', 0):.2f} m.")
        hr = measured(red)["headroom"]
        if hr:
            out.append("Least headroom over any step, measured by check_redesign.py: "
                       + "; ".join(f"{k.replace('-', ' to ')} {v:.2f} m" for k, v in hr.items()) + " (min 2.20).")
    if lift.get("shaft"):
        x0, y0, x1, y1 = lift["shaft"]
        car = lift.get("car") or [0, 0]
        out.append(f"Lift: clear shaft {abs(x1 - x0):.2f} × {abs(y1 - y0):.2f} m, car {car[0]:.2f} × {car[1]:.2f} m, "
                   f"door on the {lift.get('door_side', '?')} side, stops at {', '.join(lift.get('levels', LEVELS))}.")
    return out


def section(doc, red, x, y, width):
    """Schematic section: floor levels, a dog-leg per storey (flights unfolded), lift shaft with stops."""
    st, lift = stair_info(red), red.get("lift") or {}
    zs = [red["levels"][k]["floor_z"] for k in LEVELS]
    roof = zs[-1] + (zs[-1] - zs[-2])
    R = st.get("riser_h") or (zs[1] - zs[0]) / (st.get("risers") or 19)
    T = st.get("tread") or 0.28
    n = st.get("risers") or round((zs[1] - zs[0]) / R)
    n1, n2 = st.get("flights") or (math.ceil(n / 2), n - math.ceil(n / 2))
    land = st.get("landing_depth", 1.0)
    run = (n1 - 1) * T + land + (n2 - 1) * T
    sc = 70.0  # px per metre
    x0 = x + 160
    base = y + (roof - zs[0] + 1.2) * sc
    def Y(z):
        return base - (z - zs[0] + 0.6) * sc
    total_w = (run + 5.5) * sc
    doc.text(x, y + 10, "Section (schematic, flights unfolded along the walking line)", "rd-noteh")
    slab = (red.get("heights") or {}).get("slab", 0.15)
    for k, z in zip(LEVELS + ["roof"], zs + [roof]):
        doc.add(f'<rect class="rd-sec-slab" x="{x0 - 40:.0f}" y="{Y(z):.0f}" width="{total_w:.0f}" height="{slab * sc:.0f}"/>')
        doc.text(x, Y(z) - 10, f"{LEVEL_NAMES.get(k, 'Roof')} +{z:.2f}", "rd-sec-ts")
    # flights: up from each floor to the next (G->F, F->S)
    for i in range(len(zs) - 1):
        z = zs[i]
        pts = [(x0, Y(z))]
        cx, cz = x0, z
        for _ in range(n1):
            cz += R
            pts.append((cx, Y(cz)))
            cx += T * sc
            pts.append((cx, Y(cz)))
        cx += (land - T) * sc
        pts.append((cx, Y(cz)))
        for _ in range(n2):
            cz += R
            pts.append((cx, Y(cz)))
            cx += T * sc
            pts.append((cx, Y(cz)))
        pts += [(cx, Y(z) + 6), (x0, Y(z) + 6)]
        d = " ".join(f"{a:.0f},{b:.0f}" for a, b in pts)
        doc.add(f'<polygon class="rd-sec-stair" points="{d}"/>')
    # headroom: the checker's value (least clearance over any step, to the slab or flight above), not a formula
    hr = measured(red)["headroom"]
    for i, (k, v) in enumerate(list(hr.items())[:len(zs) - 1]):
        doc.text(x0 + (n1 + 1) * T * sc, Y(zs[i] + 0.35), f"least headroom over a step {v:.2f} m", "rd-dimt")
    doc.text(x0, Y(zs[0]) + 50, f"{n} risers × {R * 1000:.0f} mm ({n1} + {n2} per flight), treads {T * 1000:.0f} mm, "
             f"half-landing {land:.2f} m deep. Headroom figures are the least over any step, measured by check_redesign.py.",
             "rd-sec-ts")
    # lift
    if lift.get("shaft"):
        lx = x0 + run * sc + 1.5 * sc
        lw = 1.8 * sc
        pit = lift.get("pit", 0.3)
        over = lift.get("overrun", roof - 0.15 - zs[-1])
        top = zs[-1] + over
        doc.add(f'<rect class="rd-sec-lift" x="{lx:.0f}" y="{Y(top):.0f}" width="{lw:.0f}" height="{(top - zs[0] + pit) * sc:.0f}"/>')
        for z in zs:
            doc.add(f'<rect class="rd-sec-car" x="{lx + 12:.0f}" y="{Y(z + 2.2):.0f}" width="{lw - 24:.0f}" height="{2.2 * sc:.0f}"/>')
        doc.text(lx + lw + 16, Y(zs[-1] + 1.2), f"Lift: stops at {len(zs)} floors", "rd-sec-t")
        doc.text(lx + lw + 16, Y(zs[-1] + 0.8), f"pit {pit:.2f} m, headroom above the top stop {over:.2f} m (low-overhead lift)", "rd-sec-ts")
    return base + 90


# ------------------------------------------------------------------------------ views

SITE = {
    "park": [-82.0, -33.0, -26.0, -10.4],
    "club": [-51.6, -54.3, -32.0, -41.4],
    "yard": [-20.0, -15.0, -12.4, 5.0],
    "hedge": [-9.9, -60.0, -8.9, 20.0],
}
HEIGHTS = {"hedge": 2.0, "yard": 3.6, "park_trees": 10.0, "club": 20.0}  # park trees: assumed mature canopy


def seg_rect(p, q, r):
    """Parametric [t0, t1] where segment p->q is inside rect r, or None (Liang-Barsky)."""
    t0, t1 = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for pk, qk in ((-dx, p[0] - r[0]), (dx, r[2] - p[0]), (-dy, p[1] - r[1]), (dy, r[3] - p[1])):
        if pk == 0:
            if qk < 0:
                return None
        else:
            t = qk / pk
            if pk < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
    return (t0, t1) if t0 <= t1 else None


def sightline(frm, to):
    """Obstacles along the line from a window to a target: [(name, d0, d1, height)], total length."""
    L = math.dist(frm, to)
    out = []
    for name, h in (("hedge", HEIGHTS["hedge"]), ("yard", HEIGHTS["yard"])):
        hit = seg_rect(frm, to, SITE[name])
        if hit:
            out.append((name, hit[0] * L, hit[1] * L, h))
    for name, h in (("park", HEIGHTS["park_trees"]), ("club", HEIGHTS["club"])):
        hit = seg_rect(frm, to, SITE[name])
        if hit:
            out.append((name, hit[0] * L, hit[1] * L, h))
    return out, L


def first_visible_ground(eye, obstacles, ground=0.0):
    """Nearest distance at which the ground is visible past the obstacles (eye height above ground)."""
    need = 0.0
    for name, d0, d1, h in obstacles:
        if name in ("hedge", "yard") and h < eye:
            need = max(need, d1 * eye / (eye - h))
        elif name in ("hedge", "yard"):
            return math.inf
    return need


def views_svg(house, red, review, notes):
    """Site plan: park, clubhouse, yard, hedge, view cones from the first-floor glass; plus a sight-line section."""
    sc = 11.0
    X0, Y0, X1, Y1 = -88.0, -58.0, 16.0, 18.0
    W = (X1 - X0) * sc
    H = (Y1 - Y0) * sc
    ox, oy = 20, 140

    def P(x, y):
        return (ox + (x - X0) * sc, oy + (Y1 - y) * sc)

    def rect(r, cls):
        a, b = P(r[0], r[3]), P(r[2], r[1])
        doc.add(f'<rect class="{cls}" x="{a[0]:.0f}" y="{a[1]:.0f}" width="{b[0] - a[0]:.0f}" height="{b[1] - a[1]:.0f}"/>')

    def poly(pts, cls):
        doc.add(f'<polygon class="{cls}" points="{" ".join(f"{P(*p)[0]:.0f},{P(*p)[1]:.0f}" for p in pts)}"/>')

    def label(x, y, s, rot=0):
        a = P(x, y)
        extra = f' transform="rotate({rot} {a[0]:.0f} {a[1]:.0f})"' if rot else ""
        doc.text(a[0], a[1], s, "rd-sitelab", extra)

    doc = Doc(W + 40, "Views from the first floor: what the glass looks at", "rd-views")
    doc.text(20, 56, "Views: what the living rooms look at", "rd-title")
    cap = (notes.get("views", {}) or {}).get("caption",
           "Plan of the surroundings with view cones from the first-floor glass, and a section along the view to the park.")
    doc.text(20, 96, cap, "rd-sub")
    rect([X0, Y0, X1, Y1], "rv-site")
    rect([-7.5, Y0, 0, Y1], "rd-road")
    rect([X0, -8.7, X1, 0], "rd-road")
    rect(SITE["hedge"][:1] + [Y0] + SITE["hedge"][2:3] + [Y1], "rd-hedge")
    rect(SITE["yard"], "rd-yard")
    rect(SITE["park"], "rd-park")
    rect(SITE["club"], "rd-club")
    rect([0, -22.4, 10.67, -8.7], "rv-plot")
    label(-54, -21.7, "Carnelian Park (mature trees)")
    label(-41.8, -47.9, "Clubhouse + pool, G+3, 20 m tower")
    label(-16.2, -17.0, "Service yard, 3.6 m blocks")
    label(-3.75, 9.0, "Side road", -90)
    label(-9.4, -30, "Hedge 2 m", -90)
    label(-62.0, -4.4, "Street 8.7 m")
    label(7.0, -18.5, "Villas 86/87")
    label(-50, 8, "Open land (STRR)")
    lv = red["levels"]["first"]
    for pg in lv.get("floor_outline", []):
        poly(pg, "rd-house")
    # view cones: from each exterior first-floor glass facing -x or -y, to the park and the clubhouse
    o = rd.make_orient(house, review)
    cones = []
    for opn in lv["openings"]:
        if not opn.get("exterior"):
            continue
        x0, y0, x1, y1 = opn["rect"]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        big = opn["kind"] == "glass" or (opn.get("sill") or 0) < 0.1
        if not big:
            continue
        if opn["axis"] == "y" and mx < 2.0:
            a, b = (x0, y0), (x0, y1)
        elif opn["axis"] == "x" and my < 2.0:
            a, b = (x0, y0), (x1, y0)
        else:
            continue
        cones.append((opn["id"], a, b))
    # one cone per target from the glazed corner (the nearest glass to the -x/-y corner)
    gc = min((pt for _, a_, b_ in cones for pt in (a_, b_)), key=lambda p_: p_[0] + p_[1], default=(0.76, 1.25))
    for tgt in ("park", "club"):
        r = SITE[tgt]
        corners = [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]
        ang = lambda c: math.atan2(c[1] - gc[1], c[0] - gc[0]) % (2 * math.pi)
        cs = sorted(corners, key=ang)
        poly([gc, cs[0], cs[-1]], "rd-cone")
    # side glass on -x (full height): looks NNE over the yard to the open land
    for oid, a_, b_ in cones:
        if abs(a_[0] - b_[0]) < 1e-6 and abs(b_[1] - a_[1]) > 2.0:
            m_ = (a_[0], (a_[1] + b_[1]) / 2)
            poly([m_, (-70, min(m_[1] + 14, Y1 - 0.3)), (-70, m_[1] - 10)], "rd-cone")
            label(-45, m_[1] + 4.5, f"{oid}: over the yard to open land")
    # sun
    for bear, lab in ((298, "afternoon sun from the WNW"), (118, "morning sun from the ESE")):
        vx, vy = o.vec(bear)
        c = (5.33, 6.86)
        s0 = (c[0] + vx * 10.5, c[1] + vy * 10.5)
        s1 = (c[0] + vx * 8.2, c[1] + vy * 8.2)
        a, b = P(*s0), P(*s1)
        doc.add(f'<line class="rd-sun" x1="{a[0]:.0f}" y1="{a[1]:.0f}" x2="{b[0]:.0f}" y2="{b[1]:.0f}"/>')
        doc.add(f'<circle class="rd-sunh" cx="{a[0]:.0f}" cy="{a[1]:.0f}" r="9"/>')
        doc.text(a[0] - 16, a[1] + 8, lab, "rd-sitelab", ' style="text-anchor:end"')
    nc = P(10, -40)
    tip = (nc[0] + o.n[0] * 70, nc[1] - o.n[1] * 70)
    doc.add(f'<line class="rd-sun" style="stroke:#1c1915" x1="{nc[0]:.0f}" y1="{nc[1]:.0f}" x2="{tip[0]:.0f}" y2="{tip[1]:.0f}"/>')
    doc.text(tip[0], tip[1] - 14, "N", "rd-noteh", ' text-anchor="middle"')
    # section along the line from the glazed corner to the middle of the park
    y = oy + H + 50
    corner = None
    for oid, a, b in cones:
        if corner is None or (a[0] + a[1]) < (corner[0] + corner[1]):
            corner = a
    corner = corner or (0.76, 1.25)
    tgt = ((SITE["park"][0] + SITE["park"][2]) / 2, (SITE["park"][1] + SITE["park"][3]) / 2)
    obst, L = sightline(corner, tgt)
    doc.text(20, y, f"Section along the view from the glazed corner to the middle of the park ({L:.0f} m)", "rd-noteh")
    y += 20
    ssc = (W - 80) / (L + 8)
    hs = ssc
    base = y + 13 * ssc + 30

    def Q(d, z):
        return (ox + 60 + d * ssc, base - z * hs)

    a, b = Q(0, 0), Q(L + 6, 0)
    doc.add(f'<line class="rd-sec-floor" x1="{a[0]:.0f}" y1="{a[1]:.0f}" x2="{b[0]:.0f}" y2="{b[1]:.0f}"/>')
    for name, d0, d1, h in obst:
        cls = {"hedge": "rd-hedge", "yard": "rd-yard", "park": "rd-park", "club": "rd-club"}[name]
        p0, p1 = Q(d0, h), Q(d1, 0)
        doc.add(f'<rect class="{cls}" x="{p0[0]:.0f}" y="{p0[1]:.0f}" width="{max(p1[0] - p0[0], 3):.0f}" height="{p1[1] - p0[1]:.0f}"/>')
        lab = {"hedge": "hedge 2 m", "yard": "yard blocks 3.6 m", "park": "park trees (assumed ~10 m)", "club": "clubhouse"}[name]
        doc.text(p0[0] + 4, p0[1] - 8, lab, "rd-sec-ts")
    # the house at the left
    zs = [red["levels"][k]["floor_z"] for k in LEVELS]
    hb0, hb1 = Q(-0.2, 0), Q(-0.2, zs[-1] + 3.04)
    doc.add(f'<rect class="rd-house" x="{hb0[0] - 30:.0f}" y="{hb1[1]:.0f}" width="30" height="{hb0[1] - hb1[1]:.0f}"/>')
    lines = []
    for k, z in zip(LEVELS, zs):
        eye = z + 1.5
        vis = first_visible_ground(eye, obst)
        e = Q(0, eye)
        far = Q(L, 0) if math.isinf(vis) else Q(min(vis, L + 6), 0)
        doc.add(f'<line class="rd-ray" x1="{e[0]:.0f}" y1="{e[1]:.0f}" x2="{far[0]:.0f}" y2="{far[1]:.0f}"/>')
        doc.add(f'<circle class="rd-sunh" style="fill:#b0603b" cx="{e[0]:.0f}" cy="{e[1]:.0f}" r="6"/>')
        park_in = next((d0 for n_, d0, d1, h in obst if n_ == "park"), None)
        if math.isinf(vis):
            txt = "ground hidden"
        elif park_in is not None and vis <= park_in:
            txt = f"sees the park lawn from its edge ({park_in:.0f} m)"
        else:
            txt = f"ground visible beyond {vis:.0f} m, canopies above the blocks"
        lines.append(f"{LEVEL_NAMES[k]} (eye {eye:.1f} m above the road): {txt}.")
    y = base + 40
    for ln in lines:
        doc.text(40, y, ln, "rd-note")
        y += 32
    calls = (notes.get("views", {}) or {}).get("callouts", [])
    y = notes_block(doc, calls, 30, y + 20, W)
    doc.h = y + 30
    return doc.svg()



# ------------------------------------------------------------------------------ light

def light_svg(house, red, review, notes):
    o = rd.make_orient(house, review)
    W, D, m = house["plot"]["width"], house["plot"]["depth"], 1.0
    pw = 620
    doc = Doc(3 * pw + 80, "Daylight: glass per room, light slot, light-well and roof lights", "rd-light")
    doc.text(20, 56, "Daylight and nature", "rd-title")
    doc.text(20, 96, (notes.get("light", {}) or {}).get("caption",
             "Yellow: rooms that have exterior glass. Blue: walk-on glass and roof lights. Green: the light slot / court."), "rd-sub")
    hmax = 0
    for i, key in enumerate(LEVELS):
        lv = red["levels"][key]
        cv = plan_canvas(house, red, key, review, labels="redesign", furniture=None, label_at=label_overrides(notes, key))
        for r in lv.get("rooms", []):
            rs = room_rects(r)
            if not rs or room_use(r) not in ("bedroom", "living", "lounge", "dining", "study", "kitchen"):
                continue
            if room_has_exterior_glass(lv, rs):
                for rect in rs:
                    cv.rect(rect, "rd-light")
        for v in red.get("voids", []):
            if key in v.get("through_levels", []) or v.get("skylight_on"):
                cv.rect(v["rect"], "rd-skyl")
        for g in (red.get("walk_on_glass") or []):
            if g.get("level") == key:
                cv.rect(g["rect"], "rd-wog")
        rd.draw_compass(cv, o)
        x = 20 + i * (pw + 20)
        doc.text(x, 150, LEVEL_NAMES[key], "rd-noteh")
        h = doc.panel(cv.parts, [-m, -m, W + m, D + m], x, 165, pw)
        hmax = max(hmax, h)
    y = 165 + hmax + 40
    calls = (notes.get("light", {}) or {}).get("callouts", [])
    y = notes_block(doc, calls, 30, y, 3 * pw + 40)
    doc.h = y + 30
    return doc.svg()


def room_has_exterior_glass(lv, rects, tol=0.25):
    for opn in lv.get("openings", []):
        outdoor = any(w in (opn.get("near") or "").lower() for w in ("balcony", "terrace", "passage", "porch"))
        if not (opn.get("exterior") or outdoor) or opn["kind"] == "door":
            continue
        x0, y0, x1, y1 = opn["rect"]
        for r in rects:
            if x1 >= r[0] - tol and x0 <= r[2] + tol and y1 >= r[1] - tol and y0 <= r[3] + tol:
                return True
    return False


# ------------------------------------------------------------------------------ schedule

def schedule_csv(red):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["level", "room", "use", "area_m2_net_measured", "clear_width_m", "rects"])
    for key in LEVELS:
        for r in red["levels"][key].get("rooms", []):
            rs = room_rects(r)
            if not rs:
                continue
            w.writerow([key, r["name"], room_use(r) or "", f"{room_area(red, key, r):.2f}", f"{clear_width(rs):.2f}",
                        json.dumps(rs)])
    return buf.getvalue()


def option_svg(house, red, opt, review, notes, name):
    """Owner option: the base redesign and an alternative side by side, on the levels the option changes."""
    on = (notes.get("options", {}) or {}).get(name, {}) or {}
    keys = [k for k in LEVELS if json.dumps(red["levels"][k], sort_keys=True) != json.dumps(opt["levels"][k], sort_keys=True)]
    if not keys:
        return None
    o = rd.make_orient(house, review)
    W, D, m = house["plot"]["width"], house["plot"]["depth"], 1.0
    vb = [-m, -m, W + m, D + m]
    pw = 1000
    doc = Doc(2 * pw + 60, f"Option {name}", f"rd-opt-{name}")
    doc.text(20, 56, on.get("title", f"Option {name}"), "rd-title")
    doc.text(20, 96, on.get("caption", "Left: the team's design. Right: the option for the owner to choose."), "rd-sub")
    y = 130
    for key in keys:
        doc.text(20, y + 20, f"{LEVEL_NAMES[key]}: team design", "rd-noteh")
        doc.text(pw + 80, y + 20, f"{LEVEL_NAMES[key]}: option {name}", "rd-noteh")
        panes = []
        for h in (red, opt):
            cv = plan_canvas(house, h, key, review, base=None, furniture=h["levels"][key].get("furniture"), labels="redesign",
                             label_at=label_overrides(notes, key))
            draw_facade_changes(cv, facade_changes(house, h, key))
            rd.draw_compass(cv, o)
            rd.draw_scale(cv)
            panes.append(cv)
        hgt = doc.panel(panes[0].parts, vb, 20, y + 35, pw)
        doc.panel(panes[1].parts, vb, pw + 40, y + 35, pw)
        y = y + 35 + hgt + 30
    rows = on.get("compare", [])
    if rows:
        cols = [30, 760, 1300]
        doc.text(cols[0], y + 20, "", "rd-noteh")
        doc.text(cols[1], y + 20, "Team design", "rd-noteh")
        doc.text(cols[2], y + 20, f"Option {name}", "rd-noteh")
        y += 56
        for r in rows:
            doc.text(cols[0], y, r[0], "rd-note")
            doc.text(cols[1], y, r[1], "rd-note")
            doc.text(cols[2], y, r[2], "rd-note")
            y += 34
        y += 10
    y = notes_block(doc, on.get("callouts", []), 30, y + 20, 2 * pw)
    doc.h = y + 30
    return doc.svg()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=pathlib.Path, default=OUT)
    ap.add_argument("--redesign", type=pathlib.Path, default=None, help="alternative redesign JSON (for testing)")
    args = ap.parse_args(argv)
    house, red, review, notes = load(args.redesign)
    args.out.mkdir(parents=True, exist_ok=True)
    written = []
    for key in LEVELS:
        for name, svg in ((f"{key}.svg", compare_svg(house, red, review, notes, key)),
                          (f"{key}-vastu.svg", vastu_svg(house, red, review, notes, key))):
            (args.out / name).write_text(svg, encoding="utf-8")
            written.append(name)
    for name, fn in (("core.svg", core_svg), ("views.svg", views_svg), ("light.svg", light_svg)):
        svg = fn(house, red, review, notes)
        if svg:
            (args.out / name).write_text(svg, encoding="utf-8")
            written.append(name)
    for optp in sorted(REVIEW.glob("house_redesign_option_*.json")):
        name = optp.stem.rsplit("_", 1)[-1]
        svg = option_svg(house, red, load_json(optp), review, notes, name)
        if svg:
            (args.out / f"option-{name}.svg").write_text(svg, encoding="utf-8")
            written.append(f"option-{name}.svg")
    (args.out / "rooms.csv").write_text(schedule_csv(red), encoding="utf-8")
    written.append("rooms.csv")
    print(f"wrote {len(written)} files to {args.out}: {', '.join(written)}")


if __name__ == "__main__":
    main()
