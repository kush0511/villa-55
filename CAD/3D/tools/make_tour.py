"""
Build the 360-degree walkthrough data from tour/tour.json + source/house.json, and write the local
walkthrough page tour/index.html (open it with open_tour.bat / open_tour.command).

    python3 tools/make_tour.py

Plain Python 3 (standard library only), so it runs anywhere, including GitHub Actions.
The same data feeds the website (tools/build_site.py imports tour_data() from here); the viewer
itself lives in tour/lib/villa-tour.js + villa-tour.css and is shared by both.

Links:
- walk: every other viewpoint on the same floor that you can see from here (walls and windows with a
  sill block the view, doors, glass and full-height openings do not), nearest first; a farther point
  almost straight behind a nearer one is dropped to keep the view uncluttered.
- stair: the viewpoint nearest the stair on each floor links to the one nearest the stair on the
  floor above and below.

Pano convention (set in tools/blender/scene_setup.py): the image centre looks north (+y), so a
pannellum yaw equals the compass bearing from +y, clockwise (east = 90). An optional "heading" on a
tour point (same convention, degrees) is the initial view direction.
"""
import heapq
import json
import math
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent

LEVEL_NAMES = {"ground": "Ground floor", "first": "First floor", "second": "Second floor",
               "terrace": "Terrace", "roof": "Terrace"}
LEVEL_SHORT = {"ground": "Ground", "first": "First", "second": "Second", "terrace": "Terrace",
               "roof": "Terrace"}
EYE = 1.55                # camera height above the floor used by render.py
MAX_WALK = 14.0           # m
MIN_WALK = 0.6            # m
DECLUTTER_DEG = 11.0      # a farther point within this angle of a nearer linked one is dropped
MAX_LINKS = 10


# ----------------------------------------------------------------------------- geometry (stdlib)

def _rect(r, grow=0.0):
    x0, y0, x1, y1 = r
    return (min(x0, x1) - grow, min(y0, y1) - grow, max(x0, x1) + grow, max(y0, y1) + grow)


def _inside(r, x, y):
    return r[0] < x < r[2] and r[1] < y < r[3]


def _clip(a, b, r):
    """Parameter interval [t0, t1] of segment a->b inside rectangle r, or None (Liang-Barsky)."""
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - r[0]), (dx, r[2] - a[0]), (-dy, a[1] - r[1]), (dy, r[3] - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return None
        else:
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 > t1:
                return None
    return (t0, t1) if t1 - t0 > 1e-9 else None


def point_in_poly(x, y, poly):
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


class Floor:
    """One level: walls as axis-aligned rectangles, the openings you can see / walk through, and a
    coarse walking grid for routing between viewpoints."""

    CELL = 0.1        # walking grid, m
    CLEARANCE = 0.12  # keep walking routes this far from walls

    def __init__(self, lv):
        # erode walls by 2 cm (as the old shapely version did) so grazing a corner doesn't block
        self.walls = [_rect(w, -0.02) for w in lv.get("walls", [])]
        see = [o for o in lv.get("openings", [])
               if o["kind"] in ("door", "main_door", "glass") or not o.get("sill")]
        self.gaps = [_rect(o["rect"], 0.05) for o in see]
        # for walking: openings stretched across the wall thickness plus the clearance
        self.ways = []
        for o in see:
            x0, y0, x1, y1 = _rect(o["rect"])
            e = self.CLEARANCE + 0.1
            self.ways.append((x0, y0 - e, x1, y1 + e) if x1 - x0 >= y1 - y0 else (x0 - e, y0, x1 + e, y1))
        self.outline = [p for p in lv.get("floor_outline", []) if len(p) >= 3]
        self._grid = None

    def visible(self, a, b):
        """Line of sight: no wall between a and b except where an opening you can see through is."""
        for w in self.walls:
            iv = _clip(a, b, w)
            if iv is None:
                continue
            spans = sorted(g for g in (_clip(a, b, g) for g in self.gaps) if g)
            t = iv[0]
            for g0, g1 in spans:
                if g0 > t + 1e-6:
                    break
                t = max(t, g1)
            if t < iv[1] - 1e-6:
                seg = math.dist(a, b) * (iv[1] - t)
                if seg > 0.005:
                    return False
        return True

    # walking grid -----------------------------------------------------------------------------
    def grid(self):
        if self._grid is None:
            xs = [x for p in self.outline for x, _ in p] or [0, 1]
            ys = [y for p in self.outline for _, y in p] or [0, 1]
            x0, y0 = min(xs) - 0.5, min(ys) - 0.5
            nx = int((max(xs) + 0.5 - x0) / self.CELL) + 1
            ny = int((max(ys) + 0.5 - y0) / self.CELL) + 1
            walls = [_rect(w, self.CLEARANCE) for w in self.walls]
            free = bytearray(nx * ny)
            for j in range(ny):
                y = y0 + (j + 0.5) * self.CELL
                for i in range(nx):
                    x = x0 + (i + 0.5) * self.CELL
                    if self.outline and not any(point_in_poly(x, y, p) for p in self.outline):
                        continue
                    if any(_inside(w, x, y) for w in walls) and not any(_inside(g, x, y) for g in self.ways):
                        continue
                    free[j * nx + i] = 1
            self._grid = (x0, y0, nx, ny, free)
        return self._grid

    def cell_of(self, pt):
        """Nearest free cell to a point (viewpoints can sit a little outside the walking area)."""
        x0, y0, nx, ny, free = self.grid()
        ci, cj = int((pt[0] - x0) / self.CELL), int((pt[1] - y0) / self.CELL)
        best = None
        for r in range(0, 12):
            for j in range(cj - r, cj + r + 1):
                for i in range(ci - r, ci + r + 1):
                    if 0 <= i < nx and 0 <= j < ny and free[j * nx + i]:
                        d = (i - ci) ** 2 + (j - cj) ** 2
                        if best is None or d < best[0]:
                            best = (d, j * nx + i)
            if best:
                return best[1]
        return None

    def centre(self, c):
        x0, y0, nx, _, _ = self.grid()
        return (x0 + (c % nx + 0.5) * self.CELL, y0 + (c // nx + 0.5) * self.CELL)

    def routes_from(self, pt):
        """Dijkstra over the walking grid: (distance, parent) arrays from pt's cell."""
        x0, y0, nx, ny, free = self.grid()
        src = self.cell_of(pt)
        dist = [math.inf] * (nx * ny)
        parent = [-1] * (nx * ny)
        if src is None:
            return dist, parent
        dist[src] = 0.0
        heap = [(0.0, src)]
        steps = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                 (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
        lim = MAX_WALK * 1.5 / self.CELL
        while heap:
            d, c = heapq.heappop(heap)
            if d > dist[c] or d > lim:
                continue
            i, j = c % nx, c // nx
            for di, dj, w in steps:
                ii, jj = i + di, j + dj
                if not (0 <= ii < nx and 0 <= jj < ny):
                    continue
                n = jj * nx + ii
                if not free[n] or (di and dj and not (free[j * nx + ii] and free[jj * nx + i])):
                    continue
                if d + w < dist[n]:
                    dist[n] = d + w
                    parent[n] = c
                    heapq.heappush(heap, (d + w, n))
        return dist, parent


def polygon_area(poly):
    s = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        s += x0 * y1 - x1 * y0
    return abs(s) / 2


def _f(v):
    return f"{v:.3f}".rstrip("0").rstrip(".") if v else "0"


def rects_path(rects, depth):
    """SVG path for rectangles, y flipped so north is up (svg y = depth - y)."""
    out = []
    for r in rects:
        x0, y0, x1, y1 = _rect(r)
        out.append(f"M{_f(x0)} {_f(depth - y1)}H{_f(x1)}V{_f(depth - y0)}H{_f(x0)}Z")
    return "".join(out)


def poly_path(polys, depth):
    out = []
    for p in polys:
        if len(p) < 3:
            continue
        out.append("M" + "L".join(f"{_f(x)} {_f(depth - y)}" for x, y in p) + "Z")
    return "".join(out)


# ----------------------------------------------------------------------------- data

def level_order(house, pts):
    """Level keys sorted bottom to top: house.json levels by floor_z, then any extra level that
    only the tour uses (e.g. "terrace"), placed by the height of its viewpoints."""
    z = {k: lv["floor_z"] for k, lv in house["levels"].items()}
    for p in pts:
        if p["level"] not in z:
            z[p["level"]] = p["z"] - EYE
    return sorted(z, key=lambda k: z[k]), z


def bearing(a, b):
    dx, dy = b["x"] - a["x"], b["y"] - a["y"]
    yaw = math.degrees(math.atan2(dx, dy))
    # aim at the floor below the other viewpoint (its camera height above our floor)
    dz = (b["z"] - EYE) - a["z"]
    pitch = math.degrees(math.atan2(dz, max(0.5, math.hypot(dx, dy))))
    return yaw, max(-45.0, pitch)


def _angle_diff(a, b):
    return abs((a - b + 180) % 360 - 180)


def stair_centre(house):
    treads = house.get("stair", {}).get("treads") or []
    xs = [p[0] for t in treads for p in t]
    ys = [p[1] for t in treads for p in t]
    if not xs:
        w, d = house["plot"]["width"], house["plot"]["depth"]
        return w / 2, d / 2
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def level_geometry(house, key, order, z):
    """Minimap/plan geometry for one level, as SVG path strings (north up, metres)."""
    W, D = house["plot"]["width"], house["plot"]["depth"]
    lv = house["levels"].get(key)
    g = {"key": key, "name": LEVEL_NAMES.get(key, key.title()), "short": LEVEL_SHORT.get(key, key.title()),
         "z": round(z[key], 3), "plan": None, "outline": "", "walls": "", "doors": "", "windows": "",
         "stair": "", "rooms": []}
    if lv is None:
        # a level without drawings (e.g. the roof terrace): show the floor below as a faint outline
        below = [k for k in order if k in house["levels"] and z[k] < z[key]]
        if below:
            g["outline"] = poly_path(house["levels"][below[-1]].get("floor_outline", []), D)
            g["ghost"] = True
        return g
    g["name"] = LEVEL_NAMES.get(key, lv.get("name", key))
    g["plan"] = lv.get("plan_image")
    g["outline"] = poly_path(lv.get("floor_outline", []), D)
    g["walls"] = rects_path(lv.get("walls", []), D)
    g["doors"] = rects_path([o["rect"] for o in lv.get("openings", [])
                             if o["kind"] in ("door", "main_door")], D)
    g["windows"] = rects_path([o["rect"] for o in lv.get("openings", [])
                               if o["kind"] in ("window", "glass")], D)
    st = house.get("stair", {})
    if key in (st.get("from_levels") or []) or (order.index(key) > 0 and order[order.index(key) - 1] in (st.get("from_levels") or [])):
        g["stair"] = poly_path(st.get("treads", []), D)
    g["rooms"] = [{"name": r["name"], "x": round(r["at"][0], 3), "y": round(r["at"][1], 3)}
                  for r in lv.get("rooms", [])]
    g["area_m2"] = round(sum(polygon_area(p) for p in lv.get("floor_outline", [])), 1)
    return g


def walk_paths(fl, here):
    """Walking routes between the viewpoints of one floor.
    Returns {(a_id, b_id): (length m, waypoint or None)}: the waypoint is the farthest point along
    the route that you can still see from a (where the hotspot goes); None if b itself is in sight."""
    out = {}
    pos = {p["id"]: (p["x"], p["y"]) for p in here}
    for a in here:
        pa = pos[a["id"]]
        if fl is not None:
            dist, parent = fl.routes_from(pa)
        for b in here:
            if a is b:
                continue
            pb = pos[b["id"]]
            if fl is None:  # no drawings for this level: everything is in plain sight
                out[a["id"], b["id"]] = (math.dist(pa, pb), None)
                continue
            if fl.visible(pa, pb):
                out[a["id"], b["id"]] = (math.dist(pa, pb), None)
                continue
            cb = fl.cell_of(pb)
            if cb is None or dist[cb] == math.inf:
                continue
            path = []
            c = cb
            while c != -1:
                path.append(c)
                c = parent[c]
            path.reverse()  # a .. b
            way = None
            for c in path[1:]:
                q = fl.centre(c)
                if not fl.visible(pa, q):
                    break
                way = q
            if way is None or math.dist(pa, way) < 0.3:
                continue
            out[a["id"], b["id"]] = (dist[cb] * fl.CELL + math.dist(pa, fl.centre(path[0])), way)
    return out


MAIN_ROOM = re.compile(r"suite|bed ?room|study|lounge|living|dining|kitchen|guest", re.I)


def pretty(name):
    return re.sub(r"\s*/\s*", " / ", name).strip()


def _norm(n):
    return re.sub(r"[^a-z0-9]", "", n.lower())


def house_rooms(house, level):
    """Rooms of a level as [(group key, display name, room)]. Rooms that share a name on one floor
    (two "Walk In Closet"s) are told apart by the nearest main room: "Walk In Closet · Suite-01"."""
    rooms = house["levels"].get(level, {}).get("rooms", [])
    names = [_norm(r["name"]) for r in rooms]
    main = [r for r in rooms if MAIN_ROOM.search(r["name"]) and names.count(_norm(r["name"])) == 1]
    out = []
    for i, r in enumerate(rooms):
        n = _norm(r["name"])
        same = [j for j, m in enumerate(names) if m == n]
        if len(same) < 2:
            out.append((f"{level}|{n}", pretty(r["name"]), r))
            continue
        k = same.index(i)
        qual = min(main, key=lambda m: math.dist(m["at"], r["at"]))["name"] if main else str(k + 1)
        out.append((f"{level}|{n}|{k}", f"{pretty(r['name'])} · {pretty(qual)}", r))
    return out


def room_labels(house, pts):
    """{point id: (group key, display name)}, matching each viewpoint to its room in house.json."""
    out = {}
    for p in pts:
        cands = [g for g in house_rooms(house, p["level"]) if _norm(g[2]["name"]) == _norm(p["room"])]
        if not cands:
            out[p["id"]] = (f"{p['level']}|{_norm(p['room'])}", pretty(p["room"]))
            continue
        g = min(cands, key=lambda g: math.dist(g[2]["at"], (p["x"], p["y"])))
        out[p["id"]] = (g[0], g[1])
    return out


def tour_data(root=ROOT, pano_url=None):
    """Everything the viewer needs. pano_url(id) -> dict of urls (pano, preview, mid, thumb)."""
    house = json.loads((root / "source" / "house.json").read_text(encoding="utf-8"))
    pts = json.loads((root / "tour" / "tour.json").read_text(encoding="utf-8"))
    W, D = house["plot"]["width"], house["plot"]["depth"]
    order, z = level_order(house, pts)
    floors = {k: Floor(house["levels"][k]) for k in order if k in house["levels"]}
    used = [k for k in order if any(p["level"] == k for p in pts)]

    names = room_labels(house, pts)
    links = {p["id"]: [] for p in pts}
    paths = {k: walk_paths(floors.get(k), [p for p in pts if p["level"] == k]) for k in used}
    for a in pts:
        cand = []
        for b in pts:
            if b is a or b["level"] != a["level"]:
                continue
            d = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
            if d < MIN_WALK:
                continue
            route = paths[a["level"]].get((a["id"], b["id"]))
            if route and route[0] <= MAX_WALK:
                cand.append((route[0], b, route[1]))
        cand.sort(key=lambda t: t[0])
        kept = []
        for d, b, via in cand:
            if via is None:
                yaw, pitch = bearing(a, b)
            else:  # marker on the floor where the route turns out of sight
                yaw, _ = bearing(a, {"x": via[0], "y": via[1], "z": a["z"]})
                pitch = max(-45.0, math.degrees(math.atan2(-EYE, math.dist((a["x"], a["y"]), via) + 0.3)))
            if any(_angle_diff(yaw, k["yaw"]) < DECLUTTER_DEG for k in kept):
                continue
            link = {"to": b["id"], "kind": "walk", "yaw": round(yaw, 2), "pitch": round(pitch, 2),
                    "d": round(d, 2), "label": names[b["id"]][1]}
            if via is not None:
                link["via"] = "door"
            kept.append(link)
            if len(kept) >= MAX_LINKS:
                break
        links[a["id"]] = kept

    # stairs: nearest viewpoint to the stair on each floor <-> the same on the floors above/below
    sx, sy = stair_centre(house)
    near = {}
    for k in used:
        here = [p for p in pts if p["level"] == k]
        near[k] = min(here, key=lambda p: math.hypot(p["x"] - sx, p["y"] - sy))
    for i, k in enumerate(used):
        a = near[k]
        for j, word in ((i + 1, "Up to"), (i - 1, "Down to")):
            if not 0 <= j < len(used):
                continue
            t = near[used[j]]
            yaw = math.degrees(math.atan2(sx - a["x"], sy - a["y"]))
            if math.hypot(sx - a["x"], sy - a["y"]) < 0.4:
                yaw = 0.0 if j > i else 180.0
            links[a["id"]].append({"to": t["id"], "kind": "up" if j > i else "down",
                                   "yaw": round(yaw + (6 if j > i else -6), 2),
                                   "pitch": 14.0 if j > i else -24.0, "d": 0,
                                   "label": f"{word} {LEVEL_NAMES.get(used[j], used[j])}"})

    points = []
    for p in pts:
        q = {"id": p["id"], "room": names[p["id"]][1], "group": names[p["id"]][0], "level": p["level"],
             "x": round(p["x"], 3),
             "y": round(p["y"], 3), "z": round(p["z"], 3), "links": links[p["id"]]}
        if p.get("heading") is not None:
            q["heading"] = float(p["heading"])
        q.update(pano_url(p["id"]) if pano_url else {"pano": f"panos/{p['id']}.jpg"})
        points.append(q)

    first = next((p["id"] for p in pts if p["level"] == used[0] and "foyer" in p["id"]), None) \
        or next((p["id"] for p in pts if "foyer" in p["id"]), pts[0]["id"])
    return {
        "title": "Villa 55",
        "plot": {"w": W, "d": D},
        "levels": [level_geometry(house, k, order, z) for k in used],
        "points": points,
        "first": first,
    }


def check(data):
    """Warnings for viewpoints you cannot walk to (the room list and map still reach them)."""
    pts = {p["id"]: p for p in data["points"]}
    seen, todo = {data["first"]}, [data["first"]]
    while todo:
        for l in pts[todo.pop()]["links"]:
            if l["to"] not in seen:
                seen.add(l["to"])
                todo.append(l["to"])
    lost = [i for i in pts if i not in seen]
    if lost:
        print(f"note: no walking route from {data['first']} to: {', '.join(lost)}")
    return lost


def main():
    data = tour_data()
    check(data)
    html = (ROOT / "tools" / "tour_template.html").read_text(encoding="utf-8")
    html = html.replace("/*TOUR*/", json.dumps(data, separators=(",", ":")))
    (ROOT / "tour" / "index.html").write_text(html, encoding="utf-8")
    n = sum(len(p["links"]) for p in data["points"])
    print(f"tour/index.html: {len(data['points'])} viewpoints, {n} links")


if __name__ == "__main__":
    main()
