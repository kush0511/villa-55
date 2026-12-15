# DESIGN.md: West Villa 55 interior redesign (owner: A)

The design data is `CAD/3D/source/review/house_redesign.json`, built by `CAD/3D/tools/redesign_build.py`. Areas are the clear floor areas measured by B's checker (`CAD/3D/tools/check_redesign.py`), net of voids and stair openings, not declared values.

Plan metres, house.json frame, y = 0 at the street. On the building grid the door side (-x) is N, +y is E, +x is S and -y is W. True bearings are about 28° clockwise of that grid. The owner's Andhra report reads rooms on the true compass, so Vastu is scored there (B, `scores.md`). The grid reading is secondary.

v6 answers the adversarial review of 43e285b (`team/REVIEW_43e285b.md`) and the owner's two decisions:
- **Option M:** the main suite stays in the first-floor SW.
- **Open kitchen allowed:** considered and not used for the hob kitchen. See "Kitchen" below.

v8 (after the v7 review) clears the route from the guest bed to G-D9. See "Guest bath" and the decision log.

v7 answers the reviewer's v6 verdict (NO-GO as drawn, GO after 4 fixes):
- the guest basin moves to where it has 0.80 m clear in front;
- the three sliding doors with nowhere to park become hinged, outward-opening doors;
- the hob gets a 0.8 m standing bay;
- the main-bath shaft grows to 1.40 × 0.90 m (1.26 m², the NBC 8.2.5(b) size), topped by a rooflight box.
It also takes the quick items: F-D4, the stack drawn, the transfer figure, a main-suite wardrobe on the fin wall, a shower screen and the disclosures. The checker now tests clear space in front of every fixture and where each sliding door parks.

## The idea in four lines

1. **The core moves to the blind +x side.** The stair and lift go to the +x middle band, away from the view side. The -x frontage and the glazed corner, which see the park, become living space.
2. **The couple live on the first floor.**
   - The main suite is in the SW, and the Park Lounge keeps the glazed park corner. The study and tea pantry are on the same floor.
   - The lift links them to the ground-floor kitchen, living, dining and pooja.
3. **The ground floor is for hosting.**
   - The foyer opens to the open Brahmasthan hall. Living + dining sit at the rear, the kitchen in the SE and the pooja in the NE.
   - The guest suite's accessible bath is also the visitors' WC. That suite is the couple's step-free fallback.
4. **The second floor is for family and the occasional party.** It has Bedroom 4, a bath shared through a lobby, the party lounge opening onto the terrace, and the laundry and bar pantry. The owner: "parties are very rare btw, never really an issue."

## Room schedule (measured, v7)

| Level | Room | Clear area | Notes |
|---|---|---|---|
| G | Foyer | ~6.4 m² | Shoe cabinet. A jaali screen at x 3.42–3.52 keeps the door from looking into the living room. |
| G | Hall (Brahmasthan) | ~11.9 m² | Open; nothing built in the centre cell. |
| G | Living + dining | ~16.3 m² | Behind all of G-W06. The dining table is 1.0 × 2.4 m for 8 and extends to 3.0 m for 10 (to y 12.3), west of the lift wall and clear of the lift's turning square. |
| G | Pooja | 1.91 m² | NE, with the G-W07 window. The worshipper faces E. Nothing wet is above. |
| G | Stair and lift landing | ~4.8 m² (checker split; declared rect 4.42) | Open-fronted joinery under the stair: a 0.9 m low store under the half-landing, and 1.8 m shelving from y 6.85, where the soffit is ≥ 1.9 m. |
| G | Kitchen | 9.22 m² | Closable wet kitchen. Usable floor: galley 6.3 + niche 1.2 + servery strip 1.8 m². See "Kitchen". |
| G | Light slot | ~3.0 m² | A 0.9 m-wide planted strip behind G-W03, roofed by the walk-on glass passage two floors up. Glass door G-D7 from the kitchen niche. |
| G | Guest anteroom | ~1.6 m² | A straight lobby, 1.05 × 1.5 m. G-D4 from the hall is in line with G-D5 into the bath (the visitors' route). G-D6 leads to the bedroom. |
| G | Guest bath (dual-use) | 4.45 m² | Accessible fallback. See "Guest bath". |
| G | Guest bedroom | 10.28 m² | G-W01 + G-W02. Bed head S. G-D9 opens straight into the bath, reached by a 0.9 m route past the bed's foot. One wardrobe, plus a loft over the entry strip. |
| F | Park Lounge | 25.6 m² net (28.2 gross) | Keeps the glazed park corner (F-G02, F-G03) and F-W03. Usable: about 12 m² of seating in the main room, a 4.6 m² corner bay and a 2.9 m² leg. The rest is the light-well hole (2.6 m²) and the route past it to the suite and the landing. |
| F | Main bedroom | 15.44 m² | L-shaped. The SW part holds a 1.52 m queen bed with its head E and 1.1 m / 0.95 m clear at the sides, but only 0.62 m at the foot. The fin zone behind the solid street fins holds a 2.18 m wardrobe on the fin wall (x 3.97–6.15) and, in front of it, a clear 1.5 m turning square (x 4.95–6.45, y 2.25–3.75). Openings: F-G01 to the balcony (acoustic glazing; its sliding leaf is at the -x end, `design.door_leaves`) and F-W11 (+x, sill 1.5). |
| F | Main bath | 4.32 m² | Level wet room, 1.88 × 2.30 m. WC 0.47 m off the side wall, facing N. Wall-hung basin. Level shower with a fixed 0.8 m glass screen on its +x edge (x 3.55, y 4.05–4.85), clear of the basin's standing space. The WC keeps 0.60 m clear in front. 0.90 m hinged door F-D1, opening out into the bedroom. Ventilation and daylight: a 1.40 × 0.90 m (1.26 m²) shaft open to the sky through a rooflight box on the S terrace (NBC 12.4.3 and the 8.2.5(b) table size), plus the frosted clerestory F-I2 to the lounge; a ducted extract fan is kept as a backup. |
| F | Dressing | 1.44 m² | A 0.9 m walk-in closet in the slot strip, lit by F-W07, with 0.4 m shelving from y 6.02. |
| F | Bedroom 3 | 15.34 m² | F-W04 + F-W06 bay. Queen bed, head E, 0.65 m clear each side. Wardrobe on the -y wall. |
| F | Bath 3 | 4.13 m² | 1.76 m wide. WC and basin in line on the -x wall. Level shower in the bay under a frosted F-W05. The door opens outward. |
| F | Study | 9.33 m² | Over the kitchen (dry). Door F-D6 from the landing. The desk runs across the F-W08 strip, facing the slot and the internal window F-I1. |
| S | Party lounge | ~18.9 m² | S-G02 to the terrace, plus S-W06 and S-W07 (the L corner window, now complete). |
| S | Bath 4 lobby | 2.16 m² | Doors to Bath 4 (opens outward) and to Bedroom 4 (lockable). |
| S | Bedroom 4 | 12.93 m² | S-W01 + S-W03 bay. Queen bed. |
| S | Bath 4 (dual-use) | 4.13 m² | As Bath 3, stacked on it. |
| S | Laundry, bar pantry and store | 7.45 m² | S-W05. The washer and sink sit over the F study: washer on a drip tray, tanked floor with a floor trap. |

- **Lofts:** at 2.2 m (NBC 12.5.1 headroom below) over the guest bath and anteroom, the main bath (clear of the shaft), the dressing, Baths 3 and 4, and the S lobby. Doors under lofts are 2.1 m high.
- **Roof equipment:** the overhead tank (~1,600 L, ≤ 0.85 m high) and the solar heater sit on the roof over the stair, below the parapet line.
- **Roof access:** a steel cat ladder from the S passage at x 9.32–9.77, y 9.95–10.35, with a retractable handhold post and nothing fixed above the parapet (`design.roof_access`).
- **Four qualifying bedrooms**, each enclosed, with its own door and window, at least 9.5 m² and 2.4 m wide: Guest bedroom (G) 10.28, Main bedroom (F) 15.44, Bedroom 3 (F) 15.34, Bedroom 4 (S) 12.93.
- **Developer's comparison:** the developer's Suite-01 was about 28.4 m² (20.1 + 3.2 + 5.0). Our main suite is 21.2 m² (bedroom 15.4 + bath 4.3 + closet 1.4).

## Stair and lift

- **Stair:** box x 6.47–8.72, y 5.10–8.62, the same on every storey.
  - Treads and risers: 19 risers of 160 mm (160.5 from F to S) and 280 mm treads (2R+T = 600).
  - Flights and landing: two 1.00 m flights of 10 and 9 risers (NBC maximum 12), with a 1.00 m half-landing at the -y end.
  - Direction: the ascent is clockwise.
  - Headroom: at least 2.86 m (G–F) and 3.05 m (F–S), measured as the least clearance over any step (checker and core.svg agree).
- **Why the half-landing stays at 1.00 m.** NBC Annex B-6.3.1(e) asks for 1.2 m, but NBC 13.1.2 makes the accessibility annex advisory for private homes, and the lift is the accessible route. A 1.2 m landing in this box would cost 20 mm on every tread (0.26 m). For elderly owners going down, the deeper tread matters more.
- **Guards:** 1.0 m guards on every landing and around the well, and 0.9 m handrails on the flights.
- **Stair gate:** a self-closing 1.0 m gate across the head of each descending flight on F and S, facing the lift door 1.5 m away (`design.stair_gates`).
- **Glass facing the stair opening:**
  - S-G01 is fixed, non-opening laminated glass, rated as the guard.
  - The S-G02 panels in front of the F–S half-landing void are made fixed, with a 1.0 m rail on the mullions. The facade is unchanged.
- **Lift:** shaft outer x 5.76–7.66, y 9.85–11.95; clear 1.60 × 1.80; car 1.10 × 1.40.
  - The 0.90 m door is at x 6.26–7.16 on every floor.
  - The 1.5 × 1.5 m turning square in front of each door is 100% clear.
  - Overhead above S is 2.89 m: use a low-overhead home lift, or a roof upstand under 0.9 m, hidden by the parapet.

## Kitchen (reviewer B1, and the owner's open-kitchen offer)

- **Plan.** A closable wet kitchen with a parallel galley.
  - The kitchen is entered from the landing through its niche (G-D3 at x 8.72, y 8.90–9.80), and the niche also leads to the green slot (G-D7).
  - Run A, on the +y wall, is 1.49 m: the sink sits under G-W05, and the hob is in the SE corner with the cook facing E and a ducted hood to +x.
  - Run B, on the +x wall, is 0.65 m (v7). It stops at y 11.60, which leaves a 0.8 m standing bay in front of the 0.6 m hob.
  - Run C, on the lift wall, holds the fridge, a tall pantry and 0.58 m of counter.
  - The aisle is 0.91 m.
  - The pantry is out of the niche, so G-D7 is usable.
- **Servery and windows.**
  - The strip behind the lift is a clear 1.0 m servery passage to G-D2, which opens to the dining room. The hob-to-table route is about 3.9 m (v7; it was about 7 m in v5).
  - Three windows on two walls: G-W05 (+y), G-W08 (+x, moved to y 10.15–10.90, clear of the developer's pipe niche) and G-W09 (+y, in the servery).
- **Honest size.** The usable kitchen is about 6.3 m² of galley, plus the niche and the servery passage. As drawn, kitchen and utility were 13.8 m². The galley is boxed at 2.1 m wide between the lift and the +x wall.
- **Open kitchen: considered, not used for the hob kitchen.**
  - Opening it does not change its 2.1 m width.
  - Its only open side is the landing, which is the open stair and light-well. Tadka smoke and smell would be drawn up the stack-ventilated core into F and S.
  - So the hob stays behind a door. The hob is also out of view of the main door, because the lift blocks the sightline.
- **The coordinator's open-kitchen scheme (show kitchen with island open to living/dining, closable scullery with the hob in the SE), checked by A, B and C after 69a09c5 and rejected:**
  - *Island or peninsula in the living/dining (16.3 m², 3.54 m wide).* A 0.6 m peninsula on the lift wall plus a 0.9 m aisle pushes the table to x 3.3–4.3. That costs about 2.9 m² and the table for 10, and leaves about 1.1 m for the sofas. It has no hob, so it is a counter, not a kitchen.
  - *Swap the lift and kitchen bands.*
    - The leftover scullery is 1.07 m deep, which is unusable, so the hob goes into the open room.
    - G-W05, G-W08 and G-W09 are lost or stranded.
    - On S the shaft runs through the open-air passage.
    - The lift's 1.5 m square hits the stair foot.
    - The lift door collides with F-D6 and S-D3.
    - The study drops to about 7.4 m².
    - B scores it about 7.28 against 7.44 (Kitchen 7.0, Storage 7.0), with Vastu unchanged at 98.5.
  - *Counter in the 1.0 m servery strip.* It leaves a 0.4 m aisle, which is the v5 B1 fault.
  - *Island in the hall.* It breaks the Brahmasthan (Vastu row 9).
  - *Taking the guest wing.* It loses the 4th bedroom.
  - Root cause: the lift shaft sits between the only 2.1 m kitchen band and the dining room. v6 is unchanged.
- **The reviewer's lift shift to x 4.9–6.8, checked and rejected.** It would make a 2.97 m-wide kitchen, about 2.5 m² more. But:
  - F/S: the lift would land on Bath 3 and Bath 4 and on Bedroom 3's leg, and the lift landing would need x 5.1–5.76 of Bedroom 3. Bedrooms 3 and 4 would drop to about 11 and 9.5 m². Baths 3 and 4 would lose their stacked position, and the only free spot behind the lift is over the kitchen strip, which is a FAIL.
  - G: the living + dining would lose about 1.8 m².

## Guest bath, the accessible fallback (reviewer B1)

- **Shape.** An L. The main part is 1.8 × 1.95 m. A 0.6 m leg reaches G-W04, which gives the bath its wall to outside air (NBC 12.4.3). In v7 the leg is just the window bay. The wall-hung basin moved to the -x wall of the main part, at y 2.45–2.95, with 0.80 m clear in front (in v6 it had 0.13 m).
- **Fixtures.**
  - The WC is on the +x wall facing N, 0.54 m off the -y wall, with 1.22 m of clear transfer space on its +y side.
  - The level shower is in the SW corner, with a fold-down seat.
- **Doors.**
  - G-D9 is a 0.9 m hinged door straight from the bedroom, opening out into it, so the night route has no turns.
  - G-D5 is a 0.9 m hinged door from the lobby, opening out into the lobby, for visitors. The hall door G-D4 is re-hung to open into the hall, so the two leaves never meet.
  - In v6 these were sliding doors with no wall to park against.
  - Both sides lock.
- **Reaching G-D9 (v8).** v7 left only 0.27 m between the bed's foot and the wardrobes, so G-D9 could not be reached. v8 deletes the wardrobe at the bed foot's +y end. Its storage moves to a loft at 2.2 m over the entry strip (x 6.92–7.82, y 3.25–4.95), which leaves a clear 0.9 m route from the bed's +y side, past the foot, to G-D9. One wardrobe remains, at the -y end.
- **Wheelchair use, honestly.**
  - With the bed as drawn, the 0.9 m route works on foot.
  - For a wheelchair, swap the 1.8 m bed for a 1.52 m queen turned head to +y at about x 8.20–9.72. That leaves a 1.28 m clear strip from the bedside to G-D9. It is moving furniture, not building work.
  - G-D5 from the anteroom works on foot but not in a wheelchair: there is no space beside the door to pull it open. From a wheelchair the bath is used through G-D9.

## Porch service door (reviewer B3)

- **Steps.** The ground floor is 0.38 m above the porch.
  - Outside G-D8 there is a 0.9 × 0.9 m landing at floor level.
  - Three 127 mm risers (matching the main entry steps) run down along -x (`design.service_steps`).
- **Cost.** Parking bay 2 shortens from 4.94 m to 4.0 m, which takes a compact car.
- **Accessibility.** G-D8 is not step-free. The step-free route into the house remains the main door's fixed steps (not step-free either) or a future platform lift. This is disclosed, not solved.

## Light (honest claims)

1. **Brahmasthan light-well**, x 4.10–5.30, y 5.80–8.00.
   - It is cut through the F slab, with walk-on glass at S. The roof lantern has vertical glazing on the true N/NE faces, a 0.85 m upstand (under the 0.9 m parapet line), 0.55 m of glazing, an insulated opaque top and opening vents.
   - What it does: it lights the F lounge and the S lounge round the well, and drives stack ventilation.
   - What it doesn't: the ground-floor hall, 9 m below, gets little daylight from it. The hall is lit mainly by the foyer and living glass.
2. **The light slot**, x 8.87–9.77.
   - At G it is a 0.9 m-wide planted strip behind G-W03, mostly roofed by the S walk-on glass. G-W03 is its real light source, and the stair borrows light through G-I1.
   - At F the void runs y 6.82–8.45. The study borrows light through F-I1 and has F-W08, with the walk-on glass overhead.
3. **Rooms without a window of their own:** only the F main bath. It gets daylight and air through its 1.26 m² shaft and the rooflight box above it.
4. **+x/+y windows (owner-approved):** G-W08, G-W09 and F-W11 face SSW or ESE. G-W08 and F-W11 get a deep reveal or an external louvre.

## Main suite (Option M, owner's decision)

- **Terrace above the bedroom.** The S terrace is above the main bedroom. The owner says parties are rare, so the remedy is a simple acoustic terrace build-up (resilient layer under the screed and tiles) and the street-side acoustic glazing on F-G01.
- **Bed head and the stair.** The bed head backs the 230 mm acoustic wall to the stair half-landing, so footsteps may be heard. The landing tiles go on a resilient underlay, and the stringer is isolated from that wall.
- **Bed clearance.** The bed has 0.62 m at its foot, against the fixed balcony glass, because the SW part is 2.64 m deep. Both sides are clear (1.1 m and 0.95 m), so nobody needs to pass the foot.
- **Bath ventilation and services** (`design.vent_shafts`):
  - The shaft is 1.40 × 0.90 m (1.26 m²), at x 2.50–3.90, y 3.00–3.90, over the basin and the front of the shower. That meets the NBC 8.2.5(b) table (1.2 m², 0.9 m least side). The ceiling well is open, with insect mesh only. The bath loft is x 3.90–4.80.
  - On the S terrace it ends in a guarded rooflight box, 1.0 m high, under the 1.05 m parapet and not seen from the street. The lid is fixed obscured laminated glass rated to carry a person (people will sit on it), and three sides have rain-proof louvres of about 0.65 m² free area. The box is 0.88 m clear of the S-G02 glass, so the glass can be cleaned. It takes about 1.3 m² of terrace, and the slab opening needs trimmer beams.
  - A ducted extract fan stays as a backup.
  - The bath slab is depressed 120 mm, which shows as a 120 mm downstand panel in the porch ceiling below.
  - The soil stack drops in a cased duct on the porch face of the hall wall at about (2.58, 4.82), between parking bays 1 and 2, to the inspection chamber. It is drawn as ground furniture `stack`.
  - The porch beam layout must be confirmed with the developer's structural drawings.

## Decision log

- **D1 (3/3):** core in the +x middle band; floor landings at the +y end of the stair; lift west of the band.
- **D2 (3/3):** main suite on F-SW. The owner confirmed it as Option M in v6.
- **D3 (3/3):** Brahmasthan light-well at x 4.10–5.30.
- **D4 (3/3):**
  - the living/kitchen line at x ≥ 5.76;
  - nothing wet over the hob or the pooja;
  - the S terrace door at x < 6.47;
  - S-W06 closes the as-drawn gap.
- **v1 → v4:**
  - the lift enlarged and moved +y;
  - Baths 3 and 4 behind the bay windows;
  - the study grown to 9.33 m²;
  - the S lobby making Bath 4 dual-use;
  - lofts and the under-stair store;
  - the tank and solar heater over the stair.
- **v4 → v5 (facade relaxation):**
  - porch service door G-D8;
  - G-W08, G-W09 and F-W11;
  - main suite from 18.4 to 21.2 m², with the bath moved into the back of the lounge's front zone.
  - Option S (the suite across the street front) was offered and the owner chose M, so it is dropped.
- **v5 → v6 (the review):**
  - accessible guest bath with G-D9;
  - Baths 3 and 4 widened to 1.76 m, with outward doors;
  - the galley kitchen and servery passage;
  - the study door and desk;
  - G-D8 steps;
  - the main-bath vent shaft;
  - stair gates;
  - 1.0 m guards;
  - lofts at 2.2 m;
  - S-W07;
  - S-G01 made fixed;
  - roof access;
  - queen beds;
  - honest light claims;
  - the dining table for 8–10.

- **v6 → v7 (the review of 9194b58):**
  - guest basin to the main part of the bath;
  - F-D1, G-D5 and G-D9 hinged, with G-D4 re-hung;
  - hob bay 0.8 m;
  - main-bath shaft at 1.26 m² with a rooflight box;
  - F-D4 at x 4.70–5.60;
  - suite wardrobe on the fin wall;
  - shower screen;
  - stack drawn;
  - new fixture-front and sliding-door tests in the checker.
- **v7 → v8 (the review of b1d1b12):**
  - guest wardrobe at the bed foot removed, with its storage moved to a loft, so G-D9 has a 0.9 m route;
  - honest wheelchair wording: turn the bed for a 1.28 m strip, and G-D5 is on foot only;
  - shower screen drawn on x 3.55;
  - rooflight lid rated for a person;
  - G-W09 note corrected;
  - checker test for a clear path from each bed to its en-suite door.

- **Notes for the reviewer's scripts on v7.**
  - fixtures.py reports the hob at "0.01 m clear (-y)". The script measures from the hob's own edge (y 12.40), which sits 0.034 m inside run A's front edge (y 12.366), so its first strip hits the counter the hob is set into. Measured from the counter front, as a cook stands, there is 0.77–0.79 m clear down to run B's end at y 11.60.
  - clash.py flags only artefacts:
    - fixed glass: F-G02 and F-G03, and F-G01 apart from its door_leaves leaf;
    - windows: G-I1, F-I1, F-I2 and S-W04;
    - F-V1, the ceiling opening;
    - S-G02, where the rooflight box, 0.88 m off the glass, clips the 0.9 m zone by 0.025 m² far from the opening leaf at x 4.97–6.05.

## Accepted costs

- **Main suite size.** It is 21.2 m², against the developer's 28.4 m².
- **Kitchen.** About 6.3 m² of galley, against 13.8 m² of kitchen plus utility as drawn.
- **Parking bay 2** is 4.0 m.
- **The 0.62 m bed foot.**
- **Bath 3 and Bath 4 over the G living/dining room.** Each has a 120 mm depressed, tanked slab with an accessible soffit trap. The living ceiling drops locally to 2.77 m (NBC 12.2.1 asks for 2.75 m). The stacks drop in a duct beside the lift.
- **The laundry over the study.**
- **Open-plan ground floor.** The foyer, hall, living + dining and landing form one region, divided by the jaali screen and the foyer wall.

## Where the score stops

The reviewer puts the honest ceiling for this arrangement at about 7.6–7.8. It says "much higher than 6.9" needs the SW bedroom, the terrace or the porch to be relaxed. We agree on the mechanism. B scores v7 at **7.44** (as drawn 6.17, light-touch 6.89). The reviewer scores v6 at 7.17 as drawn and 7.39 after the four fixes that v7 makes. B's only row above the reviewer's is Storage (+0.5), for the 2.18 m fin-wall wardrobe added in v7. Vastu is **98.5/114 on the true compass** (101.0 on the grid, secondary), and the reviewer agrees. B's point-by-point answers to the reviewer's per-row numbers are in `scores.md`. The binding constraints are:

- **Kitchen:** the 2.1 m band between the lift and the +x wall.
- **Suite depth:** the fixed balcony line and the half-landing.
- **No garden:** the fixed porch, setbacks and terrace.
- **Entry steps:** fixed.
- **Bath 3 and Bath 4 over the living room:** the only stack positions.
- **Vastu on the true compass:**
  - the plot's 28° skew puts the main bedroom mostly in true W;
  - Baths 3 and 4 fall in true SE;
  - the stair falls in true SW.

## Open questions for the developer and the authority

1. **F-W03.** house.json puts F-W03 at x 0.72, y 5.1–8.85 (full height, overhanging the porch). PDF p.2 shows the wall at x ≈ 1.67, with glazing only over y ≈ 7.3–8.85. The lounge's side view depends on which is right.
2. **Bye-laws.** Devanahalli is likely under BIAAPA and the local body, not BBMP. Confirm which building bye-laws apply (setbacks, shaft sizes, loft rules).
3. **Main-bath shaft.** At 1.40 × 0.90 m (1.26 m²) it now meets the NBC 8.2.5(b) table. Confirm the trimmer beams round the terrace slab opening, and that the authority accepts a louvred rooflight box as "open to the sky". The extract fan stays as a backup.
4. **Porch structure.** Beam layout and the sunk-slab position over the porch, from the developer's structural drawings.
5. **Lift.** Overhead of 2.89 m: confirm with the supplier.
