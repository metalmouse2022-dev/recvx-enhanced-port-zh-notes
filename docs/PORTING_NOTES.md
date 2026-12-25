# 《生化危机：代号维罗妮卡》强化版 PC & Android 中文移植与排坑记录

**简体中文** | [English](PORTING_NOTES.en.md)

> 基准上游：[`aikatore/recvx-enhanced-port`](https://github.com/aikatore/recvx-enhanced-port)（`v0.8.4` / `4268bce`，`decomp` `08397c8`）  
> 目标平台：Windows x64（PC）& Android `arm64-v8a`（目标设备：骁龙 865 / Android 13 / 4:3 掌机，单 APK < 2 GB）  
> 本文已做脱敏处理，不含任何本地私人路径、API 密钥或签名密码。

---

## 1. 核心架构改动总览

- **语言扩展（`LANG_ZH`）**：在 `lang.h` 中增加 `LANG_ZH`，为 `LANG_OTHER(LANG_ZH, c)` 分配 `0xD800..0xF7FF`（13 位）码位段，避开 `0xFE00+` 控制码。
- **双层字库方案**：
  - 剧情/物品文本沿用原盘中文版字库（`ZH_GAME.BIN`）；
  - 增强版 UI、作弊菜单、房间名使用 `HarmonyOS_Sans_SC_Medium.ttf` 渲染的 4 页 `512×512`（18×18 格，28×28 px）4bpp 图集（`ZH_FONT.BIN`，容量 1,296 格，实际收字 1,126 字）。
- **增强版 UI 全量翻译**：`translation/ui_zh.json` 覆盖 2,217 条 `tr_table.inc` 文案，已校验 printf 占位符、清理假名残留与重名术语。
- **单 APK 内嵌 ISO 与增量抽离**：`noCompress 'iso'` 零额外占盘挂入 `assets/usa.iso`（Windows 下推荐 NTFS 硬链接），运行时经 `AAsset_openFileDescriptor` + `pread64` 流式直读；`mods/` 依据 `mods_manifest.txt` 与标记文件逐项 `access(line, F_OK) == 0` 跳过，覆盖安装不重复解压。

---

## 2. 关键故障根因与修复记录

### 2.1 Android 启动即闪退：Scudo 保护页越界读（`SIGSEGV`）
- **现场**：`Clut_Load_Func`（`ps2_loadtim2.c:474`）读入 `ZH_FONT.BIN` 末尾 4bpp TIM2 调色板时触发 `SIGSEGV`，故障地址紧贴 `0x...000` 页边界。
- **根因**：`Clut_Load_Func` 无论 4bpp 调色板是否只有 128 B，都固定按 64 qword（1024 B）上传；Windows 堆通常静默放行，但 Android 11+ **Scudo** 分配器在大块末尾紧贴 `PROT_NONE` 保护页，立刻崩溃。
- **修复**：`pc/glue/lang_glue.c` 中 `read_bin_file()` 改用 `calloc((size_t)n + 2048, 1)`，在文件末尾补足 2048 B 安全零填充。

### 2.2 特定地点打开地图崩溃（`0xC0000005` / `SIGSEGV`）
- **现场**：控制台打印 `ARGB1555` 与 `malloc area = ...` 后立刻异常退出，帧链为空。
- **根因**：全盘扫描 `MRY.AFS[5..70]` 发现，**只有 `MRY[23]`（Stage 3 第 0 层：军事训练设施 B1，涉及 `3/00`、`3/01`、`3/20`、`3/21`、`3/22`）** 的对象表仅有 `31` 个对象（`0..30`），但字节码偏移 `534` 和 `554` 处引用了越界索引 **`obj=39`**。
  - 原版 PS2（及 32 位构建）上，`obj[39]` 落在末尾零填充区，`model == NULL` 被静默跳过；
  - 64 位构建（`disc64.c` 的 `bhMlbBinRealize()`）将 `obj[0..30]` 与 `model[0..23]` 紧凑排布在同一个 `calloc` 块内，`mwP->map_objP + 39` 无论结构对齐如何都落在模型数组内，读出伪造的非空 `model` 指针并传给 `njCnkEasyMultiDrawModel()` 崩溃。
- **修复**（见 `patches/01-decomp-map-oob-fix.patch`）：
  - 在 `MapCodeProcess()` 的 `case 3` 增加 `#ifdef TARGET_PC` 越界检查（越界置 `mwP->cur_objP = NULL`）；
  - 在 `case 4` 增加 `mwP->cur_objP != NULL` 判空；
  - 同时修正 `MapCncInit()` 中循环上限错误（外层循环原写 `map_num` 导致越界写 6 倍内存，改为 `mwP->cnc_map`）。

### 2.3 作弊菜单 / 给予物品道具名错行（偏移 +1 行）
- **根因**：`pc/glue/cheat_glue.c` 中 `zh_item_names[]` 数组开头多余一个空字符串 `""`，导致 `id = 1..155` 全部向后错位 1 行（例如 `id 1` 显示成 `无法使用`、`id 2` 显示成 `火箭筒`）。
- **修复**：移除前导 `""` 并在末尾补回 `""`，对照原盘 `SYSMES.ALD`（注意表头 `tab[0]` 为数量，`tab[id + 1]` 才是第 `id` 条偏移！）与 `itemdata[]` 全量校验 156 项 1:1 对齐；`zh_room_names[1..18]` 对照 `RoomNameSwitch` 与 `mes_sp`（`215 + k`）校验无错位。
- **附带清理**：`tr_table.inc` 中将 `Location` 改为 `区域`（避免与 `Position` 的 `位置` 重名），并修正 2 处残留日文假名（`オート`→`自动`、`オフ`→`关闭`）。

### 2.4 Android 菜单字体模糊（动态降分卡死 `1x`）
- **根因**：游戏内菜单与中文小字直接绘制在内部游戏帧缓冲上；动态分辨率降档到 `1x`（480p）后中文小字严重发虚。
- **修复**：`pc/src/gs/gs_gl.c` 中提高 Android `auto_scale()` 最低倍率与 `drs_update()` 下限至 `2x`，并在 `host.c` 默认设 `scale = 2, dyn_res = 0`。

### 2.5 Android 首次启动 `subtitles = 0` 覆盖默认值
- **根因**：自动识别中文并设置字幕后未及时落盘，被后续流程写回旧默认值。
- **修复**：在 `pc/src/host/host.c` 完成所有 `#ifdef __ANDROID__` 默认值与自动语言/字幕判定后统一调用 `config_save()`。

### 2.6 Windows NTFS 下 NDK Clang++ `<version>` 撞车
- **根因**：`libnatpmp` 根目录无后缀 `VERSION` 文件被导出在 `INTERFACE_INCLUDE_DIRECTORIES`，在大小写不敏感的 Windows NTFS 上编译 `#include <version>` 时误包含该文件。
- **修复**：`pc/CMakeLists.txt` 中清空 `natpmp` 的 `INTERFACE_INCLUDE_DIRECTORIES`，仅对 `src/net/portmap.c` 局部注入包含路径，并对 `GAME_SOURCES` 加 `-Wno-return-type`。

### 2.7 屏蔽游戏本体更新检查与入口（可选补丁）
- `patches/04-disable-update-check.patch`：将 `.update_check` 默认改为 `0`，`update_start()` 直接跳过联网与线程创建，`update_newest()` 恒返 `UPD_OFF`、`update_offer()` 恒返 `0`（兼容旧 `recvx.ini`），同时从 `settings.c` 与 `menu_layout.c` 移除选项、在主菜单右下角去掉 `Latest Version` 行。

---

## 3. 构建、体积与省 SSD 经验

### 3.1 构建环境要求
- **PC（Windows x64）**：MinGW-w64 GCC + CMake 3.30+ + Ninja（上游依赖 GCC 的 32 字节数组对齐，勿用 llvm-mingw）。
  - 若 `cmake/mingw-x86_64.cmake` 找不到带前缀的 `x86_64-w64-mingw32-windres`，可直接显式传入 `-DCMAKE_C_COMPILER=... -DCMAKE_CXX_COMPILER=... -DCMAKE_RC_COMPILER=.../windres.exe`。
- **Android（arm64-v8a）**：JDK 17 + Gradle 8.5/8.7 + SDK 34 + Build-Tools 34.0.0 + NDK r26d（`26.3.11579264`）+ CMake 3.31.6。

### 3.2 Release vs RelWithDebInfo 体积差异
- Win64 `RelWithDebInfo`（带 DWARF 调试符号）：`recvx.exe` 约 54.9 MB（zip 约 20.2 MB），适合开发者直接用 `addr2line` 定位行号；
- Win64 `Release`（剥离调试符号）：`recvx.exe` 约 14.7 MB（zip 约 6.4 MB），适合轻量分发给玩家；需要反查崩溃地址时可按对应 Git 提交临时重编带符号版本。

### 3.3 纯原生改动原地更新 Android APK（大幅省 SSD 写入）
当仅修改 C/C++ 代码且 `assets/` 未变化时，无需重建近 2 GB 的 `assets/` 与 Gradle 整包：
1. 仅用 NDK CMake 编译 `libmain.so`；
2. 用 `llvm-strip --strip-unneeded` 剥离调试符号；
3. 按**标准非 ZIP64** 格式（无数据描述符、`STORED`、`lib/arm64-v8a/libmain.so` 保持 **16 KB 页对齐**、其余 `STORED` 条目保持 4 B 对齐）流式替换进原 APK 并移除旧 `META-INF/*.SF|RSA|MF`；
4. 用 `zipalign -c -p 4` 检查对齐，再用 `apksigner` 重签名并校验：
```powershell
apksigner sign --v1-signing-enabled false --v2-signing-enabled true --v3-signing-enabled true `
  --ks <YOUR_KEYSTORE_PATH> --ks-key-alias <YOUR_ALIAS> `
  --ks-pass env:KEYSTORE_PASSWORD --key-pass env:KEY_PASSWORD `
  --out app-signed.apk app-unsigned-clean.apk
apksigner verify --verbose app-signed.apk
```
> 注意：Python `zipfile.ZipFile.open(..., force_zip64=True)` 会给小条目（如 `classes.dex`）在 Local File Header 写入 `0xFFFFFFFF` 占位，导致 `apksigner` 报错退出；应直接用 `struct.pack` 输出标准 32 位 LFH 与 Central Directory（APK 小于 4 GB）。
