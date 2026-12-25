# 可回馈提交给上游 `aikatore/recvx-enhanced-port` 的改动清单

**简体中文** | [English](UPSTREAM_CONTRIBUTION.en.md)

本清单基于 `v0.8.4`（`4268bce`）与本地最终版的完整对比整理，按“上游接受度与通用价值”分级，方便逐个拆分成干净的 PR 或 Issue。

## 一、高优先级推荐 PR（通用 Bug 修复，强烈建议提交）

| 改动 | 所在补丁 / 文件 | 问题描述 | 修复方案 |
|---|---|---|---|
| **1. `MRY[23]` 64 位地图对象越界崩溃** | `patches/01-decomp-map-oob-fix.patch`<br>（`decomp/src/ps2/veronica/prog/map.c`） | 核查全盘 `MRY.AFS[5..70]` 后确认，仅 `MRY[23]`（Stage 3 第 0 层：军事训练设施 B1，涉及 `3/00`、`3/01`、`3/20`、`3/21`、`3/22`）对象表仅有 31 项（`0..30`），但字节码偏移 `534`/`554` 引用了越界索引 **`obj=39`**。原版 PS2 落在末尾零填充区无害；64 位 `bhMlbBinRealize()` 紧凑排布对象与模型数组，会读入伪造 `model` 指针并触发 `0xC0000005` / `SIGSEGV`。 | 在 `MapCodeProcess()` 的 `case 3` 校验 `0 <= idx < mwP->map_mdl.obj_num`（越界时置 `mwP->cur_objP = NULL`），在 `case 4` 判空；顺手将 `MapCncInit()` 外层循环上限由 `map_num` 修正为 `mwP->cnc_map`（避免 6 倍越界写）。 |
| **2. Android Scudo 保护页 `SIGSEGV`** | `patches/02-zh-cn-and-android-core.patch`<br>（`pc/glue/lang_glue.c`） | `Clut_Load_Func`（`ps2_loadtim2.c:474`）对 4bpp 128B 调色板仍固定按 64 qword（1024B）上传；在 Android 11+ Scudo 分配器下，资源缓冲末尾若紧贴 `PROT_NONE` 页边界会直接 `SIGSEGV`。 | `read_bin_file()` 分配时改为 `calloc((size_t)n + 2048, 1)`，尾部补足零填充安全区。 |
| **3. Windows NTFS `libnatpmp` `<version>` 撞车** | `patches/02-zh-cn-and-android-core.patch`<br>（`pc/CMakeLists.txt`） | `libnatpmp` 根目录存在无后缀 `VERSION` 文件且被导出至 `INTERFACE_INCLUDE_DIRECTORIES`，在大小写不敏感的 Windows NTFS 上编译 C++20/NDK Clang++ `#include <version>` 时会误包含该文件导致编译失败。 | 清空 `natpmp` 的 `INTERFACE_INCLUDE_DIRECTORIES`，仅对真正依赖它的 `src/net/portmap.c` 局部注入包含路径；同时在 `GAME_SOURCES` 补充 `-Wno-return-type` 以兼容 Clang 17。 |
| **4. `lang_char()` 越界保护** | `patches/02-zh-cn-and-android-core.patch`<br>（`pc/src/host/glyphs.c`） | 扩展字库反查若传入小于 `f->base` 的索引，会读出错误单元格。 | 增加 `< f->base` 边界检查并返回 `'?'`。 |

## 二、高价值内容 PR（建议独立提交）

| 改动 | 所在文件 | 说明 |
|---|---|---|
| **5. 完整简体中文（`zh-CN`）UI 译文** | `translation/ui_zh.json`<br>`patches/03-tr-table-zh-cn.patch` | 覆盖 `tr_table.inc` 全部 **2,217 条** 增强版 UI 文案（设置项、联机、BioRand、作弊菜单等），已通过 printf 占位符校验、日文假名残留清零（`オート`→`自动`、`オフ`→`关闭`）与重名消歧（`Location`→`区域`、`Position`→`位置`）。注：上游主仓如未正式新增 `LANG_ZH` 列，可先提 Issue 询问作者对 `zh-CN` 的字库与编码接入方案。 |
| **6. `LANG_ZH` 多语言框架扩展** | `patches/02-zh-cn-and-android-core.patch`<br>（`pc/src/host/lang.h`、`glyphs.c`、`pc/glue/lang_glue.c`、`pc/src/import/lang.c`） | 分配 `0xD800..0xF7FF` 码位段给 `LANG_ZH`（13 位空间，避开 `0xFE00+` 控制码），支持双层字库（原盘字库 + `ZH_FONT.BIN` UI 扩展字库）并补齐 `test_lang.c` / `test_menu_tr.py` 检查。 |

## 三、可选特性 PR（建议先提 Issue 与作者确认风格）

| 改动 | 所在文件 | 说明 |
|---|---|---|
| **7. Android 触屏横竖屏切换 + 陀螺仪瞄准** | `android/.../RecvxActivity.java`、`pc/src/host/android.c`、`pc/src/input/touch.c`、`pc/src/input/tps_input.c` | 在触屏 `F` 菜单增加 `TC_ORIENT`（切换横竖屏），接入 `SDL_SENSOR_GYRO` 方向自适应陀螺仪瞄准。 |
| **8. Android `mods/` 增量补抽机制** | `pc/src/host/android.c` | 基于 `version.txt` 与标记文件配合 `access(line, F_OK) == 0` 跳过已存在文件，覆盖安装升级时只补抽新增文件，不重解全部资源。 |
| **9. 中文小字场景下的 Android `2x` 分辨率保底** | `pc/src/gs/gs_gl.c` | 若开启 CJK 字体，动态降分到 `1x` 会导致菜单小字糊成马赛克。建议上游考虑给用户增加最低渲染倍率选项。 |

## 四、不建议提交给上游的个人定制项

- `patches/04-disable-update-check.patch`：屏蔽上游更新检查与菜单入口（仅供离线分发版使用）。
- `pc/glue/lobby_glue.c` 中的主菜单个人署名。
- `pc/src/host/host.c` 中针对骁龙 865 / 4:3 掌机的硬编码默认值（`aspect = 0`、`scale = 2`、默认越肩视角、默认开启作弊相关易用项等）。
- `android/app/src/main/res/values/strings.xml` 应用名改写及自定义图标。
- `pc/glue/cheat_glue.c` 中硬编码的 `zh_item_names[]` / `zh_room_names[]`（适合作为民间中文盘过渡方案；最理想的上游方案是修正 `SLPS_950.26` `SYSMES.ALD` 码表逆映射或由 `lang.txt` 提供名称表）。
- `pc/src/host/zh_font_data.c` 等二进制字库产物（涉及第三方字体与游戏模板，不应进入仓库）。
