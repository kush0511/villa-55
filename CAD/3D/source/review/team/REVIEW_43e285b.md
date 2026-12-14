# Adversarial review of 43e285b (v5): NO-GO, with the owner's decisions since

This is the coordinator's relay, kept verbatim so A, B and C work from one list. The reviewer's scripts are in the session scratchpad, `advreview/` (facade.py, clash.py, vastu.py, walls_removed.py and PNG renders). Its per-row Vastu table is not in the relay: rerun `advreview/vastu.py`. It reports true-compass shares per room.

## Confirmed

The facade is identical (new openings G-D8, G-W08, G-W09, F-W11, S-W06 only). The 4 bedrooms qualify. The stair is NBC-compliant. The lift lines up on every floor. Every room is reachable. The overall arrangement is close to the best for this envelope.

## BLOCKING

**B1. Fixtures and doors that don't work. Your checker has no furniture/door-clash test, so add one.**

- **Guest bath.** The WC niche is 0.63 m clear (x 4.97–5.60, y 3.30–4.15). It needs at least 0.70 m, and a wheelchair transfer is impossible. The anteroom is 1.0 m with two 90° turns. Fix: put the WC on the open wall with 0.9 m side transfer space. It must genuinely work as the accessible fallback.
- **Baths 3 and 4 (F and S).** The WC at (4.80, 11.45) faces the basin at (5.50, 11.35) with about 0.10 m between them. The basin is on the lift-shaft wall, and the inward door F-D5/S-D2 hits the WC. Fix: WC and basin in line on the -x wall, basin in the bay, door opening outward.
- **Kitchen.**
  - The scullery strip behind the lift (y 11.95–12.97) has a 0.42 m aisle.
  - G-D2, the kitchen–dining door, opens onto a counter end (0.35 m clear), so food reaches the table by a ~7 m route round the lift.
  - The pantry [9.17, 8.67, 9.75, 9.95] blocks G-D7, the only access to the green slot.
  - Usable kitchen is about 6.3 m², against 13.8 m² kitchen + utility as drawn.

  Fix: a clear 1.0 m passage in the strip, a parallel galley along the lift wall (2 × 0.6 m runs, 0.9 m aisle), and move the pantry. Also consider the reviewer's sketch of the lift shifted to x 4.9–6.8, which gives a 2.97 m kitchen.
- **Study.** Door F-D6 opens 0.30 m from the desk [9.17, 8.70, 9.75, 9.90], and the chair sits in the doorway.

**B2. Main bath ventilation (NBC Part 3 cl. 12.4.3).** It needs one wall to external air, or a ventilator of at least 0.3 m² (min side 0.3 m) onto a shaft or open space. Reviewer's fix: a 0.3 × 1.0 m light-and-vent shaft up through the second-floor terrace, in a planter below the 1.05 m parapet. Alternative: move the bath to the +x wall (x 8.57–9.77, y 2.25–3.8, true W), which the owner's Andhra rules allow. Choose one and show it.

**B3. Owner-facing text the JSON contradicts.**

- The service door's 0.38 m step is missing. Two risers plus a landing cut parking bay 2 from 4.94 to about 3.8–4.0 m, and the drawings show car 2 ending 0.2 m from G-D8. Draw the steps, or a ramp, and disclose it.
- The "accessible fallback bath" claim (fix it per B1).
- Stair headroom is 2.86 m in the text but 2.68 m in core.svg.
- The developer's Suite-01 is about 28.4 m² (20.1 + 3.2 + 5.0), not "about 26".
- Plus the main-bedroom items (now unblocked, see the owner's decisions below).

**B4. Scores are inflated.** The reviewer independently scores v5 as drawn at 7.0, against our 8.11, and about 7.6 after fixes:

| Criterion | Reviewer |
|---|---|
| Circulation | 7.5 |
| Privacy | 7.0 |
| Daylight | 7.5 |
| Space | 7.0 |
| Storage | 7.0 |
| Ageing | 7.5 |
| Baths | 7.0 |
| Kitchen | 7.0 |
| Outdoor | 6.5 |

Re-score v6 honestly against the reviewer's evidence. Where you disagree, give your evidence point by point. Don't publish a number you can't defend to the reviewer.

## NON-BLOCKING (fix where cheap)

1. The lift door faces the head of the descending flight 1.5 m away, with no guard. Add a self-closing gate or another fix.
2. **Vastu.** The owner's Andhra report uses TRUE-compass 45° sectors, not our grid. On the true compass the reviewer gets 97.5/114:
   - the main bedroom is 63% W, 31% NW, 6% SW;
   - Baths 3 and 4 fall in true SE;
   - the true SW holds the stair.

   Score Vastu on the true compass, as the owner's report does. Show the grid reading only as secondary.
3. G-W08 sits in the developer's +x pipe niche (x 9.92–10.12, y 11.02–12.02, where stacks are drawn).
4. S-W06 is only half the corner window. PDF p.3 shows an L. The -y leg (x ≈ 1.0–1.65, y ≈ 7.2–7.35) is made solid wall, which changes a street-facing opening, so glaze it (see p3crop-3.png).
5. house.json's F-W03 (y 5.1–8.85 at x 0.72, overhanging the porch) differs from PDF p.2, where the wall is at x ≈ 1.67 and glazing only spans y ≈ 7.3–8.85. Flag it in the open questions for the developer: the lounge's side-glass view depends on it.
6. S-G01 and part of S-G02 face the stair void 1.45 m above the half-landing. Make them fixed and guarded.
7. Guards at 0.9 m must be at least 1.0 m (NBC 12.11). Lofts at 2.1 m are below the 2.2 m headroom (NBC 12.5.1).
8. The laundry (washer + sink) sits over the F study and isn't flagged. Bath 3's sunk slab pushes the G living ceiling below 2.75 m (NBC 12.2.1).
9. Show the downstand beams and the soil stack for the main bath over the car porch.
10. Hosting: a table for 8–10 only fits by extending across the lift route.
11. The lantern's upstand leaves about 0.3 m of glazing over a 9 m well, so the ground hall gets negligible daylight. The green slot is 0.9 m wide and mostly roofed. Make honest claims, or redesign them.
12. The "28 m² Park Lounge" includes the void, a leg and a passage. Usable seating is about 11–12 m² plus a 4.6 m² bay. State usable areas honestly. First-floor labelled area falls from 87.3 to 82.3 m².
13. Bedroom clearance is 0.62 m at the bed foot. The main-bath WC centreline is 0.32 m from the wall.
14. Checker: max risers per flight is 12 (NBC Part 3 12.18.1.3). Add furniture and door-clash tests.
15. SVG problems:
    - text collisions: Foyer/jaali on G; callout 6 on F; Laundry/4/washer on S; a stray "e" in the core S panel;
    - inconsistent areas: lounge 27.7, 28.2 and 28; landing 4.4 and 4.8;
    - the porch steps aren't drawn.
16. Show roof access for the tank, solar heater and lantern.
17. Devanahalli is likely under BIAAPA and the local body, not BBMP. Say which bye-laws apply, or flag it as an open question.

The reviewer also concluded that the honest ceiling for this arrangement is about 7.6–7.8, and that "much higher than 6.9" isn't reachable without relaxing the SW main bedroom or the fixed terrace and porch.

## Owner's decisions since the review (via the coordinator)

- **Main suite: OPTION M.** Keep the main suite in the SW of the first floor; do not switch to "Option R" (a quiet-rear suite the coordinator had put to the owner). In the owner's words: "parties are very rare btw, never really an issue." Terrace noise over the bedroom is minor: disclose it briefly, and a simple acoustic terrace build-up is enough. B2 still applies. Keep acoustic glazing on F-G01. Option S stays only if it is cheap to keep consistent; otherwise drop it.
- **Open kitchen allowed:** "Also wouldn't mind an open kitchen if that makes everything better." Watch for Indian cooking smoke and smell (a strong ducted hood, and a closable wet/dirty kitchen for heavy frying), the hob staying in the SE with the cook facing E and out of view of the main door, and storage. Our call whether it improves the design; re-score honestly if used.
