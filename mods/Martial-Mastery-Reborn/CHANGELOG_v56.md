# v56 - Smash on the Ground reworked

- The three separate modes (arms / head / torso) are gone from the menu. The mode now comes from the body part you
  chose to control (Head / Arms / Torso in the control menu). Legs: not usable.
- It is now a toggle like Ground and Pound: Grapple menu > Brutality > "Smash on the ground: START", then pass turns
  and the character smashes the controlled part each turn. "STOP" turns it off; it also turns off by itself when you
  stop holding anyone. While you are downed / in ground fighting, Ground and Pound keeps its normal behaviour.
- No more per-use cooldown on it (stamina is the limit, 350 per smash); the 4 stages per part are unchanged.
- Terrain bonus: smashing on asphalt/pavement/sidewalk (ROAD flag) = +4 damage; other hard ground such as concrete or
  stone (MINEABLE flag) = +2 damage.
- Debris bonus: rocks, stone, concrete, glass, steel, iron or ceramic items lying on the target's tile = +3 damage.
- Messages tell you when the ground or the debris made it worse.
- The version number (v56) is in modinfo.json (mod name and description).
- Also restores CHANGELOG_v55.md, which was missing from the later v55 zips.

Not changed: Smart Smash (wall) has no terrain/debris bonus.
Detection is by terrain flags and item materials; tell me if some floor or item does not count and I add it.
