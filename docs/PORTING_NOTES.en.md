# Resident Evil Code: Veronica X Enhanced Port — PC & Android Chinese Porting Notes

[简体中文](PORTING_NOTES.md) | **English**

> Upstream baseline: [`aikatore/recvx-enhanced-port`](https://github.com/aikatore/recvx-enhanced-port) (`v0.8.4` / `4268bce`, `decomp` `08397c8`)  
> Target platforms: Windows x64 (PC) & Android `arm64-v8a` (target device: Snapdragon 865 / Android 13 / 4:3 handheld, single APK < 2 GB)  
> This document has been scrubbed of all personal local paths, API keys, and signing passwords.

---

## 1. Core Architectural Changes

- **Language extension (`LANG_ZH`)**: Added `LANG_ZH` in `lang.h` and allocated code range `0xD800..0xF7FF` (13-bit) for `LANG_OTHER(LANG_ZH, c)` to stay clear of `0xFE00+` control codes.
- **Two-tier font strategy**:
  - Story and item text reuse the Chinese reference disc's original font (`ZH_GAME.BIN`).
  - Enhanced UI, cheat menus, and room names use a 4-page `512×512` (18×18 grid, 28×28 px) 4bpp atlas (`ZH_FONT.BIN`, 1,296 cells capacity, 1,126 populated glyphs) rendered from `HarmonyOS_Sans_SC_Medium.ttf`.
- **Complete enhanced UI translation**: `translation/ui_zh.json` covers all 2,217 `tr_table.inc` entries, verified for matching `printf` placeholders, zero leftover kana, and consistent terminology.
- **Single-APK embedded ISO & incremental extraction**: `noCompress 'iso'` mounts `assets/usa.iso` with zero extra disk copy (NTFS hardlink recommended on Windows) and streams it at runtime via `AAsset_openFileDescriptor` + `pread64`. `mods/` extraction checks `mods_manifest.txt` and marker files with `access(line, F_OK) == 0` so upgrades never re-extract unchanged files.

---

## 2. Root Causes and Fixes for Critical Bugs

### 2.1 Android Launch Crash: Scudo Guard-Page Out-of-Bounds Read (`SIGSEGV`)
- **Symptom**: `Clut_Load_Func` (`ps2_loadtim2.c:474`) triggered `SIGSEGV` while loading the 4bpp TIM2 palette at the tail of `ZH_FONT.BIN`, faulting directly on a `0x...000` page boundary.
- **Root cause**: `Clut_Load_Func` unconditionally uploads 64 qwords (1024 B) even when a 4bpp palette is only 128 B. Windows heaps typically let this pass silently, but Android 11+'s **Scudo** allocator places a `PROT_NONE` guard page immediately after large allocations.
- **Fix**: Changed `read_bin_file()` in `pc/glue/lang_glue.c` to use `calloc((size_t)n + 2048, 1)` so every buffer ends with 2048 B of safe zero padding.

### 2.2 Map Open Crash at Specific Location (`0xC0000005` / `SIGSEGV`)
- **Symptom**: Immediately after printing `ARGB1555` and `malloc area = ...`, the process terminated with an empty stack trace.
- **Root cause**: Scanning `MRY.AFS[5..70]` showed that **only `MRY[23]` (Stage 3 Floor 0: Military Training Facility B1, used by rooms `3/00`, `3/01`, `3/20`, `3/21`, `3/22`)** has an object table of 31 entries (`0..30`), yet bytecode offsets `534` and `554` reference out-of-bounds index **`obj=39`**.
  - On original PS2 (and 32-bit builds), `obj[39]` landed in trailing zero padding where `model == NULL` was silently skipped.
  - On 64-bit builds (`bhMlbBinRealize()` in `disc64.c`), `obj[0..30]` and `model[0..23]` are packed inside the same `calloc` block, so `mwP->map_objP + 39` always lands inside the model array, reads a bogus non-null `model` pointer, and crashes inside `njCnkEasyMultiDrawModel()`.
- **Fix** (see `patches/01-decomp-map-oob-fix.patch`):
  - Added `#ifdef TARGET_PC` bounds checking in `MapCodeProcess()` `case 3` (sets `mwP->cur_objP = NULL` when out of bounds);
  - Added a `mwP->cur_objP != NULL` guard in `case 4`;
  - Fixed the outer loop bound in `MapCncInit()` from `map_num` (which caused a 6× buffer overwrite) to `mwP->cnc_map`.

### 2.3 Cheat Menu / Give Item Name Off-by-One (+1 Row Shift)
- **Root cause**: `zh_item_names[]` in `pc/glue/cheat_glue.c` had an extra leading empty string `""`, shifting `id = 1..155` forward by one slot (e.g., `id 1` showed "无法使用" and `id 2` showed "火箭筒").
- **Fix**: Removed the leading `""` and appended a trailing `""`. Verified all 156 entries 1:1 against the disc's `SYSMES.ALD` (note: `tab[0]` holds the count, so `tab[id + 1]` is the offset for item `id`) and `itemdata[]`. Also checked `zh_room_names[1..18]` against `RoomNameSwitch` and `mes_sp` (`215 + k`).
- **Additional cleanup**: Renamed `Location` in `tr_table.inc` to `区域` to avoid colliding with `Position` (`位置`), and fixed 2 leftover Japanese kana strings (`オート` → `自动`, `オフ` → `关闭`).

### 2.4 Blurry Android Menu Text (Dynamic Resolution Stuck at `1x`)
- **Root cause**: In-game menus and small Chinese glyphs render onto the internal game framebuffer; dropping dynamic resolution to `1x` (480p) makes small Chinese glyphs unreadable.
- **Fix**: Raised the minimum scale in `auto_scale()` and `drs_update()` inside `pc/src/gs/gs_gl.c` to `2x`, and defaulted `scale = 2, dyn_res = 0` in `host.c`.

### 2.5 First-Launch `subtitles = 0` Overwriting Default on Android
- **Root cause**: Auto-enabling Chinese subtitles was not persisted to disk before subsequent logic wrote back the old default.
- **Fix**: Called `config_save()` once after all `#ifdef __ANDROID__` defaults and automatic language/subtitle detection finish in `pc/src/host/host.c`.

### 2.6 NDK Clang++ `<version>` Header Collision on Windows NTFS
- **Root cause**: `libnatpmp` ships an extensionless `VERSION` file at its root and exports it in `INTERFACE_INCLUDE_DIRECTORIES`. On case-insensitive Windows NTFS, C++ `#include <version>` accidentally includes that file.
- **Fix**: Cleared `natpmp`'s `INTERFACE_INCLUDE_DIRECTORIES` in `pc/CMakeLists.txt`, scoped the include path strictly to `src/net/portmap.c`, and added `-Wno-return-type` to `GAME_SOURCES`.

### 2.7 Disabling Built-in Update Checks and Menu Entry (Optional Patch)
- `patches/04-disable-update-check.patch`: Changes `.update_check` default to `0`, makes `update_start()` skip networking and thread creation, forces `update_newest()` to return `UPD_OFF` and `update_offer()` to return `0` (safe with existing `recvx.ini`), removes the option from `settings.c` and `menu_layout.c`, and drops the `Latest Version` line from the main menu corner.

---

## 3. Build, Size, and SSD-Friendly Tips

### 3.1 Build Toolchain Requirements
- **PC (Windows x64)**: MinGW-w64 GCC + CMake 3.30+ + Ninja (upstream depends on GCC's 32-byte array alignment—do not use llvm-mingw).
  - If `cmake/mingw-x86_64.cmake` cannot find prefixed `x86_64-w64-mingw32-windres`, explicitly pass `-DCMAKE_C_COMPILER=... -DCMAKE_CXX_COMPILER=... -DCMAKE_RC_COMPILER=.../windres.exe`.
- **Android (`arm64-v8a`)**: JDK 17 + Gradle 8.5/8.7 + SDK 34 + Build-Tools 34.0.0 + NDK r26d (`26.3.11579264`) + CMake 3.31.6.

### 3.2 Release vs RelWithDebInfo Size Comparison
- Win64 `RelWithDebInfo` (with DWARF debug info): `recvx.exe` ~54.9 MB (zip ~20.2 MB), convenient for direct `addr2line` lookups.
- Win64 `Release` (stripped): `recvx.exe` ~14.7 MB (zip ~6.4 MB), better for lightweight distribution; rebuild the matching commit with symbols if crash symbolication is needed.

### 3.3 In-Place Android APK Update for Native-Only Changes (Saves SSD Writes)
When only C/C++ code changes and `assets/` is untouched, avoid rebuilding the ~2 GB `assets/` bundle via Gradle:
1. Rebuild only `libmain.so` with NDK CMake.
2. Strip debug symbols with `llvm-strip --strip-unneeded`.
3. Stream-replace `lib/arm64-v8a/libmain.so` in the existing APK as a **standard non-ZIP64** entry (no data descriptor, `STORED`, **16 KB page-aligned** for `libmain.so`, 4 B aligned for other `STORED` entries) and remove old `META-INF/*.SF|RSA|MF`.
4. Verify alignment with `zipalign -c -p 4`, then re-sign and verify with `apksigner`:
```powershell
apksigner sign --v1-signing-enabled false --v2-signing-enabled true --v3-signing-enabled true `
  --ks <YOUR_KEYSTORE_PATH> --ks-key-alias <YOUR_ALIAS> `
  --ks-pass env:KEYSTORE_PASSWORD --key-pass env:KEY_PASSWORD `
  --out app-signed.apk app-unsigned-clean.apk
apksigner verify --verbose app-signed.apk
```
> Note: Python's `zipfile.ZipFile.open(..., force_zip64=True)` writes `0xFFFFFFFF` placeholders into the Local File Header of small entries (like `classes.dex`), causing `apksigner` to fail. Write standard 32-bit LFH and Central Directory records via `struct.pack` for APKs under 4 GB.
