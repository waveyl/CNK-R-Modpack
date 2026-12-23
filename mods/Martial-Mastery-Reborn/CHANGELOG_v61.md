# v61.0 - Upd 27 11 2026 (modinfo.json shows v62.0)

## Bases / guards are free, choosable stances
- Spear Grip (Pike / Reverse / none), Staff Base (Total / One Handed / One H Inverted / Long / Monkey / none) and the new Sword Guard
  (Duelist / Offensive / Half Sword / none) are mutations that appear while you wield that kind of weapon. No perk is needed to pick a
  stance, and every option is always listed. The base perks were removed from the learn menus; perks that needed them now just need
  the weapon.

## Spears and staves
- Spin Multi Hits (small chance of a second hit), Spin Combos (2-3 hits, stun 2-3 turns, cooldown 3).
- Spinning Defence and Spinning 360 Defence (perks): "Spin Defence" mutation turns them on/off while holding a spear or staff. Each
  second it costs stamina (360 costs more); an enemy that gets adjacent takes 3 consecutive blows and may be stunned 2-3 turns (the
  360 version hits everyone around you, the normal one one enemy per second). One H Inverted stance deals 50% more. It switches off
  when stamina drops below 250. Monsters only.
- Staff Techniques (spear perk): staff techniques also work with a spear (bash damage). No thrusts. At 2 tiles they get a 1-2 turn
  cooldown; swings and spinning attacks have a small chance of a light cut.

## Submissions
- Strangulation: start it from Grapple > Strangulation / Neck Snap while holding. Strength advantage, standing-over-fallen bonus and head
  control; it starts weak and gets stronger each second, deals some physical damage, makes the target slow and clumsy and muted
  (MUTE). It does not advance for 2 s after you hit.
- Neck Snap: switch on/off and "do it" in the same menu. Success depends on head control, strangulation level, your strength and a
  target that is downed, asleep or restrained. Success: massive damage, then kill (50% humans, 30% monsters) or permanent paralysis
  (it can still shout), small chance of ruined airway.

## One handed swords (perk menu > Weapons > One handed)
- Sword Thrust, Side Swings, Diagonal Down Swings, Overhaul Strike, Fast Strikes, Wrist Spin, Fast Pommel Strike, Decapitation,
  Neck Strike, Attack to the Legs, Fast Attack to the Legs, Diagonal Flow, Diagonal Upper Strikes.
- Blocks (block counters): Sharp Block, Hard Block, Smart Sharp Block, Side Block.
- Guards: Duelist, Offensive, Half Sword (Half Sword disables the slashing techniques; thrusts and pommel strikes stay).

## Simplifications (untested in game)
- Weapon wear from the blocks, armed/unarmed differences, random crit of the Duelist guard and the Half Sword reflected damage are not
  implemented; the blocks are counter-attacks and the guards are accuracy/dodge/crit/damage buffs.
- Spinning defence checks once per second instead of reacting to each step.
- Swords use the MEDIUM-SWORDS and LONG_SWORDS categories.

## v61.1
- The Embed perk is back in the spears learn menu (needs only a spear). It unlocks Embed Mode and the embed techniques again.
  Embedded Takedown, Hand to Help, Smart Embed, Embedded Finisher and Attack while Embedding need it again.

## v61.2 - bases and guards are unlocked by learning the perk again
- Pike Man Base, Reverse Pike Base, Total / One Handed / One H Inverted / Long / Monkey bases and the Duelist / Offensive / Half Sword
  guards are perks in the learn menus again. Holding the weapon is not enough.
- The Spear Grip, Staff Base and Sword Guard mutations appear only while you hold that weapon AND know at least one of its bases or
  guards. The menu lists only the ones you learned, plus "none". The perks that depend on a base need it again.

## v61.3 - embed bug: spear stays "embedded" after the enemy leaves
- Cause: when the embed ended, the old target kept its "impaled" marker for up to 20 s, so the next scan could still find it (or a
  wrong monster) and treat you as embedded. Releasing now clears the marker on the target (monsters and NPCs).
- The spear now comes free when: the target is more than 2 tiles away, or you step away from it (you moved and the distance grew).
  It stays attached if the target follows you at the same distance. The firm-mode wall push-back no longer counts as stepping away.

## v61.4 - one handed swords: Deep Thrust redone
- The knife-oriented "Deep Thrust" (text about knives and piercing weapons) is gone from the one handed swords menu and no longer
  applies to MEDIUM-SWORDS (it stays for knives, spears and thrusting swords).
- In its place the sword "Thrust" follows your description: from little to higher damage, bleeding that varies and follows the damage,
  low stamina, normal speed.
