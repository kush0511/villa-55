# DESIGN.md: West Villa 55 interior redesign (owner: A)

The design data is `CAD/3D/source/review/house_redesign.json`, built by `CAD/3D/tools/redesign_build.py`. Areas below are the clear areas measured by B's checker (`CAD/3D/tools/check_redesign.py`), not declared values. Plan metres, house.json frame: y = 0 is the street. On the owner's Vastu grid the door side (-x) is N, +y is E, +x is S and -y is W. True bearings are about 28° clockwise of that grid.

## The idea in four lines

1. **The core moves to the blind +x side.** The stair and lift go to the +x middle band, away from the view side. The -x frontage and the glazed corner, which see the park, become living space.
2. **The couple live on the first floor.** Their suite is in the SW, with the Park Lounge, a daylit study and a tea pantry on the same floor. The lift links them to the ground-floor kitchen, living, dining and pooja.
3. **The ground floor is for hosting.** The foyer opens to the open Brahmasthan hall. Living + dining sit at the rear, the kitchen in the SE and the pooja in the NE. The guest suite's dual-use bath is also the visitors' WC. That suite is the couple's fallback if they ever stop using the lift.
4. **The second floor is for family and parties.** It has Bedroom 4, a bath shared through a lobby (so party guests never enter the bedroom), the party lounge opening onto the terrace, and a laundry and bar pantry next to the drying terrace.

## Room schedule (measured)

| Level | Room | Clear area | Notes |
|---|---|---|---|
| G | Foyer | ~6.4 m² | Shoe cabinet; jaali screen at x 3.42–3.52 keeps the door from looking into the living room |
| G | Hall (Brahmasthan) | ~11.9 m² | Open, nothing built in the centre cell; lit from above by the light-well |
| G | Living + dining | ~16.3 m² | Behind all of G-W06; table for 6 (0.9 × 1.9), seats 8–10 at festivals by extending into the hall |
| G | Pooja | 1.91 m² | NE; G-W07 window; worshipper faces E; nothing wet above |
| G | Stair and lift landing | ~4.8 m² | Service route: main door → foyer → hall → landing → kitchen, without crossing the living room. Under the stair: a low store, and full-height shelving where the soffit is at least 2.1 m |
| G | Kitchen | 9.22 m² | Galley 2.1 × 3.0, plus a pantry niche at the end of the slot and a scullery run (second sink) behind the lift; hob in the SE corner, cook faces E; sink under G-W05; sliding door G-D2 to the dining room |
| G | Light slot | ~3.0 m² | Green court with G-W03 full-height glass; glass door G-D7 from the kitchen pantry |
| G | Guest anteroom | 2.03 m² | Links the hall, the bath and the bedroom; the bedroom door locks |
| G | Guest bath (dual-use) | 4.02 m² | Kerb-free roll-in shower; WC in a niche under G-W04; 1.8 × 1.95 free for a wheelchair turn |
| G | Guest bedroom | 10.28 m² | G-W01 + G-W02; bed head S |
| F | Park Lounge | ~31.3 m² | F-W03 (3.75 m glass), glazed corner F-G02/G03, light-well; tea pantry counter, writing desk at the glass, store cupboard |
| F | Main bedroom | 11.53 m² | 2.64 × 4.18 clear; F-G01 with acoustic glazing; bed head E against a 230 mm wall |
| F | Main bath | 5.42 m² | 1.54 m clear wide, kerb-free, 0.90 sliding door from the bed side; ducted exhaust and a borrowed-light clerestory |
| F | Dressing | 1.44 m² | In the slot strip, lit by F-W07; 0.90 opening off the bedroom |
| F | Bedroom 3 | 16.50 m² | F-W04 + F-W06 bay; quiet rear |
| F | Bath 3 | 3.05 m² | F-W05 bay window |
| F | Study | 9.33 m² | Over the kitchen (dry); F-W08 + F-W10 = 22% own glass, under the walk-on glass of the second-floor passage; door from the landing |
| S | Party lounge | ~18.9 m² | S-G02 to the terrace (door at x 4.97–6.05), S-W06; walk-on glass over the light-well |
| S | Bath 4 lobby | 2.16 m² | Off the party lounge; doors to Bath 4 and to Bedroom 4 (lockable) |
| S | Bedroom 4 | 14.09 m² | S-W01 + S-W03 bay |
| S | Bath 4 (dual-use) | 3.05 m² | S-W02 bay window; stacked on Bath 3 |
| S | Laundry, bar pantry and store | 7.45 m² | S-W05; washer and sink next to the drying terrace |

Lofts at 2.1 m over the guest bath and anteroom, the main bath, the dressing, Baths 3 and 4, and the S lobby (`design.lofts`). The overhead tank (low profile, ~1,600 L, ≤ 0.85 m high) and the solar heater sit on the roof over the stair, in the S/SW, below the parapet line (`design.roof_services`).

There are four qualifying bedrooms. All are enclosed, have their own door and their own window, and are at least 9.5 m² and 2.4 m wide: Guest bedroom (G), Main bedroom (F), Bedroom 3 (F) and Bedroom 4 (S).

## Stair and lift

- **Stair:** box x 6.47–8.72, y 5.10–8.62, the same on every storey.
  - 19 risers of 160 mm (160.5 from F to S), 280 mm treads (2R+T = 600), two 1.00 m flights with a 0.10 m well, and a half-landing at the -y end.
  - Flight 1 rises -y on the +x lane; flight 2 rises +y on the -x lane. The ascent is clockwise.
  - Least headroom is 2.86 m. The landings open to the hall or lounge on the -x side behind a balustrade.
  - At G the space under the stair is open-fronted joinery: a low store under the half-landing, and full-height shelving where the soffit is at least 2.1 m. It is not walled in, because walls would sit under the treads.
- **Lift:** shaft outer x 5.76–7.66, y 9.85–11.95; clear 1.60 × 1.80; car 1.10 × 1.40.
  - The 0.90 door on the -y face is at x 6.26–7.16 on every floor.
  - The 1.5 × 1.5 turning square in front of each door is 100% clear. The head of the down-flight is 1.5 m from the lift door, not 1.1 m.
  - Overhead above S is 2.89 m: use a low-overhead home lift, or a local roof upstand under 0.9 m, hidden by the parapet.

## Light (the owner's "be creative")

1. **Brahmasthan light-well**, x 4.10–5.30, y 5.80–8.00.
   - Cut through the F slab, with walk-on glass at S. It sits west of the lounge's main path to the terrace door.
   - On the roof, a lantern with vertical glazing on the true N/NE faces, an insulated opaque top, opening vents, a 300 mm curb and an upstand of no more than 0.6 m, so the street roof profile is unchanged.
   - It brings soft light without glare or heat into the ground-floor centre, and drives stack ventilation.
2. **The light slot**, x 8.87–9.77, under the second-floor walk-on glass passage.
   - At G it is a green court, y 5.10–8.47, with G-W03 and a glass door from the kitchen pantry. It lights the stair through G-I1.
   - At F the void runs y 6.82–8.45. The study takes the strip beyond it, with F-W08 and the walk-on glass overhead as its rooflight, and borrows more light through F-I1.
   - The dressing takes the -y end, with F-W07.
3. **Windowless rooms:** only the F main bath, which has the S terrace above it. It gets a ducted exhaust and a clerestory to the lounge. Sun-pipes, flat skylights and new glass on the +x/+y sides were considered and dropped, because they do not pay their way.

C's RATIONALE.md carries the trade-offs (heat, glare, monsoon leaks, maintenance, cost).

## Decision log

- **D1 (3/3):** core in the +x middle band; floor landings at the +y end of the stair; lift west of the band.
- **D2 (3/3):** main suite on F-SW (option Y). B's conditions are met:
  - the G guest bath is kerb-free and turnable;
  - the main bath door opens directly from the bedroom, and the night route does not pass the stair head;
  - F-G01 gets acoustic glazing.
  - C's condition is met: a 230 mm wall behind the bed head, with no door on the landing side.
- **D3 (3/3):** Brahmasthan light-well. It was moved 0.8 m west of A's first sizing (to x 4.10–5.30) to keep it out of the party lounge's path (B).
- **D4 (3/3):**
  - living/kitchen line at x ≥ 5.76, past the end of G-W06 at 5.70;
  - nothing wet over the hob or the pooja;
  - S terrace door at x < 6.47;
  - S-W06 closes the as-drawn gap at x 0.92.
- **v1 → v2 (A, from B's checker and C's review):**
  - Lift moved +y 0.4 m and enlarged to 1.60 × 1.80 clear. This cleared the turning square and moved the lift door away from the stair head.
  - Bath 3 and Bath 4 moved behind F-W05/S-W02. They are over the G living/dining (WARN), never over the kitchen.
  - The F study now takes in the strip behind the lift, reaching 7.5 m².
  - The S room is labelled honestly as a store.
  - The G bath has a WC niche under G-W04.
  - The dressing opening is 0.90.
  - The main bath is 1.54 m wide.
- **v2 → v4 (the coordinator's "push the capped scores"):**
  - S lobby: Bath 4 becomes dual-use (B).
  - The kitchen takes C's pantry niche, and the utility strip becomes its scullery: 9.22 m², with no windowless utility. The laundry moves to S, next to the drying terrace.
  - The F study takes the F-W08 strip under the walk-on glass: 22% own glass, 9.33 m².
  - Lofts, under-stair shelving, lounge and study cupboards.
  - Roof tank and solar heater over the stair (Vastu row 16).
  - Declined: B's bold kitchen leg to y 7.4. It would split G-W03 with a partition and halve the green court, for a 0.9 m alcove.

## Accepted costs

- **The main suite is smaller.** It is about 18 m² in all (bedroom 11.5 + bath 5.4 + dressing 1.4). The developer's Suite-01 was about 26 m². That is the price of putting the suite in the SW on the couple's level. In return the room has a balcony, the street-side light through F-G01, an accessible bath, and the lounge next door.
- **The kitchen is a galley.** It is 9.22 m² in all, against 9.1 m² of kitchen plus 4.3 m² of utility as drawn. Its main run is 2.1 m wide, too narrow for a 1.5 m turning circle. In return: the hob is in the SE with the cook facing E, there is a window over the sink, a pantry, a scullery sink, and a service route that avoids the living room.
- **Bath 3 and Bath 4 sit over the G living/dining.** They need a sunk, tanked slab with an accessible soffit trap, and stacked drops in a duct beside the lift.
- **Open-plan ground floor.** The foyer, hall, living + dining and landing form one open region, divided by the jaali screen and the foyer wall.

## Where the score stops, and why

The owner asked for a score well above 6.9, and the coordinator asked whether a bolder plan would go further. We tried to break each cap below and could not. We expect a recomputing reviewer to land at about 8.0, give or take 0.1. These are the constraints that hold each sub-score there:

- **Kitchen and service, about 7.5.**
  - The rear band (y 10–13) carries, from +x, the slot, a 2.1 m kitchen and the 1.9 m lift.
  - The lift cannot go into the rear-right corner without blanking the fixed G-W05, F-W10 and S-W05.
  - In the centre it would kill the Brahmasthan; on the -x or -y side it would take the view.
  - At S it must sit at x ≤ 8.72 for y < 10.42.
  - There is no service door, because the facade is fixed.
- **Outdoor connection, about 7.0.** The porch, the 0.6 m rear setback, the balcony and the terrace are all fixed, so there is no ground garden, and no new opening onto the balcony from the lounge. The green court and the light-well bring nature inside, but they are not outdoor space.
- **Daylight, about 8.0.** The main bath has the terrace above it and no facade wall available, so it stays on exhaust plus a clerestory.
- **Main suite size.** The bedroom is 2.62 m clear deep, set by the fixed balcony line (y 2.25) and the stair's half-landing (y 5.10). Moving the half-landing +y pushes the lift into the kitchen. Moving the suite elsewhere loses Vastu's SW and the couple's level.
- **Bath 3 over the G living room.** Under the F rear there is only the living room, dining and pooja. A service room there would have to split G-W06, which is fixed.
- **Ageing in place.** The three entry steps are part of the fixed porch.
- **Vastu.**
  - The plot's 28° skew.
  - The open SW terrace at the top, which is fixed (partly remedied by the tank and solar heater over the stair).
  - The stair's -x lane clips the centre cell by 0.30 m.
