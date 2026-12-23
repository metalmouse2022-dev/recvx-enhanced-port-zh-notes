#!/usr/bin/env python3
"""
CJK 字库贴图网格生成器 (512x512, 18x18=324 格/页, 每格 28x28 px)
依赖: Pillow (pip install pillow)

用途:
  1. 根据输入的字符集文件 (UTF-8) 和本地中文字体 (.ttf / .otf / .ttc)，
     生成标准的 512x512 预览贴图 (page_00.png, page_01.png, ...)。
  2. 同步导出严格对齐的 zh_cells.txt（供 msg_codec.py 与 glyphs.c 使用）以及
     4-bit 索引化原始像素 (.raw4) 便于后续写入 PS2 TIM2 贴图。

用法:
  python3 font_atlas_gen.py --font /path/to/NotoSansCJK-Regular.ttc \
                            --charset charset.txt \
                            --out-dir out_font \
                            --font-size 22
"""

import argparse
import os
import sys

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("缺少 Pillow 库，请先执行: pip install pillow", file=sys.stderr)
    sys.exit(1)


GRID = 18
CELL = 28
TEX_SIZE = 512
CELLS_PER_PAGE = GRID * GRID  # 324

# 默认前 80 格放标准半角/全角 ASCII 与常用标点（与日/韩字库习惯保持一致）
DEFAULT_PREFIX = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz▶▼"
    "0123456789－？！．・ー：；，。、“”‘’（）【】《》「」＋－×÷＝％…～—·"
)


def build_charset(user_chars: str) -> str:
    seen = set()
    ordered = []
    for ch in DEFAULT_PREFIX + user_chars:
        if ch in ("\r", "\n", "\t", " "):
            continue
        if ch not in seen:
            seen.add(ch)
            ordered.append(ch)
    return "".join(ordered)


def main():
    p = argparse.ArgumentParser(description="生成 recvx 512x512 (18x18) CJK 字库贴图与字表")
    p.add_argument("--font", required=True, help="TTF/OTF/TTC 字体文件路径")
    p.add_argument("--charset", required=True, help="UTF-8 字符集文本文件")
    p.add_argument("--out-dir", required=True, help="输出目录")
    p.add_argument("--font-size", type=int, default=22, help="字号（推荐 20..24）")
    p.add_argument("--max-pages", type=int, default=12, help="最大页数限制（原生为 4，扩展版推荐 12）")
    args = p.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    raw = open(args.charset, "r", encoding="utf-8").read()
    chars = build_charset(raw)
    max_cells = args.max_pages * CELLS_PER_PAGE
    if len(chars) > max_cells:
        print(f"[警告] 字符数 {len(chars)} 超过 {args.max_pages} 页上限 ({max_cells})，将截断超出部分。")
        chars = chars[:max_cells]

    font = ImageFont.truetype(args.font, args.font_size)
    num_pages = (len(chars) + CELLS_PER_PAGE - 1) // CELLS_PER_PAGE

    for page in range(num_pages):
        img = Image.new("L", (TEX_SIZE, TEX_SIZE), 0)
        draw = ImageDraw.Draw(img)
        start = page * CELLS_PER_PAGE
        chunk = chars[start : start + CELLS_PER_PAGE]
        for local_idx, ch in enumerate(chunk):
            r = local_idx // GRID
            c = local_idx % GRID
            x0 = c * CELL
            y0 = r * CELL
            bbox = draw.textbbox((0, 0), ch, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            tx = x0 + (CELL - tw) // 2 - bbox[0]
            ty = y0 + (CELL - th) // 2 - bbox[1]
            draw.text((tx, ty), ch, fill=255, font=font)

        png_path = os.path.join(args.out_dir, f"font_page_{page:02d}.png")
        img.save(png_path)

        # 同时导出 4-bit 打包数据 (低 4 位在前，高 4 位在后，符合 PS2 PSMT4)
        px = img.tobytes()
        raw4 = bytearray(TEX_SIZE * TEX_SIZE // 2)
        for i in range(0, len(px), 2):
            lo = px[i] >> 4
            hi = px[i + 1] >> 4
            raw4[i // 2] = lo | (hi << 4)
        raw_path = os.path.join(args.out_dir, f"font_page_{page:02d}.raw4")
        with open(raw_path, "wb") as f:
            f.write(raw4)

    cells_path = os.path.join(args.out_dir, "zh_cells.txt")
    with open(cells_path, "w", encoding="utf-8") as f:
        f.write(chars)

    print(f"生成完成: 共 {len(chars)} 字符, {num_pages} 页 512x512 贴图 -> {args.out_dir}")


if __name__ == "__main__":
    main()
