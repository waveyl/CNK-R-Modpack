# v63.1 - UPD 01 12 2026 (modinfo.json shows v63.1)
Fix: removed the ARMOR_BASH / ARMOR_CUT / ARMOR_STAB enchantment values (invalid in 0.I, caused a load error). Protection now comes only from reduced damage taken.


## New category: Preparation (perk menu > Preparation)
Fight preparations, like the street fighter who clenches his teeth before a fight. Learn the perks in the menu; the
"Preparation" mutation (appears once you know one) turns each one on or off. They are independent: you can have more than one on.

- Clenched Jaw: -8% bash damage taken and a 35% chance on each hit taken to shake off stun / daze.
- Neck Crack: micro bonus to dodge (+2).
- Protective Chin: -7% cut and stab damage taken.

## Simplifications (untested in game)
- The game has no separate neck body part and enchantments cannot target a body part, so the bonuses apply to the whole body
  as small values instead of only head / neck. Neck Crack's "more dodge for head blows" is a general micro dodge bonus, and
  Protective Chin's "neck damage goes to the chin" is a small cut/stab reduction.

## Files
New: PERKS/v63_preparo_perks.json, EOC/v63_preparo_eocs.json, enchantments_v63.json, v63_menus.json.
Changed: menu.json (Preparation entry in the main perk menu), modinfo.json (v63.0).
