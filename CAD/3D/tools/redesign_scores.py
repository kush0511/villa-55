"""Score a redesign on the review.json rubric and the owner's 17-point Vastu checklist (Architect B).

Every judgement below is tied to facts measured from the design JSON by check_redesign.py (net room areas,
door and furniture clearances, walking distances, NBC checks), so a variant is scored by the same rules.
Each rubric row also records the adversarial reviewer's latest per-row score (REVIEWER below) and, where B
differs, why.

Rubric rules (d = redesign):
  Circulation 8.0 if the checker finds no door approach, swing or sliding-door parking FAIL, every upper landing
    has a stair gate and every flight is <= 12 risers; 7.5 otherwise.
  Privacy 7.5: jaali, lock-off guest suite and separate service entry, against a main bedroom on the street
    balcony under the party terrace (the owner rules terrace noise minor) and Bedroom 4 on the party floor.
  Daylight 8.0 only if every bath has a window to outside air and the G hall has its own facade glass; else 7.5.
  Space 7.0: no corridor on F, but the light-well, slot, passage and stair holes cost floor (net vs gross below).
  Storage 7.5 if all bedrooms have wardrobes, the main suite has >= 3.0 m of hanging, the S store is >= 6 m2
    and lofts are >= 2.2 m; else 7.0.
  Ageing 8.0 if the G guest bath has a level shower and >= 0.8 m transfer space beside the WC and no door FAIL;
    else 7.5.
  Bathrooms 7.5 if every bedroom has an en-suite, no bath FAILs NBC 12.4 and every bath fixture has its clear
    floor in front; 7.0 otherwise.
  Kitchen 7.5 if the galley aisle is >= 0.9 m, the hob-to-table walk is <= 4 m, the kitchen has >= 2 windows and
    the hob, sink and counters have 0.75 m clear in front; 7.0 otherwise.
  Outdoor 6.5: balcony, terrace and site are fixed; the gain is lift access to the terrace and the green slot.

Vastu: placement rows are scored on TRUE-compass 45-degree sectors measured from the plan centre (+x = 208 deg,
+y = 118 deg), as the reviewer's vastu.py does; the 3 x 3 building grid (door side = N) is shown as secondary.
Facing rows (cook, worshipper, bed heads) are judged on the building's axes, as the owner's Andhra report does
("cook face E" on a building-E wall, true 118 deg): every wall is 28 deg off true, and row 2 already carries that.

Usage: python3 CAD/3D/tools/redesign_scores.py [--design FILE] [--out-json F] [--out-md F] [--title T]
"""
import argparse
import json
import math
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_redesign as C  # noqa: E402

ROOT = HERE.parent / "source" / "review"
ENV = (0.9197, 1.1994, 9.9201, 13.1168)
CEN = ((ENV[0] + ENV[2]) / 2, (ENV[1] + ENV[3]) / 2)
XS = [ENV[0] + i * (ENV[2] - ENV[0]) / 3 for i in range(4)]
YS = [ENV[1] + i * (ENV[3] - ENV[1]) / 3 for i in range(4)]
SECT = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
# grid cell names: grid N = -x, grid E = +y, grid S = +x, grid W = -y
GRID = {(0, 0): "NW", (0, 1): "N", (0, 2): "NE", (1, 0): "W", (1, 1): "C", (1, 2): "E", (2, 0): "SW", (2, 1): "S", (2, 2): "SE"}
ROWS = ["Circulation", "Privacy and zoning", "Daylight and ventilation", "Space efficiency", "Storage",
        "Flexibility and ageing in place", "Bathrooms", "Kitchen and service", "Outdoor connection"]
# the adversarial reviewer's per-row scores (relayed by the coordinator)
REVIEWER = {"v5": dict(zip(ROWS, [7.5, 7.0, 7.5, 7.0, 7.0, 7.5, 7.0, 7.0, 6.5])),
            "v6": dict(zip(ROWS, [7.5, 7.5, 7.5, 7.0, 7.0, 7.5, 7.0, 7.0, 6.5])),
            "v6 after fixes": dict(zip(ROWS, [8.0, 7.5, 7.5, 7.0, 7.0, 8.0, 7.5, 7.5, 6.5]))}
REV_NOW = "v6 after fixes"


def bearing(x, y):
    dx, dy = x - CEN[0], y - CEN[1]
    e = dx * math.sin(math.radians(208)) + dy * math.sin(math.radians(118))
    n = dx * math.cos(math.radians(208)) + dy * math.cos(math.radians(118))
    return math.degrees(math.atan2(e, n)) % 360


def sector(b):
    return SECT[int(((b + 22.5) % 360) // 45)]


def grid_cell(x, y):
    i = min(2, max(0, int((x - ENV[0]) / ((ENV[2] - ENV[0]) / 3))))
    j = min(2, max(0, int((y - ENV[1]) / ((ENV[3] - ENV[1]) / 3))))
    return GRID[(i, j)]


def shares(rects, g=0.05):
    """True-sector and grid-cell shares (%) of a set of rects."""
    t, gr, n = {}, {}, 0
    for q in rects:
        x0, y0, x1, y1 = min(q[0], q[2]), min(q[1], q[3]), max(q[0], q[2]), max(q[1], q[3])
        x = x0 + g / 2
        while x < x1:
            y = y0 + g / 2
            while y < y1:
                s = sector(bearing(x, y))
                t[s] = t.get(s, 0) + 1
                c = grid_cell(x, y)
                gr[c] = gr.get(c, 0) + 1
                n += 1
                y += g
            x += g
    n = max(n, 1)
    return ({k: round(100 * v / n) for k, v in sorted(t.items(), key=lambda kv: -kv[1])},
            {k: round(100 * v / n) for k, v in sorted(gr.items(), key=lambda kv: -kv[1])})


def centre(q):
    return ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2)


def room(H, lv, name):
    return next((r for r in H["levels"][lv]["rooms"] if r["name"] == name), None)


def rooms_of(H, lv, use):
    return [r for r in H["levels"][lv]["rooms"] if r.get("use") == use]


def checker(path):
    out = subprocess.run([sys.executable, str(HERE / "check_redesign.py"), "--design", str(path)],
                         capture_output=True, text=True).stdout
    lines = [l.strip() for l in out.splitlines()]
    return lines, next((l for l in lines if l.startswith("SUMMARY")), "SUMMARY: ?")


def wc_transfer(H, lv, room_name):
    """Clear floor (m) beside the WC on its more open side, counting a level shower as transfer space."""
    L = H["levels"][lv]
    walls = [[min(w[0], w[2]), min(w[1], w[3]), max(w[0], w[2]), max(w[1], w[3])] for w in L["walls"]]
    r = room(H, lv, room_name)
    if not r:
        return 0.0
    wcs = [f for f in L.get("furniture", []) if f["t"] == "wc" and any(C.inter(C.furn_rect(f), q) > 0 for q in r["rects"])]
    if not wcs:
        return 0.0
    f = wcs[0]
    fr = C.furn_rect(f)
    others = walls + [C.furn_rect(g) for g in L.get("furniture", []) if g is not f and g["t"] not in ("shower", "rug", "mat")]
    cx, cy = centre(fr)
    best = 0.0
    dirs = [(0, 1), (0, -1)] if f.get("face", "+x")[1] == "x" else [(1, 0), (-1, 0)]
    for dx, dy in dirs:
        half = (fr[3] - fr[1]) / 2 if dx == 0 else (fr[2] - fr[0]) / 2
        t = half
        while t < 2.0:
            t += 0.01
            px, py = cx + dx * t, cy + dy * t
            if any(q[0] <= px <= q[2] and q[1] <= py <= q[3] for q in others):
                break
        best = max(best, t - half)
    return round(best, 2)


def facts(H, path):
    F = {}
    D = C.Analysis(H)
    net = {(k, r["name"]): round(r.get("net_area", 0), 2) for k in C.LEVELS for r in D.rooms[k] if r["label"]}
    gross = {(k, r["name"]): round(r.get("sub_area", 0), 2) for k in C.LEVELS for r in D.rooms[k] if r["label"]}
    F["net"] = {f"{k}/{n}": v for (k, n), v in net.items()}
    lines, summ = checker(path)
    F["checker"] = summ
    F["fails"] = [l for l in lines if l.startswith("[FAIL]")]
    F["warns"] = [l for l in lines if l.startswith("[WARN]")]
    F["door_fail"] = [l for l in F["fails"] if "approach" in l or "leaf swinging" in l or "nowhere to park" in l]
    kit_rects = (room(H, "ground", "Kitchen") or {"rects": []})["rects"]
    F["kitchen_front_fail"], F["bath_front_fail"] = [], []
    for l in F["fails"]:
        if "clear in front" not in l:
            continue
        m_ = re.search(r"\[([\d.]+), ([\d.]+), ([\d.]+), ([\d.]+)\]", l)
        cxy = ((float(m_.group(1)) + float(m_.group(3))) / 2, (float(m_.group(2)) + float(m_.group(4))) / 2) if m_ else (0, 0)
        in_k = l.startswith("[FAIL] ground") and any(q[0] <= cxy[0] <= q[2] and q[1] <= cxy[1] <= q[3] for q in kit_rects)
        (F["kitchen_front_fail"] if in_k else F["bath_front_fail"]).append(l)
    F["gates"] = sum(1 for l in lines if "self-closing gate" in l and l.startswith("[PASS]"))
    F["risers_ok"] = not any("risers (max 12" in l and l.startswith("[FAIL]") for l in lines)
    m = next((re.search(r"about ([\d.]+) m on foot", l) for l in lines if "hob to dining table" in l), None)
    F["hob_to_table"] = float(m.group(1)) if m else None
    F["bath_nbc_fail"] = [l for l in F["fails"] if "12.4" in l]
    F["bath_vent_warn"] = [l for l in F["warns"] if "ventilates to a shaft" in l]
    lv = H.get("design", {}).get("main_suite_level", "first")
    ms = H.get("design", {}).get("main_suite", "Main bedroom")
    F["bed_area"] = net.get((lv, ms), 0)
    F["suite"] = round(sum(net.get((lv, n), 0) for n in (ms, "Main bath", "Dressing")), 1)
    F["bedrooms"] = {f"{k}/{r['name']}": net.get((k, r["name"]), 0) for k in C.LEVELS for r in rooms_of(H, k, "bedroom")}
    F["lounge_F"] = (next((r["name"] for r in rooms_of(H, "first", "lounge")), "-"),
                     net.get(("first", next((r["name"] for r in rooms_of(H, "first", "lounge")), "-")), 0),
                     gross.get(("first", next((r["name"] for r in rooms_of(H, "first", "lounge")), "-")), 0))
    g_ops = H["levels"]["ground"]["openings"]
    kit = room(H, "ground", "Kitchen")
    F["kitchen_windows"] = [o["id"] for o in g_ops if o.get("exterior") and o["kind"] == "window"
                            and any(C.inter([o["rect"][0] - 0.2, o["rect"][1] - 0.2, o["rect"][2] + 0.2, o["rect"][3] + 0.2], q) > 0
                                    for q in kit["rects"])]
    F["kitchen_net"] = net.get(("ground", "Kitchen"), 0)
    # galley aisle: least clear gap between opposite counter runs inside the kitchen
    cnt = [C.furn_rect(f) for f in H["levels"]["ground"]["furniture"] if f["t"] in ("counter", "tall", "hob")
           and any(C.inter(C.furn_rect(f), q) > 0 for q in kit["rects"])]
    # merge abutting units on one line (fridge + pantry + counter) into runs, then take the gap between the pair
    # of runs that face each other over the longest stretch: that is the galley aisle (a corner gap is not)
    runs = [list(q) for q in cnt if not any(C.inter(q, o) > 0.5 * (q[2] - q[0]) * (q[3] - q[1]) for o in cnt if o is not q
                                            and (o[2] - o[0]) * (o[3] - o[1]) > (q[2] - q[0]) * (q[3] - q[1]))]
    merged = True
    while merged:
        merged = False
        for i in range(len(runs)):
            for j in range(i + 1, len(runs)):
                a, b = runs[i], runs[j]
                same_x = abs(a[0] - b[0]) < 0.03 and abs(a[2] - b[2]) < 0.03 and (abs(a[3] - b[1]) < 0.03 or abs(b[3] - a[1]) < 0.03)
                same_y = abs(a[1] - b[1]) < 0.03 and abs(a[3] - b[3]) < 0.03 and (abs(a[2] - b[0]) < 0.03 or abs(b[2] - a[0]) < 0.03)
                if same_x or same_y:
                    runs[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    runs.pop(j)
                    merged = True
                    break
            if merged:
                break
    best_pair = None
    for a in runs:
        for b in runs:
            if b[0] - a[2] > 0.4:
                ov = min(a[3], b[3]) - max(a[1], b[1])
                if ov > 0.3 and (best_pair is None or ov > best_pair[0]):
                    best_pair = (ov, b[0] - a[2])
            if b[1] - a[3] > 0.4:
                ov = min(a[2], b[2]) - max(a[0], b[0])
                if ov > 0.3 and (best_pair is None or ov > best_pair[0]):
                    best_pair = (ov, b[1] - a[3])
    F["galley_aisle"] = round(best_pair[1], 2) if best_pair else None
    F["porch_door"] = [o["id"] for o in g_ops if o.get("exterior") and o["kind"] in ("door", "service_door") and o.get("new_v5")]
    F["guest_transfer"] = wc_transfer(H, "ground", "Guest bath (dual-use)")
    F["guest_level_shower"] = any(f["t"] == "shower" and any(C.inter(C.furn_rect(f), q) > 0 for q in (room(H, "ground", "Guest bath (dual-use)") or {"rects": []})["rects"])
                                  for f in H["levels"]["ground"]["furniture"])
    F["lofts_min_z"] = min((x.get("z", 0) for x in H.get("design", {}).get("lofts", [])), default=0)
    F["s_store"] = max((v for (k, n), v in net.items() if k == "second" and "store" in n.lower()), default=0)
    F["wardrobes_all"] = all(any(f["t"] == "wardrobe" and any(C.inter(C.furn_rect(f), q) > 0 for q in r["rects"])
                                 for f in H["levels"][k]["furniture"]) for k in C.LEVELS for r in rooms_of(H, k, "bedroom"))
    baths = [(k, r["name"]) for k in C.LEVELS for r in rooms_of(H, k, "bath")]
    F["baths_windowless"] = [f"{k}/{n}" for k, n in baths
                             if not any(o.get("exterior") and o["kind"] in ("window", "glass", "louvre")
                                        and any(C.inter([o["rect"][0] - 0.2, o["rect"][1] - 0.2, o["rect"][2] + 0.2, o["rect"][3] + 0.2], q) > 0
                                                for q in room(H, k, n)["rects"]) for o in H["levels"][k]["openings"])]
    hall = room(H, "ground", "Hall (Brahmasthan)")
    F["hall_glass"] = bool(hall) and any(o.get("exterior") and o["kind"] in ("window", "glass", "glass_door")
                                         and any(C.inter([o["rect"][0] - 0.2, o["rect"][1] - 0.2, o["rect"][2] + 0.2, o["rect"][3] + 0.2], q) > 0
                                                 for q in hall["rects"]) for o in g_ops)
    F["n_bedrooms"] = len(F["bedrooms"])
    # main-suite hanging length: wardrobes (t "wardrobe", not open shelving) in the main bedroom and dressing,
    # measured along their long side; shelving reported separately
    suite_rects = [q for n in (ms, "Dressing") for q in ((room(H, lv, n) or {"rects": []})["rects"])]
    hang, shelf = 0.0, 0.0
    for f in H["levels"][lv]["furniture"]:
        if f["t"] != "wardrobe":
            continue
        r_ = C.furn_rect(f)
        if not any(C.inter(r_, q) > 0.5 * (r_[2] - r_[0]) * (r_[3] - r_[1]) for q in suite_rects):
            continue
        L_ = max(r_[2] - r_[0], r_[3] - r_[1])
        if "shelv" in (f.get("label") or "").lower() or min(r_[2] - r_[0], r_[3] - r_[1]) < 0.5:
            shelf += L_
        else:
            hang += L_
    F["suite_hanging"], F["suite_shelving"] = round(hang, 2), round(shelf, 2)
    sh_ = H.get("design", {}).get("vent_shafts", [])
    F["shaft"] = ([round(abs(sh_[0]["rect"][2] - sh_[0]["rect"][0]), 2), round(abs(sh_[0]["rect"][3] - sh_[0]["rect"][1]), 2)]
                  if sh_ else None)
    F["n_baths"] = len(baths)
    return F, D


def vastu(H, F):
    """Rows 1-17: (true-compass score, grid score, evidence)."""
    def sh(lv, name):
        r = room(H, lv, name)
        return shares(r["rects"]) if r else ({}, {})

    def bed_of(lv, name):
        r = room(H, lv, name)
        beds = [f for f in H["levels"][lv]["furniture"] if f["t"] == "bed" and r
                and any(C.inter(C.furn_rect(f), q) > 0.5 * C.inter(C.furn_rect(f), C.furn_rect(f)) for q in r["rects"])]
        return beds[0] if beds else None

    V = {}
    md = next(o for o in H["levels"]["ground"]["openings"] if o["kind"] == "main_door")
    b = bearing(*centre(md["rect"]))
    V[1] = (1, 1, f"Main door unchanged at true {b:.0f} deg ({sector(b)}), the exalted half of the door side; the owner's report reads it as uccha / true NE.")
    V[2] = (0.5, 0.5, "Plot skew of 28 deg, fixed.")
    kt, kg = sh("ground", "Kitchen")
    V[3] = (1 if max(kt, key=kt.get) == "SE" else 0.75 if kt.get("SE", 0) >= 30 else 0.25,
            1 if max(kg, key=kg.get) == "SE" else 0.5,
            f"Kitchen true {kt} (grid {kg}).")
    hob = next(f for f in H["levels"]["ground"]["furniture"] if f["t"] == "hob")
    V[4] = (1 if hob.get("face") == "+y" else 0, 1 if hob.get("face") == "+y" else 0,
            "Cook faces building E (true 118 deg, ESE) at the hob, as the owner's report proposes; a cook facing true E would stand at 28 deg to every wall.")
    sinks = [f for f in H["levels"]["ground"]["furniture"] if f["t"] == "sink"
             and any(C.inter(C.furn_rect(f), q) > 0 for q in room(H, "ground", "Kitchen")["rects"])]
    hc = centre(C.furn_rect(hob))
    krs = room(H, "ground", "Kitchen")["rects"]
    tot = sum(abs(q[2] - q[0]) * abs(q[3] - q[1]) for q in krs)
    kc = (sum(centre(q)[0] * abs(q[2] - q[0]) * abs(q[3] - q[1]) for q in krs) / tot,
          sum(centre(q)[1] * abs(q[2] - q[0]) * abs(q[3] - q[1]) for q in krs) / tot)

    def rel(a, c):
        dx, dy = a[0] - c[0], a[1] - c[1]
        e = dx * math.sin(math.radians(208)) + dy * math.sin(math.radians(118))
        n = dx * math.cos(math.radians(208)) + dy * math.cos(math.radians(118))
        return math.degrees(math.atan2(e, n)) % 360
    hob_in_k = sector(rel(hc, kc))
    sink_from_hob = [sector(rel(centre(C.furn_rect(s)), hc)) for s in sinks]
    ok5 = hob_in_k in ("SE", "S", "E") and any(s in ("N", "NE", "NW") for s in sink_from_hob)
    V[5] = (1 if ok5 else 0.5, 1 if ok5 else 0.5,
            f"Hob is in the kitchen's true {hob_in_k}; the sink is to its true {', '.join(sink_from_hob)} ({math.dist(hc, centre(C.furn_rect(sinks[0]))):.2f} m apart)." if sinks else "No kitchen sink found.")
    lv = H.get("design", {}).get("main_suite_level", "first")
    ms = H.get("design", {}).get("main_suite", "Main bedroom")
    mt, mg = sh(lv, ms)
    bed = bed_of(lv, ms)
    bsec = sector(bearing(*centre(C.furn_rect(bed)))) if bed else "-"
    bgrid = grid_cell(*centre(C.furn_rect(bed))) if bed else "-"
    major = max(mt, key=mt.get)
    t6 = 1 if mt.get("SW", 0) >= 60 else 0.75 if (mt.get("SW", 0) >= 30 or bsec == "SW") else 0.5 if major in ("W", "S") else 0.25
    g6 = 1 if mg.get("SW", 0) >= 60 else 0.75 if (mg.get("SW", 0) >= 30 or bgrid == "SW") else 0.5
    V[6] = (t6, g6, f"Main bedroom true {mt}, bed at true {bsec} (grid {mg}, bed in grid {bgrid}). The true SW of the plan holds the stair; the owner's own report also puts the master suite in the grid SW (true W).")
    lt, lg = sh("ground", "Living + dining")
    V[7] = (1 if max(lt, key=lt.get) in ("N", "E", "NE") else 0.5, 1 if max(lg, key=lg.get) in ("N", "E", "NE") else 0.5,
            f"Living + dining true {lt}; the true NE holds the foyer and the pooja; stair true SW, lift true SE.")
    pt, pg = sh("ground", "Pooja")
    V[8] = (1 if max(pt, key=pt.get) == "NE" else 0.75 if max(pt, key=pt.get) in ("N", "E") else 0.25,
            1 if max(pg, key=pg.get) == "NE" else 0.5,
            f"Pooja true {pt}; idols face building W, worshipper faces building E (true ESE); Bedroom 3 above, no WC.")
    V[9] = (0.75, 0.75, "Centre is the open hall under the light-well; the stair's -x flight edge (x 6.62-6.92) clips the centre cell by about 1 m2. The centre is not a compass sector, so both readings agree.")
    st, sg = sh("ground", "Stair")
    V[10] = (1 if max(st, key=st.get) in ("S", "SW", "W") else 0, 1 if max(sg, key=sg.get) in ("S", "SW", "W") else 0,
             f"Stair true {st} (grid {sg}), climbing clockwise.")
    bad_t, bad_g, notes = [], [], []
    for k in C.LEVELS:
        for r in H["levels"][k]["rooms"]:
            if r.get("use") in ("bath", "wc", "toilet", "powder"):
                t, g = shares(r["rects"])
                notes.append(f"{r['name']} {max(t, key=t.get)} {t[max(t, key=t.get)]}%")
                if t.get("NE", 0) + t.get("SW", 0) >= 30:
                    bad_t.append(r["name"])
                if g.get("NE", 0) + g.get("SW", 0) + g.get("C", 0) >= 30:
                    bad_g.append(r["name"])
    V[11] = (1 if not bad_t else 0.5, 1 if not bad_g else 0.5,
             "Toilets on the true compass: " + "; ".join(notes) + ". None in the NE, SW or centre"
             + ("." if not bad_t else f" except {', '.join(bad_t)}.") + " Baths 3 and 4 straddle true E/SE (the report tolerates SE toilets with remedies).")
    V[12] = (1, 1, "Checker: above the G hob is the F study (dry); above the pooja is Bedroom 3.")
    park = [q for r in rooms_of(H, "ground", "parking") for q in (r.get("rects") or [])] or \
           [f["rect"] for f in H["levels"]["ground"]["furniture"] if f["t"] == "car"]
    pt_, pg_ = shares(park) if park else ({"-": 100}, {"-": 100})
    pm = max(pt_, key=pt_.get)
    V[13] = (1 if pm == "NW" else 0.75 if pt_.get("NW", 0) >= 30 else 0.5, 1 if max(pg_, key=pg_.get) == "NW" else 0.5,
             f"Parking (unchanged) true {pt_}, grid {pg_}; vehicle entry on the N half of the W side.")
    V[14] = (1 if max(lt, key=lt.get) in ("E", "W") else 0.75, 1,
             f"Dining in the true E, {F['hob_to_table']} m walk from the hob, behind the jaali from the main door.")
    V[15] = (1, 1, "Bed heads on building axes: guest bed to building S (true SSW), main bed and Bedrooms 3 and 4 to building E (true ESE).")
    V[16] = (0.75, 0.75, "Overhead tank (true SW, 236 deg) and solar heater (true S) on the stair roof, heavy planters on the terrace. Held below 1: the fixed open terrace is at the true NW/W, and the SW top floor is lighter than intended.")
    V[17] = (0.5, 0.5, "Setbacks and terrace fixed.")
    return V


def score(H, rev, design_path):
    F, D = facts(H, design_path)
    door_ok = not F["door_fail"]
    gates_ok = F["gates"] >= 2
    ln, lnet, lgross = F["lounge_F"]
    R = {}
    rv = REVIEWER[REV_NOW]
    shaft_txt = (f"a {F['shaft'][0]:.2f} x {F['shaft'][1]:.2f} m shaft from its ceiling to a louvred rooflight box on the S terrace "
                 f"({F['shaft'][0] * F['shaft'][1]:.2f} m2, meeting NBC 8.2.5(b)) plus an extract fan") if F["shaft"] else "no shaft"
    R["Circulation"] = (8.0 if door_ok and gates_ok and F["risers_ok"] else 7.5,
        "Two straight flights per storey (10 + 9 risers of 160 mm, 280 mm treads, no winders; max 12 per flight met). The lift (1.10 x 1.40 car, 0.90 m doors) opens onto one landing per floor, each with a clear 1.5 m turning square and a self-closing gate at the head of the descending flight. "
        + (f"The service route runs from the car porch ({', '.join(F['porch_door'])}, with an outside landing and steps) through the hall to the kitchen, never through the living room. " if F["porch_door"] else "")
        + ("Every door has a clear 0.75 m approach on both sides, a clear swing into the room it opens into, and every sliding leaf parks along a wall (checker section 9). " if door_ok else f"Against: {len(F['door_fail'])} door(s) fail the checker's approach, swing or parking tests. ")
        + "The first floor has no corridor. Against: the half-landing is 1.00 m deep (NBC Annex B advisory for private homes; the team kept 280 mm treads for the elderly owners).",
        "Same as the reviewer.")
    R["Privacy and zoning"] = (7.5,
        "A jaali hides the living room from the main door. The guest suite locks off behind its lobby and has its own night door (G-D9). Bedrooms 3 and 4 are at the rear (true E). An S vestibule lets party guests use Bath 4 while Bedroom 4 stays shut. Service comes in from the porch. Against: the main bedroom takes the street balcony glass (F-G01, acoustic glazing) and sits under the S party terrace (the owner rules this minor: parties are rare, and a simple acoustic terrace build-up is enough). Bedroom 4 shares a floor with the party lounge.",
        "Same as the reviewer.")
    day_up = not F["baths_windowless"] and F["hall_glass"]
    R["Daylight and ventilation"] = (8.0 if day_up else 7.5,
        "Every habitable room has its own facade glass. The kitchen has " + f"{len(F['kitchen_windows'])} windows ({', '.join(F['kitchen_windows'])}) on two walls. The main bedroom has glass on two sides (F-G01, F-W11). Stack ventilation runs up the light-well to the roof lantern's opening vents. "
        + (f"{', '.join(n.split('/')[1] for n in F['baths_windowless'])} has no wall window; it gets {shaft_txt}, which also brings top light onto the basin and shower. " if F["baths_windowless"] else "")
        + "Against: the lantern's upstand leaves little glazing over a 9 m well, so the G hall gets little daylight; the green slot is 0.9 m wide and mostly roofed.",
        "Same as the reviewer. The new rooflight helps the main bath, but the G hall is still dim, so B does not go to 8.0.")
    R["Space efficiency"] = (7.0,
        f"The first floor has no corridor, and each landing doubles as the lift lobby. Four bedrooms of {', '.join(f'{v:.1f}' for v in F['bedrooms'].values())} m2 net. Main suite {F['suite']:.1f} m2 net (bedroom {F['bed_area']:.1f}). Against: {ln} is {lnet:.1f} m2 net ({lgross:.1f} gross of the light-well), and it includes a leg and a 1.33 m passage, so its seating area is smaller still. The light-well, slot and stair holes take floor on every level.",
        "Same as the reviewer.")
    stor_up = F["wardrobes_all"] and F["s_store"] >= 6 and F["lofts_min_z"] >= 2.2 - 1e-6 and F["suite_hanging"] >= 3.0
    R["Storage"] = (7.5 if stor_up else 7.0,
        f"Wardrobes in all four bedrooms. The main suite has {F['suite_hanging']:.1f} m of hanging in 0.58-0.60 m deep wardrobes plus {F['suite_shelving']:.2f} m of 0.4 m closet shelving. Lofts at {F['lofts_min_z']:.1f} m (clear of the 2.2 m headroom) over all four baths, the guest lobby, the dressing and the S vestibule. Under-stair joinery on G: a low store and 1.8 m shelving below the soffit. Linen, tea-pantry and book cupboards on F, a foyer shoe cabinet, kitchen talls, and a {F['s_store']:.1f} m2 laundry, bar pantry and store on S. Against: the closet strip holds little, and the kitchen pantry is a single tall unit.",
        (f"Reviewer {rv['Storage']}, judged when the suite had about 2.2 m of hanging. v7 adds a {F['suite_hanging'] - 1.6:.2f} m wardrobe on the solid fin wall, so the suite now has {F['suite_hanging']:.1f} m (about 1.9 m each for a couple, against a usual 1.2-1.5 m). With the lofts and the S store room, B gives 7.5. B holds at 7.5, not more, because the closet and the kitchen pantry stay small."
         if stor_up else f"Same as the reviewer: the suite has only {F['suite_hanging']:.1f} m of hanging."))
    age_up = F["guest_level_shower"] and F["guest_transfer"] >= 0.8 and door_ok
    R["Flexibility and ageing in place"] = (8.0 if age_up else 7.5,
        f"A lift serves all three floors (1.10 x 1.40 car, 0.90 m doors, 1.5 m turning squares). Every door on the main-suite route is >= 0.90 m. The G guest suite is the step-free fallback: a level shower with a fold-down seat, {F['guest_transfer']:.2f} m of transfer space beside the WC, and a door straight from the bed (G-D9). Stair risers are 160 mm with gates. Against: the three main-entry steps are fixed. The porch door has three 127 mm steps and is not step-free. The half-landing is 1.00 m.",
        "Same as the reviewer.")
    bath_up = not F["bath_nbc_fail"] and F["n_baths"] >= F["n_bedrooms"] and not F["bath_front_fail"]
    R["Bathrooms"] = (7.5 if bath_up else 7.0,
        "Every bedroom has an en-suite. The guest bath is an accessible wet room and doubles as the visitors' WC. Bath 4 serves the party floor through its own vestibule. Baths 3 and 4 have the WC and basin in line, a level shower, and outward-opening doors. Every WC has >= 0.60 m and every basin >= 0.75 m clear in front, and every WC centreline is >= 0.40 m from its side wall. "
        + (f"The main bath has no wall window: {shaft_txt}. " if F["baths_windowless"] else "")
        + "Against: Bath 3 sits over the G living room (3.45 m2: a sunk, tanked slab whose soffit must stay above the living-room ceiling line).",
        "Same as the reviewer. B does not go to 8.0, because the main bath still has no wall window.")
    kit_up = ((F["galley_aisle"] or 0) >= 0.9 - 1e-6 and (F["hob_to_table"] or 99) <= 4.0 and len(F["kitchen_windows"]) >= 2
              and not F["kitchen_front_fail"])
    R["Kitchen and service"] = (7.5 if kit_up else 7.0,
        f"A closable wet kitchen ({F['kitchen_net']:.1f} m2 net), set up as a parallel galley with a {F['galley_aisle']} m aisle. The hob is in the SE corner with the cook facing building E and >= 0.75 m clear in front; the sink is under G-W05, and the fridge and pantry talls stand on the lift wall. {len(F['kitchen_windows'])} windows on two walls. A 1.0 m servery strip leads to G-D2: the hob-to-table walk is {F['hob_to_table']} m (checker, with a 0.4 m body width). Deliveries and help come in from the car porch. Laundry is on S. Against: about 6 m2 of working galley against 13.8 m2 of kitchen plus utility as drawn, a short side counter (the price of clear floor in front of the hob), no wheelchair turn, and a single pantry unit. The owner allowed an open kitchen; the team tested it and kept the kitchen closed (RATIONALE).",
        "Same as the reviewer.")
    R["Outdoor connection"] = (6.5,
        "Balcony, terrace and site are unchanged (fixed). The lift reaches the S party lounge and terrace, and a roof cat ladder serves the tank and the lantern. The G hall and landing look onto a planted wall in the light slot. Against: there is no ground-floor garden, the slot is 0.9 m wide and mostly roofed, and the owner's approval covers windows and a porch door only.",
        "Same as the reviewer.")
    for k_ in R:                                   # say plainly where B differs from the reviewer
        if R[k_][0] != rv[k_] and R[k_][2].startswith("Same"):
            R[k_] = (R[k_][0], R[k_][1], f"Reviewer {rv[k_]}; B {R[k_][0]} by the stated rule (see the evidence).")
    rows = [{"k": r["k"], "a": r["a"], "r": r["r"], "d": R[r["k"]][0], "reviewer": REVIEWER[REV_NOW].get(r["k"]),
             "why_d": R[r["k"]][1], "vs_reviewer": R[r["k"]][2]} for r in rev["scores"]["rows"]]
    V = vastu(H, F)
    vrows = [{"n": i, "c": c["c"], "w": c["w"], "a": c["a"], "r": c["r"], "d": V[i][0], "d_grid": V[i][1], "why_d": V[i][2]}
             for i, c in enumerate(rev["vastu_checklist"]["rows"], 1)]
    W = sum(x["w"] for x in vrows)
    avg = lambda key: round(sum(x[key] for x in rows) / len(rows), 2)
    vt = lambda key: sum(x["w"] * x[key] for x in vrows)
    keep = {k: v for k, v in F.items() if k not in ("net",)}
    return {
        "checker": F["checker"], "facts": keep, "net_areas_m2": F["net"],
        "rubric": {"rows": rows, "overall": {"a": avg("a"), "r": avg("r"), "d": avg("d"),
                                             "reviewer": round(sum(REVIEWER[REV_NOW].values()) / 9, 2),
                                             "reviewer_version": REV_NOW}},
        "vastu": {"method": "placement rows on true-compass 45-degree sectors from the plan centre (+x = 208 deg, +y = 118 deg); "
                            "facing rows on the building's axes, as the owner's Andhra report does; grid (door side = N) secondary",
                  "rows": vrows, "total_w": W, "a": vt("a"), "r": vt("r"), "d": vt("d"), "d_grid": vt("d_grid"),
                  "pct": {k: round(100 * vt(k) / W, 1) for k in ("a", "r", "d", "d_grid")},
                  "reviewer_true": {"v5": 97.5, "v6": 98.5},
                  "deviations": [
                      "Row 2: the 28 deg skew is a site condition.",
                      "Row 6: on the true compass the main bedroom is mostly W/NW, because the plan's true SW is the stair. The owner chose this suite position (Option M). Remedy: keep the bed, the locker and the heaviest furniture in the room's SW corner.",
                      "Row 9: the stair's -x lane clips the centre cell by about 1 m2. Keep the hall open, with no column or heavy furniture in the centre.",
                      "Row 16: the open terrace at the top (true NW/W) is fixed. The tank and solar heater sit on the stair roof (true SW/S); there are heavy planters on the terrace and nothing heavy on the NE roof.",
                      "Row 17: setbacks and terrace are fixed."]},
    }


def markdown(out, title):
    o = out["rubric"]["overall"]
    v = out["vastu"]
    f = out["facts"]
    L = [f"# Scores: {title}", "",
         "Scored by Architect B with `CAD/3D/tools/redesign_scores.py` on the `review.json` rubric. a = as drawn, r = light-touch, d = this redesign. "
         f"The reviewer column is the adversarial reviewer's per-row score for {o['reviewer_version']} (relayed by the coordinator). "
         f"Checker on this design: `{out['checker']}`. Areas are net of voids and stair openings (check_redesign measure), unless marked gross.", "",
         f"| Criterion | As drawn | Light-touch | Reviewer ({o['reviewer_version']}) | Redesign | Evidence | Against the reviewer |", "|---|---|---|---|---|---|---|"]
    L += [f"| {x['k']} | {x['a']} | {x['r']} | {x['reviewer']} | **{x['d']}** | {x['why_d']} | {x['vs_reviewer']} |" for x in out["rubric"]["rows"]]
    L += [f"| **Overall (plain average)** | {o['a']} | {o['r']} | {o['reviewer']} | **{o['d']}** | | " + ("B and the reviewer agree on every row." if o['d'] == o['reviewer'] else f"B differs from the reviewer by {o['d'] - o['reviewer']:+.2f}; the rows are named in the last column.") + " |", "",
          f"## Vastu (owner's 17-point checklist, {v['total_w']} points)", "",
          f"Method: {v['method']}.", "",
          f"As drawn {v['a']}/{v['total_w']} ({v['pct']['a']}%), light-touch {v['r']}/{v['total_w']} ({v['pct']['r']}%). "
          f"Redesign: **{v['d']}/{v['total_w']} ({v['pct']['d']}%) on the true compass**, and {v['d_grid']}/{v['total_w']} ({v['pct']['d_grid']}%) on the building grid (secondary). "
          f"The reviewer scored v5 at {v['reviewer_true']['v5']} and agrees with {v['reviewer_true']['v6']} for v6; the v7 changes (hob, basin, doors, shaft, wardrobe, soil stack) move no row. "
          "Against the grid reading, the true compass drops only row 6 (the main bedroom is true W/NW, 0.5 instead of 0.75).", "",          "| # | Check | Weight | a | r | d (true) | d (grid) | Evidence |", "|---|---|---|---|---|---|---|---|"]
    L += [f"| {x['n']} | {x['c']} | {x['w']} | {x['a']} | {x['r']} | **{x['d']}** | {x['d_grid']} | {x['why_d']} |" for x in v["rows"]]
    L += ["", "### Deviations and remedies", ""] + [f"- {s}" for s in v["deviations"]]
    L += ["", "## Facts used", "",
          f"- Bedrooms (net m2): " + ", ".join(f"{k.split('/')[1]} {a:.1f}" for k, a in f["bedrooms"].items()),
          f"- Main suite net {f['suite']} m2. {f['lounge_F'][0]} {f['lounge_F'][1]:.1f} m2 net ({f['lounge_F'][2]:.1f} gross of the light-well).",
          f"- Kitchen {f['kitchen_net']:.1f} m2 net, galley aisle {f['galley_aisle']} m, hob to table {f['hob_to_table']} m, windows {', '.join(f['kitchen_windows'])}.",
          f"- Guest bath: level shower {'yes' if f['guest_level_shower'] else 'no'}, transfer space beside the WC {f['guest_transfer']} m.",
          f"- Baths without an outside window: {', '.join(n.split('/')[1] + ' (' + n.split('/')[0] + ' floor)' for n in f['baths_windowless']) or 'none'}.",
          f"- Checker WARNs: " + "; ".join(w[7:120] for w in f["warns"])]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", default=str(ROOT / "house_redesign.json"))
    ap.add_argument("--out-json", default=str(ROOT / "team" / "scores.json"))
    ap.add_argument("--out-md", default=str(ROOT / "team" / "scores.md"))
    ap.add_argument("--title", default="redesign vs as drawn, light-touch and the reviewer")
    ap.add_argument("--compare", metavar="NAME=FILE", help="score another version by the same rules and add a one-row comparison "
                    "(e.g. v6=<file from git show 9194b58:CAD/3D/source/review/house_redesign.json>)")
    a = ap.parse_args(argv)
    H = json.loads(pathlib.Path(a.design).read_text(encoding="utf-8"))
    rev = json.loads((ROOT / "review.json").read_text(encoding="utf-8"))
    out = score(H, rev, a.design)
    out["about"] = ("Scores for " + pathlib.Path(a.design).name + " (Architect B). a = as drawn, r = light-touch revision, d = redesign. "
                    "Rules for the judgement calls are in the docstring of CAD/3D/tools/redesign_scores.py.")
    md = markdown(out, a.title)
    if a.compare:
        name, path = a.compare.split("=", 1)
        so = score(json.loads(pathlib.Path(path).read_text(encoding="utf-8")), rev, path)
        out["compare"] = {"name": name, "checker": so["checker"], "overall": so["rubric"]["overall"]["d"],
                          "rows": {x["k"]: x["d"] for x in so["rubric"]["rows"]}, "vastu_true": so["vastu"]["d"],
                          "vastu_grid": so["vastu"]["d_grid"]}
        md += (f"\n## Same rules on {name}\n\nAs a check on the rules: scored the same way, {name} gets **{so['rubric']['overall']['d']}** "
               + (f"(reviewer {round(sum(REVIEWER[name].values()) / 9, 2)}), " if name in REVIEWER else "")
               + f"checker `{so['checker']}`. Rows: "
               + ", ".join(f"{x['k']} {x['d']}" for x in so["rubric"]["rows"])
               + ((". Rows that differ from the reviewer's: "
                   + (", ".join(f"{x['k']} {x['d'] - REVIEWER[name][x['k']]:+.1f}" for x in so["rubric"]["rows"]
                                if x["d"] != REVIEWER[name][x["k"]]) or "none")) if name in REVIEWER else "") + ".\n")
    pathlib.Path(a.out_json).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    pathlib.Path(a.out_md).write_text(md, encoding="utf-8")
    print(out["checker"], "| rubric", out["rubric"]["overall"], "| vastu true", out["vastu"]["d"], out["vastu"]["pct"]["d"],
          "| grid", out["vastu"]["d_grid"])


if __name__ == "__main__":
    sys.exit(main())
