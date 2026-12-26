# Skylanders SWAP Force – Android port

A native Android (arm64, Vulkan) and Windows port of the Wii U version of Skylanders SWAP Force (EU, v16), made by
static recompilation. It is based on [wwhd-recomp-mods](https://github.com/asadsi/wwhd-recomp-mods) and
[ZeldaWWHDRecomp](https://github.com/ZeldaWWHDRecomp/ZeldaWWHDRecomp).

**There is no game in this repository**: no game files, no recompiled game code, no pictures, no APK. You need your own
copy of the game, and everything made from it (generated code, pictures, the APK) must stay with you.

## What is in it

- `swap/` – the runtime (Cafe OS layer, GX2 on Vulkan, menus) and the Android app
- `tools/` – the recompiler setup (`gen_swap.py`), changes to the original runtime (`patch_runtime.py`), pictures for the
  figure menu, test and build scripts

## Building (Windows)

The scripts expect everything in `C:\SwapPort`.

1. `git clone` this repository to `C:\SwapPort`, and the original project next to it:
   `git clone https://github.com/asadsi/wwhd-recomp-mods C:\SwapPort\wwhd`, then
   `git -C C:\SwapPort\wwhd checkout 4a6b723f030f646287b29d58d3db231a045f19ff`
2. Put your extracted game into `C:\SwapPort\game`: `code`, `content`, `meta` and `update\content`
3. Generate the game's code: `python tools\gen_swap.py C:\SwapPort\game\code\nova-cafe-fin.rpx C:\SwapPort\gen`, and the
   menu pictures with `tools\portraits.py` and `tools\hat_pictures.py`
4. Needed: Visual Studio 2022 build tools, LLVM, CMake, Ninja, JDK 17, Android SDK 36 with NDK 30.0.16248370
5. `tools\phone_build.ps1 -NoInstall` builds the APK

On the first start the app asks for the language, the game files, the picture and the controls.

## Licence

MPL-2.0 ([LICENSE](LICENSE)), as in the original project; see [NOTICE](NOTICE) and [CREDITS.md](CREDITS.md) for
third-party parts. Developed with AI assistance (Claude).

An unofficial fan project, not affiliated with or endorsed by Activision or Nintendo. All names belong to their owners.
