# Changes Suitable for Upstreaming to `aikatore/recvx-enhanced-port`

[简体中文](UPSTREAM_CONTRIBUTION.md) | **English**

This list compares `v0.8.4` (`4268bce`) against the local final build, ranked by upstream acceptance likelihood and general value so each item can be submitted as a clean standalone PR or Issue.

## 1. High-Priority PRs (General Bug Fixes — Strongly Recommended)

| Change | Patch / File | Issue | Fix |
|---|---|---|---|
| **1. `MRY[23]` 64-bit map object OOB crash** | `patches/01-decomp-map-oob-fix.patch`<br>(`decomp/src/ps2/veronica/prog/map.c`) | After scanning `MRY.AFS[5..70]`, only `MRY[23]` (Stage 3 Floor 0: Military Training Facility B1, rooms `3/00`, `3/01`, `3/20`, `3/21`, `3/22`) has 31 objects (`0..30`) while bytecode offsets `534`/`554` reference out-of-bounds **`obj=39`**. Harmless zero padding on PS2; under 64-bit `bhMlbBinRealize()` compact layout it reads a bogus `model` pointer and crashes with `0xC0000005` / `SIGSEGV`. | In `MapCodeProcess()` `case 3`, validate `0 <= idx < mwP->map_mdl.obj_num` (setting `mwP->cur_objP = NULL` if invalid), guard `case 4` against `NULL`, and fix `MapCncInit()`'s outer loop bound from `map_num` to `mwP->cnc_map` (fixes a 6× overwrite). |
| **2. Android Scudo guard-page `SIGSEGV`** | `patches/02-zh-cn-and-android-core.patch`<br>(`pc/glue/lang_glue.c`) | `Clut_Load_Func` (`ps2_loadtim2.c:474`) uploads a fixed 64 qwords (1024 B) even for 128 B 4bpp palettes. Under Android 11+'s Scudo allocator, reading past an allocation tail bordering a `PROT_NONE` page triggers `SIGSEGV`. | Allocate `calloc((size_t)n + 2048, 1)` in `read_bin_file()` for trailing zero-filled guard padding. |
| **3. Windows NTFS `libnatpmp` `<version>` collision** | `patches/02-zh-cn-and-android-core.patch`<br>(`pc/CMakeLists.txt`) | `libnatpmp` ships an extensionless `VERSION` file exposed via `INTERFACE_INCLUDE_DIRECTORIES`. On case-insensitive Windows NTFS, C++20/NDK Clang++ `#include <version>` accidentally resolves to it and breaks the build. | Clear `natpmp`'s `INTERFACE_INCLUDE_DIRECTORIES`, scope the include path to `src/net/portmap.c` only, and add `-Wno-return-type` to `GAME_SOURCES` for Clang 17 compatibility. |
| **4. `lang_char()` bounds guard** | `patches/02-zh-cn-and-android-core.patch`<br>(`pc/src/host/glyphs.c`) | Reverse lookups with an index smaller than `f->base` read invalid cells. | Add a `< f->base` bounds check returning `'?'`. |

## 2. High-Value Content PRs (Recommended as Separate PRs)

| Change | Files | Description |
|---|---|---|
| **5. Full Simplified Chinese (`zh-CN`) UI translation** | `translation/ui_zh.json`<br>`patches/03-tr-table-zh-cn.patch` | Covers all **2,217** enhanced UI strings in `tr_table.inc` (settings, online, BioRand, cheat menu, etc.), verified for `printf` placeholders, leftover kana removed (`オート`→`自动`, `オフ`→`关闭`), and duplicate labels disambiguated (`Location`→`区域`, `Position`→`位置`). Open an Issue first if upstream has not yet decided on a `LANG_ZH` column/atlas design. |
| **6. `LANG_ZH` multi-language framework** | `patches/02-zh-cn-and-android-core.patch`<br>(`pc/src/host/lang.h`, `glyphs.c`, `pc/glue/lang_glue.c`, `pc/src/import/lang.c`) | Allocates `0xD800..0xF7FF` (13-bit, clear of `0xFE00+` control codes), supports dual-layer fonts (original disc font + `ZH_FONT.BIN` UI extension atlas), and updates `test_lang.c` / `test_menu_tr.py`. |

## 3. Optional Feature PRs (Confirm Style via Issue First)

| Change | Files | Description |
|---|---|---|
| **7. Android orientation toggle + gyro aim** | `android/.../RecvxActivity.java`, `pc/src/host/android.c`, `pc/src/input/touch.c`, `pc/src/input/tps_input.c` | Adds `TC_ORIENT` (portrait/landscape toggle) to the touch `F` menu and integrates orientation-aware `SDL_SENSOR_GYRO` aiming. |
| **8. Android incremental `mods/` extraction** | `pc/src/host/android.c` | Uses `version.txt`, marker files, and `access(line, F_OK) == 0` to skip already-extracted assets so upgrades only unpack newly added files. |
| **9. Android `2x` resolution floor for small CJK text** | `pc/src/gs/gs_gl.c` | Dynamic scaling down to `1x` makes small CJK menu text illegible. Upstream could consider offering a user-configurable minimum render scale. |

## 4. Personal Customizations NOT Recommended for Upstreaming

- `patches/04-disable-update-check.patch`: Disables upstream update checks and menu entries (for offline builds only).
- Personal attribution text in `pc/glue/lobby_glue.c`.
- Hardcoded Snapdragon 865 / 4:3 handheld defaults in `pc/src/host/host.c` (`aspect = 0`, `scale = 2`, default over-the-shoulder camera, convenience toggles).
- App name rewrite and custom icons in `android/app/src/main/res/values/strings.xml`.
- Hardcoded `zh_item_names[]` / `zh_room_names[]` in `pc/glue/cheat_glue.c` (workaround for fan Chinese discs; the clean upstream solution is fixing the `SLPS_950.26` `SYSMES.ALD` reverse mapping or loading names from `lang.txt`).
- Binary font outputs such as `pc/src/host/zh_font_data.c` (involve third-party fonts/templates and should not enter the repo).
