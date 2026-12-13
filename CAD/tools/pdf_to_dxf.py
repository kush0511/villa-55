"""
Rebuild the architect's PDF plan sheets as editable, true-scale DXF drawings.

The source PDF is vector output from the architect's CAD system and still carries the
original CAD layer names (as PDF optional-content groups).  This script:

  * calibrates every sheet from the dashed 35'-0" x 45'-0" property line, so model space
    is in real inches (origin = south-west/bottom-left corner of the plot, as drawn);
  * rebuilds every stroke as LINE / LWPOLYLINE (true arcs as bulges) / SPLINE, and every
    fill as a solid HATCH, keeping the original colour, line weight, transparency and
    draw order;
  * rebuilds every visible text string as a real, editable TEXT entity in the original
    font (Century Gothic);
  * places the title block and sheet frame in a paper-space layout (A3, mm) with a
    viewport onto model space, so plotting the layout reproduces the PDF sheet;
  * restores the architect's layer names (xref prefixes such as "P-1002$0$" removed).

Usage:  python pdf_to_dxf.py <plans.pdf> <output_dir>
"""
from __future__ import annotations

import collections
import json
import math
import pathlib
import sys

import ezdxf
import pymupdf
from ezdxf import colors as dxfcolors
from ezdxf.fonts import fonts as dxffonts
from ezdxf.math import Bezier4P, Vec2

PLOT_W_IN = 35 * 12  # property line, as drawn left-right
PLOT_H_IN = 45 * 12  # property line, as drawn bottom-top
PT_TO_MM = 25.4 / 72

SHEETS = [
    (0, "WestVilla_01_GroundFloor", "GROUND FLOOR PLAN"),
    (1, "WestVilla_02_FirstFloor", "FIRST FLOOR PLAN"),
    (2, "WestVilla_03_SecondFloor_Option1", "SECOND FLOOR PLAN - OPTION 1"),
    (3, "WestVilla_04_SecondFloor_Option2", "SECOND FLOOR PLAN - OPTION 2"),
    (4, "WestVilla_05_SecondFloor_Option3", "SECOND FLOOR PLAN - OPTION 3"),
    (5, "WestVilla_06_SecondFloor_Option4", "SECOND FLOOR PLAN - OPTION 4"),
]

# PDF font name -> (DXF text-style name, TrueType file).  Fonts that are not installed on
# this machine fall back to Arial, width-fitted to the original string length.
FONTS = {
    "CenturyGothic": ("CENTURY GOTHIC", "GOTHIC.TTF"),
    "CenturyGothic-Bold": ("CENTURY GOTHIC BOLD", "GOTHICB.TTF"),
    "CenturyGothic-Italic": ("CENTURY GOTHIC ITALIC", "GOTHICI.TTF"),
    "CenturyGothic-BoldItalic": ("CENTURY GOTHIC BOLD ITALIC", "GOTHICBI.TTF"),
}
FALLBACK_FONT = ("ARIAL (SUBSTITUTE)", "arial.ttf")
CAP_HEIGHT = {"GOTHIC.TTF": 0.71826, "GOTHICB.TTF": 0.71826, "GOTHICI.TTF": 0.71826,
              "GOTHICBI.TTF": 0.71826, "arial.ttf": 0.71582}

VALID_LW = [0, 5, 9, 13, 15, 18, 20, 25, 30, 35, 40, 50, 53, 60, 70, 80, 90, 100, 106,
            120, 140, 158, 200, 211]

# Anything wholly in this band (or on the TITLE BLOCK layer) belongs to the sheet, not the plan.
TITLE_BAND_Y = 1080.0

LAYER_NOTES = {
    "P-WALLO-EL3": "Walls - outline",
    "P-WALLP-EL1": "Walls - plaster / thin partition lines",
    "P-WALLO-EL2": "Walls - secondary outline",
    "P-WALLE-EL2": "Walls - edge",
    "P-DOORWIN": "Doors and windows",
    "P-DOORWIN PARTITION": "Door / window partitions",
    "P-DOOR FRAME HATCH": "Door frame hatch",
    "P-STAIRS": "Staircase",
    "P-SLABLINEH": "Slab edge / cut-out lines (hidden)",
    "P-SITEBOUNDARY": "Property line (35'-0\" x 45'-0\")",
    "P-TXT-ROOM": "Room names and sizes",
    "P-TXT-MISC": "Misc. text",
    "P-SYM-FURN": "Furniture",
    "P-SYM-FURN01": "Furniture",
    "P-SYM-PLUMB": "Sanitary fixtures",
    "C-PLUMBING": "Plumbing",
    "P-SYM-TREE": "Trees",
    "P-H-LANDSCAPE": "Landscape hatch",
    "P-PEOPLE": "People (scale figures)",
    "P-PEOPLE HATCH": "People hatch",
    "P-HATCH": "Floor / material hatch",
    "P-METAL": "Metal (railings, grills)",
    "P-MISC": "Miscellaneous",
    "0": "Block contents (cars, fixtures, shading)",
    "A-WALL": "CUT WALLS - wall outlines (use these for edits / 3D extrusion)",
    "A-FLOOR-TONE": "Grey floor tone fill (from layer 0)",
    "L-PLANTING": "Planting / landscape texture (from layer 0)",
    "A-WHITE-MASK": "White masking fills and highlights (from layer 0)",
    "A-DETAIL-MISC": "Other detail linework (from layer 0)",
    "Z-SHADOW-IMAGES": "Raster wall shadows from the original rendering",
    "Z-VIEWPORT": "Layout viewport frame (no-plot)",
    "Z-HIDDEN-IN-ORIGINAL": "Leftover labels buried under the floor fill in the PDF (frozen)",
    "TITLE BLOCK": "Sheet title block",
}


# ---------------------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------------------
def clean_layer(name: str | None) -> str:
    if not name:
        return "0"
    name = name.split("$0$")[-1].strip()
    for ch in '<>/\\":;?*|=`':
        name = name.replace(ch, "_")
    return name or "0"


def rgb(c) -> tuple[int, int, int] | None:
    if c is None:
        return None
    if len(c) == 1:
        c = (c[0], c[0], c[0])
    if len(c) == 4:  # CMYK
        k = c[3]
        c = ((1 - c[0]) * (1 - k), (1 - c[1]) * (1 - k), (1 - c[2]) * (1 - k))
    return tuple(max(0, min(255, round(v * 255))) for v in c)


def lineweight(width_pt: float | None) -> int:
    if not width_pt:
        return 0
    mm100 = width_pt * PT_TO_MM * 100
    return min(VALID_LW, key=lambda v: abs(v - mm100))


def same(a, b, tol=1e-3):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


class Xform:
    """page point (pt, y down) -> drawing units (y up)."""

    def __init__(self, ox, oy, scale):  # scale = units per pt
        self.ox, self.oy, self.s = ox, oy, scale

    def __call__(self, p) -> Vec2:
        return Vec2((p[0] - self.ox) * self.s, (self.oy - p[1]) * self.s)


def calibrate(page) -> dict:
    """Find the dashed property line and return the pt->inch calibration."""
    dashes = [d for d in page.get_drawings()
              if clean_layer(d.get("layer")) == "P-SITEBOUNDARY" and d.get("fill")]
    vert = [d["rect"] for d in dashes if d["rect"].height > d["rect"].width]
    horz = [d["rect"] for d in dashes if d["rect"].width >= d["rect"].height]
    mid_x = sum((r.x0 + r.x1) / 2 for r in vert) / len(vert)
    mid_y = sum((r.y0 + r.y1) / 2 for r in horz) / len(horz)
    left = [(r.x0 + r.x1) / 2 for r in vert if (r.x0 + r.x1) / 2 < mid_x]
    right = [(r.x0 + r.x1) / 2 for r in vert if (r.x0 + r.x1) / 2 >= mid_x]
    top = [(r.y0 + r.y1) / 2 for r in horz if (r.y0 + r.y1) / 2 < mid_y]
    bottom = [(r.y0 + r.y1) / 2 for r in horz if (r.y0 + r.y1) / 2 >= mid_y]
    L, R = sum(left) / len(left), sum(right) / len(right)
    T, B = sum(top) / len(top), sum(bottom) / len(bottom)
    kx, ky = (R - L) / PLOT_W_IN, (B - T) / PLOT_H_IN
    return {"left": L, "right": R, "top": T, "bottom": B, "kx": kx, "ky": ky,
            "k": (kx + ky) / 2}


def semantic_layer(layer: str, part: str, col, width_pt) -> str:
    """Pull the key architectural items onto clearly named layers.

    * The cut-wall outline is drawn in black at 0.72 pt on every sheet, but the architect's
      file spreads it over P-WALLP-EL1 / A-WALLP-EL1 / 0.  It all goes to A-WALL.
    * The catch-all layer 0 is split by what it draws (floor tone, planting, white masks).
    The original layer names are kept in each layer's description.
    """
    if part == "stroke" and col == (0, 0, 0) and width_pt and abs(width_pt - 0.72) < 0.02:
        return "A-WALL"
    if layer != "0" or col is None:
        return layer
    r, g, b = col
    if part == "fill" and col == (240, 240, 240):
        return "A-FLOOR-TONE"
    if g > r + 12 and g >= b:  # greens
        return "L-PLANTING"
    if col == (255, 255, 255):
        return "A-WHITE-MASK"
    return "A-DETAIL-MISC"


# ---------------------------------------------------------------------------------------
# path geometry
# ---------------------------------------------------------------------------------------
def split_subpaths(item_list, close_path):
    """PDF path items -> list of (segments, closed).  segment = ('l', a, b) | ('c', a, c1, c2, b)"""
    subs, seg, cur = [], [], None

    def flush(force_close=False):
        nonlocal seg
        if seg:
            closed = force_close or same(seg[0][1], seg[-1][-1])
            subs.append([seg, closed])
        seg = []

    for it in item_list:
        op = it[0]
        if op == "re":
            flush()
            r = it[1]
            pts = [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
            subs.append([[("l", pts[i], pts[(i + 1) % 4]) for i in range(4)], True])
            cur = None
        elif op == "qu":
            flush()
            q = it[1]
            pts = [tuple(q.ul), tuple(q.ur), tuple(q.lr), tuple(q.ll)]
            subs.append([[("l", pts[i], pts[(i + 1) % 4]) for i in range(4)], True])
            cur = None
        else:
            pts = [tuple(p) for p in it[1:]]
            if cur is None or not same(pts[0], cur):
                flush()
            seg.append((op, *pts))
            cur = pts[-1]
    flush(force_close=close_path)
    if close_path and subs:
        subs[-1][1] = True
    return subs


def bezier_as_arc(a: Vec2, c1: Vec2, c2: Vec2, b: Vec2):
    """Return bulge if the cubic is (practically) a circular arc, 0.0 if a straight line,
    None if it is a free-form curve."""
    chord = (b - a).magnitude
    if chord < 1e-9:
        return None
    # straight?
    def dist_line(p):
        return abs((b - a).det(p - a)) / chord
    if dist_line(c1) < 1e-6 * max(chord, 1) + 1e-9 and dist_line(c2) < 1e-6 * max(chord, 1) + 1e-9:
        return 0.0
    bz = Bezier4P((a, c1, c2, b))
    m = Vec2(bz.point(0.5))
    # circle through a, m, b
    ax, ay, bx, by, cx, cy = a.x, a.y, m.x, m.y, b.x, b.y
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    c = Vec2(ux, uy)
    r = (a - c).magnitude
    tol = max(r * 2e-3, 1e-4)
    for t in (0.125, 0.25, 0.375, 0.625, 0.75, 0.875):
        if abs((Vec2(bz.point(t)) - c).magnitude - r) > tol:
            return None
    s1 = (a - c).angle_between(m - c)
    s2 = (m - c).angle_between(b - c)
    sweep = s1 + s2
    if sweep >= math.pi * 1.01:
        return None
    # det((m-a),(b-m)) > 0 means a CCW (left) turn -> positive bulge
    sign = 1.0 if (m - a).det(b - m) > 0 else -1.0
    return sign * math.tan(sweep / 4)


def subpath_to_vertices(segs, X, flatten_dist):
    """-> (list of (x, y, bulge), all_exact).  Free-form curves are flattened."""
    verts = []
    exact = True
    for s in segs:
        a = X(s[1])
        if s[0] == "l":
            b = X(s[2])
            if not verts:
                verts.append([a.x, a.y, 0.0])
            verts.append([b.x, b.y, 0.0])
        else:
            c1, c2, b = X(s[2]), X(s[3]), X(s[4])
            if not verts:
                verts.append([a.x, a.y, 0.0])
            bulge = bezier_as_arc(a, c1, c2, b)
            if bulge is not None:
                verts[-1][2] = bulge
                verts.append([b.x, b.y, 0.0])
            else:
                exact = False
                pts = list(Bezier4P((a, c1, c2, b)).flattening(flatten_dist))
                for p in pts[1:]:
                    verts.append([p.x, p.y, 0.0])
    # drop consecutive duplicates
    out = []
    for v in verts:
        if out and abs(out[-1][0] - v[0]) < 1e-9 and abs(out[-1][1] - v[1]) < 1e-9:
            out[-1][2] = v[2] or out[-1][2]
            continue
        out.append(v)
    return out, exact


# ---------------------------------------------------------------------------------------
# conversion of one sheet
# ---------------------------------------------------------------------------------------
class SheetBuilder:
    def __init__(self, pdf, page_no, name, title, out_dir: pathlib.Path):
        self.pdf, self.page, self.name, self.title = pdf, pdf[page_no], name, title
        self.out_dir = out_dir
        self.cal = calibrate(self.page)
        k = self.cal["k"]
        self.Xm = Xform(self.cal["left"], self.cal["bottom"], 1.0 / k)  # model, inches
        self.Xp = Xform(0.0, self.page.rect.height, PT_TO_MM)  # paper, mm
        self.doc = ezdxf.new("R2018", setup=True)
        self.doc.units = ezdxf.units.IN
        h = self.doc.header
        h["$INSUNITS"] = 1
        h["$LUNITS"] = 4      # architectural  (feet-inches)
        h["$LUPREC"] = 4      # 1/16"
        h["$MEASUREMENT"] = 0
        h["$AUNITS"] = 0
        self.msp = self.doc.modelspace()
        self.psp = self.doc.paperspace("Layout1")
        self.doc.layouts.rename("Layout1", "A3 SHEET")
        self.psp = self.doc.paperspace("A3 SHEET")
        self.layer_stats = collections.defaultdict(lambda: {"color": collections.Counter(),
                                                            "lw": collections.Counter(),
                                                            "orig": set(), "count": 0})
        self.stats = collections.Counter()
        self.font_cache = {}
        self.ent_col = {}
        self.model_bbox = None

    # ---- classification ------------------------------------------------------------
    def is_paper(self, layer, rect) -> bool:
        if layer == "TITLE BLOCK":
            return True
        r = pymupdf.Rect(rect)
        if r.y0 >= TITLE_BAND_Y:
            return True
        if r.width > 0.9 * self.page.rect.width or r.height > 0.9 * self.page.rect.height:
            return True
        return False

    def space(self, paper):
        return (self.psp, self.Xp) if paper else (self.msp, self.Xm)

    def note_layer(self, layer, orig, color, lw):
        st = self.layer_stats[layer]
        st["orig"].add(orig or "0")
        st["count"] += 1
        if color is not None:
            st["color"][color] += 1
        if lw is not None:
            st["lw"][lw] += 1

    # ---- first pass: collect everything in draw order ------------------------------
    def collect(self):
        items = []
        for d in self.page.get_drawings():
            items.append((d["seqno"], "path", d))
        for t in self.page.get_texttrace():
            if t["type"] == 3:  # invisible (searchable copy of text drawn as outlines)
                continue
            if t.get("opacity", 1) == 0:
                continue
            items.append((t["seqno"], "text", t))
        bblog = self.page.get_bboxlog()
        img_seq = [i for i, (kind, _) in enumerate(bblog) if kind == "fill-image"]
        infos = self.page.get_image_info(xrefs=True)
        for n, info in enumerate(infos):
            # match image to its bbox-log entry (same order, verify geometry)
            seq = img_seq[n] if n < len(img_seq) else 10 ** 9
            items.append((seq, "image", info))
        items.sort(key=lambda x: x[0])
        # the grey floor-tone fill hides any text drawn before it (leftover labels)
        self.floor_fills = [(d["seqno"], pymupdf.Rect(d["rect"])) for d in self.page.get_drawings()
                            if "f" in d["type"] and d.get("fill") is not None
                            and rgb(d["fill"]) == (240, 240, 240)
                            and (d.get("fill_opacity") or 1) >= 0.99]
        return items

    # ---- emitters ----------------------------------------------------------------------
    def emit_path(self, d):
        orig = d.get("layer")
        layer = clean_layer(orig)
        paper = self.is_paper(layer, d["rect"])
        space, X = self.space(paper)
        unit_per_pt = X.s
        flatten = 0.02 * unit_per_pt  # 0.02 pt chord error
        subs = split_subpaths(d["items"], d.get("closePath", False))
        if not subs:
            return
        if not paper:
            r = pymupdf.Rect(d["rect"])
            self.model_bbox = r if self.model_bbox is None else self.model_bbox | r

        typ = d["type"]
        # ---- fill
        if "f" in typ and d.get("fill") is not None:
            col = rgb(d["fill"])
            alpha = d.get("fill_opacity", 1.0)
            alpha = 1.0 if alpha is None else alpha
            if alpha > 0:
                flayer = semantic_layer(layer, "fill", col, None) if not paper else layer
                hatch = space.add_hatch(dxfattribs={"layer": flayer})
                hatch.set_solid_fill(rgb=col)
                hatch.dxf.hatch_style = 0  # odd-parity (holes stay holes)
                n_paths = 0
                for segs, closed in subs:
                    verts, _ = subpath_to_vertices(segs, X, flatten)
                    if len(verts) < 3:
                        continue
                    hatch.paths.add_polyline_path([(v[0], v[1], v[2]) for v in verts],
                                                  is_closed=True)
                    n_paths += 1
                if n_paths == 0:
                    space.delete_entity(hatch)
                else:
                    if alpha < 1:
                        hatch.transparency = 1 - alpha
                    self.note_layer(flayer, orig, col, None)
                    self.stats["hatch"] += 1
                    self.ent_col[hatch.dxf.handle] = col

        # ---- stroke
        if "s" in typ and d.get("color") is not None:
            col = rgb(d["color"])
            lw = lineweight(d.get("width"))
            alpha = d.get("stroke_opacity", 1.0)
            alpha = 1.0 if alpha is None else alpha
            if alpha <= 0:
                return
            slayer = semantic_layer(layer, "stroke", col, d.get("width")) if not paper else layer
            attribs = {"layer": slayer, "lineweight": lw}
            dashes = d.get("dashes")
            for segs, closed in subs:
                ents = []
                if len(segs) == 1 and segs[0][0] == "l" and not closed:
                    a, b = X(segs[0][1]), X(segs[0][2])
                    if (a - b).magnitude < 1e-9:
                        continue
                    ents.append(space.add_line(a, b, dxfattribs=attribs))
                    self.stats["line"] += 1
                else:
                    verts, exact = subpath_to_vertices(segs, X, flatten)
                    if not exact:
                        # keep free-form curves as true splines (lines stay polylines)
                        ents.extend(self.add_freeform(space, segs, closed, X, attribs))
                    else:
                        if len(verts) < 2:
                            continue
                        if closed and len(verts) > 2 and abs(verts[0][0] - verts[-1][0]) < 1e-9 \
                                and abs(verts[0][1] - verts[-1][1]) < 1e-9:
                            verts[0][2] = verts[0][2] or verts[-1][2]
                            verts = verts[:-1]
                        pl = space.add_lwpolyline([(v[0], v[1], 0, 0, v[2]) for v in verts],
                                                  format="xyseb", close=closed,
                                                  dxfattribs=attribs)
                        ents.append(pl)
                        self.stats["polyline"] += 1
                for e in ents:
                    self.ent_col[e.dxf.handle] = col
                    if alpha < 1:
                        e.transparency = 1 - alpha
                self.note_layer(slayer, orig, col, lw)

    def add_freeform(self, space, segs, closed, X, attribs):
        from ezdxf import path as dxfpath
        p = dxfpath.Path(X(segs[0][1]))
        for s in segs:
            if s[0] == "l":
                p.line_to(X(s[2]))
            else:
                p.curve4_to(X(s[4]), X(s[2]), X(s[3]))
        if closed:
            p.close()
        ents = list(dxfpath.render_splines_and_polylines(space, [p], dxfattribs=attribs))
        self.stats["spline_group"] += 1
        return ents

    def text_font(self, pdf_font):
        style, ttf = FONTS.get(pdf_font, FALLBACK_FONT)
        if style not in self.doc.styles:
            self.doc.styles.add(style, font=ttf)
        return style, ttf

    def emit_text(self, t):
        chars = t["chars"]
        if not chars:
            return
        text = "".join(chr(c[0]) for c in chars).replace("\xad", "-").replace("�", "-")
        if not text.strip():
            return
        orig = t.get("layer")
        layer = clean_layer(orig)
        paper = self.is_paper(layer, t["bbox"])
        if any(seq > t["seqno"] and r.contains(pymupdf.Rect(t["bbox"]))
               for seq, r in self.floor_fills):
            layer = "Z-HIDDEN-IN-ORIGINAL"  # leftover label buried under the floor fill
        space, X = self.space(paper)
        style, ttf = self.text_font(t["font"])
        dx, dy = t["dir"]
        o0 = chars[0][2]
        # advance length of the string along the writing direction
        last_bbox = chars[-1][3]
        ext = max((cx - o0[0]) * dx + (cy - o0[1]) * dy
                  for cx in (last_bbox[0], last_bbox[2]) for cy in (last_bbox[1], last_bbox[3]))
        size_units = t["size"] * X.s
        height = size_units * CAP_HEIGHT.get(ttf, 0.716)
        rotation = math.degrees(math.atan2(-dy, dx))
        width_factor = 1.0
        try:
            key = (ttf, round(height, 6))
            if key not in self.font_cache:
                self.font_cache[key] = dxffonts.make_font(ttf, height)
            w = self.font_cache[key].text_width(text)
            target = ext * X.s
            if w > 0 and target > 0:
                width_factor = target / w
                if abs(width_factor - 1) < 0.015 or not 0.4 < width_factor < 2.5:
                    width_factor = 1.0
        except Exception:
            pass
        ins = X(o0)
        col = rgb(t["color"])
        e = space.add_text(text, dxfattribs={
            "layer": layer, "style": style, "height": height, "rotation": rotation,
            "width": width_factor, "insert": ins})
        self.ent_col[e.dxf.handle] = col
        if t.get("opacity", 1) < 1:
            e.transparency = 1 - t["opacity"]
        self.note_layer(layer, orig, col, None)
        self.stats["text"] += 1
        if not paper:
            r = pymupdf.Rect(t["bbox"])
            self.model_bbox = r if self.model_bbox is None else self.model_bbox | r

    def emit_image(self, info, n):
        xref = info.get("xref", 0)
        if not xref:
            return
        bbox = pymupdf.Rect(info["bbox"])
        paper = bbox.y0 >= TITLE_BAND_Y
        space, X = self.space(paper)
        try:
            pix = pymupdf.Pixmap(self.pdf, xref)
            if pix.colorspace and pix.colorspace.n not in (1, 3):
                pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
            smask = self.pdf.extract_image(xref).get("smask", 0)
            if smask:
                mask = pymupdf.Pixmap(self.pdf, smask)
                if pix.alpha:
                    pix = pymupdf.Pixmap(pix, 0)
                pix = pymupdf.Pixmap(pix, mask)
        except Exception as exc:  # pragma: no cover
            print("   image", xref, "skipped:", exc)
            return
        img_dir = self.out_dir / "images"
        img_dir.mkdir(exist_ok=True)
        fname = f"{self.name}_img{n:02d}.png"
        pix.save(str(img_dir / fname))
        w, h = pix.width, pix.height
        a, b, c, d, e, f = info["transform"]
        T = lambda u, v: (a * u + c * v + e, b * u + d * v + f)
        # PyMuPDF: unit square (0,0)=top-left ... (1,1)=bottom-right of the image
        tl, tr, bl = X(T(0, 0)), X(T(1, 0)), X(T(0, 1))
        idef = self.doc.add_image_def(filename=f"images/{fname}", size_in_pixel=(w, h))
        layer = "Z-SHADOW-IMAGES" if not paper else "TITLE BLOCK"
        img = space.add_image(idef, insert=bl, size_in_units=(1, 1), rotation=0,
                              dxfattribs={"layer": layer})
        img.dxf.u_pixel = (tr - tl) / w
        img.dxf.v_pixel = (tl - bl) / h
        img.dxf.flags = 1 | 2 | 8  # show, show unaligned, transparency on
        img.dxf.clipping = 0
        self.note_layer(layer, None, None, None)
        self.stats["image"] += 1

    # ---- layers, layout ----------------------------------------------------------------
    def finish_layers(self):
        for name, st in self.layer_stats.items():
            col = st["color"].most_common(1)[0][0] if st["color"] else (0, 0, 0)
            lw = st["lw"].most_common(1)[0][0] if st["lw"] else -3
            if name in self.doc.layers:
                lay = self.doc.layers.get(name)
            else:
                lay = self.doc.layers.add(name)
            lay.rgb = col
            lay.dxf.lineweight = lw
            origs = sorted(o for o in st["orig"] if o)
            desc = LAYER_NOTES.get(name, "")
            if origs and origs != [name]:
                desc = (desc + " | from: " + "; ".join(origs))[:250]
            lay.description = desc
            st["layer_rgb"], st["layer_lw"] = col, lw
        # BYLAYER wherever an entity matches its layer defaults (easy restyling later)
        for space in (self.msp, self.psp):
            for e in space:
                st = self.layer_stats.get(e.dxf.layer)
                col = self.ent_col.get(e.dxf.handle)
                if st is None:
                    continue
                if col is not None and col != st["layer_rgb"]:
                    e.rgb = col
                if e.dxf.hasattr("lineweight") and e.dxf.lineweight == st["layer_lw"]:
                    e.dxf.lineweight = -1
        if "Z-HIDDEN-IN-ORIGINAL" in self.doc.layers:
            self.doc.layers.get("Z-HIDDEN-IN-ORIGINAL").freeze()
        vp = self.doc.layers.add("Z-VIEWPORT") if "Z-VIEWPORT" not in self.doc.layers \
            else self.doc.layers.get("Z-VIEWPORT")
        vp.color = 8
        vp.dxf.plot = 0
        vp.description = LAYER_NOTES["Z-VIEWPORT"]

    def make_layout(self):
        W, H = self.page.rect.width * PT_TO_MM, self.page.rect.height * PT_TO_MM
        self.psp.page_setup(size=(round(W, 2), round(H, 2)), margins=(0, 0, 0, 0), units="mm",
                            offset=(0, 0), rotation=0, scale=1,
                            name="ISO_full_bleed_A3_(297.00_x_420.00_MM)",
                            device="DWG To PDF.pc3")
        r = pymupdf.Rect(self.model_bbox) + (-2, -2, 2, 2)
        c_page = ((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        c_paper = self.Xp(c_page)
        c_model = self.Xm(c_page)
        w_mm, h_mm = r.width * PT_TO_MM, r.height * PT_TO_MM
        view_h = r.height / self.cal["k"]  # model inches
        vport = self.psp.add_viewport(center=c_paper, size=(w_mm, h_mm),
                                      view_center_point=c_model, view_height=view_h,
                                      dxfattribs={"layer": "Z-VIEWPORT"})
        vport.dxf.flags = vport.dxf.flags | 16384  # lock display
        # move viewport to the bottom of the paper-space draw order
        self.psp.set_redraw_order([(vport.dxf.handle, "0")] +
                                  [(e.dxf.handle, format(i + 1, "X")) for i, e in
                                   enumerate(self.psp) if e is not vport])
        self.vport_scale = f"1:{(1 / (self.cal['k'] * PT_TO_MM / 25.4)):.2f}"

    # ---- main ----------------------------------------------------------------------------
    def build(self):
        items = self.collect()
        n_img = 0
        for seq, kind, obj in items:
            if kind == "path":
                self.emit_path(obj)
            elif kind == "text":
                self.emit_text(obj)
            else:
                n_img += 1
                self.emit_image(obj, n_img)
        self.finish_layers()
        self.make_layout()
        self.doc.set_raster_variables(frame=0, quality=1, units="inch")
        from ezdxf import zoom
        zoom.extents(self.msp)
        self.doc.set_modelspace_vport(height=PLOT_H_IN * 1.25,
                                      center=(PLOT_W_IN / 2, PLOT_H_IN / 2))
        out = self.out_dir / f"{self.name}.dxf"
        self.doc.saveas(out)
        return out


def main():
    pdf_path, out_dir = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    only = set(int(a) for a in sys.argv[3:]) if len(sys.argv) > 3 else None
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf = pymupdf.open(pdf_path)
    report = {}
    for page_no, name, title in SHEETS:
        if only is not None and page_no not in only:
            continue
        sb = SheetBuilder(pdf, page_no, name, title, out_dir)
        out = sb.build()
        cal = sb.cal
        print(f"{name}: {dict(sb.stats)}  k={cal['k']:.5f} pt/in "
              f"(x {cal['kx']:.5f}, y {cal['ky']:.5f})  layout scale {sb.vport_scale}")
        report[name] = {"page": page_no + 1, "title": title, "file": out.name,
                        "pt_per_inch": cal["k"], "kx": cal["kx"], "ky": cal["ky"],
                        "layout_scale": sb.vport_scale, "entities": dict(sb.stats),
                        "layers": {k: v["count"] for k, v in sorted(sb.layer_stats.items())}}
    (out_dir / "tools" / "conversion_report.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
