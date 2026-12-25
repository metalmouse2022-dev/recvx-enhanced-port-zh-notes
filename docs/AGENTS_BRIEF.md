# Antigravity Agent 开工指令书：`recvx-enhanced-port` PC 中文汉化

**简体中文** | [English](AGENTS_BRIEF.en.md)

> **受众**：Google Antigravity 本地主 Agent（配合 `TECH_SPEC.md` 与 `tools/` 脚本使用）  
> **目标仓库**：`https://github.com/aikatore/recvx-enhanced-port`（基准版本 `v0.8.4`，MIT 协议）  
> **工作哲学**：**80% 实用主义原则**——优先保证游戏可玩、不崩溃、80% 以上中文流畅可读；不要在细微翻译润色、个别非关键贴图或轻微像素对齐上卡死进度。

---

## 一、必须遵守的硬性红线（先看再动手）

1. **主游戏盘硬性约束**：`recvx.exe` 只支持 **PS2 美版 `SLUS-20184` (NTSC-U)** `.iso` 作为主盘启动，不可修改此前提。中文只能通过多语言覆层（`mods/import/...` 或原生 `LANG_ZH` 语言系统）挂载。
2. **编译器红线**：如需编译 `recvx.exe`，**严禁使用 MSVC 或 clang-cl**（位域与 32 字节对齐不一致会导致画面错乱/崩溃）。必须使用 **GCC**：
   - Linux 交叉编译 Windows：`cmake -B build-win -G Ninja -DCMAKE_TOOLCHAIN_FILE=cmake/mingw-i686.cmake`（32 位主力版）或 `cmake/mingw-x86_64.cmake -DRECVX_64BIT=ON`（64 位实验版）。
   - Windows 本地编译：使用 **MSYS2 MINGW32**（或 UCRT64/MINGW64 配合 `-DRECVX_64BIT=ON`）。
3. **文本解析防死机红线**：`SYSMES.ALD` 中的物品拾取消息（索引 152/157/158）包含 `0xFF03 0xFFFF`（表示“当前物品名”）。**`0xFF03` 后的 `0xFFFF` 是操作数，不是字符串结束符！** 任何读写 `SYSMES.ALD` 的代码必须跳过 `0xFF02`/`0xFF03` 的 1 个 `u16` 操作数，否则拾取物品会直接卡死。`tools/msg_codec.py` 已正确实现此逻辑。
4. **`LANG_OTHER` 编码位宽红线**：`pc/src/host/lang.h` 中 `LANG_OTHER(l, c) = 0x8000 + (l << 11) + c`，单个语言的码点 `c` 只有 **11 bit（0..2046，0x7FF 为空格）**，且语言总数上限为 15（当前已有 11 种，`LANG_ZH` 为第 12 种，合法）。
   - 若中文字库 ≤ 1,938 字（例如沿用 4 页 = 1,296 格，加上 `LANG_JA_BASE=108` 后最大码点 1,403 < 2,047），`LANG_OTHER` **完全兼容无需改动**。
   - 若扩充字库 > 1,938 字（如 10~12 页覆盖 3,500 常用字），请将 `LANG_OTHER` 仅用于跨语言字幕，或把 `LANG_ZH` 设为独立渲染路径/扩展码点判断，避免 `c & 0x7FF` 截断。

---

## 二、三条技术路径决策树（根据用户提供的镜像选择）

收到用户的镜像后，先运行 `python3 tools/iso_inspector.py <iso路径>` 体检，再按以下分支执行：

### 路径 A：复用现成 PS2 民间中文版 ISO（最快落地，推荐首选验证）
- **适用条件**：用户提供了 PS2 中文版 ISO（通常基于日版 `SLPM-65022` 改制）。
- **步骤**：
  1. 用 `iso_inspector.py` 确认该 ISO 的 `BOOT2` 编号（`SLPM_650.22` 或 `SLUS_201.84`）、`SYSMES.ALD` 物品数（应为 183）与系统消息数（日版约 300，美版 494）。
  2. **极速免编译验证（Phase 1 优先跑通）**：
     - 如果中文 ISO 基于 `SLPM-65022` 且字库为 4 页 1,296 格：可直接测试用官方 Release 版 `recvx.exe` 的 `F9 -> Languages -> Korean fan translation` 尝试导入（因为韩语导入器的检测规则是“日版盘且系统文本不含平假名”——中文版大概率也满足！）。若成功导入，游戏内剧情、物品、图片档案即可立刻显示中文！
  3. **正式工程化接入（Phase 2，需编译）**：
     - 参照 `TECH_SPEC.md` 第六节的源码锚点，新增 `LANG_ZH`（`zh-CN`）与 `IMPORT_SLPM65022ZH`（或对应基盘），提取该中文 ISO 的 4 页字库贴图并建立 `zh_cells` 映射表，用 `tools/tr_table_helper.py` 为 `pc/src/host/tr_table.inc` 添加简体中文列（注意约束增强版菜单用字在 `zh_cells` 字表内，或对增强版 UI 使用扩展字库/ImGui 字体）。

### 路径 B：零编译纯 Mod 包（仅需美版 `SLUS-20184`，无需中文 ISO）
- **适用条件**：没有 PS2 中文 ISO，且暂时不想搭建 C/C++ 编译环境。
- **原理**：伪装成 `mods/import/slpm65022ko/ko/` 目录结构（利用官方 Release 的 `recvx.exe` 现成加载逻辑），自建 4 页（1,296 格）精简中文字库贴图注入 `SYSTEM.AFS/1`，24 份长档案渲染为 117 张 512×512 TIM2 图片放入 `ITEM1.AFS`/`ITEM2.AFS`（大幅减少所需汉字数），对话与系统文本压进 ~1,180 个常用汉字。
- **缺点**：增强版内置菜单（`ENHANCED SETTINGS`）会显示韩文或英文，无法完美汉化。

### 路径 C：终极现代 PC 中文版（扩充字库页数 + 原生 `zh-CN` 语言槽位，推荐长期方案）
- **适用条件**：追求高质量中文体验，具备 GCC/MinGW 编译条件。
- **核心改动（改动面极小且稳健）**：
  1. 在 `lang.h`、`import.h`、`lang.c`、`lang_glue.c`、`glyphs.c`、`overlay.cpp` 中增加 `LANG_ZH`（`"zh-CN"` / `"简体中文"`）。
  2. **突破 4 页（1,296 格）字库上限**：将 `lang_glue.c` 的 `XFont`（`name[4]`/`mem[4]`）和 `tim_chunks(..., 4)` 扩展到 **12 页**（12 × 324 = **3,888 格**），或为 `LANG_ZH` 接入 `imstb_truetype.h` 动态字体图集。
  3. 文本来源：从美版 `SLUS-20184` 提取 `SYSMES.ALD` + `RDX_LNK.AFS`，若用户提供了日版/欧版 ISO，则同步提取过场动画字幕时间轴（`0xFE00` + `0xFF02`）合成中文过场字幕。
  4. 增强版菜单：用 `tools/tr_table_helper.py` 翻译全部 2,209 条 `tr_table.inc` 条目，并在 `overlay.cpp` 的 `lang_fonts()` 加入 Windows `msyh.ttc`/`simhei.ttf` 与 Linux `NotoSansCJK`。
  5. 运行 `ctest --test-dir build -R lang` 验证零缺字、零占位符错乱。

---

## 三、分阶段执行清单（Agent Checklist）

- [ ] **Phase 0：环境与镜像体检**
  - 确认 `SLUS-20184` 美版 ISO 存在且能被 `recvx.exe` 正常启动。
  - 运行 `tools/iso_inspector.py` 检查用户提供的所有 ISO，向用户汇报体检结果并锁定路径（A / B / C）。
- [ ] **Phase 1：文本与资源解包**
  - 使用 `tools/msg_codec.py dump` 导出 `SYSMES.ALD` 和房间文本（`ROOMS.MES`）。
  - 统计唯一汉字数，确认字库方案（复用原盘 4 页 / 扩充至 12 页 / 动态 TTF）。
- [ ] **Phase 2：菜单与文本汉化**
  - 使用 `tools/tr_table_helper.py export` 导出 `tr_table.inc` 的 2,209 条 UI 文本并批量翻译为简洁中文（标签尽量精简，避免超宽）。
  - 完成 `SYSMES.ALD`、`ROOMS.MES`、`SAVELOAD.MES` 的中文封包（如走路径 A 则直接复用导入器提取）。
- [ ] **Phase 3：源码集成与编译（路径 A 正式版 / 路径 C）**
  - 修改 `TECH_SPEC.md` 列出的 7 个核心文件。
  - 合并 `tr_table.inc` 并运行 `tools/tr_table_helper.py check`。
  - 编译并通过 `ctest`（特别是 `test_lang`）。
- [ ] **Phase 4：冒烟验证（80% 原则）**
  - 标题界面 -> 选项/语言切换 -> 开场剧情/过场字幕 -> 牢房对话 -> 物品栏拾取（验证 `0xFF03 0xFFFF` 不死机）-> 档案查看 -> 存档界面（打字机）-> F1/F9 覆盖层中文显示。

---

## 四、给 Antigravity 的直接启动提示词（Starter Prompt）

将下方内容直接复制发送给 Antigravity 主 Agent：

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
