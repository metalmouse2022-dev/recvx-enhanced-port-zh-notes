#!/usr/bin/env python3
"""使用 Gemini API 批量翻译 ui_zh.json（脱敏通用版：从环境变量读取密钥）。

用法:
  set GEMINI_API_KEY=<你的API密钥>
  python tools/translate_ui.py --input translation/ui_zh.json --batch-size 80
"""

import argparse
import json
import os
import re
import time
import urllib.request

DEFAULT_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
FMT_RE = re.compile(r"%(?:[-+0 #]*\d*(?:\.\d+)?(?:hh|h|ll|l|z)?[diuoxXfFeEgGaAcspn%])")


def extract_fmt(s: str):
    return [m.group(0) for m in FMT_RE.finditer(s) if m.group(0) != "%%"]


def call_gemini(key: str, models, batch_items):
    prompt = (
        "你是《生化危机：代号维罗妮卡X》(Resident Evil Code: Veronica X) PC增强版菜单的本地化专家。\n"
        "请将以下 JSON 数组中的每条英文 `en`（可参考日文 `ja`）翻译为简洁、地道的简体中文 `zh`。\n"
        "严格要求：\n"
        "1. 返回严格的 JSON 数组，格式为 `[{\"i\": <原索引>, \"zh\": \"...\"}]`，数量和索引必须与输入完全一致。\n"
        "2. 所有 printf 占位符（如 `%s`, `%d`, `%.4s`, `%u`, `%.1f`, `%%` 等）和数量、顺序必须与 `en` 完全一致。\n"
        "3. 保留 `en` 原有的前导空格、尾随空格及换行符 `\\n`。\n"
        "4. UI 菜单和按钮标签务必简练（避免界面超宽），常见英文技术缩写（如 FPS, VSync, MSAA, CRT, FOV, OpenGL, Vulkan, ISO, CHD, RVZ, BIOS, UPnP, NAT, HD, HUD）可直接保留或适度中英混排。\n"
        "5. 若 `en` 末尾带有括号上下文注释如 `Back (button hint)`、`Clear (button hint)`，只翻译主词本身（如 `返回`、`清除`），不要把 `(button hint)` 译出。\n\n"
        f"输入数据：\n{json.dumps(batch_items, ensure_ascii=False)}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    body = json.dumps(payload).encode("utf-8")

    last_err = None
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        for _ in range(2):
            try:
                req = urllib.request.Request(
                    url,
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=90) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                text = res["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(text), model
            except Exception as e:
                last_err = f"{model}: {e}"
                time.sleep(2)
    raise RuntimeError(f"所有模型均调用失败: {last_err}")


def main():
    parser = argparse.ArgumentParser(description="批量初翻 UI 文本 JSON（需设置 GEMINI_API_KEY 环境变量）")
    parser.add_argument("--input", required=True, help="输入的 ui_zh.json 路径（原地断点续传更新）")
    parser.add_argument("--batch-size", type=int, default=80, help="每批条数（默认 80）")
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS, help="按优先级尝试的模型列表")
    args = parser.parse_args()

    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise SystemExit("错误：请先通过环境变量 GEMINI_API_KEY 提供你的 API 密钥。")

    with open(args.input, "r", encoding="utf-8") as f:
        rows = json.load(f)

    todo = [idx for idx, r in enumerate(rows) if not r.get("zh")]
    print(f"总计 {len(rows)} 条，待翻译 {len(todo)} 条")
    if not todo:
        return

    for pos in range(0, len(todo), args.batch_size):
        chunk_idx = todo[pos : pos + args.batch_size]
        batch = [{"i": idx, "en": rows[idx]["en"], "ja": rows[idx]["ja"]} for idx in chunk_idx]
        translated, model_used = call_gemini(key, args.models, batch)
        tmap = {item["i"]: item["zh"] for item in translated if isinstance(item, dict) and "i" in item and "zh" in item}
        ok = 0
        for idx in chunk_idx:
            zh = tmap.get(idx, "")
            if zh:
                if extract_fmt(rows[idx]["en"]) != extract_fmt(zh):
                    print(f"  [占位符警告] idx={idx} en={rows[idx]['en']!r} -> zh={zh!r}")
                rows[idx]["zh"] = zh
                ok += 1
        with open(args.input, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
        print(f"批次 {pos // args.batch_size + 1}/{(len(todo) + args.batch_size - 1) // args.batch_size} 完成 ({ok}/{len(chunk_idx)} 条, 模型: {model_used})")
        time.sleep(0.5)


if __name__ == "__main__":
    main()
