#!/usr/bin/env python3
"""
PS2 ISO / AFS / SYSMES.ALD 体检工具 (零第三方依赖)
用于快速分析 Resident Evil Code: Veronica X 各版本 ISO（美版/日版/欧版/民间中文版），
输出游戏编号、AFS 档案清单、SYSMES.ALD 布局、字符码范围以及汉化路线建议。

用法:
    python3 iso_inspector.py <path_to_game.iso>
"""

import os
import struct
import sys
from typing import Dict, List, Optional, Tuple


SECTOR_SIZE = 2048


class ISO9660Reader:
    def __init__(self, path: str):
        self.path = path
        self.f = open(path, "rb")
        self.size = os.path.getsize(path)
        self.files: Dict[str, Tuple[int, int]] = {}
        self._parse_pvd()

    def close(self):
        self.f.close()

    def _read_sector(self, lba: int, size: int) -> bytes:
        self.f.seek(lba * SECTOR_SIZE)
        return self.f.read(size)

    def _parse_pvd(self):
        pvd = self._read_sector(16, SECTOR_SIZE)
        if pvd[1:6] != b"CD001":
            raise ValueError("不是有效的 ISO9660 (2048 字节扇区) 镜像；若为 BIN/CUE 或 CHD 请先转为标准 .iso")
        root_record = pvd[156:190]
        root_lba = struct.unpack_from("<I", root_record, 2)[0]
        root_size = struct.unpack_from("<I", root_record, 10)[0]
        self._walk_dir(root_lba, root_size, "")

    def _walk_dir(self, lba: int, size: int, prefix: str):
        data = self._read_sector(lba, size)
        pos = 0
        while pos < len(data):
            rec_len = data[pos]
            if rec_len == 0:
                # 跳到下一个扇区边界
                next_sec = ((pos // SECTOR_SIZE) + 1) * SECTOR_SIZE
                pos = next_sec
                continue
            ext_lba = struct.unpack_from("<I", data, pos + 2)[0]
            ext_size = struct.unpack_from("<I", data, pos + 10)[0]
            flags = data[pos + 25]
            name_len = data[pos + 32]
            raw_name = data[pos + 33 : pos + 33 + name_len]
            pos += rec_len

            if raw_name in (b"\x00", b"\x01"):
                continue
            name = raw_name.decode("latin1").split(";")[0].upper()
            full_path = f"{prefix}/{name}" if prefix else name
            if flags & 0x02:
                self._walk_dir(ext_lba, ext_size, full_path)
            else:
                self.files[full_path] = (ext_lba * SECTOR_SIZE, ext_size)

    def read_file(self, path: str, max_bytes: Optional[int] = None) -> Optional[bytes]:
        key = path.upper().lstrip("/")
        if key not in self.files:
            return None
        off, size = self.files[key]
        if max_bytes is not None:
            size = min(size, max_bytes)
        self.f.seek(off)
        return self.f.read(size)

    def list_afs(self, path: str) -> Optional[List[Tuple[int, int]]]:
        key = path.upper().lstrip("/")
        if key not in self.files:
            return None
        off, size = self.files[key]
        self.f.seek(off)
        header = self.f.read(8)
        if header[:4] != b"AFS\x00":
            return None
        count = struct.unpack_from("<I", header, 4)[0]
        if count > 4096 or 8 + count * 8 > size:
            return None
        table = self.f.read(count * 8)
        entries = []
        for i in range(count):
            e_off, e_sz = struct.unpack_from("<II", table, i * 8)
            entries.append((off + e_off, e_sz))
        return entries


def pc_mes_len(buf: bytes, start_off: int) -> int:
    """严格遵循 pc_parse.h pc_mes_len：跳过 0xFF02/0xFF03 的 1 个 u16 操作数。"""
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


def analyze_sysmes(data: bytes) -> dict:
    info = {"valid": False}
    if len(data) < 12:
        return info
    ni = struct.unpack_from("<I", data, 0)[0]
    if ni > len(data) - 8 or (ni & 3):
        return info
    items_buf = data[4 : 4 + ni]
    ns = struct.unpack_from("<I", data, 4 + ni)[0]
    sys_buf = data[8 + ni :]

    item_cnt = struct.unpack_from("<I", items_buf, 0)[0]
    sys_cnt = struct.unpack_from("<I", sys_buf, 0)[0]

    # 统计系统消息中的字形码分布
    glyphs = 0
    max_code = 0
    kana_cnt = 0
    ascii_cnt = 0
    high_cnt = 0
    unique_codes = set()
    invalid_msgs = 0

    for idx in range(min(sys_cnt, 4096)):
        off = struct.unpack_from("<I", sys_buf, 4 + 4 * idx)[0]
        mlen = pc_mes_len(sys_buf, off)
        if mlen == 0:
            invalid_msgs += 1
            continue
        k = 0
        while k + 1 < mlen:
            c = struct.unpack_from("<H", sys_buf, off + k * 2)[0]
            if c in (0xFF02, 0xFF03):
                k += 2
                continue
            k += 1
            if c >= 0xFE00:
                continue
            glyphs += 1
            unique_codes.add(c)
            if c > max_code:
                max_code = c
            if 54 <= c <= 99:
                kana_cnt += 1
            if c < 95:
                ascii_cnt += 1
            if c >= 314:
                high_cnt += 1

    info.update(
        {
            "valid": True,
            "items_count": item_cnt,
            "sys_count": sys_cnt,
            "declared_sys_bytes": ns,
            "actual_sys_bytes": len(sys_buf),
            "invalid_msgs": invalid_msgs,
            "total_glyphs": glyphs,
            "unique_glyphs": len(unique_codes),
            "max_code": max_code,
            "kana_54_99_count": kana_cnt,
            "high_314_plus_count": high_cnt,
        }
    )
    return info


def inspect_iso(path: str):
    print(f"=== 正在体检 ISO: {path} ===")
    iso = ISO9660Reader(path)
    try:
        print(f"文件大小: {iso.size / (1024**3):.2f} GB ({iso.size:,} bytes)")
        print(f"ISO 内文件总数: {len(iso.files)}")

        cnf_raw = iso.read_file("SYSTEM.CNF", 512)
        if not cnf_raw:
            print("[错误] 未找到 SYSTEM.CNF，可能不是 PS2 游戏镜像。")
            return
        cnf_text = cnf_raw.decode("latin1", errors="replace").strip()
        print("\n--- SYSTEM.CNF ---")
        print(cnf_text)

        region = "未知"
        if "SLUS_201.84" in cnf_text:
            region = "PS2 美版 (SLUS-20184, NTSC-U)"
        elif "SLPM_650.22" in cnf_text:
            region = "PS2 日版完全版 (SLPM-65022, NTSC-J)"
        elif "SLES_503.06" in cnf_text:
            region = "PS2 欧版 (SLES-50306, PAL)"
        print(f"\n识别基盘版本: {region}")

        # 检查关键 AFS 档案
        print("\n--- 关键档案检查 ---")
        candidates = ["SYSMES.ALD", "SYSTEM.AFS", "ADV.AFS", "MRY.AFS", "ITEM1.AFS", "ITEM2.AFS", "RDX_LNK.AFS"]
        if "SLES_503.06" in cnf_text:
            candidates = ["ENG/SYSMES1.ALD", "FRA/SYSMES2.ALD", "SPA/SYSMES4.ALD", "GER/SYSMES5.ALD", "ENG/RDX_LNK1.AFS"]
        for name in candidates:
            if name in iso.files:
                _, sz = iso.files[name]
                extra = ""
                if name.endswith(".AFS"):
                    entries = iso.list_afs(name)
                    if entries is not None:
                        extra = f" (AFS 条目数: {len(entries)})"
                print(f"  [OK] {name:<18} {sz:>12,} bytes{extra}")
            else:
                print(f"  [--] {name:<18} 未找到")

        # 分析 SYSMES.ALD
        sysmes_path = "SYSMES.ALD" if "SYSMES.ALD" in iso.files else ("ENG/SYSMES1.ALD" if "ENG/SYSMES1.ALD" in iso.files else None)
        if sysmes_path:
            sm = analyze_sysmes(iso.read_file(sysmes_path))
            print(f"\n--- {sysmes_path} 分析 ---")
            if not sm["valid"]:
                print("  [警告] SYSMES.ALD 结构解析失败！")
            else:
                print(f"  物品名数量: {sm['items_count']} (标准值应为 183)")
                print(f"  系统消息数: {sm['sys_count']} (美版=494, 日版=300)")
                print(f"  异常消息数: {sm['invalid_msgs']}")
                print(f"  总字符数: {sm['total_glyphs']}, 唯一码点数: {sm['unique_glyphs']}, 最大码点: {sm['max_code']}")
                print(f"  码点 54..99 (日文平假名区) 出现次数: {sm['kana_54_99_count']}")
                print(f"  码点 >=314 (CJK 汉字区) 出现次数: {sm['high_314_plus_count']}")

                # 给出自动判断与建议
                print("\n--- 自动诊断结论 ---")
                if "SLUS_201.84" in cnf_text:
                    if sm["max_code"] <= 107:
                        print("  => 结论: 标准干净的美版 SLUS-20184！可直接作为 recvx-enhanced-port 主游戏盘。")
                    else:
                        print(f"  => 结论: 改版美版 SLUS-20184（最大码点 {sm['max_code']}，疑似外语/中文民间汉化补丁盘）。")
                        if sm["max_code"] >= 324:
                            print("     注意: 码点超过单页 324 格，说明该汉化版使用了多页字库或自定义编码。")
                elif "SLPM_650.22" in cnf_text:
                    kana_ratio = sm["kana_54_99_count"] / max(1, sm["total_glyphs"])
                    if kana_ratio > 0.10:
                        print("  => 结论: 标准日版 SLPM-65022（可用于提取 565 条过场字幕时间轴与图片档案页参考）。")
                    else:
                        print("  => 结论: 基于日版 SLPM-65022 改制的非日语汉化盘（极可能是中文或韩文汉化版）！")
                        if sm["max_code"] < 1296:
                            print("     [好消息] 最大码点 < 1296（4 页字库以内），与仓库现有韩语导入器 (slpm65022ko) 高度兼容！")
                            print("     建议: 可立即走【路径 A】——先用官方 Release 版 F9 -> Korean fan translation 测试极速导入验证，再接入独立 zh-CN！")
                        else:
                            print(f"     [注意] 最大码点 = {sm['max_code']} (>=1296)，该汉化版扩充了 4 页以上字库，需走【路径 C】扩展 lang_glue.c 页数上限。")
                elif "SLES_503.06" in cnf_text:
                    print("  => 结论: 欧版 SLES-50306（不可做主盘，可提供法/德/西过场字幕时间轴参考）。")
    finally:
        iso.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python3 iso_inspector.py <path_to_game.iso>")
        sys.exit(1)
    for p in sys.argv[1:]:
        inspect_iso(p)
        print()
