# HD design principles

## Scope: the original game, in HD

Apart from HD graphics, small improvements and the rule additions below,
everything stays as in the original: rules, AI, combat results, scenarios,
pacing, screen layout and music. When a choice is open, take the one that keeps
the original behaviour.

Rule additions add to the original routines rather than replacing them, and each has a switch in the Esc menu
(`docs/notes/controls.md`, "Rules of the port").

## Preserve the original game's character

Use original gameplay captures as the visual baseline. Match the slightly
elevated side view, depth between ranks, faction palettes and status panel.
Show turret roofs, upper hulls and track shadows. Use vehicle photos to refine
details at the original scale, not to change the camera or art direction.
Avoid cartoon proportions, heavy outlines and bright decorative wheel rims.
Use consecutive original riding frames to guide the horse's
silhouette, the rider's weight shift and how long each pose is held.

## Sound

Music and sound effects stay the original ones for now. Do not replace, remix or retime them;
new visual effects are timed to the existing sounds.

## Map

The look: bright painted meadow, dense
dark forests, tan roads and rough ground, brown peaks, thin dark hex lines, small icons. Icons
show the real vehicle, built from the same references as the battle art. Vehicles and terrain
objects must stand on the ground. The helmet and the horse's head are symbols: they float, with no
shadow and no grass. Every icon's middle is the middle of its hex.

## Start with live gameplay

Improve the existing ADRecomp renderer. Keep the original game in charge of
movement, visibility, targeting, casualties and combat outcomes. An enlarged
screenshot or a prerecorded battle is not an engine implementation.

Use the Japanese Rev A build and Standard scenario 0 (Case White) as the first
reference. Capture both scenes from the same run:

1. **Map:** record the opening position and the command menu after moving the
   Pz.Kpfw. I Ausf. A from (27,34) to (29,34). Check hex alignment, road
   connections, fog, unit positions, cursor and menu placement.
2. **Battle:** attack the cavalry at (30,34). Record the approach, firing,
   losses and return to the map. Check facing, formation and timing against
   consecutive original frames, not a single still.

## Identify the real equipment before drawing it

Confirm the exact variant in the game. For each new vehicle, cite photographs
and list the identifying features to preserve at both map and battle scale.
Simplify details for small icons without substituting a generic silhouette.

For the **Panzer I Ausf. A**, compare the [Munster museum side view](https://commons.wikimedia.org/wiki/File:Munster_2022_-_Panzermuseum_-_Panzerkampfwagen_I_Ausf%C3%BChrung_A_-_by-RaBoe_013.jpg)
and [variant specifications](https://wwiitanks.co.uk/FORM-Tank_Data.php?I=80).
Preserve the short hull, small turret, front drive sprocket, four road wheels
per side, ground-contact rear idler and three return rollers. Show two
side-by-side MG 13 machine guns, not a long cannon.

## Reproduce motion, not sliding stills

- **Cavalry:** animate leg extension, contact, gathering and suspension.
  The rider follows the horse's back. Check planted hooves for sliding.
- **Tanks:** drive wheel and track motion from distance travelled. Stop both
  when the vehicle stops. Keep the track grounded as the hull settles.
- **Formations:** match the original entry, halt, attack, losses and exit.
  Drive unit visibility and counts from the game, never from a sample timeline.

## Match firing effects to the weapon

Anchor flashes to the moving muzzles. Design flash, smoke, recoil and impacts
for each weapon type. For the Panzer I, try brief staggered flashes, fading
smoke and small ground dust puffs, not a cannon fireball or heavy hull recoil.
Keep silhouettes and combat values readable. Calibrate timing against original
footage; prototype frame counts are not universal requirements.

## Review in context

Compare original and HD captures side by side. Inspect equipment in close-up,
then at gameplay scale. Review motion at normal speed, slow speed and frame by
frame. Replay identical inputs with HD off and on; verify the same destination,
target and combat outcome. Label concept art and standalone animation studies
separately from live engine output.
