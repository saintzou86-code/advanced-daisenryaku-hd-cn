---
name: battle-art
description: Prepare and review HD battle artwork for Advanced Daisenryaku while preserving the original camera, equipment identity, lighting and formation.
---

# HD battle artwork

Use the [design principles](../../design/hd-design-principles.md) for acceptance
criteria. Treat the original capture as the layout reference and `art/hd/bg-forest.png` with
the units in the art file as the rendering reference.

**Review priority: silhouette and proportions first, mechanical details second,
paint and markings last.** Reject an incorrect hull even if the finish looks
convincing. A different emblem position alone is not a reason to redraw an
approved vehicle unless it obscures a structural feature.

## Before drawing: establish the evidence

For **each** side, start a short reference card, even when only changing the
opponent. A convincing generated sprite is not a historical source.

- **Game:** unit ID, exact translated variant, selected weapon and terrain.
  Check the simulator rather than inferring the variant from a family name.
- **Vehicle:** inspect a side photograph for proportions and a front or raised
  view for plate angles, roof and attachments. Save the URLs and the feature
  checked in each. A caption or search snippet is not a viewed photograph.
  Prefer dated archive or museum records; flag ambiguous identifications.
- **Variant plates:** use the [WWII database Panzer IV](https://wwii.site/weapon/de/army/tank/iv/)
  F2 profile and field photo, and the [Sherman](https://wwii.site/weapon/us/army/tank/m4/)
  M4A1 plate. Compare the gun shield, cupola, turret position between axles,
  rear deck slope and wheel spacing at equal hull scale. Check the top view
  before interpreting the side view. Distinguish spare wheels on the F2 hull
  from its running gear. Use the drawings as references, not sprite layers.
- For the forest 369 vs 395 study use the [early Tiger I plate](https://wwii.site/weapon/de/army/tank/vi/)
  and [T-34/85 plate](https://wwii.site/weapon/ru/army/tank/t34/), not the
  T-34/76 drawing. The early Tiger has the tall drum cupola;
  do not mix in the low late cupola. At the same depth use the site's overall
  length and height pairs (8.45 x 2.93 m and 7.50 x 2.50 m) for the side
  elevation only. Do not flatten the elevated sprite to this aspect ratio.
  Compare the unobstructed third rank at the simulator's first halt (relative
  frame 137 in this study). Match the visible roof band, height of the gun
  above the deck, and wheel-to-hull split at the same display size. Reject
  both a flat profile and a bird's-eye view. Check the four outer Tiger wheels
  overlapping the inner row, and the T-34/85's forward cast turret, overhanging
  bustle and five large wheels. Refit animation pivots and muzzle offsets after
  changing proportions; use the same masters for entry and halt.
- **Side plates fix the construction, never the camera.** Start each redraw from
  the approved game sprite and pass the plate as a second reference. The camera is
  about 10-12 degrees above the horizon: a thin roof band, flattened hatch
  ellipses, a sliver of the far track. Check both sides at the same elevation.
- Iterate on the best version so far, not on the latest one. Keep its composition, rank positions and palette and
  change only the named faults.
- **Do not redraw from side plates alone:** it drifts toward an
  eye-level view, and clean, uniformly sharp sprites on a painted field look
  as if they hovered. Keep vehicles grounded: track bottoms sink 1-2 px into the
  grass, a dark contact line under the lower track run, grass and bushes overlap
  the lower wheels, and sprite sharpness and contrast match the ground at that
  depth. Prefer editing the approved painting locally over regenerating it.
- Generated paintings often miscount or respace wheels. Measure hubs against the
  plate: the Tiger has eight evenly spaced axles; the T-34 has a wider gap between
  the second and third wheel from the front. Wheels roll with the travel direction.
- **Measurements:** distinguish hull length, gun-forward length, barrel overhang
  and vehicle height. Record reference dimensions and measured sprite ratios.
  Do not use caliber length (e.g. L/43) as the distance beyond the hull.
  Before detailing, align the reference and draft at the track contact line
  and scale both to the same hull length. Compare the nose and rear profiles,
  hull height, deck steps, turret footprint and position, wheel spacing and
  gun projection. Account for the visible roof depth in elevated views.
  If a major contour differs, correct the geometry before painting.
- **Art choices:** identify what comes from the game (palette, camera, HUD)
  versus the photos (geometry). Mark inferred details and simplifications.
  If evidence is missing, label the result a concept, not an exact restoration.

## Lock the composition

1. Capture the actual encounter. Record variant IDs, terrain, weapon, frame,
   visible survivors and screen sides. Input order specifies initiative, not
   screen position. Never transplant a plains result into a forest shot.
2. Mark the horizon, HUD boundary, track contact points and hull lengths per
   rank. In the seven-per-side forest still the ranks are 3/2/1/1, far to near.
   Keep the central gap and cropped foreground vehicles. Do not enlarge tanks
   to showcase details.
3. Separate sky, distant hills, forest edge, clearing, shadows, vehicles,
   foreground foliage and HUD. Deliver the full HD landscape, not detailed
   sprites on a magnified low-resolution field. Reduce contrast with distance.
   Copy the original HUD last; never synthesize lettering or combat values.

## Draw one master per variant

Use museum photos for construction, not for the camera. Draw a shallow elevated
broadside: show roof hatches, engine deck and track tops without switching to
an isometric view. Check the silhouette first at gameplay size.

| Reference | Features that must survive reduction |
| --- | --- |
| [Tiger I, Bovington](https://commons.wikimedia.org/wiki/Category:Tiger_131_in_the_Bovington_Tank_Museum) | Boxy hull, upright driver plate, overlapping wheels on eight stations, front sprocket, cylindrical turret, rear bin, thick mantlet and double-baffle brake. Bolt segmented skirts to the hull; check both ends after mirroring. |
| [T-34/85, GRYF](https://muzeumgryf.pl/en/eksponaty/t-3485-en/) | Sloped nose, five large wheels, raised rear drive, forward rounded cast turret, rear external fuel cylinders and plain-ended 85 mm barrel. Do not reuse a German turret or brake. |
| [Panzer IV F2, 360](https://collection.awm.gov.au/C40990) | Stepped hull, angular turret cheek with vision port ahead of the paired doors, rear cupola and bin, 75 mm L/43 with early single-baffle brake. Eight small road wheels in four pairs, four return rollers. Do not substitute late skirts or Tiger running gear. |
| [M4 / Sherman I, 408](https://erenow.org/ww/sherman-tank-rare-photographs-from-wartime-archives/12.php) | Tall welded hull, sloped front, cast turret, plain 75 mm muzzle and three VVSS bogies with two road wheels each. Do not substitute the rounded M4A1 hull or a long 76 mm gun. |
| [M4A1 / Sherman II, 410](https://afvdatabase.com/usa/m4sherman.html#M4A1) | Rounded cast **upper hull**, not just a cast turret. Follow the continuous shoulder into the glacis, distinct driver hatches, short 75 mm gun and three two-wheel VVSS units. Compare [side](https://afvdatabase.com/usa/pics/m4sherman/m4sherman.html#M4A1RIGHT10) and [quarter views](https://afvdatabase.com/usa/pics/m4sherman/m4sherman.html#M4A1LF6LR8). |

When the reference depicts a different variant, name the discrepancy and use
a separate master and matching simulator record. Do not patch a welded hull
into a cast hull by rounding the turret. If several local fixes still leave
the silhouette wrong, recheck the full profile before editing details again.

Compare hulls, not gun tips: approximately 6.32 m versus 6.1 m. The Tiger is
bulkier, not a whole size class longer on screen. Keep the original faction
contrast. Use restrained steel highlights and dark recesses instead of thick
outlines, bright wheel rings or flat poster colours. Preserve natural rider tones.

### Worked check: Panzer IV F2

Compare the [side photograph](https://www.historyofwar.org/Pictures/pictures_panzer_IV_ausf_F2_side.html)
and [front quarter photograph](https://www.historyofwar.org/Pictures/pictures_panzer_IV_ausf_F2.html).
Both captions allow an early G; check the [designation history](https://www.historyofwar.org/articles/weapons_panzer_IV_ausf_F2.html).
Use them for the cheek, doors and stowage, not a universal paint or cross
position. Do not let markings replace vision ports. Measure from a near-level
broadside, not a foreshortened photograph:

    overhang ratio = abs(muzzle x - hull front x) / abs(hull rear x - hull front x)

The [0.70 m overhang](https://www.onwar.com/wwii/tanks/germany/ge045pz4f2.html)
and [5.92 m F-series hull](https://www.wardrawings.be/WW2/Files/1-Vehicles/Axis/1-Germany/02-mPanzers/PzKpfw4/Data/PzKpfw-4F.htm)
give about 12%. With the fender ends as approximate landmarks on a 1,023 px
sprite, expect about 121 px, not 213 px (21%). Check before shrinking. Recompute
for every variant; this is not a default for other tanks.

### Counterexample: M4 (75), not a long-gun Sherman

The [M4 data table](https://afvdatabase.com/usa/m4sherman.html#M4) gives
5.89 m length without sandshields, 2.74 m over the hatch and **zero** forward
overhang. In a level side view the muzzle must not project beyond the nose.
Zero overhang is a limit, not a requirement to line up the two tips. Do not
draw a longer tube just to make it legible. Check the [left side](https://afvdatabase.com/usa/pics/m4sherman/m4sherman.html#M4LEFT7)
and [right front](https://afvdatabase.com/usa/pics/m4sherman/m4sherman.html#M4RF4)
in TM 9-731A (1942): rounded turret shoulders over a welded hull, ribbed
heavy-duty VVSS housings and offset return rollers. Counting six wheels alone
does not validate the suspension. Exclude roof depth and accessories when
comparing a raised view with a side elevation.

## Ground both formations

- **Map icons and terrain objects follow the same rule.** Never put a dark ellipse under a
  sprite: it shows below the lower edge and the object hovers. Project the object's own outline
  away from the light, starting at the contact line, and let the ground cover its lowest rows.
  Give every loose stone its own shadow. Do not put a patch of earth under an icon; level its
  lower edge instead. Check at 4x before showing it.
- Use one world light direction. Mirror geometry, not the lighting. Shade the
  turret overhang, underside of fenders and upper track run; keep the roof lit.
- After moving or resizing a turret, rebuild the deck under it. Use the lower
  casting silhouette for a narrow contact shadow and a softer cast shadow
  away from the light. Clip both to the deck, not the hull side. Inspect the
  ring at 2x for floating edges, a stale black oval or a rectangular patch.
- Establish the turret deck and ring together before cutting out the gun.
  In a level broadside, the ring's major axis must be parallel to the track
  run. Show a shallow symmetric arc for elevation, not a sagging turret floor.
  On the welded M4 the engine deck slopes behind the level mounting area;
  do not extend that slope through the ring or lower the whole roof for gun clearance.
- Darken the grass most directly under the contacting track. Add a softer,
  slightly offset cast shadow, sized from the hull, **not** the full gun span.
  Preserve grass texture. Scale offset and softness with rank. Compare both
  sides at equal depth; neither should float or sit on a black oval.
- Composite bushes over wheels and shadows. During recoil keep the track and
  contact shadow fixed; retract the barrel quickly and return it more slowly.

## Animate approved art, do not redraw it

When the poses are approved, a wrong movement is a matter of order, timing and alignment. Put the
painted poses in the right order, lay them over each other by the body, tie them to the distance
covered, and check consecutive frames of the running game. Do not replace legs with drawn ones.

## Revise locally and verify

Run these checks on the **export**, not just the drawing instructions:

1. **Silhouette:** hide colour and markings. Check the hull step or slope,
   turret location, gun projection and visible roof planes. Reject a flat side
   elevation, toy-like bright rims or a shape identifiable only by its emblem.
2. **Mechanical fit:** count road wheels separately from sprockets, idlers and
   return rollers. Check fender ends against the tracks at both orientations.
   Clip each plate to its mounting span; never repeat a full segment past the
   hull. Check the gun joins the mantlet and the bin joins the turret.
   Trace the entire lower arc of the mantlet, not a straight cut from the
   sleeve to the cheek. Inspect the negative space below the barrel against
   a contrasting background. Keep the deck below the sleeve and clip the
   mantlet shadow to the deck, without filling the air gap.
3. **Local edits:** keep transparent masters and versioned full frames.
   Reuse one master at every depth. Restore clean ground behind the entire old
   silhouette, including barrel, cupola and shadow. Inspect for ghost parts,
   repeated turf seams and bushes covering upper hulls. Pixel-diff the locked
   opponent and HUD; a fix on one side must not redesign the other.
4. **Presentation:** review close-up and normal size, including both sides'
   shadows and the HD landscape. Deliver a full frame, a detail comparison
   and the evidence for disputed features. Distinguish a study from live play.

## Full motion is not a firing loop

Use the simulator's sampled frame numbers and HUD throughout, not evenly
spaced screenshots or a surviving formation repeated from the start. Check
entry, halt, initiative, counterfire, losses by rank, final hold and transition.
For the forest 369 vs 395 reference, 3/3/2/2 becomes 3/2/1/1 per side; never
hard-code those counts into other encounters. Drive wheel rotation and track
phase from distance; stop them at rest. Avoid hull bouncing. For cavalry, check
four staggered hoof contacts, rider weight transfer and a short flexible tail.
Review the encoded loop next to the original on the same clock. Verify HUD
changes, duration and that effects never paint over the panel.
