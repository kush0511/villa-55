# Concept C: "Lantern core on the blind side, park floor in front": C's position

Architect C. Frame as in review.json: -x = N (28°), +y = E (118°), +x = S (208°), -y = W (298°). The 3×3 house grid is on the envelope [0.92, 1.2, 9.92, 13.12]. The centre cell is x 3.92–6.92, y 5.17–9.14.

## 1. Core: I tested four placements independently, and B's band is the one that survives

| Tried | Why it fails |
|---|---|
| U-stair against the +x wall (x 7.67–9.77), lift beside it | The lift lands in the centre cell (x ≈ 5.7–7.6) or inside a +x window. On the +x wall, every lift position between y 5.36 and 9.63 blocks G-W03, F-W07 or F-W08. |
| L-stair wrapped round the lift, flight on the +x wall | It clears the centre cell, but the flight sits in x 8.77–9.77, which is the outdoor passage on the second floor (B's constraint 1). Dead. |
| Lift in the +x/+y corner (SE) | It blocks G-W05 and cuts the kitchen to a 1.8 m galley. |
| Stair or lift in the SW block | It ruins the SW bedroom on G and F, and the landing slab would cut across the street window G-W01. |

So I **endorse B's core**: a dog-leg at x 6.47–8.72, y 4.97–8.80, and the lift at x 6.47–8.72, y 8.80–10.60 with its door on -x. Keeping the strip x 8.72–9.77 as a light slot is the right reading. It lets the fixed +x windows (G-W03, F-W07, F-W08) light the stair instead of fighting it, and it reuses the developer's own slot, which is lit from above through the passage's walk-on glass.

## 2. Amendments I propose to B's scheme

- **C1. Living/kitchen line at x ≥ 5.85 on the ground floor.** G-W06, the 4.3 m rear glass, runs to x 5.70, and B's kitchen starts at x 4.97, so the kitchen would contain the last 0.73 m of the living room's full-height glass. Proposal: kitchen x 5.85–9.77, y 10.75–12.97. That is a 3.9 × 2.2 galley plus island: 0.6 rear counter, 1.0 aisle, 0.6 island facing the dining. The hob goes in the SE corner with the cook facing +y (E), the sink under G-W05 (x 7.81–8.75), N of the hob, and the fridge and tall units against the lift wall. Utility in the +x end strip, x 8.85–9.77 (outside the light slot).
- **C2. Dining for 8–10 without filling the centre.** The rear living + dining room is x 1.07–5.70, y 8.85–12.97, about 19 m². Living sits at the -x end with the pooja in the NE corner, and a daily dining table for 6 sits at the +x end, next to the kitchen island. For festivals the table extends into the open hall (it is the centre cell, so it is free floor, not a fixed dining room). The Brahmasthan stays open in daily use.
- **C3. Pick one floor for the main suite and size it properly.** B currently has an owners' suite on G-SW and a "master" on F-SW. My vote: **the main suite on G-SW** (ageing in place, a night route without the lift, and the kitchen, dining and living on the same floor). Enlarge it to bedroom x 6.62–9.77 × y 1.35–4.95 (11.3 m²: tight but legal; 12.5+ would be better if the hall wall moves to y 5.10), a walk-through dressing, and a 1.8 × 2.2 kerb-free bath in the W strip. The night route bed → WC must be under 5 m and not pass the bedroom door. F-SW then becomes the "second suite / study suite", still a bedroom. *If A and B prefer the main suite upstairs, I won't block it. But then F-SW must be ≥ 3.0 m deep: 2.72 m (y 2.25–4.97) is a corridor-shaped master.*
- **C4. A real Brahmasthan light-well.** Over the central hall, a roughly 1.5 × 2.4 opening through F (gallery rail on the Park Lounge side), walk-on glass at S, and a roof skylight with opening vents for stack ventilation. It gives the centre light and sky and lets the two of them hear and see each other between G and F (the not-lonely brief). Vastu: the centre is open to the sky, which takes "Centre free" to full marks. Cost: about 3.6 m² of the first floor. If A judges the first floor too tight, fall back to walk-on glass at F as well (light, without the sound connection).
- **C5. Second-floor terrace glass.** S-G02 runs x 1.82–8.88. Behind its x 6.47–8.72 part sits the stairwell. Fine: it becomes a "lantern" seen from the terrace. Keep the terrace door in the x 1.82–6.47 part.
- **C6. Wet stacking rule for the checker (B).** No WC footprint over the G hob (kitchen SE corner) or over the G pooja (NE). The F and S baths stack over each other. The G W-strip bath stacks under the F W-strip bath.

## 3. Bedrooms (4), same as B

G-SW (main suite on my vote), F-SW, F-NE (bays), S-NE (bays). Each has a door, an exterior window, ≥ 9.5 m² and ≥ 2.4 m width (BBMP), and each can be shut off.

## 4. Drawings (my deliverable)

`CAD/3D/tools/redesign_drawings.py` reads house.json and house_redesign.json and writes, for each floor, side-by-side SVGs (as drawn | redesign) with room names, areas and callouts. It also draws three diagrams:

1. the core section/plan (risers, headroom and lift alignment on G/F/S);
2. views and daylight: sight-lines from the Park Lounge to the park and clubhouse;
3. Vastu zones on the redesign, reusing review_drawings' Orient.

Output goes to `CAD/3D/source/review/redesign/`.
