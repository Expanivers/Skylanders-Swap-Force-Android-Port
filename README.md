# Skylanders SWAP Force – Android port

A native Android (arm64, Vulkan) and Windows port of the Wii U version of Skylanders SWAP Force (EU, v16), made by
static recompilation. It is based on [wwhd-recomp-mods](https://github.com/asadsi/wwhd-recomp-mods) and
[ZeldaWWHDRecomp](https://github.com/ZeldaWWHDRecomp/ZeldaWWHDRecomp).

**There is no game in this repository**: no game files, no recompiled game code, no pictures, no APK. You need your own
copy of the game, and everything made from it (generated code, pictures, the APK) must stay with you.

## Features

**Skylanders without a portal**
- An emulated Portal of Power: choose any figure from a menu with pictures, filtered by element and series. SWAP Force
  figures can be mixed, top and bottom half on their own. Magic items, adventure packs and sidekicks work too.
- Figures keep their level, gold and upgrades.
- Editor for the figure on the portal: hat, gold, level, abilities, upgrade path and Soul Gem ability.

**Saving**
- Save states: four slots that keep exactly this moment and still load after the app was closed.
- Automatic save states every 5, 10, 15 or 30 minutes of play, in a slot of their own.
- Export and import of saved games and figures as one ZIP. Saved games and figure dumps (`.sky`, `.bin`) of Cemu can be
  imported as well. The app makes a backup first.
- Progress editor: story, stars, collectibles, accolades and modes one by one, or everything to 100 %.

**Less waiting**
- Quick start past the logos and films, with the language already chosen.
- Skip button for dialogues, cutscenes and films, or skipping by itself.
- Straight to Woodburrow, past the tutorial.

**Cheats** (all off by default)
- Invincible: your Skylanders lose no health.
- Revive all Skylanders that are exhausted in this level.
- Elemental gates open for any Skylander.
- SWAP zones with any Skylander: the right figure steps in for the zone, afterwards yours comes back.

**Picture and battery**
- 720p, 1080p, 1440p or 4K; 30 or 60 frames per second; even frame pacing for 90 and 120 Hz displays.
- Smart upscaling (edge-adaptive, after AMD FSR 1) for a picture smaller than the display, meant for 720p: drawn small, enlarged
  sharply. Saves power.
- Made to use less power: fewer whole-picture transfers in the GPU, lower CPU clocks when there is time left, a 60 Hz display mode at
  30 and 60 frames per second.
- Anti-aliasing, 16x anisotropic filtering, original 16:9 or stretched to the whole display.
- The GamePad screen in a corner, automatic, on its own or off.
- Display of frame rate, temperature and load; other Adreno drivers can be installed.

**Controls**
- Touch buttons with adjustable size and visibility.
- Bluetooth and USB controllers with free button mapping, stick dead zone and vibration.

**Setup and languages**
- Guided setup on the first start. It takes the game from a folder or unpacks a `.wua` of Cemu by itself.
- Menus and setup in German, English, French, Italian, Spanish, Dutch, Danish, Finnish, Norwegian and Swedish; the game's
  own language is chosen separately.

### Limits

- Only the EU version with update 16. Android: arm64, Android 13 or newer, Vulkan 1.3. Tested on one phone, a Galaxy S26
  Ultra; at 60 frames per second it gets warm after some minutes and slows down.
- The power saving of 27 December 2026 has been checked on the PC (the same picture in two levels). On the phone it is not measured yet
  for this game; the same changes saved about a quarter in the Trap Team port.
- Two players have not been tested.
- Only some kinds of SWAP zones have been tested with the cheat, and a few dialogues cannot be skipped.
- The translations apart from German and English have not been proofread. Corrections are welcome
  (`swap/translations/`).

## What is in it

- `swap/` – the runtime (Cafe OS layer, GX2 on Vulkan, menus) and the Android app
- `tools/` – the recompiler setup (`gen_swap.py`), changes to the original runtime (`patch_runtime.py`), pictures for the
  figure menu, test and build scripts
- `wwhd/` – the original project's sources, unchanged (wwhd-recomp-mods 4a6b723, without its documentation, Android app
  and examples): `gen_swap.py` uses its recompiler, and `patch_runtime.py` starts from its runtime
- `swap/third_party_src/` – the source archives of the libraries
- `swap/translations/` – the menus' texts in French, Italian, Spanish, Dutch, Danish, Finnish, Norwegian and Swedish
  (German and English are in the code); `make_texts.py` checks them

No other source repository is needed.

## Building (Windows)

The scripts expect everything in `C:\SwapPort`.

1. `git clone` this repository to `C:\SwapPort`
2. Put your extracted game into `C:\SwapPort\game`: `code`, `content`, `meta` and `update\content`
3. Generate the game's code: `python tools\gen_swap.py C:\SwapPort\game\code\nova-cafe-fin.rpx C:\SwapPort\gen`, and the
   menu pictures with `tools\portraits.py` and `tools\hat_pictures.py`
4. Needed: Visual Studio 2022 build tools, LLVM, CMake, Ninja, JDK 17, Android SDK 36 with NDK 30.0.16248370
5. `tools\phone_build.ps1 -NoInstall` builds the APK (Gradle fetches the Android build tools from Google)

Optional: `tools\profile_build.ps1` and `tools\profile_run.ps1` play some levels on the PC and make a profile that lets the compiler
optimize the phone version. `tools/power_test.ps1` compares settings by the phone's own current meter.

On the first start the app guides through its setup.

## Licence

MPL-2.0 ([LICENSE](LICENSE)), as in the original project; see [NOTICE](NOTICE) and [CREDITS.md](CREDITS.md) for
third-party parts. Developed with AI assistance (Claude).

An unofficial fan project, not affiliated with or endorsed by Activision or Nintendo. All names belong to their owners.
