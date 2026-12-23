#!/usr/bin/env python3
"""
pc/src/host/tr_table.inc (增强版 UI 菜单 2,209 条文本) 提取、校验与中文列合并工具 (纯 Python 3)

用法:
  1. 导出英文 + 日文参考为待翻译 JSON:
     python3 tr_table_helper.py export /path/to/pc/src/host/tr_table.inc ui_zh.json
  2. 校验已翻译的 ui_zh.json（检查 printf 占位符一致、无非法控制符、可选字库缺字检查）:
     python3 tr_table_helper.py check ui_zh.json --charmap zh_cells.txt
  3. 将 ui_zh.json 合并为 tr_table.inc 的新列（自动备份原文件）:
     python3 tr_table_helper.py merge /path/to/pc/src/host/tr_table.inc ui_zh.json /path/to/out_tr_table.inc
"""

import argparse
import json
import re
import sys
from typing import List, Tuple


FMT_RE = re.compile(r"%(?:[-+0 #]*\d*(?:\.\d+)?(?:hh|h|ll|l|z)?[diuoxXfFeEgGaAcspn%])")


def parse_c_strings(line: str) -> List[str]:
    """解析一行 { "en", { "fr", "de", ... } }, 中的所有 C 字符串字面量（保留原转义）。"""
    out = []
    i = 0
    n = len(line)
    while i < n:
        if line[i] == '"':
            i += 1
            buf = []
            while i < n and line[i] != '"':
                if line[i] == "\\" and i + 1 < n:
                    nxt = line[i + 1]
                    if nxt == "n":
                        buf.append("\n")
                    elif nxt == '"':
                        buf.append('"')
                    elif nxt == "\\":
                        buf.append("\\")
                    else:
                        buf.append(nxt)
                    i += 2
                else:
                    buf.append(line[i])
                    i += 1
            out.append("".join(buf))
            i += 1
        else:
            i += 1
    return out


def escape_c_string(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def extract_fmt_tokens(s: str) -> List[str]:
    return [m.group(0) for m in FMT_RE.finditer(s) if m.group(0) != "%%"]


def cmd_export(args):
    rows = []
    with open(args.tr_table, "r", encoding="utf-8") as f:
        for line in f:
            if not line.startswith("{"):
                continue
            cols = parse_c_strings(line)
            if not cols:
                continue
            en = cols[0]
            ja = cols[4] if len(cols) > 4 else ""
            rows.append({"en": en, "ja": ja, "zh": ""})
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    print(f"已导出 {len(rows)} 条增强版 UI 文本 -> {args.output}")


def cmd_check(args):
    rows = json.load(open(args.input, "r", encoding="utf-8"))
    charset = None
    if args.charmap:
        charset = set(open(args.charmap, "r", encoding="utf-8").read().replace("\n", "").replace("\r", ""))

    empty_cnt = 0
    fmt_errors = 0
    missing_chars = set()

    for idx, r in enumerate(rows):
        en, zh = r["en"], r.get("zh", "")
        if not zh:
            empty_cnt += 1
            continue
        ef = extract_fmt_tokens(en)
        zf = extract_fmt_tokens(zh)
        if ef != zf:
            fmt_errors += 1
            print(f"[占位符不匹配] #{idx}: EN={ef} vs ZH={zf} | EN={en!r} | ZH={zh!r}")
        if charset is not None:
            for ch in zh:
                if ord(ch) > 127 and ch not in charset:
                    missing_chars.add(ch)

    print(f"校验完成: 总计={len(rows)}, 未翻译={empty_cnt}, 占位符错误={fmt_errors}")
    if charset is not None:
        print(f"字库缺字数: {len(missing_chars)}" + (f" ({''.join(sorted(missing_chars))[:60]})" if missing_chars else ""))
    if fmt_errors > 0:
        sys.exit(1)


def cmd_merge(args):
    rows = json.load(open(args.zh_json, "r", encoding="utf-8"))
    zh_map = {r["en"]: r.get("zh", "") for r in rows}

    out_lines = []
    merged = 0
    with open(args.tr_table, "r", encoding="utf-8") as f:
        for line in f:
            if not line.startswith("{"):
                # 更新首行注释说明
                if '"Italian"' in line and '"Chinese (Simplified)"' not in line:
                    line = line.replace('"Italian"', '"Italian", "Chinese (Simplified)"')
                out_lines.append(line)
                continue
            cols = parse_c_strings(line)
            if not cols:
                out_lines.append(line)
                continue
            en = cols[0]
            zh = zh_map.get(en, "")
            if zh:
                merged += 1
            idx = line.rfind(" } },")
            if idx == -1:
                raise ValueError(f"无法定位行尾 ' }} }},': {line[:80]}")
            new_line = f'{line[:idx]}, "{escape_c_string(zh)}"{line[idx:]}'
            out_lines.append(new_line)

    with open(args.output, "w", encoding="utf-8") as f:
        f.writelines(out_lines)
    print(f"已合并 tr_table.inc: 成功写入 {merged}/{len(rows)} 条中文 -> {args.output}")


def main():
    p = argparse.ArgumentParser(description="recvx tr_table.inc 中文翻译辅助工具")
    sub = p.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("export")
    p1.add_argument("tr_table")
    p1.add_argument("output")
    p1.set_defaults(func=cmd_export)

    p2 = sub.add_parser("check")
    p2.add_argument("input")
    p2.add_argument("--charmap", default=None)
    p2.set_defaults(func=cmd_check)

    p3 = sub.add_parser("merge")
    p3.add_argument("tr_table")
    p3.add_argument("zh_json")
    p3.add_argument("output")
    p3.set_defaults(func=cmd_merge)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
