# v66.8 (modinfo.json shows v66.8)
Grab fix and a single grab.  The normal grab let you seize a not hostile NPC without them noticing, while the surprise grab made them hostile.
There is now only one grab (Grapple menu > Grab a creature).  If the target is an NPC that is not hostile, the game asks if you really want to grab them;
if you say yes you seize them and they turn hostile (what the surprise grab did), if you say no nothing happens.  If the target is a creature that is
friendly to you (ally or pet), it also asks before grabbing (no hostility change).  Hostile NPCs and hostile creatures are grabbed as before, with no question.
Removed the Surprise grab menu entry and its EOCs (EOC_PERK_SURPRISE_GRAB, EOC_PERK_SURPRISE_TILE); their effects were moved into EOC_PERK_GRAB_TILE.
Mod name written without the colon: "Martial Mastery Reborn" (modinfo.json name and description, start message, Help text).  The id is unchanged.

# v66.7 (modinfo.json shows v66.7)
Stable release without starting backgrounds.  Removed the 11 backgrounds that started the character with a loadout of techniques
(Kentucky Fugitive, Brutalist, Brute, Boxer, Muay Thai Fighter, Taekwondo Practitioner, Brazilian Jiu-Jitsu Fighter, Wrestler, Judoka,
Capoeirista, Bareknuckle Fighter): hobbies_v66.json, PERKS/v66_markers.json (MM_BG_* traits), EOC_V66_BG_GRANT, EOC_V66_GRANT_BISECT and the
hidden MELEE_PERK_BG_DONE state.  Nothing else was changed.  Backgrounds will come back in a separate version.
Mod renamed to "Martial Mastery: Reborn" (name and description in modinfo.json only; the id is unchanged so saves keep working).  Description now says what the mod offers and that it is a fork; author stays northen_raider; the description names John-Candlebury as author of the original Martial Mastery (once).

# v66.6 (modinfo.json shows v66.6)
Fix for the crash when an enemy hits you: the Shrug It Off perk (EOC/shrug_off.json) had its enchantment point to the spell "sp_shrug_off_hit",
which does not exist (the spell is called "sp_shrug_off_trigger"), so every hit that landed while Shrug It Off was ready used an invalid spell
(DEBUG: invalid spell id "sp_shrug_off_hit").  This is an old bug of the perk, not of the backgrounds; the Brute and the Bareknuckle Fighter
backgrounds include Shrug It Off.  Every spell reference in the mod was checked and this was the only missing one.

# v66.5 (modinfo.json shows v66.5)
Backgrounds now go through exactly the same steps as learning a perk in the menu, one perk per second: first you gain 1 perk point (u_num_ma_perks++),
then it is spent (the perk is added, u_num_ma_perks--) and the four grant EOCs (guards, stances, takedown toggle, combat options) run after each perk,
the same as the menu does.  Your own unspent points are not changed.
If the game still closes with a background, the next step is a build without backgrounds (they cannot be removed by just deleting a file because other files refer to their traits).

# v66.4 (modinfo.json shows v66.4)
Diagnostic tool for the background crash: the "Perk Test" mutation (given when a background has finished) lets you switch groups of background perks
off and on while you play (strikes, kicks, takedowns and throws, grappling and ground, submissions, defense and counters, guards and stances, everything else),
to find which group makes the game close.

# v66.3 (modinfo.json shows v66.3)
- Knee Strikes rebuilt the way Ground and Pound works: the damage is dealt directly to the part you hold (head hold = head, torso or arms hold = torso,
  legs only = cannot knee).  Grapple menu: "Knee strike" (one knee) and "Knee strikes mode" (keeps kneeing every 2 seconds while you hold and have stamina).
  The old knee techniques were removed because techniques cannot choose the body part.
- Background training is now given one perk per second, with a message for each ("[Boxer] training 5/38: Hook").  The game crashed with backgrounds
  but not without them, so if it crashes again the last message on screen names the perk that was being added.

# v66.2 (modinfo.json shows v66.2)
Hardening against random crashes without an error message (cause not confirmed; no crash log yet):
- Removed the per-turn u_run_npc_eocs call (EOC_V64_TICK).  NPCs now count as clothed inside the NPC mirror EOCs that use Clothes Advantage.
- Item detection (EOC_V64_TICK, EOC_V65_TICK) only scans your hands when you actually hold something (u_has_weapon), because the game
  returns the special value "none" when nothing is wielded; material filters now use a plain string like the docs.
- The follow-up attack of Feint of Reposition / Repeated Armed Feint (u_attack) can no longer chain into another follow-up (perk_repos_lock).
- Knockout events skip enemies that are already knocked out.

# v66.1 (modinfo.json shows v66.1)
Fix: "u_has_profession" does not exist in cdda-0.I-2026-09-19 (the doc copy in the mod folder is from a newer version).  Each background now gives one
simple marker trait (like the vanilla PROF_ traits, PERKS/v66_markers.json) and EOC_V66_BG_GRANT checks that trait instead.

# v66.0 - UPD 06 12 2026

## Backgrounds (hobbies at character creation)
Kentucky Fugitive (Shove, Stomp, Brutal Stomp), Brutalist, Brute, Boxer, Muay Thai Fighter, Taekwondo Practitioner,
Brazilian Jiu-Jitsu Fighter, Wrestler, Judoka, Capoeirista, Bareknuckle Fighter.
How it works (different from the old attempt): the backgrounds in hobbies_v66.json only have skills and points, with no mod perks,
no traits and no starting styles, so character creation never touches the mod.  EOC_V66_BG_GRANT (EOC/v66_eocs.json) runs every 2 seconds
after the mod is initialized, checks the background's marker trait and adds the perks (with all their prerequisites), then runs the same four grant EOCs
the perk menu runs, and stops by adding MELEE_PERK_BG_DONE.

## New perks and techniques
- Improvisation menu: Headbutt, Tactical Headbutt, Brutish Headbutt (recoil if the enemy is tougher than you; better with Intelligence 8 or less).
- Standalone menu: Knockout Artist, Knockout Artist +, Master of KO (2%, 5%, 10% chance on a hit to knock out living enemies).
- Striking menu: Body Blow, Body Jab, Body Long Punch (rib breaking, minimal body KO chance on living creatures, undead suffer less).
- Grappling menu: Knee Strikes, switched on and off in the grapple menu.

## Simplifications (untested in game)
- Toughness is compared by size.  Body KO durations are fixed values (15, 30 or 60 s), not random, and the target is paralyzed, not knocked down.
- Knee Strikes alternate with Ground and Pound by random selection.

# v65.2 (modinfo.json shows v65.2)
Help rewritten: XP rules, Mental Training page (all bonuses and penalties) and a Using your perks page.  Mutation, start message and mod descriptions updated.

# v65.1 (modinfo.json shows v65.1)
Embed mode: moving toward the embedded target no longer lets it attack you.  While the spear is embedded and the target is 2 tiles away,
or you just got closer to it, the target gets the "Held by the spear" effect (3 s, very slow) in every embed mode, not only Firm.
(EOC_V59_TICK_TARGET in EOC/v59_spear_eocs.json)

# v65.0 - UPD 02 12 2026 (modinfo.json shows v65.0)

## Unusual Weapons menu
- Blankets: wield a blanket for a defense bonus (a little less dodge).  Blanket Throw (reach 2) and Blanket Cover (adjacent) cover the target;
  Cords menu while grabbing: "Wrap it in the blanket".  Covered target: blind, deaf, slower, less accurate, can trip; 2 to 6 turns by its speed
  (slow = longer); holding it extends the effect.  While a covered enemy is next to you, the damage you take is reduced by 35%.
- Hammers: +1 damage, a little more accuracy, new Claw Strike (stab damage and strong bleeding).
- General Piercing: +2 damage, more accuracy, Deep Penetration, Skull Execution (while holding), "Inverted Grip" mutation to toggle (more damage, less accuracy).
- Old Man (rocks): +1 damage, accuracy, Spin Strike.
- Caveman (wood): +1 damage and a micro accuracy bonus.
- Backpacks: big defense bonus with a backpack in hand, attacking is harder, faster to dominate on the ground (bonus on the ground-hold chances).

## Long Hafted Weapons menu (polearms, great axes, great hammers, axes)
Horizon Strike, Vertical Strike, Diag Vert Upper/Down Strike, Hook Strike, Hook to the Legs, Strike the Legs, Strike the Arms (+ severing variants),
Long Thrust, Trust, Moulinet, Empowerer, Front and Return Pommel Blow, Armed Shove.
Polearms (hooked) get the full effects; axes and hammers get the reduced bash versions.
Stances: Knight and Half Grip (choose in the "Hafted Stances" mutation).

## Simplifications (untested in game)
- Items are detected by id (lists in EOC_V65_TICK in EOC/v65_eocs.json); if an item is not detected add its id there.
- The blanket is not consumed or moved to the enemy's inventory and does not get dirty or torn; it stays with you.
- The enemy damage reduction from a covered enemy applies to all damage taken while one is adjacent.
- Backpack bonus does not scale with how full it is, and the random attack cooldown is replaced by a flat accuracy penalty.
- No critical stat exists for buffs: the critical bonuses are small accuracy bonuses.
- Hook pulling the enemy 1 tile closer is not possible with techniques: it stuns and knocks down only.
- "Chance to kill in one blow" and "dismember" are rare very strong variants / long maimed effects.
- Knight stance: more accuracy, defense and a random extra cooldown on strikes; Half Grip: reach only for thrust and long thrust (with cooldown).

# v64.3 (modinfo.json shows v64.3)
Fix: EOC_V64_GRANT_SW_STANCES is recurring, so it was removed from the martial art static_eocs (it runs on its own).

# v64.2 (modinfo.json shows v64.2)
Fix: removed the invalid max_duration "PERMANENT" from the stance and Shielding effects (load error).

# v64.1 - UPD 02 12 2026
v64.1 adds the five items that were missing from v64.0: Shielding, Clothes Advantage, Improvisation Move, WWE Fan, Bar Fighter (see the end of this file).


## Feints (Feints menu)
Failure Feint, Feint, Feint of Reposition, Feint +, Basic Armed Feint, Armed Feint, Armed Failure Feint, Repeated Armed Feint.
The "strike right after" chances (Reposition / Repeated) are 15% and use an extra attack in the same turn.

## Two-handed swords (Melee Weapons: By Weapon Type > Two-handed Swords, weapon category GREAT_SWORDS)
Diagonal Up To Down, Diagonal Down To Up, Diagonal Flow (+), Horizon Cut (arm and neck variants), Moulinet (+ follow-up),
Cut to the Neck (+ rare clean kill variant), Pommel Direct Hit (+ after a miss), Brutal Pommel Strike, Execution Strike,
Long Thrust, Thrust, Strike to the Legs, Heavy Strike to the Legs, Overhead,
Get Off, Slice of Freedom, Side Getaway Thrust, Free Punch (grab breaks).
Stances: Duelist, Half Sword (+ Saw Cut), Over Shoulder, One Handed, One Handed Inverted.
Once you know a stance a "Sword Stances" mutation appears to choose or drop it.

## Clinch menu
Better Grab Break (replaces Basic Grab Break), Better Clinch (replaces Basic Clinch), Better Positioning Clinches (head and arms).

## Simplifications (untested in game)
- Critical chance has no stat in techniques, so "more critical" became more accuracy / damage.
- Armor ignoring uses flat armor penetration values instead of percentages.
- "Small chance to kill in one blow" (Cut to the Neck, Overhead) is a rare very high damage variant, not an instant kill.
- Stances: Duelist/Half/Over/One/Inverted give dodge, block and incoming damage changes; Half Sword blocks the other blade
  techniques; One Handed and Inverted add the reach thrust, double cut and pommel techniques.  Extra drawbacks (worse grab
  escape in Duelist, pain and crit taken in Inverted) are not implemented.
- Better Positioning Clinches: head and arms only give accuracy / small defense; the torso bonus (easier throws and submissions) is missing.

## Added in v64.1
- Clothes Advantage (Grappling menu): minimal bonus on grab and takedown chances and a micro bonus on submissions against NPCs and basic
  zombies (mon_zombie, cop, fat, tough, child, soldier).  Swimmers and special infected do not count.
- Shielding (Grappling menu, needs Orbit Hold): the "Shielding" mutation starts or leaves it while you hold someone.  While on you get a big
  dodge/block/damage reduction bonus and the target gets a big accuracy penalty, but you cannot attack until you leave it.  Starting it
  depends on how much control you have over the held parts and being behind the target; a failure can hurt you.  The target is kept by the
  normal hold (it is not teleported back to the starting tile).
- Improvisation Move (Submissions menu, Ground > Submissions menu option "Improvise"): twist or squeeze what you hold.  Never breaks anything:
  head = stun/daze, arms = accuracy penalty, legs = stagger and a short maimed leg, torso = stagger/daze.  It gives a bonus for 10 turns on the next real submission.
- WWE Fan (Unusual Weapons): folding chair wielded = +1 bash damage and a little accuracy.
- Bar Fighter (Unusual Weapons): wielded bottles (any glass item), chairs, pool cue/balls and similar bar items = small accuracy bonus.
  Item ids are in EOC_V64_TICK (search ids "chair_folding", "bottle_glass", "pool_cue" and others); add more ids there if an item is not detected.
- There is no critical stat for buffs, so the "+% critical" parts are small accuracy bonuses instead.
