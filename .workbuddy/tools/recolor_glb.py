"""把第三方模型的材质颜色改成本项目的调色板。

## 为什么需要

第三方素材包有自己的配色。实测 Kenney Nature Kit 是**青绿树叶 + 橙棕树干**，
而本项目按 Len's Island 调好的目标是**深绿树叶 + 暖棕树干**，直接拿来会风格打架。

好消息：这些模型的 GLB **没有贴图**，颜色全在 `material.pbrMetallicRoughness.baseColorFactor` 里，
所以「换皮」是纯数值替换 —— 一个模型 5~30 KB，改完即用，不需要任何建模工作。

## 单一数据源

调色板从 `tools/blender/make_lowpoly_assets.py` 的 `PALETTE` **解析**出来，
不在这里复制一份 —— 否则两边会漂移，改了树色却忘了改素材色。

## 前置条件

必须先跑 `patch_glb_colorspace.py`：那些包把 sRGB 值写进了本该是线性的字段。
本脚本写回的也是 **linear** 值（把调色板的 sRGB 值做 srgb->linear）。

用法:
    python recolor_glb.py <目录或文件...>            # 就地改色
    python recolor_glb.py --dry-run <目录>
"""

import json
import os
import re
import struct
import sys

BLENDER_SCRIPT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..",
    "tools", "blender", "make_lowpoly_assets.py")

## Kenney Nature Kit 的材质名 -> 本项目调色板的键。
##
## 注意材质名**跨类别复用**（实测）：
##   grass  既是植物的茎叶，也是石头上的苔藓，还是花的花梗 —— 统一给绿
##   dirt   只出现在岩石模型里，是**石头本体**（名字有误导性），所以映射到 rock
##   wood   只出现在桥/栅栏/篝火/花盆/帐篷，是木板，不是树干
##   树干用的是 woodBark / woodBarkDark
NAME_MAP = {
    "leafsGreen":   "leaf_mid",
    "grass":        "leaf_mid",
    "woodBark":     "bark",
    "woodBarkDark": "bark_dark",
    "wood":         "wood_plank",
    "woodInner":    "wood_plank",
    "woodDark":     "bark",
    "dirt":         "rock",
    "stone":        "rock",
    "stoneDark":    "rock",
    "_defaultMat":  "rock",
    # ⚠️ colorRed / colorRedDark **故意不映射**。
    #   本项目的 PALETTE 里没有强调色（只有树/岩/木/草四系 + 石头中性色），
    #   花与帐篷就没有可用的颜色。这是**待决的美术问题**，不该由脚本擅自决定：
    #   保留 Kenney 原本的珊瑚红，先看看「我们的世界里出现一个红色强调色」是什么效果，
    #   由人来决定要不要为花/帐篷单独加一档。
}


def load_palette() -> dict:
    src = open(BLENDER_SCRIPT, encoding="utf-8").read()
    m = re.search(r"^PALETTE = \{(.*?)^\}", src, re.S | re.M)
    if not m:
        raise RuntimeError("解析不到 PALETTE：%s" % BLENDER_SCRIPT)
    out = {}
    for line in m.group(1).splitlines():
        mm = re.match(r'\s*"([a-z_]+)":\s*\(([^)]+)\)', line)
        if mm:
            out[mm.group(1)] = tuple(float(x) for x in mm.group(2).split(","))
    if not out:
        raise RuntimeError("PALETTE 解析结果为空")
    return out


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _chunks(data: bytes):
    magic, ver, total = struct.unpack("<III", data[:12])
    if magic != 0x46546C67:
        raise ValueError("不是 GLB")
    off = 12
    js = binc = None
    while off < len(data):
        clen, ctype = struct.unpack("<II", data[off:off + 8])
        payload = data[off + 8:off + 8 + clen]
        if ctype == 0x4E4F534A:
            js = payload
        elif ctype == 0x004E4942:
            binc = payload
        off += 8 + clen
    return js, binc


def _repack(js: bytes, binc) -> bytes:
    body = js + b" " * ((4 - len(js) % 4) % 4)
    chunks = struct.pack("<II", len(body), 0x4E4F534A) + body
    if binc is not None:
        bb = binc + b"\x00" * ((4 - len(binc) % 4) % 4)
        chunks += struct.pack("<II", len(bb), 0x004E4942) + bb
    return struct.pack("<III", 0x46546C67, 2, 12 + len(chunks)) + chunks


def recolor_file(path: str, palette: dict, dry: bool) -> int:
    data = open(path, "rb").read()
    js, binc = _chunks(data)
    j = json.loads(js.decode("utf-8"))
    n = 0
    for m in j.get("materials", []):
        key = NAME_MAP.get(m.get("name"))
        if key is None or key not in palette:
            continue
        srgb = palette[key]
        pbr = m.setdefault("pbrMetallicRoughness", {})
        old = pbr.get("baseColorFactor")
        pbr["baseColorFactor"] = [srgb_to_linear(c) for c in srgb] + [1.0]
        n += 1
        if dry:
            print("    %-14s %-16s -> %s" % (m.get("name"), key, [round(c, 3) for c in srgb]))
    if n and not dry:
        open(path, "wb").write(_repack(json.dumps(j, separators=(",", ":")).encode("utf-8"), binc))
    return n


def main():
    dry = "--dry-run" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    palette = load_palette()
    print("调色板（来自 make_lowpoly_assets.py）: %d 项" % len(palette))
    targets = []
    for a in args:
        if os.path.isdir(a):
            targets += [os.path.join(a, f) for f in sorted(os.listdir(a))
                        if f.lower().endswith(".glb")]
        else:
            targets.append(a)
    files = mats = 0
    for t in targets:
        try:
            n = recolor_file(t, palette, dry)
        except Exception as e:
            print("  FAIL %s: %s %s" % (os.path.basename(t), type(e).__name__, e))
            continue
        if n:
            files += 1
            mats += n
            print("  %-24s 改 %d 个材质" % (os.path.basename(t), n))
    print("共 %d 个文件 / %d 个材质%s" % (files, mats, "（dry-run）" if dry else ""))


if __name__ == "__main__":
    main()
