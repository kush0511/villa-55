"""Write team/scores.json and team/scores.md: the redesign scored on the review.json rubric and the owner's Vastu checklist.

The d scores are judgements; the evidence lines quote check_redesign.py output for house_redesign.json.
Usage: python3 CAD/3D/tools/redesign_scores.py [scores.json scores.md]
"""
import json, sys, pathlib
root = str(pathlib.Path(__file__).resolve().parents[1] / "source" / "review") + "/"
if len(sys.argv) < 3:
    sys.argv[1:] = [root + "team/scores.json", root + "team/scores.md"]
rev = json.load(open(root + "review.json"))
H = json.load(open(root + "house_redesign.json"))
clere = any(o.get("kind") in ("window", "glass") and not o.get("exterior") and o.get("near") == "Main bath"
            for o in H["levels"]["first"]["openings"]) or any(
            o["id"].startswith("F-I") and o["rect"][0] < 5.7 and o["rect"][1] < 4.9 for o in H["levels"]["first"]["openings"])
D = {
 "Circulation": (8.5, "Two straight 1.00 m flights per storey (19 x 160 mm risers, 280 mm treads, half-landing, no winders, clockwise; headroom 2.86 / 3.05 m) and a 1.10 x 1.40 m lift with 0.90 m doors open onto one landing per floor, each with a 1.5 m turning square that is 100% clear. Service route: door, foyer, hall, landing, kitchen (G-D3), never through the living room. The guest suite has its own anteroom off the hall (G-D4). The first floor has no corridor."),
 "Privacy and zoning": (8.0, "A jaali screen hides the living room from the main door. The guest suite locks off behind its anteroom. The couple's floor is F, and Bedrooms 3 and 4 sit at the rear (true E), away from the street and the terrace. On S, a vestibule lets party guests use Bath 4 while Bedroom 4 stays shut. Against: the main bedroom's glass (F-G01) faces the street and needs acoustic glazing, and Bedroom 4 shares a floor with the party lounge."),
 "Daylight and ventilation": (8.0, "Every habitable room has its own facade glass: kitchen 16%, Bedroom 3 20%, study 22% (F-W08 and F-W10, plus walk-on glass over it), up to 98% in the party lounge. The Brahmasthan light-well, under a roof lantern with N/NE vertical glazing and opening vents, lights the middle of G and F and drives stack ventilation. The guest bath has G-W04, and no wet room now vents into the slot. Against: the F main bath, behind the fixed fins, has no window" + (" (mitigated by F-I2, a frosted clerestory borrowing light from the Park Lounge, and ducted exhaust). Most of the fixed glass still faces close side boundaries." if clere else " (ducted exhaust only). Most of the fixed glass still faces close side boundaries."), ),
 "Space efficiency": (8.0, "F has 0 m2 of corridor and a 31.3 m2 Park Lounge, against the drawn 5.10 x 3.60 m lounge. G has 2.0 m2 of separate circulation (the guest anteroom). Each landing, about 4 m2, doubles as the lift lobby. Against: the light-well and slot take about 2.6 m2 of the first floor."),
 "Storage": (8.0, "Wardrobes in all four bedrooms. Lofts at 2.1 m over all four baths, the guest anteroom, the dressing and the S vestibule. Under-stair joinery on G (about 3.3 m2: full-height shelving where the soffit is 2.1 m or more, low store under the half-landing). Linen, tea-pantry, books and lounge store cupboards on F, a foyer shoe cabinet, a kitchen pantry niche, and the 7.45 m2 laundry, bar pantry and store on S. Against: the main dressing is a 1.44 m2 strip, and there is no walk-in store room."),
 "Flexibility and ageing in place": (8.5, "A wheelchair lift serves all three floors (car 1.10 x 1.40, 0.90 m doors, 1.5 m turning squares). Every door on the main-suite route is at least 0.90 m. The F main bath is 1.54 m clear wide with a direct sliding door from the bedroom (the short night route). The G guest suite (10.3 m2, kerb-free 4.0 m2 bath with a 1.8 x 1.95 m turning space) is the fallback suite. The stair has 160 mm risers. Against: the three entry steps are part of the fixed facade."),
 "Bathrooms": (8.5, "Every bedroom has an en-suite. The G guest bath doubles as the visitors' WC, and Bath 4 serves the party floor through its own vestibule. Nothing wet sits over the kitchen or the pooja, and 78% of upper-floor wet area stacks over wet, service or circulation space. Against: Bath 3 sits over the G living room (2.55 m2; sunk, tanked slab with an access trap), and the F main bath has no window."),
 "Kitchen and service": (7.5, "9.2 m2: a 2.1 x 3.0 m galley, a scullery run with a second sink behind the lift (sliding door G-D2 to the dining) and a pantry niche. The hob is in the SE corner with the cook facing E, and the sink sits under its own window (G-W05). The kitchen is reached off the landing, out of sight of the door, and laundry goes to S beside the drying terrace. Against: the galley is too narrow for a wheelchair turn, there is only one small window, and there is no separate service door (the facade is fixed)."),
 "Outdoor connection": (7.0, "The Park Lounge takes the whole -x frontage plus the glazed park corner (F-W03, F-G02, F-G03). The G hall and landing look onto a planted green wall in the light slot, lit by G-W03. The lift reaches the S party lounge and terrace. Against: balcony, terrace and site are unchanged (fixed), there is no ground-floor garden, and no new door to the outside is allowed."),
}
V = {
 1: (1, "Main door unchanged, in the exalted half of the N side."),
 2: (0.5, "Plot skew of 28 deg, fixed."),
 3: (1, "Kitchen in grid SE (true SSE 157 deg); its scullery run reaches into grid E behind the lift."),
 4: (1, "Cook faces grid E (true ESE)."),
 5: (1, "Hob at the kitchen's grid-SE corner, sink 1.25 m to its grid N, under G-W05; fire and water apart. On the true compass the hob is at 157 deg, the S edge of SE."),
 6: (1, "Main bedroom in grid SW (true W 267 deg) on the first floor; the elders' fallback room is the G SW room below it."),
 7: (1, "The NE now holds the pooja, the living room and the foyer. The stair has moved to the S and the lift to the E/SE (true 137 deg)."),
 8: (1, "Pooja in the G NE corner (true ENE), idols face W, worshipper faces E; no WC above, below or beside it (Bedroom 3 is above)."),
 9: (0.75, "Centre cell is the open hall with the light-well over it. The stair's -x flight edge (x 6.62-6.92) clips the centre cell by about 1 m2."),
 10: (1, "Stair in grid S (true SSW), climbing clockwise."),
 11: (1, "Toilets in grid W (G guest bath, F main bath) and grid E (Baths 3 and 4); none in the NE, SW or centre."),
 12: (1, "Checker: above the G hob is the F study (dry); above the pooja is Bedroom 3."),
 13: (1, "Parking in the NW, unchanged."),
 14: (1, "Dining in grid E, linked to the kitchen through the utility (G-D2) and screened from the door by the jaali."),
 15: (1, "Bed heads: G guest bed to S (true SSW); main bedroom and Bedrooms 3 and 4 to E (true ESE)."),
 16: (0.75, "Overhead tank (about 1,600 L) and solar heater on the roof over the stair (S/SW, design.roof_services), plus heavy planters on the SW terrace. Held below 1 because the fixed open terrace and pergola leave the SW top floor lighter than the NE, which carries Bedroom 4."),
 17: (0.5, "Setbacks and terrace fixed."),
}
rows = []
for r in rev["scores"]["rows"]:
    d, ev = D[r["k"]]
    rows.append({"k": r["k"], "a": r["a"], "r": r["r"], "d": d, "why_d": ev})
avg = lambda key: round(sum(x[key] for x in rows) / len(rows), 2)
vrows = []
for i, c in enumerate(rev["vastu_checklist"]["rows"], 1):
    d, ev = V[i]
    vrows.append({"n": i, "c": c["c"], "w": c["w"], "a": c["a"], "r": c["r"], "d": d, "why_d": ev})
vt = lambda key: sum(x["w"] * x[key] for x in vrows)
W = sum(x["w"] for x in vrows)
out = {
 "about": "Team scores for the redesign (Architect B), scored on house_redesign.json against the review.json rubric and the owner's 17-point Vastu checklist. a = as drawn, r = light-touch revision, d = redesign. Evidence comes from CAD/3D/tools/check_redesign.py.",
 "rubric": {"rows": rows, "overall": {"a": avg("a"), "r": avg("r"), "d": avg("d")}},
 "vastu": {"rows": vrows, "total_w": W,
           "a": vt("a"), "r": vt("r"), "d": vt("d"),
           "pct": {k: round(100 * vt(k) / W, 1) for k in "ard"},
           "deviations": [
             "Row 2: the 28 deg skew is a site condition. Remedy: none needed beyond the grid reading the door side as N.",
             "Row 9: the stair's -x lane clips the centre cell by 0.30 m. Remedy: keep the hall and light-well open, with no column, pillar or heavy furniture in the centre.",
             "Row 16: the open SW terrace at the top is fixed. Remedy (in the design): tank and solar heater over the stair roof (S/SW); heavy planters on the SW terrace; nothing heavy on the NE roof.",
             "Row 17: setbacks and terrace are fixed."]},
}
json.dump(out, open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
L = ["# Scores: redesign vs as drawn and light-touch", "", "Scored by Architect B on `house_redesign.json` with the `review.json` rubric. a = as drawn, r = light-touch, d = redesign. Evidence is from `CAD/3D/tools/check_redesign.py`.", "",
     "| Criterion | As drawn | Light-touch | Redesign | Evidence (redesign) |", "|---|---|---|---|---|"]
for x in rows:
    L.append(f"| {x['k']} | {x['a']} | {x['r']} | **{x['d']}** | {x['why_d']} |")
o = out["rubric"]["overall"]
L += [f"| **Overall (plain average)** | {o['a']} | {o['r']} | **{o['d']}** | |", "",
      f"## Vastu (owner's 17-point checklist, {W} points)", "",
      f"As drawn {out['vastu']['a']}/{W} ({out['vastu']['pct']['a']}%), light-touch {out['vastu']['r']}/{W} ({out['vastu']['pct']['r']}%), redesign **{out['vastu']['d']}/{W} ({out['vastu']['pct']['d']}%)**.", "",
      "| # | Check | Weight | a | r | d | Evidence |", "|---|---|---|---|---|---|---|"]
for x in vrows:
    L.append(f"| {x['n']} | {x['c']} | {x['w']} | {x['a']} | {x['r']} | **{x['d']}** | {x['why_d']} |")
L += ["", "### Deviations and remedies", ""] + [f"- {s}" for s in out["vastu"]["deviations"]]
open(sys.argv[2], "w").write("\n".join(L) + "\n")
print(o, out["vastu"]["d"], out["vastu"]["pct"])
