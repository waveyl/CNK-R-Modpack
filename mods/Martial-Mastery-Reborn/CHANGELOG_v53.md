# v53

## Fixes
- EOC_PERK_GRAB_TILE / EOC_PERK_SURPRISE_TILE: guarded with has_beta (v52). The "no valid talker" debug line from EOC_PERK_GRAB_START on an empty tile is raised by the engine itself in cdda-0.I-2026-09-19; the mod still answers "There is nobody on that tile to grab."

## Armed grappling (new)
- Holding an item while grappling: grip efficiency 70% (one-handed) / 40% (two-handed: ALWAYS_TWOHAND or FIRE_TWOHAND flag). Perks "Armed Grappling" and "Armed Grappling (Two-Handed)" (Grappling menu) remove each penalty.
- Central value grab_eff_g set by EOC_PERK_GRAB_EFF_UPDATE. Applied to: the initial grab (can fail), control/immobilize progression, control bonus damage, ground strike damage. Not yet applied to chokes, takedowns, submissions, hold down.

## Ground and pound balance
- Damage formula of all ground strikes: (3 + unarmed*0.8 + str*K*0.35) * M * 0.6 (about -58% at unarmed 8 / str 12). Stamina cost 100 -> 150, minimum stamina 200 -> 250. Auto technique scaled down as well.

## New moves
- Kicks: Front Kick, Queixada, Armada, Meia-Lua de Compasso, Martelo, Cartwheel Kick. Strikes: Cross, Hammer Fist. Distance keepers: Teep, Range Punch. Test Kick renamed Push Kick (ids unchanged).
## Guard buffs
- Gingada: +1 pure damage (ignores blocks and armor) on your attacks, and -0.35 accuracy until your first hit. Spear and Shield: +0.3 accuracy. Implemented as static buffs keyed to hidden state perks.
## New guards
- Gingada, Grappler Guard, Spear and Shield (dambe).

# v54
- Slap hits: Diagonal Slap now requires Godem; Palm Hook requires Side Palm Strike and Godem (no punch prerequisites).
- Gingada: fixed +1 pure damage removed; rare (4%) chance of 1-2 pure damage per strike or kick (8% for capoeira kicks); rhythm now fades after 2 seconds without a hit.
- Stances (new category): Base, Jumping, Sided, Flexed, Ginga, Low, Low Split, Power. Chosen from an active "Stances" ability, independent of guards.
- Defense: Simple Forearm Block, Beginner Palm Block, Novice Forearm Block, Novice Palm Block, Simple Origin Block, Regular Origin Block (chance to negate the next hit).
- Desperation: Desperation I, Eye Scratch, Groin Rip (after 5 hits in a row without block or dodge), Trachea Rip (on a held target).
- Brutality (new category): Brutal Core I, II, +, Lethal.
- Exercises (new category): Stretching, practiced from the training menu or the Exercises menu; buff grows with sessions.
- Fix: v53 new kicks and strikes never ran the guard cooldown hooks; now they do.
- Grab efficiency may exceed 100 (up to 130) with Low, Low Split, Power stances, Grappler guard.
- Not included: Improvisation (Improvisor I/II, Bar Knowledge, Envorimentist).
