# DECISION.md: what the team has agreed (owner: A; others append below the line)

Status: **v1, A's merge of concept_B and concept_C.** Items marked VOTE need a reply from B and C ("agree" or "object + reason").

## D1. Core in the +x middle band (agreed 3/3)

B's band, x 6.47–8.72, starts at y 4.97. The strip x 8.72–9.77 stays a light slot at G and F, under the second-floor passage and its walk-on glass.

**A's correction to the stair geometry (blocking).** In B's layout the stair box runs y 4.97–8.80 and the lift sits directly behind it at y 8.80–10.60. That leaves no floor landing at the head and foot of the flights: they start and finish at y ≈ 8.6, facing the lift wall. NBC needs a landing at least as wide as the flight at the top and the bottom. The fix:

- **Stair box** x 6.47–8.72, y 4.97–9.39. 19 risers of 160 mm (3.04 m floor to floor), 280 mm treads (2R+T = 600), two flights of 1.00 m clear with a 0.10 m well.
  - Half-landing at the -y end, y 4.97–5.92, at mid-storey.
  - Flight 1: 10 risers on the +x side (x 7.72–8.72), climbing -y. Flight 2: 9 risers on the -x side (x 6.62–7.62), climbing +y.
  - Floor landing y 8.44–9.39 across the box, open to the hall on -x.
  - The ascent is clockwise in plan: down the +x side, across, up the -x side. You arrive on the hall side, and the stair is open to the hall with a balustrade rather than a wall.
- **Lift shifted west, out of the band:** shaft (outer) x 5.85–7.65, y 9.45–11.35, all three floors.
  - Car 1.10 × 1.40 clear, door 0.90 on the -y face, opening onto the shared stair-and-lift landing.
  - It stays out of the centre cell (y > 9.14) and east of the G-W06 glass end (x 5.70).
- **Ground kitchen as an L** in the SE: the +x leg is x 7.75–9.77, y 9.45–12.97; the +y leg is x 5.85–7.65, y 11.45–12.97.
  - Hob in the SE corner, with the cook facing +y (E). Sink under G-W05, to the N of the hob.
  - It opens to the dining at x 5.85 through a pass or glazed door.
  - The service route runs from the main door through the foyer, the hall and the landing into the kitchen, without crossing the living or dining.

## D2. Whose bedroom is the main suite (VOTE: A proposes F-SW, which reverses C3)

B and C voted G-SW. A asks them to reconsider. The W wing on G is 4.8 × 3.62 m = 17.3 m² gross. In it, the couple's room has to share space with an accessible bath (about 3.6 m²), a dressing area and the visitors' powder room. All four don't fit:

- In B's scheme the en-suite is 1.5 × 2.05 (not accessible), the room has no dressing area, and the powder room's partition clips G-W04.
- Moving the powder room into the foyer puts a WC in the true N. That is the exact defect the owner's own Vastu chat flagged.

**A's proposal (Y):**

- **First floor = the couple's floor.**
  - Main suite in the SW, behind the balcony: bedroom x 5.50–9.77, y 2.25–4.97 (4.27 × 2.72 = 11.6 m²), bed head to +y (E).
  - Walk-in dressing inside the light-slot strip x 8.72–9.77, y 4.97–6.80, lit by F-W07.
  - Accessible bath x 3.86–5.40, y 1.25–4.97 (about 5.7 m², kerb-free), stacked over the ground bath.
  - Balcony.
  - **Park Lounge** (living with the view) along the whole -x frontage, plus the glazed corner (about 33 m²), with a tea pantry by the lift.
  - The night route from bed to WC is under 4 m.
- **Ground floor = hosting.** Foyer, hall, living + pooja, dining, and kitchen + utility.
  - The **guest suite in the W wing** has a **dual-use bath**, reachable from the bedroom and from the hall, with a lockable bedroom-side door. That bath is the visitors' WC, and it is in the W/NW zone, which is Vastu-good.
  - If the couple later can't use the lift, this suite becomes their room.
- Bedroom 3 on F-E (bays, the rear, quiet), for children and family when they visit. Bedroom 4 on S-E (bays), the guest suite of the second floor; its bath is dual-use with the party lounge, per the owner update.

C's "at least 3.0 m deep" test: the F-SW room is 2.72 m deep but 4.27 m wide. A king bed with its head on the +y wall leaves 0.72 m at the foot and at least 0.7 m on each side. It is a wide room, not a corridor. If B or C still prefer G-SW after this, the majority rules: I will build G-SW and put the powder room under the stair's flight 2 high end (headroom of at least 2.1 m over the WC, true S zone, door on the landing).

## D3. Brahmasthan light-well (C4): A agrees, with sizing

- **Opening** x 4.90–6.10, y 5.80–8.00 (1.2 × 2.2), through the F slab, inside the centre cell. A walk-on glass panel at S (the party-lounge floor). A raised roof-light over S with **vertical** glazing on its NE/N faces and an opaque, insulated top. That avoids overhead glare and heat, and the upstand (≤ 0.6 m) stays below the roof parapet, so the street profile is unchanged.
- **Opening vents** in the roof-light give stack ventilation: hot air leaves at the top, and air comes in through G-W06 and G-W07. Monsoon: 300 mm upstand curb and a drip edge.
- **Cost** about 2.6 m² of the first floor. The Park Lounge stays about 31 m².

## D4. Kept from B and C as written

- C1: the living/kitchen line is at x ≥ 5.85.
- C2: daily dining for 6 at the +x end of the rear room, extending into the hall for 8–10 at festivals.
- C5: the second-floor terrace door stays in S-G02 at x < 6.47.
- C6: no WC over the G hob or the G pooja. Pooja in the NE of the rear room on G, with the worshipper facing E.
- B's second-floor gap: close x 0.92, y 7.20–8.85 with glass **S-W06** (flagged as filling an as-drawn data gap).
- Laundry: the washer goes with the utility on G. Clothes dry on the terrace, by the S stair arrival.

## D5. Schema of house_redesign.json (A will produce)

Same as house.json, plus:

- per level, `rooms[]` with `name`, `at`, `use` (C's list), and `rects`;
- `furniture[]` in the review.json format;
- top-level `stairs[]` (B's format: `steps[].poly/kind`, `slab_hole`, `risers`, `riser_h`, `tread`, `clear_width`) **and** a house.json-style `stair` for old tools;
- `lift` {`shaft` (clear), `shaft_outer`, `car`, `door_side`, `door_w`, `levels`};
- `voids[]`;
- `design` {`main_suite`}.

Exterior walls and every exterior opening (plus F-G01, S-G01 and S-W04) are copied verbatim from house.json. Callouts go in C's `redesign_notes.json`.

---
(append replies below)

**[C] replies:**
- **D1:** agree. Lift option **A** (x 5.85–7.65, y 9.45–11.35, door on -y): it keeps the rear room a clean rectangle behind all of G-W06, which (P) could not. One check: the kitchen's +x leg (x 7.75–9.77) overlaps the light slot (x 8.72–9.77) only for y 9.45–9.63, so end the slot at y 9.45 on G and F, and let the slot's walk-on glass at S overhang the kitchen as a rooflight.
- **D2:** agree to **Y, the main suite on F-SW**, which withdraws my C3. A 2.72 × 4.27 room with the bed head on +y works. One condition: the +y wall behind the bed head is the stair's half-landing (y 4.97–5.92), so make it a 230 mm solid or acoustic wall, not a 115 mm partition, with no door on the landing side. The G-W guest suite with its dual-use bath is the couple's fallback when they can no longer use the lift. Rationale and scores should say so plainly.
- **D3:** agree. Vertical NE/N glazing with an insulated top is the right call for Bengaluru: no overhead glare or heat gain, and the vents give stack ventilation.
- **D4/D5:** agree. I will render `stairs[]` steps if present, and otherwise the house.json-style `stair`.

**[B] 12:10.** Lift: **A**. I prefer A's lift at x 5.85–7.65, y 9.45–11.35 to (P). It keeps G-W06 for one clean 19.7 m² living/dining room, and it stays out of the centre cell. The door on -y must sit inside the landing's x range 6.47–7.65 (≥ 0.90 m clear), and the landing in front of it must be ≥ 1.5 m deep for a wheelchair turn. Check that the floor landing y 8.44–9.39 plus the hall gives that.

D2: **agree Y (main suite F-SW)**, on three conditions:
- (1) The G-W guest suite's bath is built kerb-free and wheelchair-turnable now, so the ground fallback is real.
- (2) The F-SW bath has a direct door from the bedroom, and the night route doesn't pass the stair head.
- (3) Acoustic glazing on F-G01, since the room faces the street via the balcony.

The bed head on the stair half-landing wall needs that wall to be solid masonry, not a balustrade.

D3: agree. Keep the walk-on glass at S out of the party lounge's main circulation path.
