# Antigravity Agent Onboarding Brief: `recvx-enhanced-port` PC Chinese Localization

[简体中文](AGENTS_BRIEF.md) | **English**

> **Audience**: Local Antigravity primary agent (used together with `TECH_SPEC.en.md` and `tools/` scripts)  
> **Target repository**: `https://github.com/aikatore/recvx-enhanced-port` (baseline `v0.8.4`, MIT license)  
> **Working philosophy**: **80% pragmatism** — prioritize playable, crash-free builds with 80%+ readable Chinese over obsessing over minor phrasing polish, non-critical textures, or 1 px alignment tweaks.

---

## 1. Non-Negotiable Guardrails (Read First)

1. **Master disc constraint**: `recvx.exe` only boots from the **PS2 US `SLUS-20184` (NTSC-U)** `.iso`. Do not break this assumption. Chinese must be mounted via the multi-language overlay (`mods/import/...` or native `LANG_ZH`).
2. **Compiler constraint**: **Never build `recvx.exe` with MSVC or clang-cl** (bitfield/32-byte alignment differences break rendering or crash). Always use **GCC**:
   - Linux cross-compile to Windows: `cmake -B build-win -G Ninja -DCMAKE_TOOLCHAIN_FILE=cmake/mingw-i686.cmake` (32-bit default) or `cmake/mingw-x86_64.cmake -DRECVX_64BIT=ON` (64-bit).
   - Native Windows build: **MSYS2 MINGW32** (or UCRT64/MINGW64 with `-DRECVX_64BIT=ON`).
3. **Text parser anti-freeze rule**: Pickup prompts in `SYSMES.ALD` (indices 152/157/158) contain `0xFF03 0xFFFF` ("current item name"). **The `0xFFFF` after `0xFF03` is an operand, NOT an end-of-string terminator!** Any code parsing `SYSMES.ALD` must skip the 1 `u16` operand for `0xFF02`/`0xFF03` or item pickups will hang. `tools/msg_codec.py` already handles this.
4. **`LANG_OTHER` bit-width limit**: `LANG_OTHER(l, c) = 0x8000 + (l << 11) + c` in `pc/src/host/lang.h` gives each language **11 bits (`0..2046`, `0x7FF` = space)** and supports up to 15 languages (11 exist; `LANG_ZH` is #12, valid).
   - If the Chinese atlas fits in ≤ 1,938 glyphs (e.g., 4 pages = 1,296 cells; max code with `LANG_JA_BASE=108` is 1,403 < 2,047), `LANG_OTHER` works unchanged.
   - If expanding past 1,938 glyphs (e.g., 10–12 pages for ~3,500 common hanzi), limit `LANG_OTHER` to cross-language subtitles or give `LANG_ZH` its own render/code-range path to avoid `c & 0x7FF` truncation.

---

## 2. Three Technical Paths (Decision Tree)

First inspect the user's disc images with `python3 tools/iso_inspector.py <iso_path>`, then pick a branch:

### Path A: Reuse an Existing PS2 Fan Chinese ISO (Fastest — Recommended First Test)
- **When to use**: User supplies a PS2 Chinese ISO (usually built on JP `SLPM-65022`).
- **Steps**:
  1. Confirm `BOOT2` serial (`SLPM_650.22` or `SLUS_201.84`), `SYSMES.ALD` item count (183), and system message count (~300 on JP, 494 on US).
  2. **Quick zero-compile validation (Phase 1)**:
     - If based on `SLPM-65022` with a 4-page 1,296-cell font, test importing it directly in official `recvx.exe` via `F9 -> Languages -> Korean fan translation` (the Korean importer checks for a JP disc without hiragana, which Chinese discs typically satisfy).
  3. **Full integration (Phase 2, requires build)**:
     - Follow the source anchors in `TECH_SPEC.en.md` to add `LANG_ZH` (`zh-CN`) and `IMPORT_SLPM65022ZH`, extract the 4-page font atlas and build `zh_cells`, then populate `pc/src/host/tr_table.inc` via `tools/tr_table_helper.py` (keep UI glyphs inside `zh_cells` or use an extended atlas/ImGui font).

### Path B: Zero-Compile Pure Mod Pack (US `SLUS-20184` Only)
- **When to use**: No Chinese ISO available and no C/C++ build environment set up yet.
- **Approach**: Masquerade as `mods/import/slpm65022ko/ko/` using the official `recvx.exe` loader. Build a compact 4-page (1,296-cell) Chinese atlas into `SYSTEM.AFS/1`, render the 24 long files as 117 512×512 TIM2 images in `ITEM1.AFS`/`ITEM2.AFS`, and fit dialogue/system text within ~1,180 common hanzi.
- **Trade-off**: The enhanced built-in menu (`ENHANCED SETTINGS`) remains in Korean or English.

### Path C: Full Modern PC Chinese Edition (Expanded Font Pages + Native `zh-CN` Slot)
- **When to use**: Seeking high-quality Chinese presentation with a GCC/MinGW toolchain available.
- **Key changes**:
  1. Add `LANG_ZH` (`"zh-CN"` / `"简体中文"`) across `lang.h`, `import.h`, `lang.c`, `lang_glue.c`, `glyphs.c`, and `overlay.cpp`.
  2. **Lift the 4-page (1,296-cell) font cap**: Expand `XFont` (`name[4]`/`mem[4]`) and `tim_chunks(..., 4)` in `lang_glue.c` to **12 pages** (3,888 cells), or integrate `imstb_truetype.h` dynamic font atlases.
  3. Text source: Extract `SYSMES.ALD` + `RDX_LNK.AFS` from US `SLUS-20184`, and optionally pull cutscene subtitle timings (`0xFE00` + `0xFF02`) from JP/EU discs.
  4. Enhanced UI: Translate all 2,209 `tr_table.inc` entries with `tools/tr_table_helper.py`, and add Windows `msyh.ttc`/`simhei.ttf` and Linux `NotoSansCJK` in `overlay.cpp`'s `lang_fonts()`.
  5. Run `ctest --test-dir build -R lang` to confirm zero missing glyphs and valid placeholders.

---

## 3. Agent Execution Checklist

- [ ] **Phase 0: Environment & disc audit**
  - Verify US `SLUS-20184` ISO boots cleanly in `recvx.exe`.
  - Run `tools/iso_inspector.py` on every supplied ISO and confirm path (A / B / C).
- [ ] **Phase 1: Text & asset extraction**
  - Dump `SYSMES.ALD` and `ROOMS.MES` with `tools/msg_codec.py dump`.
  - Count unique hanzi and lock the font plan (original 4 pages / expanded 12 pages / dynamic TTF).
- [ ] **Phase 2: Menu & text translation**
  - Export 2,209 UI strings with `tools/tr_table_helper.py export` and translate concisely so labels fit.
  - Repack Chinese `SYSMES.ALD`, `ROOMS.MES`, and `SAVELOAD.MES` (or reuse importer extraction on Path A).
- [ ] **Phase 3: Source integration & build (Path A full / Path C)**
  - Patch the 7 core files listed in `TECH_SPEC.en.md`.
  - Merge `tr_table.inc` and run `tools/tr_table_helper.py check`.
  - Build and pass `ctest` (especially `test_lang`).
- [ ] **Phase 4: Smoke test (80% rule)**
  - Title screen → Options / Language switch → Opening & cutscene subtitles → Cell dialogue → Item pickup (confirms `0xFF03 0xFFFF` does not hang) → File viewer → Typewriter save screen → F1/F9 overlay Chinese rendering.

---

## 4. Starter Prompt for Antigravity

Copy and send the following prompt to your local Antigravity agent (original Chinese template retained for Chinese-language agent sessions):

```markdown
请先完整阅读 `zh-kit/AGENTS_BRIEF.md` 和 `zh-kit/TECH_SPEC.md`，了解 `aikatore/recvx-enhanced-port` 的多语言架构、防坑红线和 `zh-kit/tools/` 里的现有脚本。

我准备好的镜像路径如下：
- 美版主盘 (SLUS-20184): <YOUR_LOCAL_PATH> usa.chd
- 中文版/日版/欧版参考盘 (如有): <YOUR_LOCAL_PATH> chn.bin

请按以下步骤推进（遵循 80% 实用主义原则，先跑通核心中文显示，不纠结细枝末节）：
1. 运行 `python3 zh-kit/tools/iso_inspector.py` 对上述 ISO 做体检，汇报各盘的游戏编号、SYSMES 结构与字幕情况。
2. 结合体检结果与当前机器的编译环境（检查是否已有 gcc / mingw-w64 / cmake / ninja），推荐最快的执行路径（路径 A 复用中文盘 / 路径 B 免编译 Mod / 路径 C 源码扩充字库），等我确认后立即开始 Phase 1。
3. 所有联机/联网/合作部分不用管
4. 总目标：制作PC和安卓（单apk最好2G以内）中文版。先做PC版，调整优化完毕后再做安卓版
```
