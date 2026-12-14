"""Score a redesign on the review.json rubric and the owner's 17-point Vastu checklist.

The d scores are architect B's judgements. Each one is tied to facts read from the design JSON (room
rectangles, openings) and from check_redesign.py, so a variant (e.g. Option S) is scored by the same rules.
The rules, stated up front:
  Daylight 8.5 if every habitable room keeps its own glass, the main bedroom has a second aspect and the
    kitchen has two windows; 8.0 otherwise (the main bath behind the fixed fins stays windowless).
  Space efficiency 8.0 if the main suite (bedroom + bath + dressing) is >= 20 m2, else 7.5.
  Privacy 7.5 if the main bedroom takes the street (-y) corner glass F-G03, else 8.0.
  Kitchen 8.0 with a porch service door and a second (+x) kitchen window, else 7.5.
  Bathrooms 8.5, or 8.0 if the main bath is narrower than 1.5 m clear (no wheelchair turn).
  Vastu row 6: 1 if >= 60% of the main bedroom is in grid SW, 0.75 if the bed is in SW and >= 30%, else 0.5.

Usage: python3 CAD/3D/tools/redesign_scores.py [--design FILE] [--out-json F] [--out-md F] [--title T]
       [--option S=CAD/3D/source/review/house_redesign_option_S.json]
"""
import argparse
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent / "source" / "review"
ENV = (0.9197, 1.1994, 9.9201, 13.1168)
XS = [ENV[0] + i * (ENV[2] - ENV[0]) / 3 for i in range(4)]
YS = [ENV[1] + i * (ENV[3] - ENV[1]) / 3 for i in range(4)]
SW_CELL = (XS[2], YS[0], XS[3], YS[1])          # grid S = +x, grid W = -y


def area(r):
    return abs(r[2] - r[0]) * abs(r[3] - r[1])


def clip(r, c):
    x0, y0 = max(min(r[0], r[2]), c[0]), max(min(r[1], r[3]), c[1])
    x1, y1 = min(max(r[0], r[2]), c[2]), min(max(r[1], r[3]), c[3])
    return max(0, x1 - x0) * max(0, y1 - y0)


def touches(o, rects, pad=0.25, overlap=0.3):
    """The opening lies along an edge of one of the rects: within pad across the wall, >= overlap along it."""
    x0, y0, x1, y1 = o["rect"]
    along_x = abs(x1 - x0) >= abs(y1 - y0)
    for q in rects:
        qx0, qy0, qx1, qy1 = min(q[0], q[2]), min(q[1], q[3]), max(q[0], q[2]), max(q[1], q[3])
        if along_x:
            if min(x1, qx1) - max(x0, qx0) >= overlap and y0 - pad <= qy1 and y1 + pad >= qy0:
                return True
        elif min(y1, qy1) - max(y0, qy0) >= overlap and x0 - pad <= qx1 and x1 + pad >= qx0:
            return True
    return False


def side(o):
    x0, y0, x1, y1 = o["rect"]
    if abs(x1 - x0) < abs(y1 - y0):
        return "-x" if (x0 + x1) / 2 < 5.42 else "+x"
    return "-y" if (y0 + y1) / 2 < 7.16 else "+y"


def room(H, lv, name):
    return next((r for r in H["levels"][lv]["rooms"] if r["name"] == name), None)


def facts(H, base):
    f = {}
    d = H.get("design", {})
    lv = d.get("main_suite_level", "first")
    bed = room(H, lv, d.get("main_suite", "Main bedroom"))
    bath = room(H, lv, "Main bath")
    dress = room(H, lv, "Dressing")
    f["bed_area"] = sum(area(q) for q in bed["rects"])
    f["bath_area"] = sum(area(q) for q in bath["rects"]) if bath else 0
    f["bath_width"] = max((min(abs(q[2] - q[0]), abs(q[3] - q[1])) for q in bath["rects"]), default=0) if bath else 0
    f["suite"] = f["bed_area"] + f["bath_area"] + (sum(area(q) for q in dress["rects"]) if dress else 0)
    f["sw_share"] = sum(clip(q, SW_CELL) for q in bed["rects"]) / f["bed_area"]
    beds = [x for x in H["levels"][lv].get("furniture", []) if x["t"] == "bed"]
    f["bed_in_sw"] = any(clip(b["rect"], SW_CELL) > 0.5 * area(b["rect"]) for b in beds)
    ops = H["levels"][lv]["openings"]
    ext = [o for o in ops if o.get("exterior") or o["id"][:3] in ("F-W", "F-G")]
    bed_ext = [o for o in ext if touches(o, bed["rects"], 0.2) and o["kind"] in ("window", "glass", "glass_door", "sliding_door")]
    f["bed_sides"] = len({side(o) for o in bed_ext})
    f["corner_to_bed"] = any(o["id"] == "F-G03" for o in bed_ext)
    base_ids = {o["id"] for o in base["levels"]["ground"]["openings"]}
    g_ops = H["levels"]["ground"]["openings"]
    f["porch_door"] = [o["id"] for o in g_ops if o["id"] not in base_ids and o.get("exterior")
                       and o["kind"] in ("door", "sliding_door", "service_door")
                       and o["rect"][0] < 4.9 and o["rect"][1] < 5.2]
    kit = room(H, "ground", "Kitchen")
    f["kitchen_windows"] = [o["id"] for o in g_ops if o.get("exterior") and o["kind"] == "window" and touches(o, kit["rects"], 0.2)]
    f["new_windows"] = [o["id"] for lvk in ("ground", "first", "second") for o in H["levels"][lvk]["openings"]
                        if o.get("exterior") and o["kind"] == "window"
                        and o["id"] not in {q["id"] for q in base["levels"][lvk]["openings"]}
                        and not o["id"].startswith("S-W06")]
    lounge = next((r for r in H["levels"][lv]["rooms"] if r.get("use") == "lounge"), None)
    f["lounge"] = (lounge["name"], sum(area(q) for q in lounge["rects"])) if lounge else ("-", 0)
    return f


def checker(path):
    out = subprocess.run([sys.executable, str(HERE / "check_redesign.py"), "--design", str(path), "--quiet"],
                         capture_output=True, text=True).stdout
    return next((l.strip() for l in out.splitlines() if l.startswith("SUMMARY")), "SUMMARY: ?")


def score(H, base, rev, design_path):
    F = facts(H, base)
    S = checker(design_path)
    suite_ok = F["suite"] >= 20.0
    day_ok = not F["corner_to_bed"]
    daylight_up = day_ok and F["bed_sides"] >= 2 and len(F["kitchen_windows"]) >= 2
    kitchen_up = bool(F["porch_door"]) and len(F["kitchen_windows"]) >= 2
    bath_ok = F["bath_width"] >= 1.5
    ln, la = F["lounge"]
    corner = ("the park corner glass (F-G02, F-G03) lights the main bedroom, so the shared day room keeps only F-W03 on the side road"
              if F["corner_to_bed"] else "the glazed park corner (F-G02, F-G03) and F-W03 belong to the shared day room")
    D = {
     "Circulation": (8.5, "Two straight 1.00 m flights per storey (19 x 160 mm risers, 280 mm treads, half-landing, no winders, clockwise; headroom 2.86 / 3.05 m). A 1.10 x 1.40 m lift with 0.90 m doors opens onto one landing per floor, each with a 100% clear 1.5 m turning square. "
                     + (f"Service entry from the car porch ({', '.join(F['porch_door'])}), then hall, landing and kitchen (G-D3), never through the living room or the guest suite. " if F["porch_door"] else "Service route: door, foyer, hall, landing, kitchen (G-D3), never through the living room. ")
                     + "The guest suite has its own anteroom off the hall (G-D4). The first floor has no corridor."),
     "Privacy and zoning": ((8.0 if day_ok else 7.5), "A jaali screen hides the living room from the main door. The guest suite locks off behind its anteroom. Bedrooms 3 and 4 are at the rear (true E), away from the street and the terrace, and an S vestibule lets party guests use Bath 4 while Bedroom 4 stays shut. Against: "
                     + ("the couple's bedroom takes the street and side-road corner glass (F-G02, F-G03, true WNW and NNE), so it needs sheers and acoustic glazing on two sides, and the family lounge loses sight of the street and the arrival." if not day_ok
                        else "the main bedroom's balcony glass (F-G01) faces the street and needs acoustic glazing, and Bedroom 4 shares a floor with the party lounge.")),
     "Daylight and ventilation": ((8.5 if daylight_up else 8.0), "Every habitable room has its own facade glass, and the Brahmasthan light-well, under a roof lantern with N/NE vertical glazing and opening vents, lights the middle of G and F and drives stack ventilation. "
                     + (f"The kitchen has {len(F['kitchen_windows'])} windows ({', '.join(F['kitchen_windows'])}) on two walls. " if len(F["kitchen_windows"]) >= 2 else "The kitchen has one window (G-W05). ")
                     + (f"The main bedroom has glass on {F['bed_sides']} sides. " if F["bed_sides"] >= 2 else "")
                     + (f"New owner-approved +x/+y windows: {', '.join(F['new_windows'])}. " if F["new_windows"] else "")
                     + ("Against: " + ("" if day_ok else corner + "; ") + "the F main bath has no window (frosted clerestory F-I2 plus ducted exhaust), and most of the fixed glass faces close side boundaries.")),
     "Space efficiency": ((8.0 if suite_ok else 7.5), f"The first floor has no corridor. {ln} {la:.1f} m2 gross. Main suite {F['suite']:.1f} m2 (bedroom {F['bed_area']:.1f}, bath {F['bath_area']:.1f}, dressing), against about 26 m2 as drawn (Bedroom-02 3.45 x 4.42 m plus toilet and closet). Each landing (about 4 m2) doubles as the lift lobby. "
                     + ("Against: the light-well takes about 2.6 m2 of the first floor, and the shared first-floor day room has shrunk to buy the larger suite." if not day_ok
                        else (f"Against: the suite is still about {26 - F['suite']:.0f} m2 smaller than as drawn (that area went to the shared day room), and the light-well and slot take about 2.6 m2." if suite_ok and F['suite'] < 25 else "Against: the light-well and slot take about 2.6 m2.") if suite_ok else ( "Against: the main bedroom is only 2.64 m clear between the balcony glass and the bed wall, and the suite is smaller than as drawn."))),
     "Storage": (8.0, "Wardrobes in all four bedrooms. Lofts at 2.1 m over all four baths, the guest anteroom, the dressing and the S vestibule. Under-stair joinery on G (about 3.3 m2). Linen, tea-pantry, books and store cupboards on F, a foyer shoe cabinet, a kitchen pantry niche, and the 7.45 m2 laundry, bar pantry and store on S. Against: the main dressing is a 1.44 m2 strip, and there is no walk-in store room."),
     "Flexibility and ageing in place": (8.5, f"A wheelchair lift serves all three floors (car 1.10 x 1.40, 0.90 m doors, 1.5 m turning squares). Every door on the main-suite route is at least 0.90 m. The main bath is {F['bath_width']:.2f} m wide with a direct door from the bedroom (the short night route). The G guest suite (10.3 m2, kerb-free 4.0 m2 bath) is the fallback suite. The stair has 160 mm risers. Against: the three entry steps are fixed"
                     + (", and the porch door sits 0.38 m above the porch, so it is step-free only with a ramp or platform lift, which is not shown." if F["porch_door"] else ".")),
     "Bathrooms": ((8.5 if bath_ok else 8.0), "Every bedroom has an en-suite; the main bath is a level wet room. The G guest bath doubles as the visitors' WC, and Bath 4 serves the party floor through its own vestibule. Nothing wet sits over the kitchen or the pooja. Against: Bath 3 sits over the G living room (2.55 m2; sunk, tanked slab with an access trap), and the main bath has no window"
                     + ("." if bath_ok else f", and it is only {F['bath_width']:.2f} m wide: no wheelchair turn.")),
     "Kitchen and service": ((8.0 if kitchen_up else 7.5), "9.2 m2: a 2.1 x 3.0 m galley, a scullery run with a second sink behind the lift (G-D2 to the dining room) and a pantry niche. The hob is in the SE corner with the cook facing E. "
                     + (f"Windows {', '.join(F['kitchen_windows'])} give cross-ventilation. " if len(F["kitchen_windows"]) >= 2 else "There is one window over the sink (G-W05). ")
                     + (f"Deliveries and help come in from the car porch through {', '.join(F['porch_door'])} and the hall, away from the living room. " if F["porch_door"] else "")
                     + "Laundry goes to S beside the drying terrace. Against: the galley is too narrow for a wheelchair turn"
                     + ("." if F["porch_door"] else ", and there is no separate service door.")),
     "Outdoor connection": (7.0, f"Views: {corner}. The G hall and landing look onto a planted green wall in the light slot, lit by G-W03, and the lift reaches the S party lounge and terrace. Against: balcony, terrace and site are unchanged (fixed), there is no ground-floor garden, and the owner's approval covers windows and a porch door only."),
    }
    v6 = 1 if F["sw_share"] >= 0.6 else (0.75 if F["bed_in_sw"] and F["sw_share"] >= 0.3 else 0.5)
    V = {
     1: (1, "Main door unchanged, in the exalted half of the N side." + (f" The porch service door ({', '.join(F['porch_door'])}) is in the N (exalted) half of the W side." if F["porch_door"] else "")),
     2: (0.5, "Plot skew of 28 deg, fixed."),
     3: (1, "Kitchen in grid SE (true SSE 157 deg); its scullery run reaches into grid E behind the lift."),
     4: (1, "Cook faces grid E (true ESE)."),
     5: (1, "Hob at the kitchen's grid-SE corner, sink 1.25 m to its grid N (fire and water apart). On the true compass the hob is at 157 deg, the S edge of SE."),
     6: (v6, f"Main bedroom {100 * F['sw_share']:.0f}% in grid SW, bed {'in' if F['bed_in_sw'] else 'outside'} the SW (head to E)."
            + ("" if v6 == 1 else " The room also takes in the W" + (" and NW cells." if F["corner_to_bed"] else " cell."))),
     7: (1, "The NE holds the pooja, the living room and the foyer; the stair is in the S, and the lift in the E/SE (true 137 deg)."),
     8: (1, "Pooja in the G NE corner (true ENE), idols face W, worshipper faces E; no WC above, below or beside it."),
     9: (0.75, "Centre cell is the open hall under the light-well; the stair's -x flight edge (x 6.62-6.92) clips the centre cell by about 1 m2."),
     10: (1, "Stair in grid S (true SSW), climbing clockwise."),
     11: (1, "Toilets in grid W/NW (G guest bath, F main bath) and grid E (Baths 3 and 4); none in the NE, SW or centre."),
     12: (1, "Checker: above the G hob is the F study (dry); above the pooja is Bedroom 3."),
     13: (1, "Parking in the NW, unchanged."),
     14: (1, "Dining in grid E, linked to the kitchen (G-D2) and screened from the door by the jaali."),
     15: (1, "Bed heads: G guest bed to S (true SSW); main bedroom and Bedrooms 3 and 4 to E (true ESE)."),
     16: (0.75, "Overhead tank (about 1,600 L) and solar heater on the roof over the stair (S/SW), plus heavy planters on the SW terrace. Held below 1 because the fixed open terrace leaves the SW top floor lighter than the NE."),
     17: (0.5, "Setbacks and terrace fixed."),
    }
    rows = [{"k": r["k"], "a": r["a"], "r": r["r"], "d": D[r["k"]][0], "why_d": D[r["k"]][1]} for r in rev["scores"]["rows"]]
    vrows = [{"n": i, "c": c["c"], "w": c["w"], "a": c["a"], "r": c["r"], "d": V[i][0], "why_d": V[i][1]}
             for i, c in enumerate(rev["vastu_checklist"]["rows"], 1)]
    W = sum(x["w"] for x in vrows)
    avg = lambda key: round(sum(x[key] for x in rows) / len(rows), 2)
    vt = lambda key: sum(x["w"] * x[key] for x in vrows)
    return {
        "checker": S, "facts": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in F.items()},
        "rubric": {"rows": rows, "overall": {"a": avg("a"), "r": avg("r"), "d": avg("d")}},
        "vastu": {"rows": vrows, "total_w": W, "a": vt("a"), "r": vt("r"), "d": vt("d"),
                  "pct": {k: round(100 * vt(k) / W, 1) for k in "ard"},
                  "deviations": [
                      "Row 2: the 28 deg skew is a site condition; the grid reads the door side as N.",
                      "Row 9: the stair's -x lane clips the centre cell by 0.30 m. Remedy: keep the hall and light-well open, with no column, pillar or heavy furniture in the centre.",
                      "Row 16: the open SW terrace at the top is fixed. Remedy (in the design): tank and solar heater over the stair roof (S/SW); heavy planters on the SW terrace; nothing heavy on the NE roof.",
                      "Row 17: setbacks and terrace are fixed."] + (
                      ["Row 6: the enlarged main bedroom spreads beyond the SW. Remedy: keep the bed, the safe and the heaviest furniture in the SW corner."] if v6 < 1 else [])},
    }


def markdown(out, title):
    o = out["rubric"]["overall"]
    v = out["vastu"]
    L = [f"# Scores: {title}", "",
         "Scored by Architect B with `CAD/3D/tools/redesign_scores.py` on the `review.json` rubric. a = as drawn, r = light-touch, d = redesign. "
         f"Checker on this design: `{out['checker']}`.", "",
         "| Criterion | As drawn | Light-touch | Redesign | Evidence (redesign) |", "|---|---|---|---|---|"]
    L += [f"| {x['k']} | {x['a']} | {x['r']} | **{x['d']}** | {x['why_d']} |" for x in out["rubric"]["rows"]]
    L += [f"| **Overall (plain average)** | {o['a']} | {o['r']} | **{o['d']}** | |", "",
          f"## Vastu (owner's 17-point checklist, {v['total_w']} points)", "",
          f"As drawn {v['a']}/{v['total_w']} ({v['pct']['a']}%), light-touch {v['r']}/{v['total_w']} ({v['pct']['r']}%), redesign **{v['d']}/{v['total_w']} ({v['pct']['d']}%)**.", "",
          "| # | Check | Weight | a | r | d | Evidence |", "|---|---|---|---|---|---|---|"]
    L += [f"| {x['n']} | {x['c']} | {x['w']} | {x['a']} | {x['r']} | **{x['d']}** | {x['why_d']} |" for x in v["rows"]]
    L += ["", "### Deviations and remedies", ""] + [f"- {s}" for s in v["deviations"]]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", default=str(ROOT / "house_redesign.json"))
    ap.add_argument("--out-json", default=str(ROOT / "team" / "scores.json"))
    ap.add_argument("--out-md", default=str(ROOT / "team" / "scores.md"))
    ap.add_argument("--title", default="redesign vs as drawn and light-touch")
    ap.add_argument("--option", action="append", default=[], metavar="NAME=FILE",
                    help="also score a variant and add a side-by-side section (e.g. S=house_redesign_option_S.json)")
    a = ap.parse_args(argv)
    H = json.loads(pathlib.Path(a.design).read_text(encoding="utf-8"))
    base = json.loads((ROOT.parent / "house.json").read_text(encoding="utf-8"))
    rev = json.loads((ROOT / "review.json").read_text(encoding="utf-8"))
    out = score(H, base, rev, a.design)
    out["about"] = ("Scores for " + pathlib.Path(a.design).name + " (Architect B). a = as drawn, r = light-touch revision, d = redesign. "
                    "Rules for the judgement calls are in the docstring of CAD/3D/tools/redesign_scores.py.")
    md = markdown(out, a.title)
    out["options"] = {}
    for spec in a.option:
        name, path = spec.split("=", 1)
        Ho = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        so = score(Ho, base, rev, path)
        diff = [{"k": x["k"], "base": x["d"], name: y["d"], "why": y["why_d"]}
                for x, y in zip(out["rubric"]["rows"], so["rubric"]["rows"]) if x["d"] != y["d"]]
        vdiff = [{"n": x["n"], "c": x["c"], "base": x["d"], name: y["d"], "why": y["why_d"]}
                 for x, y in zip(out["vastu"]["rows"], so["vastu"]["rows"]) if x["d"] != y["d"] or x["n"] in (6, 7)]
        fb, fo = out["facts"], so["facts"]
        summ = (f"Main suite {fo['suite']:.1f} m2 (base {fb['suite']:.1f}); first-floor day room {fo['lounge'][0]} "
                f"{fo['lounge'][1]:.1f} m2 (base {fb['lounge'][0]} {fb['lounge'][1]:.1f}); park corner glass to the "
                + ("main bedroom." if fo["corner_to_bed"] else "day room."))
        out["options"][name] = {"file": path, "checker": so["checker"], "summary": summ, "facts": fo,
                                "rubric_overall": so["rubric"]["overall"]["d"], "vastu": so["vastu"]["d"],
                                "vastu_pct": so["vastu"]["pct"]["d"], "rubric_rows_that_differ": diff, "vastu_rows": vdiff,
                                "rubric_rows": so["rubric"]["rows"], "vastu_all_rows": so["vastu"]["rows"]}
        md += (f"\n## Option {name}\n\nScored by the same rules on `{pathlib.Path(path).name}`. {summ} Checker: `{so['checker']}`.\n\n"
               f"| Criterion | Base | Option {name} | Evidence (option {name}) |\n|---|---|---|---|\n"
               + "".join(f"| {d['k']} | {d['base']} | {d[name]} | {d['why']} |\n" for d in diff)
               + f"| **Overall** | **{out['rubric']['overall']['d']}** | **{so['rubric']['overall']['d']}** | |\n"
               + "".join(f"| Vastu row {d['n']} ({d['c']}) | {d['base']} | {d[name]} | {d['why']} |\n" for d in vdiff)
               + f"| **Vastu total** | **{out['vastu']['d']}/114 ({out['vastu']['pct']['d']}%)** | **{so['vastu']['d']}/114 ({so['vastu']['pct']['d']}%)** | |\n")
    pathlib.Path(a.out_json).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    pathlib.Path(a.out_md).write_text(md, encoding="utf-8")
    print(out["checker"], "| rubric", out["rubric"]["overall"], "| vastu", out["vastu"]["d"], out["vastu"]["pct"]["d"], "|", out["facts"])


if __name__ == "__main__":
    sys.exit(main())
