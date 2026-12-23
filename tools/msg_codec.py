#!/usr/bin/env python3
"""
SYSMES.ALD 与 ROOMS.MES (RMES) 解包/封包与字频统计工具 (纯 Python 3)
严格遵循 recvx-enhanced-port (pc/src/import/lang.c & pc/include/pc_parse.h) 的二进制规格：
  - 正确处理 0xFF02 <n> 与 0xFF03 <id>（包含 0xFF03 0xFFFF 不断句！）
  - 支持美版 ASCII 文本解码、自定义 charmap 解码/编码、以及 CJK LANG_JA_BASE (+108) 偏移。

用法示例:
  1. 从美版 SYSMES.ALD 导出 JSON:
     python3 msg_codec.py dump-sysmes SYSMES.ALD out_sysmes.json --mode us
  2. 从已导入的 ROOMS.MES 导出 JSON:
     python3 msg_codec.py dump-rooms ROOMS.MES out_rooms.json --mode cjk --charmap zh_cells.txt
  3. 统计翻译后 JSON 中的唯一汉字并检查是否超出字库容量:
     python3 msg_codec.py stats translated_sysmes.json translated_rooms.json --limit 1180
  4. 将中文 JSON 封包为 SYSMES.ALD (CJK 偏移 +108):
     python3 msg_codec.py pack-sysmes translated_sysmes.json zh_cells.txt out_SYSMES.ALD --base-offset 108
  5. 将中文房间 JSON 封包为 ROOMS.MES:
     python3 msg_codec.py pack-rooms translated_rooms.json zh_cells.txt out_ROOMS.MES --base-offset 108
"""

import argparse
import json
import re
import struct
import sys
from collections import Counter
from typing import Dict, List, Optional, Tuple


CTRL_RE = re.compile(r"\{(NL|SP|INSTANT|PAGE|CHOICE|WAIT:\d+|ITEM:\d+|ITEM:CUR|COLOR:\d+|RAW:0x[0-9A-Fa-f]+)\}")


def pc_mes_len(buf: bytes, start_off: int) -> int:
    n_u16 = (len(buf) - start_off) // 2
    i = 0
    while i < n_u16:
        code = struct.unpack_from("<H", buf, start_off + i * 2)[0]
        if code == 0xFFFF:
            return i + 1
        if code in (0xFF02, 0xFF03):
            i += 2
        else:
            i += 1
    return 0


def read_mes_table(buf: bytes) -> List[List[int]]:
    if len(buf) < 4:
        raise ValueError("MesTable 数据过短")
    count = struct.unpack_from("<I", buf, 0)[0]
    msgs: List[List[int]] = []
    for i in range(count):
        off = struct.unpack_from("<I", buf, 4 + 4 * i)[0]
        mlen = pc_mes_len(buf, off)
        if mlen == 0:
            msgs.append([0xFFFF])
            continue
        codes = list(struct.unpack_from(f"<{mlen}H", buf, off))
        msgs.append(codes)
    return msgs


def write_mes_table(msgs: List[List[int]]) -> bytes:
    count = len(msgs)
    header_size = 4 + 4 * count
    offsets = []
    payload = bytearray()
    cur = header_size
    for m in msgs:
        if not m or m[-1] != 0xFFFF:
            m = list(m) + [0xFFFF]
        offsets.append(cur)
        for c in m:
            payload.extend(struct.pack("<H", c & 0xFFFF))
        cur += 2 * len(m)
    out = bytearray()
    out.extend(struct.pack("<I", count))
    for o in offsets:
        out.extend(struct.pack("<I", o))
    out.extend(payload)
    # 4 字节对齐填充
    while len(out) % 4 != 0:
        out.append(0)
    return bytes(out)


def decode_codes(codes: List[int], mode: str, charmap: Optional[str], base_offset: int) -> str:
    out: List[str] = []
    i = 0
    n = len(codes)
    while i < n:
        c = codes[i]
        if c == 0xFFFF:
            break
        elif c == 0xFF00:
            out.append("{NL}")
        elif c == 0xFF01:
            out.append("{SP}")
        elif c == 0xFF02:
            val = codes[i + 1] if i + 1 < n else 0
            out.append(f"{{WAIT:{val}}}")
            i += 1
        elif c == 0xFF03:
            val = codes[i + 1] if i + 1 < n else 0xFFFF
            out.append("{ITEM:CUR}" if val == 0xFFFF else f"{{ITEM:{val}}}")
            i += 1
        elif c == 0xFF04:
            out.append("{CHOICE}")
        elif c == 0xFE00:
            out.append("{INSTANT}")
        elif 0xFE01 <= c <= 0xFE05:
            out.append(f"{{COLOR:{c - 0xFE00}}}")
        elif c == 0xFE08:
            out.append("{PAGE}")
        elif c >= 0xFE00:
            out.append(f"{{RAW:0x{c:04X}}}")
        else:
            if mode == "us":
                if 0 <= c < 95:
                    out.append(chr(c + 32))
                elif c == 95:
                    out.append("®")
                else:
                    out.append(f"{{RAW:0x{c:04X}}}")
            elif mode == "cjk" and charmap is not None:
                cell = c - base_offset
                if 0 <= cell < len(charmap) and charmap[cell] != "\x01":
                    out.append(charmap[cell])
                elif 0 <= c < 95:
                    out.append(chr(c + 32))
                else:
                    out.append(f"{{RAW:0x{c:04X}}}")
            else:
                out.append(f"{{RAW:0x{c:04X}}}")
        i += 1
    return "".join(out)


def encode_text(text: str, char_to_cell: Dict[str, int], base_offset: int, missing: Counter) -> List[int]:
    codes: List[int] = []
    pos = 0
    for m in CTRL_RE.finditer(text):
        if m.start() > pos:
            _encode_plain(text[pos : m.start()], char_to_cell, base_offset, codes, missing)
        tok = m.group(1)
        if tok == "NL":
            codes.append(0xFF00)
        elif tok == "SP":
            codes.append(0xFF01)
        elif tok == "INSTANT":
            codes.append(0xFE00)
        elif tok == "PAGE":
            codes.append(0xFE08)
        elif tok == "CHOICE":
            codes.append(0xFF04)
        elif tok.startswith("WAIT:"):
            codes.extend([0xFF02, int(tok.split(":")[1])])
        elif tok == "ITEM:CUR":
            codes.extend([0xFF03, 0xFFFF])
        elif tok.startswith("ITEM:"):
            codes.extend([0xFF03, int(tok.split(":")[1])])
        elif tok.startswith("COLOR:"):
            codes.append(0xFE00 + int(tok.split(":")[1]))
        elif tok.startswith("RAW:"):
            codes.append(int(tok.split(":")[1], 16))
        pos = m.end()
    if pos < len(text):
        _encode_plain(text[pos:], char_to_cell, base_offset, codes, missing)
    codes.append(0xFFFF)
    return codes


def _encode_plain(s: str, char_to_cell: Dict[str, int], base_offset: int, codes: List[int], missing: Counter):
    for ch in s:
        if ch == "\n":
            codes.append(0xFF00)
        elif ch == " " or ch == "\u3000":
            codes.append(0xFF01)
        elif ch in char_to_cell:
            codes.append(base_offset + char_to_cell[ch])
        elif 32 < ord(ch) < 127:
            # 回退到 US ASCII 码（< LANG_JA_BASE）
            codes.append(ord(ch) - 32)
        else:
            missing[ch] += 1
            # 缺字回退为 '?'
            codes.append(ord("?") - 32)


def load_charmap(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    with open(path, "r", encoding="utf-8") as f:
        return f.read().replace("\r", "").replace("\n", "")


def cmd_dump_sysmes(args):
    data = open(args.input, "rb").read()
    ni = struct.unpack_from("<I", data, 0)[0]
    items = read_mes_table(data[4 : 4 + ni])
    sys_msgs = read_mes_table(data[8 + ni :])
    cmap = load_charmap(args.charmap)
    obj = {
        "items": [decode_codes(m, args.mode, cmap, args.base_offset) for m in items],
        "sys": [decode_codes(m, args.mode, cmap, args.base_offset) for m in sys_msgs],
    }
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    print(f"已导出 SYSMES.ALD: items={len(items)}, sys={len(sys_msgs)} -> {args.output}")


def cmd_pack_sysmes(args):
    obj = json.load(open(args.input, "r", encoding="utf-8"))
    cmap = load_charmap(args.charmap)
    char_to_cell = {ch: i for i, ch in enumerate(cmap) if ch != "\x01"}
    missing = Counter()
    items_codes = [encode_text(t, char_to_cell, args.base_offset, missing) for t in obj["items"]]
    sys_codes = [encode_text(t, char_to_cell, args.base_offset, missing) for t in obj["sys"]]
    ib = write_mes_table(items_codes)
    sb = write_mes_table(sys_codes)
    out = struct.pack("<I", len(ib)) + ib + struct.pack("<I", len(sb)) + sb
    with open(args.output, "wb") as f:
        f.write(out)
    print(f"已封包 SYSMES.ALD ({len(out):,} bytes) -> {args.output}")
    if missing:
        print(f"[警告] 发现 {len(missing)} 个缺字 (共 {sum(missing.values())} 处): {''.join(missing.keys())[:80]}")


def cmd_dump_rooms(args):
    data = open(args.input, "rb").read()
    if data[:4] != b"RMES":
        raise ValueError("不是有效的 ROOMS.MES (缺少 RMES 文件头)")
    ver, count = struct.unpack_from("<II", data, 4)
    cmap = load_charmap(args.charmap)
    rooms = {}
    for idx in range(count):
        off, sz = struct.unpack_from("<II", data, 12 + 8 * idx)
        if sz == 0:
            continue
        msgs = read_mes_table(data[off : off + sz])
        rooms[str(idx)] = [decode_codes(m, args.mode, cmap, args.base_offset) for m in msgs]
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump({"version": ver, "room_count": count, "rooms": rooms}, f, ensure_ascii=False, indent=2)
    print(f"已导出 ROOMS.MES: 总房间={count}, 非空房间={len(rooms)} -> {args.output}")


def cmd_pack_rooms(args):
    obj = json.load(open(args.input, "r", encoding="utf-8"))
    cmap = load_charmap(args.charmap)
    char_to_cell = {ch: i for i, ch in enumerate(cmap) if ch != "\x01"}
    missing = Counter()
    room_count = obj.get("room_count", 205)
    rooms = obj["rooms"]

    header_len = 12 + 8 * room_count
    table = bytearray(8 * room_count)
    body = bytearray()
    cur = header_len
    for idx in range(room_count):
        key = str(idx)
        if key not in rooms or not rooms[key]:
            continue
        encoded = [encode_text(t, char_to_cell, args.base_offset, missing) for t in rooms[key]]
        blob = write_mes_table(encoded)
        struct.pack_into("<II", table, 8 * idx, cur, len(blob))
        body.extend(blob)
        cur += len(blob)

    out = b"RMES" + struct.pack("<II", 1, room_count) + bytes(table) + bytes(body)
    with open(args.output, "wb") as f:
        f.write(out)
    print(f"已封包 ROOMS.MES ({len(out):,} bytes, 房间槽位={room_count}) -> {args.output}")
    if missing:
        print(f"[警告] 发现 {len(missing)} 个缺字 (共 {sum(missing.values())} 处): {''.join(missing.keys())[:80]}")


def cmd_stats(args):
    counter = Counter()
    for path in args.inputs:
        obj = json.load(open(path, "r", encoding="utf-8"))
        texts = []
        if "items" in obj:
            texts.extend(obj["items"])
        if "sys" in obj:
            texts.extend(obj["sys"])
        if "rooms" in obj:
            for arr in obj["rooms"].values():
                texts.extend(arr)
        for t in texts:
            clean = CTRL_RE.sub("", t)
            for ch in clean:
                if ord(ch) > 127:
                    counter[ch] += 1
    unique_n = len(counter)
    pages_needed = (unique_n + 100 + 323) // 324
    print(f"唯一非 ASCII 字符总数: {unique_n} (含常用符号预计需要 {pages_needed} 页 512x512 字库贴图)")
    if unique_n > args.limit:
        print(f"[提示] 超出 {args.limit} 字限制 ({unique_n - args.limit} 字) -> 建议走【路径 C】扩充字库页数，或对低频字做同义替换。")
    else:
        print(f"[通过] 在 {args.limit} 字容量内，可直接装入 4 页原生字库！")
    if args.out_charset:
        ordered = "".join(ch for ch, _ in counter.most_common())
        with open(args.out_charset, "w", encoding="utf-8") as f:
            f.write(ordered)
        print(f"已按字频降序导出字符集 -> {args.out_charset}")


def main():
    p = argparse.ArgumentParser(description="recvx SYSMES.ALD / ROOMS.MES 编解码工具")
    sub = p.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("dump-sysmes")
    p1.add_argument("input")
    p1.add_argument("output")
    p1.add_argument("--mode", choices=["us", "cjk", "raw"], default="us")
    p1.add_argument("--charmap", default=None)
    p1.add_argument("--base-offset", type=int, default=108)
    p1.set_defaults(func=cmd_dump_sysmes)

    p2 = sub.add_parser("pack-sysmes")
    p2.add_argument("input")
    p2.add_argument("charmap")
    p2.add_argument("output")
    p2.add_argument("--base-offset", type=int, default=108)
    p2.set_defaults(func=cmd_pack_sysmes)

    p3 = sub.add_parser("dump-rooms")
    p3.add_argument("input")
    p3.add_argument("output")
    p3.add_argument("--mode", choices=["us", "cjk", "raw"], default="cjk")
    p3.add_argument("--charmap", default=None)
    p3.add_argument("--base-offset", type=int, default=108)
    p3.set_defaults(func=cmd_dump_rooms)

    p4 = sub.add_parser("pack-rooms")
    p4.add_argument("input")
    p4.add_argument("charmap")
    p4.add_argument("output")
    p4.add_argument("--base-offset", type=int, default=108)
    p4.set_defaults(func=cmd_pack_rooms)

    p5 = sub.add_parser("stats")
    p5.add_argument("inputs", nargs="+")
    p5.add_argument("--limit", type=int, default=1180)
    p5.add_argument("--out-charset", default=None)
    p5.set_defaults(func=cmd_stats)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
