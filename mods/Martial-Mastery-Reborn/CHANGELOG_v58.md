# v58 - everything from Mais_ideias_2.txt

## Counters (perk menu > Counters)
- Counter Attack Basic (cd 2), Basic Break Counter (cd 4, after a dodge or a block: hurt = damage and -15% accuracy;
  break = -35% accuracy and 10% weaker arms; a second break = both arms broken and unusable), Palm Deflection Counter
  (cd 3), Dodge and Counter (cd 4, extra inertia damage), Side Dodge Counter (cd 3, slight dodge bonus),
  Duck Counter (cd 3, uppercut with a little more damage, critical and KO chance), Withdrawing Counter (cd 2, easier),
  Back and Sides Counter (kick, small crit bonus), Front and Sides Counter (punch, small crit bonus).
- None of them is guaranteed: each has its own chance to trigger and cooldown.

## Defences (perk menu > Defence)
- Basic Dodge, Torso Back Dodge, Side Dodge with Torso, Duck Dodge, Backward+Sides Dodge, Forward+Sides Dodge,
  Head in Motion, Face Turn I (after each dodge you cannot attack for 1 turn), Unbalancing Dodge (after a dodge your
  attacks are less accurate for 1 turn), Abdomen Defense, Torso Defense.

## Simplifications
- The counter blow is its own technique (a punch, palm or kick) with its own messages; it does not pick one of the
  techniques you already know at random.
- Head in Motion cannot be head-only: it gives a micro dodge and a micro chance to avoid any hit.
- Unbalancing Dodge cannot tell "a hit that would do lots of damage": it applies after any dodge, and it only lowers your attack accuracy for 1 turn (a to-hit buff, not a Dexterity penalty), so your dodging is not affected.
- Untested in game.


## v58.1 hotfix
- Fixed "Tried to use an invalid beta talker" on kill (EOC_V57_ONKILL): it no longer runs from onkill_eocs (the victim was invalid there). It is now an EVENT EOC on monster_takes_damage (dies = true) that reads the dying monster as alpha; the tied item still drops only when YOU kill it.

## v58.2 hotfix
- Fixed "Type mismatch in diag_value: requested string, got double": the dies context of monster_takes_damage is a number, so EOC_V57_ONKILL now checks it with math (_dies == 1) instead of compare_string.

## v58.3 - Garrote: rope stats and fainting
- The pass-out was only handled by the Choke Hold tick, so a garrote never made anyone faint. Now every garrote use that takes
  the choke level to 5/5 knocks the target out on the spot (stun + downed 30s, sleep 1 min for people, stun + downed 30s for
  monsters). Monsters now also have a 5-step choke level (perk_choked_mon is now 1-5). Zombies do not breathe: no faint, damage only.
- Faster than the Choke Hold: each use raises the choke level by a number that depends on the cord (+1 to +3), instead of +1.
- Damage depends on the cord (pure damage per use, +2 behind the target as before): vine 1-2 / 2-3, makeshift rope 2-3 / 2-4,
  rope 3-5 (short) / 4-7 (long), nylon line 3-5 / 3-4, steel wire 5-8 (+3 levels), barbed wire 5-10 (+bleed), cloth 1-2 (as before).
- Level per use: vine/makeshift short/cloth +1, makeshift long/rope short/nylon/barbed +2, long rope and steel wire +3.
- A tie (A Tie) is unchanged in this version.

## v58.4 - Garrote now keeps choking every second, no head control needed
- Why it did not pass out: a garrote use only applied one effect; the continuous choking is the Choke Hold tick, which did not know
  about the cord, and for monsters it reset the choke level every second. Now a successful garrote (on anything that is not a zombie)
  starts the choke hold (perk_choking) with the cord remembered in a new effect (perk_garrote_on, 2 s, refreshed by the tick).
- While the cord is on, each second: choke chance per tick = 25% + 15% per head-control level + 10% x cord level (+1/+2/+3, see v58.3),
  plus damage of cord damage / 3 (min 1) to the head. People pass out at 5/5 as with the Choke Hold, only faster; monsters now also
  climb the 5 levels and are stunned + downed for 30 s at 5/5 ("It goes limp and slumps, out cold."). Zombies: damage only.
- Garrote no longer requires head control: just holding the target (grabbed). Head control still makes the choke faster.
- Plain Choke Hold is unchanged for people; on monsters it keeps the speed penalty only.

## v58.5 - Garrote hold no longer slips
- Cause: the hold effects on you (grabbing, perk_holding, perk_choking, 6 s each) were only renewed when you pass a turn, while the choke tick
  only renewed the target. If you kept doing other things the rope "let go" after ~6 s, and you could end up with the target still marked as
  held while your own hold was gone ("You are not holding anyone").
- Now, as long as the cord is on and the target is still found, the choke tick renews your side too (grabbing, perk_holding, perk_choking)
  every second, together with the target's grab it already renewed. The Choke Hold without a cord is unchanged.

## v58.6 - A Tie: lethal knot, keeps the strength of the choke, NPCs try to undo it
- Before: the knot only did damage over time to monsters (not NPCs) and ignored how good the choke was. Now it works on monsters and NPCs.
- Knot strength (new effect perk_knot, 1-10) is taken at the moment you tie: 1 + the target's choke level + your head control + 1 if behind
  + 2 if the cord was already choking (Garrote) + (cord level - 1). A firm choke makes a firm knot. Zombies keep the old blind-only behavior.
- Each second the knot chokes like the Garrote: chance to raise the choke level = 30% + 6% x knot + 10% x cord level, and it starts at half the
  knot strength (so a strong knot works fast). Damage per second = cord damage / 3 + knot / 3. At 5/5 the target passes out (stun + downed,
  refreshed while the knot holds) and takes lethal damage every second (cord damage / 2 + knot / 2, min 2) until it dies.
- NPCs that are awake try to undo it every second: chance = 35% + 2 x STR + DEX - 7 x knot - 6 x "fighting" - 4 x choke level, between 1% and 90%.
  Every time the NPC attacks or is attacked (new effect perk_knot_fight, up to 10, lasts 12 s) it gets 6% harder, so it ends near impossible.
  Strong knots (8-10) are near impossible even without fighting. On success the cord drops and the knot is gone. Passed-out NPCs cannot try.
- Monsters do not try to undo the knot.

## v58.7 - The knot keeps an unconscious target unconscious
- Releasing the target to tie it wiped its "out cold" state (perk_choke_ko), and a weak knot would not bring the choke back to 5/5, so the
  NPC could wake up and start fighting the knot. Now, if the target is already out when you tie it (choke level 5/5, choke KO or asleep), the
  knot gets a new hidden effect (perk_knot_ko) and from then on every second it forces choke level 5/5: the target stays stunned and downed,
  cannot try to undo the knot, and takes the lethal damage until it dies. If it was awake when tied, nothing changes from v58.6.

## v58.8 - The knot's damage does not wake an unconscious target
- Damage taken by a sleeping creature can wake it. The knot tick now deals its damage first and only then renews the out-cold state in the same
  second (sleep 1 min, stun and downed 10 s, choke KO), so a target that was out cold when tied stays out until it dies, and an NPC knocked
  out by the knot never gets a turn awake. The knot's own damage still does not count as "being attacked" (no attacker), so it does not make
  the NPC harder to free either.
