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

On the first start the app asks for the language, the game files (a folder, or a `.wua` of Cemu with the game and its
update, which it unpacks itself), the picture and the controls. Saved games and figures
can be exported and imported under System > Backup, also from Cemu.

## Licence

MPL-2.0 ([LICENSE](LICENSE)), as in the original project; see [NOTICE](NOTICE) and [CREDITS.md](CREDITS.md) for
third-party parts. Developed with AI assistance (Claude).

An unofficial fan project, not affiliated with or endorsed by Activision or Nintendo. All names belong to their owners.
