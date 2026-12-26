# Alduin's Bane Fix

Skyrim SE/AE mod that watches the Alduin's Bane quest and gets it moving when it stops: the Elder Scroll vision,
the fight at the Throat of the World and Alduin's escape. Works with the quest already in progress.

## Automatic fixes
Checked every 3 seconds while the quest runs. A notification shows when one acts.
- **First dragon of the vision does not die**: killed 45 s after stage 35, or 150 s after stage 32.
- **Alduin does not land in the vision**: moved to his landing spot after 90 s
  ([UESP](https://en.uesp.net/wiki/Skyrim:Alduin%27s_Bane)'s fix).
- **Two Alduins**: the past one is removed when the vision ends.
- **Alduin is friendly to you**: some mods add you to a faction that is his friend, such as
  [White Hearth](https://www.nexusmods.com/skyrimspecialedition/mods/135581). That faction becomes his enemy and the fight starts.
- **Alduin does not fight**: his aggression and combat are restored.
- **Alduin stays on the ground after the fight**: his last line can stop halfway, and the quest waits for it. After
  30 s he is released, as the end of the line would do. The whole line takes about 27 s, so a normal ending is not cut.
- **Alduin does not leave**: once released he cannot be hit, so followers do not keep him down. If he is still there after
  120 s, the escape ends.
- **Dragonrend does nothing**: `MQAlduinIgnoreDragonrend` stuck at 1 goes back to 0, except while the main quest sets it on purpose.

## Panel
SKSE Menu Framework > Alduin's Bane Fix > Unstick: the quest's part and stage, whether Alduin is hostile and whom he
targets, and a button for each fix. Use the buttons only if you are stuck, and save first. A command runs when you close the menu.

## Requirements
- SKSE64, PapyrusUtil SE
- SKSE Menu Framework 3 (panel only; the automatic fixes work without it)

## Install
Download the `Alduin's Bane Fix` artifact from the latest successful Actions run and install it in MO2. The FOMOD asks for
the patches. The one marked ⚠ is for a DLL-only mod: tick it by hand. All plugins are ESL-flagged.

If you add or remove one of the mods the patches cover, run the installer again.

## Compatibility
The main plugin edits no game record. FOMOD patches:
- **[Dragons Use Thu'um](https://www.nexusmods.com/skyrimspecialedition/mods/87085)** (`AlduinsBaneFix - Fire Patch.esp`): stops the CTD when
  Alduin's fire hits the Time-Wound, by removing the fire glow (`FireFXShader`) on whatever his fire hits. His fire rain in
  this fight falls at the game's own pace instead of every 0.1 s. Damage is unchanged. Versions for Better Dragon Breath and Dragon War.
- **[Dragon Races of Skyrim](https://www.nexusmods.com/skyrimspecialedition/mods/159377)** (`AlduinsBaneFix - Vision Dragons.esp`): shows two
  dragons that are invisible in the vision, including the one Gormlaith kills. They get the new race but not the outfit that is
  now its body. Versions for Dragons Use Thu'um, Dragon War and Better and Realistic Dragon Melee.
- **[Fight With Me](https://www.nexusmods.com/skyrimspecialedition/mods/194766)** (`ABF_FightWithMeGuard.dll`): stops the CTD when you
  read the Elder Scroll and Fight With Me tells a follower with no AI process to equip a weapon. Only Skyrim 1.6.1170 with
  SeverActions; otherwise it changes nothing.

Use only one mod that fixes this quest.

## Layout
- `data/`: files that ship in the mod (`AlduinsBaneFix.esp`, the script and its source)
- `optional/`: the patch plugins, one folder per version
- `src/panel/`: the SKSE Menu Framework panel (C). It talks to the script through `ABF_cmd.txt` and `ABF_status.txt` in
  `Data/SKSE/Plugins`, and never touches the game's memory
- `src/fight-with-me-guard/`: the Fight With Me patch (C)
- `tools/build_esp.py`: rebuilds `data/AlduinsBaneFix.esp`; with `--mods`, also the patches, from the original plugins
- `tools/build.sh`: builds both DLLs with mingw-w64 and packs `data/` as `core` and the patches into `build/fomod`
- `tests/`: runs the compiled script through the ending of the fight, outside the game
- `fomod/`: the installer
- Compiling `ABF_Main.psc` needs the script sources of the game, SKSE and PapyrusUtil
- Logs: `ABF:` lines in `Papyrus.0.log`, and `Documents/My Games/Skyrim Special Edition/SKSE/ABF_FightWithMeGuard.log`

## AI disclosure
The mod's code (the script, the SKSE plugins, the ESP builder and the build pipeline) is written with the help of an LLM,
Claude (Anthropic), under the direction of the author, who designs the fixes, reviews the changes and tests them in game.

## License
GPL-3.0. See `LICENSE.md`.
