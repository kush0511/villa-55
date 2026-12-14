# Villa 55: redesign brief (the owner's requirements)

West Villa 55, Merusri Antelopes, Devanahalli, Bengaluru. Plot 35' × 45' (10.668 × 13.716 m), ground + 2 floors + roof terrace. The villa is being **built from scratch** and is highly customisable. Only the facade must be preserved.

## Who it is for

- Two residents, both in their 60s. Guests visit occasionally.
- **Keep 4 bedrooms** (hard requirement). A study, lounge or flex room does not count as a bedroom.

## What the owner asked for (their words, lightly edited)

- "Only the facade needs to be preserved, and that would also entail the [windows], possibly. Anything else inside can be moved around, like the stairs, lift."
- "Move the stairs and the lift to the opposite side for a roomier first floor and better space utilization."
- "I don't like that you're still constrained to a 6.9 even after the improvements. Could you make it much higher?"
- The revised plan must be **Vastu compliant**. The owner's own Andhra Vastu analysis (in `Archive/`) takes precedence over generic rules. Remedies must be practical (no crystals or pyramids).
- "Think of it from a view maximisation perspective: we want as much living space as possible facing the outside, with areas with nice views of the park ahead."
- "I'd love natural light and the integration of nature into the house."
- "The ethos of tranquility, and avoid the feeling of loneliness."

## Qualitative requirements (what the house must feel and work like)

These are outcomes the owner wants. How to achieve them is up to you.

- **Built around the couple.** Two people in their 60s should be able to live their whole daily life comfortably on one or two levels joined by the lift: main suite, kitchen, living, and a place to sit with a view. The house should also work for them in 20–25 years: step-free routes, a lift big enough for a wheelchair, wide doors, kerb-free showers, gentle stairs with handrails, and a short, safe night route from bed to toilet.
- **Not lonely.**
  - The house should feel lived-in and connected, not like a string of empty rooms.
  - The two of them should be aware of each other between rooms and between floors.
  - They should be able to see the arrival and the street and park life.
  - Guest bedrooms can be shut off when they aren't used.
  - Hosting should be easy: family gatherings and festivals, a table for 8–10, and guests with their own route and privacy.
- **Tranquil.**
  - Calm and uncluttered, with plenty of storage.
  - Bedrooms are quiet, away from the street and from the terrace party area.
  - A peaceful pooja or meditation space.
- **Natural light.** Every room used daily should be bright, with daylight in every habitable room. Morning sun suits the daily spaces; the house needs protection from the hot WNW afternoon sun.
- **Nature inside.** Greenery, sky and fresh air as part of the house: planting, a courtyard or light-well, cross-ventilation.
- **Views.**
  - As much living space as possible faces outside.
  - The rooms used most get the best views, above all of the park and clubhouse beyond the -x/-y corner.
  - The blind sides (+x and +y) suit service rooms.
- **Roomier, better used space.** The first floor in particular should feel noticeably more generous than the developer's plan. No wasted corridors.
- **Second-floor toilet.** No separate toilet is needed for the second-floor party area; the owner is fine without one. If there is a guest bedroom on that floor, its bathroom can be dual-use: reachable from both the bedroom and the party/lounge area (for example with two doors and a lockable bedroom side), so it works for guests and for parties.
- **Be creative.** The owner wants interesting features, especially for natural light. Roof lights or skylights are one idea; the owner isn't sure they're a good idea and wants your judgement. Propose what you think genuinely improves the home, and for each feature give the honest trade-offs: Bengaluru heat and glare, monsoon leaks, cleaning and maintenance, cost.
  Roof features are allowed as long as the roof profile seen from the street stays the same. Leave out anything that doesn't pay its way.
- **A much better home overall.** An honest score well above the light-touch 6.9, on the same rubric. `review.json` lists the as-drawn plan's problems: the dining room used as a corridor, no service route, a windowless kitchen, WCs over the kitchen, a tiny foyer and too little storage.

## Fixed vs free

- **Fixed (the facade):**
  - the outer envelope and external wall positions;
  - all openings in the street front (-y) and in the corner/side-road (-x) facade;
  - the main door's position on the -x side;
  - the terracotta fins and cladding;
  - the balcony, terrace, pergola, car porch, entry steps and porch;
  - the roof profile seen from the street.

  **Owner-approved relaxation (v5):**
  - New or changed windows on the rear (+y, Villa 44 side) and +x (Villa 56 side) walls are allowed.
  - One service door from the car porch into the house is allowed.
  - Everything else above stays fixed: the street front (-y) and corner/side-road (-x) facades, the main door, the fins, the balcony, terrace, pergola and porch, and the roof profile seen from the street.
  - `check_redesign.py` lists +x/+y opening changes and porch doors as INFO. Any change to a -x/-y opening FAILs. `--strict-facade` restores the old all-fixed rule.
- **Free:** everything inside. That covers internal walls, doors, room allocation, the stair, the lift, the double-height cut-out, skylight and walk-on glass, all wet areas and plumbing, and the structural grid (RCC frame).
- **The stair and the lift are free to move anywhere inside.** The owner suggested moving them to the opposite side for a roomier first floor. Today they sit in the -x half: stair treads at x 3.3–4.8, y 5.1–6.05; lift shaft centred at about (4.08, 8.30). "The opposite side" means the +x half, towards Villa 56. The current double-height slot is at x 8.87–9.76, y 6.82–10.05, and it can move too.

## Orientation and surroundings (verified)

Plan metres, origin at the plot's SW drawing corner, x along the 35' side, y along the 45' side. y = 0 is the street edge.

- The main door, on the -x side, faces **28° east of north** (confirmed by the owner). So:
  - -x faces 28° (NNE);
  - -y, the street front, faces 298° (WNW) and gets the hot afternoon sun;
  - +y, the rear, faces 118° (ESE) and gets the morning sun;
  - +x faces 208° (SSW).
- **-x (corner, side road):**
  - the road and footpath run to x ≈ -7.5;
  - a tree verge at x ≈ -8.3;
  - a 2 m hedge at x -9.9..-8.9;
  - a service yard at x -20..-12.4, y -15..5, with single-storey blocks 3.6 m high;
  - then open land (STRR) at x -100..-10.

  The ground-floor view is partly blocked. From the first floor up you see over it.
- **The -x/-y diagonal has the best view:**
  - Carnelian Park at x -82..-26, y -33..-10.4, with mature trees;
  - the clubhouse with its pool at x -51.6..-32, y -54.3..-41.4: G+3, with a 20 m tower.
- **-y:** an 8.7 m street, with Villas 87 and 86 opposite.
- **+y:** Villa 44, back to back.
- **+x:** Villa 56, next in the row (a blind side).
- **Climate:** Bengaluru. Hot west and south-west afternoons; south-west monsoon.

## Inputs in this repo

- `CAD/3D/source/house.json`: the developer's plan as data. The schema has `levels{ground,first,second}`:
  - walls as `[x0,y0,x1,y1]` rectangles;
  - openings with `kind`, `rect`, `axis`, `sill`, `head` and `exterior`;
  - rooms as `{name, at}`;
  - `floor_outline`;
  - `stair`, `voids`, `second_floor` (terrace) and `heights`.

  Read only; it uses CRLF line endings.
- `CAD/3D/source/plans/{ground,first,second}.png`: the developer's drawings. `35X45_WEST VILLA_UPDATED PLANS_11.02.2026.pdf` at the repo root is the original. `CAD/WestVilla_0[3-6]_SecondFloor_Option*.dxf` are the developer's second-floor options.
- The existing review:
  - `CAD/3D/source/review/review.json`: the scoring rubric and scores (as drawn 6.2/10, light-touch revision 6.9/10), the 17-point / 114-point Vastu checklist, and the orientation;
  - `house_revised.json`: the light-touch revision;
  - `CAD/3D/tools/review_drawings.py`: the SVG plan generator;
  - `site/review/`: the review web page.
- The owner's Vastu documents:
  - `Archive/V55_Vastu_Optimised_Design.pdf`
  - `Archive/output/pdf/Villa_Andhra_Vastu_Analysis.pdf`
  - `Archive/vastu_analysis_chat_export.pdf`

  `pdftotext` works on them.
- `Antelopes Brochure.pdf` (pp. 30–35 cover the villa) and `Specifications.jpeg`.

## What to deliver first: the 2D architecture

- `CAD/3D/source/review/house_redesign.json`: the redesign in the house.json schema. Exterior walls and openings must be identical to house.json.
- Plan drawings per floor (SVG, generated): as drawn vs redesign, with room names, areas and annotations. Add whatever extra diagrams explain the design best.
- Evidence anyone can check: a script that verifies, at minimum:
  - the facade is unchanged;
  - there are 4 qualifying bedrooms;
  - wherever you put the new stair and lift, they are buildable: riser and tread sizes, clear width, headroom, and a lift shaft that lines up on every floor;
  - room minimum sizes (BBMP/BDA bye-laws and NBC 2016);
  - wet areas are placed sensibly.
- Scores on the **same rubric** as `review.json`, so they compare with 6.2 and 6.9. Give each sub-score one line of evidence. Also give the Vastu score on the same checklist, with any deviations and remedies.
- A short design rationale in plain English for a non-architect.

The Review web page is updated only after an independent adversarial reviewer approves the 2D design. Don't change it yet.

## Constraints

- No Blender and no rendering: 2D only (Python, SVG).
- Work only in this worktree, `.claude/worktrees/arch-team`, branch `arch-team`.
- Don't edit any of:
  - `CAD/3D/source/{house,design,furniture}.json`
  - `CAD/3D/tools/blender/*`
  - `.blend` files
  - renders
  - `CAD/3D/tour/`
- Commit with messages ending `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Don't push.
- If you start a local server, bind it to 127.0.0.1 and kill it when you're done.
