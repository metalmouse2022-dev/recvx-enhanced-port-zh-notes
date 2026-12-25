# `recvx-enhanced-port` Multi-Language & Localization Technical Specification

[简体中文](TECH_SPEC.md) | **English**

> **Source baseline**: `aikatore/recvx-enhanced-port` `v0.8.4` (commit `4268bce`)  
> **Upstream references**: `docs/LANGUAGES.md`, `docs/BUILDING.md`, `docs/ARCHITECTURE.md`

---

## 1. Disc Image Specifications

| Release | Serial (`SYSTEM.CNF`) | Approx. Size | Role |
|---|---|---|---|
| **PS2 US (NTSC-U)** | `SLUS_201.84` | ~1.88 GB | **Only required master disc.** Hardcoded memory layout and resource indices depend on the US release. Note: US rooms contain **no cutscene subtitle text** (only empty `0xFF02 1` placeholders). |
| **PS2 JP Complete (NTSC-J)** | `SLPM_650.22` | ~1.88 GB | **CJK reference disc.** Ships a 4-page 512×512 4-bit font, 565 cutscene subtitle timings, and 117 512×512 file-page images (`ITEM1/2.AFS` entries 160..276). |
| **PS2 EU (PAL)** | `SLES_503.06` | ~3.99 GB | Contains `ENG`/`FRA`/`GER`/`SPA` folders; French/German/Spanish include ~470 cutscene subtitle timings useful as reference. |
| **PS2 Fan Chinese Release** | Usually `SLPM_650.22` (rarely `SLUS_201.84`) | 1.88–2.6 GB | **Path A data source.** Builds derived from `SLPM-65022` closely match the upstream Korean (`SLPM-65022`) importer layout. |

---

## 2. Language Pack Layout (`mods/import/<source>/<code>/`)

After startup or import, `lang_scan()` (`pc/glue/lang_glue.c`) scans for `mods/import/<source>/<code>/lang.txt`. Any complete, valid `lang.txt` makes that language selectable under `LANGUAGE`.

```text
mods/import/<source>/<code>/
├── lang.txt            # Required! Written last; version, glyph widths, file tables, subtitle count
├── SYSMES.ALD          # System messages & item names (re-indexed to US layout)
├── ROOMS.MES           # Merged messages for all 205 rooms (custom RMES container)
├── SAVELOAD.MES        # Optional: save/load memory card prompts (45 entries from executable)
├── SYSTEM.AFS/
│   ├── 1               # Required: font TIM2 textures (first 4 pages are 512×512 4-bit for CJK) + YOU DIED texture
│   └── 2               # Optional: computer terminal font & graphics
├── ADV.AFS/            # Optional: title screen (2), options menu (4), warning (0), title voice (3)
├── MRY.AFS/            # Optional: map labels & area name textures
├── ITEM1.AFS/          # Optional: inventory text (145..159), CJK file-page images (160..276)
├── ITEM2.AFS/          # Optional: Disc 2 equivalents
├── RM_0000.RDX         # Optional: opening crawl textures (textures 85..87)
└── MOVIE/              # Optional: ending/demo movies (only entries differing from US)
```

---

## 3. Core Binary Formats

### 1. Text Control Codes (`u16` Little-Endian Stream)
All messages are little-endian `uint16_t` arrays:
- `0x0000 .. 0xFDFF`: Glyph code
  - **US/EU/RU/PT**: Direct font cell index (US `0..94` = `ASCII - 32`).
  - **CJK (JP/KO/recommended for ZH)**: For `code >= LANG_JA_BASE (108)`, cell index = `code - 108`. Codes `< 108` are reserved for engine-emitted ASCII digits/timers/counters and map to full-/half-width look-alikes in the CJK atlas (or fall back to the US font).
- `0xFE00`: Instant display (no typewriter effect; **all cutscene subtitles start with `0xFE00`**).
- `0xFE01 .. 0xFE05`: Text color switches (green/red/blue, etc.).
- `0xFE08`: Timed page advance.
- `0xFF00`: Line break (`\n`).
- `0xFF01`: Space (width 14 on US, 28 on CJK).
- `0xFF02 <u16 n>`: Wait `n` frames (**takes 1 `u16` operand**).
- `0xFF03 <u16 id>`: Insert item name (**takes 1 `u16` operand**; ⚠️ `0xFF03 0xFFFF` means "current item being interacted with"—it is **NOT** a string terminator!).
- `0xFF04`: Option cursor position (Yes/No choices).
- `0xFFFF`: End of message.

### 2. `SYSMES.ALD`
```text
[u32 items_table_bytes]     # Byte length of item-name table (4-byte aligned)
[MesTable items]            # 183 item names
[u32 sys_table_bytes]       # Byte length of system message table
[MesTable sys]              # 494 entries on US (300 on JP; remapped via ja_card during import)
```
`MesTable` layout:
```text
[u32 count]
[u32 offset_0] ... [u32 offset_{count-1}]   # Byte offsets relative to start of this MesTable
[u16 data ...]                              # Messages terminated by 0xFFFF
```
Key US (`SLUS-20184`) index ranges:
- `0 .. 279`: General system prompts (pickup, doors, status; aligned across regions).
- `280 .. 446`: Text pages for 24 files (if `fpics|160` is enabled for CJK, files render as 512×512 images from `ITEM1/2.AFS` and these entries can stay empty or English).
- `447 .. 448`: Load game confirmation.
- `451 .. 493`: Memory card save/load and controller prompts (43 entries).

### 3. `ROOMS.MES` (`RMES` Container)
```text
[4 bytes]  "RMES"
[u32]      version = 1
[u32]      room_count (normally 205)
[room_count × (u32 offset, u32 size)]  # size == 0 means no replacement messages for that room
[MesTable room_0] [MesTable room_1] ... # Each non-empty room is a standard MesTable
```
> **Cutscene subtitle mechanism**: When `bhSetRoom` merges room messages, if the US slot is empty or `0xFF02 1` while the language pack entry begins with `0xFE00`, the engine treats it as a **cutscene subtitle** controlled independently by the `Subtitles` toggle.

### 4. `SAVELOAD.MES`
Standard `MesTable` with `count == 45` and total size strictly `<= 10956` bytes (`SaveLoadMessage` buffer size).

### 5. `lang.txt` (v4)
```ini
# recvx language 4
source|<source_key>
iso|<iso_path>
widths|<w0,w1,...,w107>         # 108 ASCII look-alike widths for CJK (or blank to default to 28)
offsets|<o0,o1,...,o107>        # Optional for CJK: look-alike left offset + 32
fstbl|<24 comma-separated ints> # Max page index (pages - 1) for each of the 24 files
fsheader|<24 comma-separated ints> # Starting page offset for each of the 24 files
subtitles|<count>               # >0 enables the Subtitles toggle
fpics|160                       # Starting ITEM1/2.AFS index for CJK image file pages (0 for text)
pageend|5,4,3,2,1,0             # Playing Manual hidden pages by story flag (JP/KO: 5..0, US: 7..0)
```

---

## 4. Font Atlas (`SYSTEM.AFS/1`) and Capacity Constraints

- **Per-page layout**: 512×512 px, 4-bit indexed (16-color CLUT), TIM2 format; divided into **18 × 18 = 324 cells**, each **28 × 28 px** (8 px right/bottom margin).
- **Cell math**: `page = cell / 324`, `col = (cell % 324) % 18`, `row = (cell % 324) / 18`.
- **Native CJK capacity**: First **4** TIM2 textures in `SYSTEM.AFS/1` = `4 × 324 = 1,296` cells.
  - JP uses 314 cells for Latin, kana, and punctuation, leaving ~982 cells for kanji (~1,100 total kanji used by the script).
  - KO replaces 755 cells (736 Hangul syllables + punctuation).
  - **Chinese bottleneck**: Full Chinese scripts typically need **2,000–2,800 unique hanzi**.
    - **Path A/B (unchanged page count)**: Keep the 24 long files as images (`fpics|160`) and trim dialogue vocabulary to ~1,180 common characters.
    - **Path C (recommended)**: Expand the font page cap in `lang_glue.c` (`XFont` and `bhSetFontTexture`) from `4` to **`12` pages (3,888 cells)** to eliminate missing characters.

---

## 5. Exact Source Anchors (Path A Full Integration / Path C)

| Source File | Key Edits |
|---|---|
| `pc/src/host/lang.h` | 1. Add `LANG_ZH` to `enum { ..., LANG_IT, LANG_ZH, LANG_COUNT };`.<br>2. Extend `lang_cjk(l)` to `((l) == LANG_JA \|\| (l) == LANG_KO \|\| (l) == LANG_ZH)`.<br>3. If atlas exceeds 1,938 cells, review the 11-bit `0x7FF` mask in `LANG_OTHER(l, c)`. |
| `pc/src/import/import.h` | Append the new import source at the **end** of `enum { ..., IMPORT_DARKSIDE, IMPORT_SLPM65022ZH, IMPORT_SOURCES };` to preserve `g_import_hidden` bit positions. |
| `pc/src/import/import.c` | Register the Chinese import entry in `import_sources[]` (name, serial, `IMPORT_CAT_LANGUAGES`). |
| `pc/src/import/lang.c` | 1. Append `"zh-CN"` to `lang_codes[]` and `"\xE7\xAE\x80\xE4\xBD\x93\xE4\xB8\xAD\xE6\x96\x87"` (简体中文) to `lang_names[]`.<br>2. Add Chinese disc detection rules in `lang_discs[]` (or distinguish JP/KO/ZH in `fan_patched()`). |
| `pc/glue/lang_glue.c` | 1. `XFont` struct: expand `name[4]`/`mem[4]` to `name[12]`/`mem[12]` (along with `tim_chunks` limit and `font_keep` bitmask).<br>2. `script_at()`: Chinese and Japanese share `U+4E00..U+9FFF`; prefer `LANG_ZH` when installed so "简体中文" is not rendered with Japanese glyphs in other UI languages. |
| `pc/src/host/glyphs.c` | 1. Add UTF-8 glyph table `zh_cells[]` and punctuation table `zh_signs[]`.<br>2. Expand `cjk[]` from 2 to 3 entries and index `cjk_of(l)` for `LANG_JA` / `LANG_KO` / `LANG_ZH`.<br>3. Replace global `JA_CELLS` with per-language `max_cells` if expanding pages (1296 for JP/KO, 3888 for ZH).<br>4. Verify full-width Chinese punctuation mappings (`，。！？：「」`) in `code_of()`. |
| `pc/src/host/tr_table.inc` | **2,209** UI strings total; append column 11 (Simplified Chinese UTF-8). Use `tools/tr_table_helper.py` for merge and validation. |
| `pc/src/host/overlay.cpp` | Add `zh[]` system font list in `lang_fonts()`: `"C:/Windows/Fonts/msyh.ttc"`, `"C:/Windows/Fonts/simhei.ttf"`, `"C:/Windows/Fonts/simsun.ttc"`, `"/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"`, `"/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"`, and include `l != LANG_ZH`. |
| `pc/tests/test_lang.c` | Run `ctest --test-dir build -R lang` to verify every Chinese character in `tr_table.inc` exists in `zh_cells` and all `printf` placeholders match. |
