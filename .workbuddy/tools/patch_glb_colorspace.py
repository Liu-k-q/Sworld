"""修正 glTF 材质的色彩空间：把 `baseColorFactor` 从 sRGB 值转成真正的线性值。

## 为什么需要这个

glTF 规范要求 `pbrMetallicRoughness.baseColorFactor` 存**线性**数值。
但不少素材包（实测 Kenney Nature Kit 2.1 就是）把 **sRGB 数值原样写了进去**。
Godot 按规范当线性处理，于是渲染时又多做了一次 linear→sRGB 的转换，
结果颜色被整体提亮、饱和度大幅下降。

实测数据（Kenney tree_default 的 `leafsGreen` = (0.161, 0.788, 0.671)）：
    官方预览图的树叶    rgb(40, 210, 170)   色相 165.9°  饱和 0.81  明度 0.82
    当 sRGB 直接显示    rgb(41, 201, 171)   色相 168.8°  饱和 0.80  明度 0.79   <- 吻合
    当线性（默认行为）  rgb(112, 230, 214)  色相 171.9°  饱和 0.51  明度 0.90   <- 发白发灰

所以修正方式就是把每个 baseColorFactor 分量做 sRGB -> 线性。

## 做法与代价

直接改 GLB 里的 JSON 块（BIN 块原样保留），因此**文件与上游不再逐字节一致**。
所以：原始 zip 留档，本脚本随库提交，并在素材目录放一份说明 —— 随时可重放。

用法:
    python patch_glb_colorspace.py <目录或文件...>          # 就地修正
    python patch_glb_colorspace.py --dry-run <目录>        # 只报告
"""

import json
import os
import struct
import sys


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _chunks(data: bytes):
    """返回 (json_bytes, bin_bytes 或 None)。"""
    magic, ver, total = struct.unpack("<III", data[:12])
    if magic != 0x46546C67:
        raise ValueError("不是 GLB（magic 不对）")
    off = 12
    js = None
    binc = None
    while off < len(data):
        clen, ctype = struct.unpack("<II", data[off:off + 8])
        payload = data[off + 8:off + 8 + clen]
        if ctype == 0x4E4F534A:      # 'JSON'
            js = payload
        elif ctype == 0x004E4942:    # 'BIN\0'
            binc = payload
        off += 8 + clen
    return js, binc


def _repack(js: bytes, binc) -> bytes:
    body = js + b" " * ((4 - len(js) % 4) % 4)          # JSON 块用空格补齐
    chunks = struct.pack("<II", len(body), 0x4E4F534A) + body
    if binc is not None:
        bb = binc + b"\x00" * ((4 - len(binc) % 4) % 4)  # BIN 块用 0 补齐
        chunks += struct.pack("<II", len(bb), 0x004E4942) + bb
    return struct.pack("<III", 0x46546C67, 2, 12 + len(chunks)) + chunks


def patch_file(path: str, dry: bool = False, force: bool = False) -> int:
    data = open(path, "rb").read()
    js, binc = _chunks(data)
    if js is None:
        print("  跳过（无 JSON 块）:", path)
        return 0
    j = json.loads(js.decode("utf-8"))

    # ⚠️ 幂等保护。
    # srgb->linear 不是幂等的：已经转过的值再转一次会被压得更暗，
    # 而且**看不出来**（只是整体变暗一点）。实测踩过：同一批文件被转了两次。
    # 所以在 GLB 的 asset.extras 里写一个标记，第二次运行直接跳过。
    # 判定「当前值到底是 sRGB 还是线性」在做不到的前提下，标记是唯一可靠的办法。
    marker = (j.setdefault("asset", {}).setdefault("extras", {})
              .get("sworld_colorspace_patched"))
    if marker and not force:
        print("  已是线性（有标记），跳过: %s" % os.path.basename(path))
        return 0

    n = 0
    for m in j.get("materials", []):
        pbr = m.setdefault("pbrMetallicRoughness", {})
        f = pbr.get("baseColorFactor")
        if not f:
            continue
        new = [srgb_to_linear(float(c)) for c in f[:3]] + [float(f[3]) if len(f) > 3 else 1.0]
        if any(abs(a - b) > 1e-6 for a, b in zip(f, new)):
            pbr["baseColorFactor"] = new
            n += 1
            if dry:
                print("    %-14s %s -> %s" % (m.get("name"),
                      [round(x, 4) for x in f], [round(x, 4) for x in new]))
    if dry:
        return n
    if not marker:
        j.setdefault("asset", {}).setdefault("extras", {})["sworld_colorspace_patched"] = True
    open(path, "wb").write(_repack(json.dumps(j, separators=(",", ":")).encode("utf-8"), binc))
    return n


def main():
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    dry = "--dry-run" in sys.argv
    force = "--force" in sys.argv
    args = [a for a in args if a != "--force"]
    targets = []
    for a in args:
        if os.path.isdir(a):
            for f in sorted(os.listdir(a)):
                if f.lower().endswith((".glb", ".gltf")):
                    targets.append(os.path.join(a, f))
        else:
            targets.append(a)
    total_files = 0
    total_mats = 0
    for t in targets:
        try:
            n = patch_file(t, dry, force)
        except Exception as e:
            print("  FAIL %s: %s %s" % (os.path.basename(t), type(e).__name__, e))
            continue
        if n:
            total_files += 1
            total_mats += n
            print("  %-34s 修正 %d 个材质" % (os.path.basename(t), n))
    print("共 %d 个文件 / %d 个材质%s" % (total_files, total_mats, "（dry-run，未写入）" if dry else ""))


if __name__ == "__main__":
    main()
