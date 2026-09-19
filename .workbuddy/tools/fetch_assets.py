"""从 CC0 素材站抓取候选素材包，并打印它们的结构摘要。

只走**允许匿名直连**的源（实测本机可达性）：
    OpenGameArt  ✅ 直链 zip，无需登录
    kenney.nl    ⚠️ 可达但握手不稳定，需要重试
    quaternius    ✅
    itch.io      ❌ 被出站代理拦（502），所以 KayKit 走 OpenGameArt 的镜像

用法:
    python fetch_assets.py download     # 下全部候选
    python fetch_assets.py report       # 打印已下载包的结构摘要
"""

import io
import os
import ssl
import sys
import time
import urllib.request
import zipfile

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "Chrome/124.0 Safari/537.36")
CTX = ssl.create_default_context()

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
TMP = os.path.join(ROOT, ".workbuddy", "tmp", "assets")

# name -> (url, 备注)
# 全部经 OpenGameArt 页面核实为 **CC0**（可商用 / 可修改 / 无需署名）。
# 走 OGA 而不是各作者官网的原因：OGA 提供匿名直链 zip，
# 而 itch.io 在本机被出站代理拦（502），kenney.nl 握手不稳定。
#
# ⚠️ 本机下行实测约 40 KB/s（代理限速），所以字典顺序 = 下载优先级。
#    先只下「做风格决策必需」的三个（合计 31 MB），巨型包放最后。
SOURCES = {
    "kenney_nature_kit": (
        "https://opengameart.org/sites/default/files/Nature%20Kit%20%282.1%29.zip",
        "CC0 / Kenney / 树木·岩石·植被 [决策必需]"),
    "kaykit_medieval_builder": (
        "https://opengameart.org/sites/default/files/kaykit_medieval_builder_pack_1.0.zip",
        "CC0 / Kay Lousberg / 200+ 资产 / 支持方形网格放置 [决策必需]"),
    "quaternius_survival": (
        "https://opengameart.org/sites/default/files/survival_pack_-_sept_2020.zip",
        "CC0 / Quaternius / 生存道具 [决策必需]"),
    "kenney_survival_kit": (
        "https://opengameart.org/sites/default/files/kenney_survival-kit.zip",
        "CC0 / Kenney / 营地道具"),
    "modular_terrain": (
        "https://opengameart.org/sites/default/files/modular_terrain_collections.zip",
        "CC0 / Keith / 模块化地形块（M2 参考）"),
    "low_poly_forest_pack": (
        "https://opengameart.org/sites/default/files/Low_Poly_Forest_Pack_Devilswork.Shop_v02.zip",
        "CC0 / devilsworkshop / 森林"),
    "stylized_nature_megakit": (
        "https://opengameart.org/sites/default/files/stylized_nature_megakitstandard.zip",
        "CC0 / Quaternius / 99 MB 巨型自然素材集（最后下）"),
}

## 只下这三个就够做风格决策了（合计约 31 MB）。加 --all 才下全部。
ESSENTIAL = ["kenney_nature_kit", "kaykit_medieval_builder", "quaternius_survival"]


def fetch(url, dest, timeout=120, tries=3):
    """分块流式下载。

    ⚠️ 不要用 `r.read()` 整块读：一是拿不到进度（大文件只能干等），
       二是 100 MB 的包会整个进内存。分块写盘才能边下边看。
    """
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
                total = int(r.headers.get("Content-Length") or 0)
                got = 0
                last_print = 0.0
                with open(dest, "wb") as f:
                    while True:
                        chunk = r.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        got += len(chunk)
                        now = time.time()
                        if now - last_print > 5.0:
                            last_print = now
                            pct = ("%5.1f%%" % (got * 100.0 / total)) if total else "  ?  "
                            print("        %s  %.1f/%.1f MB  %.0f KB/s"
                                  % (pct, got / 1048576, total / 1048576,
                                     got / max(0.001, now - t0) / 1024))
            return got
        except Exception as e:
            last = e
            print("        重试 %d/%d: %s %s" % (i + 1, tries, type(e).__name__, str(e)[:70]))
            time.sleep(2 + 3 * i)
    raise last


def _valid_zip(path):
    """完整性能校验。半截的 zip 不能被跳过逻辑当成「已下载」。"""
    try:
        with zipfile.ZipFile(path) as z:
            return z.testzip() is None
    except Exception:
        return False


def cmd_download():
    os.makedirs(TMP, exist_ok=True)
    only = [] if "--all" in sys.argv else ESSENTIAL
    for name, (url, note) in SOURCES.items():
        if only and name not in only:
            continue
        dest = os.path.join(TMP, name + ".zip")
        if os.path.exists(dest) and os.path.getsize(dest) > 100_000 and _valid_zip(dest):
            print("  已有 %-28s %.1f MB" % (name, os.path.getsize(dest) / 1048576))
            continue
        print("  下载 %-28s %s" % (name, note))
        try:
            t0 = time.time()
            n = fetch(url, dest)
            print("       OK %.1fs  %.1f MB  %s" % (time.time() - t0, n / 1048576,
                                                    "zip 完整" if _valid_zip(dest) else "!! zip 损坏")) 
        except Exception as e:
            print("       FAIL %s %s" % (type(e).__name__, str(e)[:100]))


def cmd_report():
    if not os.path.isdir(TMP):
        print("还没有下载任何素材包")
        return
    for f in sorted(os.listdir(TMP)):
        if not f.endswith(".zip"):
            continue
        p = os.path.join(TMP, f)
        print("=" * 72)
        print("%s  (%.1f MB)" % (f, os.path.getsize(p) / 1048576))
        try:
            with zipfile.ZipFile(p) as z:
                names = z.namelist()
        except Exception as e:
            print("   打不开:", e)
            continue
        exts = {}
        for n in names:
            e = os.path.splitext(n)[1].lower()
            exts[e] = exts.get(e, 0) + 1
        top = sorted(exts.items(), key=lambda kv: -kv[1])[:8]
        print("   文件 %d 个，类型分布: %s" % (len(names), ", ".join("%s×%d" % t for t in top)))
        # 顶层目录
        roots = sorted({n.split("/")[0] for n in names if "/" in n})
        print("   顶层:", ", ".join(roots[:12]))
        # 模型文件样例
        models = [n for n in names if os.path.splitext(n)[1].lower() in
                  (".glb", ".gltf", ".fbx", ".obj", ".blend", ".dae")]
        print("   模型 %d 个，前 12 个:" % len(models))
        for m in sorted(models)[:12]:
            print("      ", m)
        # 授权文件
        lic = [n for n in names if "licen" in n.lower() or "readme" in n.lower()]
        print("   授权/说明文件:", lic[:4] if lic else "(无)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    {"download": cmd_download, "report": cmd_report}[cmd]()
