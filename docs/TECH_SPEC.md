# `recvx-enhanced-port` 多语言与汉化深度技术规格书

**简体中文** | [English](TECH_SPEC.en.md)

> **源码基准**：`aikatore/recvx-enhanced-port` `v0.8.4`（commit `4268bce`）  
> **参考上游文档**：仓库内 `docs/LANGUAGES.md`、`docs/BUILDING.md`、`docs/ARCHITECTURE.md`

---

## 一、所需光盘镜像规格对照

| 镜像版本 | 游戏编号 (`SYSTEM.CNF`) | 体积参考 | 角色与用途 |
|---|---|---|---|
| **PS2 美版 (NTSC-U)** | `SLUS_201.84` | ~1.88 GB | **唯一必需主盘**。主程序硬编码依赖美版内存布局与资源索引。注意：美版房间内**没有过场字幕文本**（仅空占位符 `0xFF02 1`）。 |
| **PS2 日版完全版 (NTSC-J)** | `SLPM_650.22` | ~1.88 GB | **CJK 架构基准盘**。含 4 页 512×512 4-bit 字库、565 条过场字幕时间轴、117 张 512×512 图片档案页（`ITEM1/2.AFS` 条目 160..276）。 |
| **PS2 欧版 (PAL)** | `SLES_503.06` | ~3.99 GB | 含英/法/德/西四语文件夹（`ENG`/`FRA`/`GER`/`SPA`），法/德/西含 ~470 条过场字幕时间轴，可作字幕时间轴参考。 |
| **PS2 民间中文汉化版** | 通常为 `SLPM_650.22`（少数为 `SLUS_201.84`） | 1.88~2.6 GB | **路径 A 数据源**。若基于 `SLPM-65022` 改制，结构与仓库已支持的韩语版 (`SLPM-65022`) 高度一致。 |

---

## 二、语言包目录结构（`mods/import/<source>/<code>/`）

引擎启动或导入完成后，通过 `lang_scan()`（`pc/glue/lang_glue.c`）扫描 `mods/import/<source>/<code>/lang.txt`。只要存在完整且合法的 `lang.txt`，该语言就会出现在 `LANGUAGE` 设置中。

```text
mods/import/<source>/<code>/
├── lang.txt            # 必需！最后写入，含版本号、字宽、文件页表、字幕计数等
├── SYSMES.ALD          # 系统消息与物品名（必须已按美版索引重排）
├── ROOMS.MES           # 全部 205 个房间的合并消息表（自定义 RMES 容器）
├── SAVELOAD.MES        # 可选：存档/读档记忆卡提示（45 条，从可执行文件提取）
├── SYSTEM.AFS/
│   ├── 1               # 必需：含字库 TIM2 贴图（CJK 为前 4 张 512×512 4-bit）与 YOU DIED 贴图
│   └── 2               # 可选：电脑终端字库与画面
├── ADV.AFS/            # 可选：标题画面(2)、选项菜单(4)、警告(0)、标题语音(3)
├── MRY.AFS/            # 可选：地图界面文字与区域名贴图
├── ITEM1.AFS/          # 可选：物品栏文字(145..159)、CJK 文件页图片(160..276)
├── ITEM2.AFS/          # 可选：Disc 2 对应条目
├── RM_0000.RDX         # 可选：开场滚动文字贴图（纹理 85..87）
└── MOVIE/              # 可选：片尾/演示动画（仅替换与美版不同者）
```

---

## 三、核心二进制格式规格

### 1. 文本控制码（`u16` 小端流，通用）
所有消息均为 `uint16_t` 数组，小端序存储：
- `0x0000 .. 0xFDFF`：字形码（Glyph Code）
  - **美/欧/俄/葡**：直接对应字库格索引（美版 `0..94` = `ASCII - 32`）。
  - **CJK（日/韩/建议中文沿用）**：`code >= LANG_JA_BASE (108)` 时，字库格索引 = `code - 108`；`code < 108` 保留给引擎内部硬编码输出的 ASCII 数字/时间/计数，自动映射为 CJK 字库中的全角/半角对应格（或回退到美版字库）。
- `0xFE00`：瞬间显示（无打字机逐字效果，**过场字幕均以 `0xFE00` 开头**）。
- `0xFE01 .. 0xFE05`：文字颜色切换（绿/红/蓝等）。
- `0xFE08`：定时文本翻页。
- `0xFF00`：换行（`\n`）。
- `0xFF01`：空格（美版宽 14，CJK 宽 28）。
- `0xFF02 <u16 n>`：等待 `n` 帧（**带 1 个 `u16` 操作数**）。
- `0xFF03 <u16 id>`：插入物品名（**带 1 个 `u16` 操作数**；⚠️ `0xFF03 0xFFFF` 表示“当前正在交互的物品名”，**不是结束符**！）。
- `0xFF04`：选项光标位（Yes/No 选项）。
- `0xFFFF`：消息结束符。

### 2. `SYSMES.ALD` 格式
```text
[u32 items_table_bytes]     # 物品名表字节长度（4 字节对齐）
[MesTable items]            # 183 条物品名
[u32 sys_table_bytes]       # 系统消息表字节长度
[MesTable sys]              # 美版为 494 条（日版原盘为 300 条，导入时需按 ja_card 重映射至美版 494 条槽位）
```
其中 `MesTable` 格式为：
```text
[u32 count]
[u32 offset_0] ... [u32 offset_{count-1}]   # 相对于本 MesTable 起点的字节偏移
[u16 data ...]                              # 各条以 0xFFFF 结尾的消息
```
关键索引段（美版 `SLUS-20184` 布局）：
- `0 .. 279`：常规系统提示（拾取、开关门、状态等，各版本一致）。
- `280 .. 446`：24 份文件的文本页（CJK 版若启用 `fpics|160`，文件阅读界面改绘 `ITEM1/2.AFS` 中的 512×512 图片，此处可留空或保留英文）。
- `447 .. 448`：读档询问。
- `451 .. 493`：记忆卡存读档与手柄提示（43 条）。

### 3. `ROOMS.MES`（`RMES` 容器）格式
```text
[4 bytes]  "RMES"
[u32]      version = 1
[u32]      room_count (通常为 205)
[room_count × (u32 offset, u32 size)]  # size == 0 表示该房间无替换消息
[MesTable room_0] [MesTable room_1] ... # 每个非空房间是一个标准 MesTable
```
> **过场字幕机制**：`bhSetRoom` 合并房间文本时，若美版该条消息为空或 `0xFF02 1` 占位符，而语言包对应索引处以 `0xFE00` 开头，引擎即视其为**过场字幕**，受 `Subtitles` 开关独立控制。

### 4. `SAVELOAD.MES` 格式
标准 `MesTable`，`count == 45`，总大小严格 `<= 10956` 字节（`SaveLoadMessage` 缓冲区大小）。

### 5. `lang.txt`（v4）格式
```ini
# recvx language 4
source|<source_key>
iso|<iso_path>
widths|<w0,w1,...,w107>         # CJK 语言为 108 个 ASCII look-alike 字符宽度（或留空由代码默认 28）
offsets|<o0,o1,...,o107>        # CJK 可选：look-alike 左偏移 + 32
fstbl|<24个逗号分隔整数>         # 24 份文件的最大页索引（页数 - 1）
fsheader|<24个逗号分隔整数>      # 24 份文件的起始页偏移
subtitles|<字幕条数>             # >0 时启用 Subtitles 选项
fpics|160                       # CJK 图片档案页起始条目（160）；若用纯文本渲染档案则设为 0
pageend|5,4,3,2,1,0             # Playing Manual 随剧情隐藏页数（日/韩为 5..0，美版 7..0）
```

---

## 四、字库贴图（`SYSTEM.AFS/1`）与容量瓶颈

- **单页规格**：512×512 像素，4-bit 索引色（16 色 CLUT），TIM2 格式；划分为 **18 × 18 = 324 格**，每格 **28 × 28 像素**（右/下留 8 px 边缘）。
- **页码计算**：`page = cell / 324`，`col = (cell % 324) % 18`，`row = (cell % 324) / 18`。
- **原生 CJK 容量**：`SYSTEM.AFS/1` 的前 **4 张** TIM2 贴图 = `4 × 324 = 1,296` 格。
  - 日版用前 314 格放拉丁字母、假名、标点，后 ~982 格放汉字（仅收录游戏用到的 ~1,100 汉字）。
  - 韩版重绘了 755 格（736 个韩语音节 + 标点）。
  - **中文核心瓶颈**：中文全剧本通常需要 **2,000 ~ 2,800 个不重复汉字**。
    - 若走 **路径 A/B（不改贴图页数）**：24 份长文件必须走图片页（`fpics|160`），对话压缩至 ~1,180 常用字。
    - 若走 **路径 C（推荐）**：在 `lang_glue.c` 中将 `XFont` 与 `bhSetFontTexture` 的字库页数上限从 `4` 扩展至 **`12` 页（3,888 格）**，彻底解决缺字问题！

---

## 五、源码修改精确锚点（面向路径 A 正式版 / 路径 C）

| 源码文件 | 修改要点 |
|---|---|
| `pc/src/host/lang.h` | 1. 在 `enum { ..., LANG_IT, LANG_ZH, LANG_COUNT };` 新增 `LANG_ZH`。<br>2. 将 `lang_cjk(l)` 宏扩展为 `((l) == LANG_JA \|\| (l) == LANG_KO \|\| (l) == LANG_ZH)`。<br>3. 若字库 > 1,938 格，注意检查 `LANG_OTHER(l, c)` 的 11-bit 掩码 `0x7FF`。 |
| `pc/src/import/import.h` | 在 `enum { ..., IMPORT_DARKSIDE, IMPORT_SLPM65022ZH, IMPORT_SOURCES };` 末尾追加新导入源（必须加在末尾以兼容 `g_import_hidden` 位掩码）。 |
| `pc/src/import/import.c` | 在 `import_sources[]` 注册中文导入条目（名称、序列号、`IMPORT_CAT_LANGUAGES`）。 |
| `pc/src/import/lang.c` | 1. `lang_codes[]` 追加 `"zh-CN"`，`lang_names[]` 追加 `"\xE7\xAE\x80\xE4\xBD\x93\xE4\xB8\xAD\xE6\x96\x87"`（简体中文）。<br>2. `lang_discs[]` 追加中文盘识别规则（或在 `fan_patched()` 区分日版/韩版/中文版）。 |
| `pc/glue/lang_glue.c` | 1. `XFont` 结构体：`name[4]`/`mem[4]` 可扩为 `name[12]`/`mem[12]`（同步扩大 `tim_chunks` 上限与 `font_keep` 位掩码）。<br>2. `script_at()`：中文与日文共享 `U+4E00..U+9FFF` 区间，当 `LANG_ZH` 已安装时优先路由至 `LANG_ZH`（避免在英文/其他语言界面下把“简体中文”四字错用日文字库渲染）。 |
| `pc/src/host/glyphs.c` | 1. 新增 `zh_cells[]` UTF-8 字表及 `zh_signs[]` 标点映射表。<br>2. 扩展 `cjk[]` 数组从 2 项变为 3 项，`cjk_of(l)` 按 `LANG_JA` / `LANG_KO` / `LANG_ZH` 索引。<br>3. `JA_CELLS` 若扩页则改为每语言独立 `max_cells`（日/韩 1296，中文 3888）。<br>4. 检查 `code_of()` 中中文全角标点 `，。！？：「」` 的映射。 |
| `pc/src/host/tr_table.inc` | 共 **2,209 条** UI 文本，每行追加第 11 个翻译字段（简体中文 UTF-8）。可用 `tools/tr_table_helper.py` 自动合并与校验。 |
| `pc/src/host/overlay.cpp` | 在 `lang_fonts()` 新增 `zh[]` 系统字体列表：<br>`"C:/Windows/Fonts/msyh.ttc"`, `"C:/Windows/Fonts/simhei.ttf"`, `"C:/Windows/Fonts/simsun.ttc"`, `"/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"`, `"/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"`，并在条件判断中加入 `l != LANG_ZH`。 |
| `pc/tests/test_lang.c` | 运行 `ctest --test-dir build -R lang`，会自动校验 `tr_table.inc` 中每一条中文翻译的所有字符是否都在 `zh_cells` 字库内，以及 printf 占位符是否一致。 |
