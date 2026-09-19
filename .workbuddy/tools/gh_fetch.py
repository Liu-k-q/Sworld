"""从 GitHub 仓库**选择性**拉取素材文件（只取需要的，不整包下）。

## 为什么不用 git clone / codeload zip
这些素材仓把同一条模型的 FBX / OBJ / glTF / Unity 变体全塞在一起。
KayKit Medieval Hexagon Pack 整包 62 MB，其中 44 MB 是我们不用的 FBX；
只取 gltf + 贴图只要 12 MB。

## 为什么不用 curl
本机 curl 走 Windows schannel，`CRYPT_E_NO_REVOCATION_CHECK` 直接握手失败。
用 Python urllib（OpenSSL 默认链）正常。

## 通路实测（2026-09-19，本机出口代理环境）
    cdn.jsdelivr.net           ✅ 稳定，单文件 1.6~2.1s，零失败   ← 主用
    raw.githubusercontent.com  ⚠️  时好时坏，出现过 RemoteDisconnected / 502  ← 备1
    fastly/gcore.jsdelivr.net  ✅ jsdelivr 备用节点                ← 备2/3
    codeload / github.com(git) ❌ CONNECT tunnel failed 502
    opengameart.org            ❌ TLS 握手超时（整站不可达）

**结论：CDN 优先，raw 兜底。** 出口代理会间歇性 502，任何单通路都不能当唯一
依赖 —— 这正是上次走 OGA 单源失败 3 次的原因。

## jsdelivr 的限制
单文件上限 20 MB。素材仓里那些 4K 未压缩源贴图会被拒，
用 `--max-kb` 提前挡掉（反正也不需要）。

用法:
    python gh_fetch.py <owner/repo> --dest DIR [--include REGEX]... [--exclude REGEX]...
                        [--branch main] [--max-kb N] [--jobs 8] [--dry]
"""

import argparse
import concurrent.futures as cf
import json
import os
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
CTX = ssl.create_default_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

# 按顺序尝试的镜像模板。{repo} {ref} {path}
MIRRORS = [
    ("jsdelivr", "https://cdn.jsdelivr.net/gh/{repo}@{ref}/{path}"),
    ("raw",      "https://raw.githubusercontent.com/{repo}/{ref}/{path}"),
    ("fastly",   "https://fastly.jsdelivr.net/gh/{repo}@{ref}/{path}"),
    ("gcore",    "https://gcore.jsdelivr.net/gh/{repo}@{ref}/{path}"),
]

DEFAULT_EXCLUDE = [r"\.ds_store$", r"\.import$", r"\.url$", r"\.godot$", r"^\.gitignore$"]

TIMEOUT = 25
_lock = threading.Lock()
_stat = {"ok": 0, "skip": 0, "fail": 0, "bytes": 0, "done": 0}


def api_get(url, tries=6):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=dict(UA, **{
                "Accept": "application/vnd.github+json"}))
            with urllib.request.urlopen(req, timeout=40, context=CTX) as r:
                return json.load(r)
        except Exception as e:
            last = e
            if i < tries - 1:
                time.sleep(1.5 * (i + 1))
    raise last


def get_tree(repo, branch):
    for b in (branch, "main", "master"):
        try:
            return api_get("%s/repos/%s/git/trees/%s?recursive=1" % (API, repo, b)), b
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
    raise RuntimeError("找不到分支: %s" % branch)


def _try_one(url):
    req = urllib.request.Request(url, headers=dict(UA, Connection="close"))
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=CTX) as r:
        return r.read()


def download(repo, refs, path, dest, tries=3):
    """先试镜像顺序，失败整个镜像列表再来一轮。

    `refs` 是「引用名候选」列表（commit sha 优先，其次分支名）——
    jsdelivr 对某些 sha 解析会失败，退回分支名即可。
    """
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return "skip", os.path.getsize(dest)
    quoted = path.replace(" ", "%20")
    last = None
    for i in range(tries):
        for name, tpl in MIRRORS:
            for ref in refs:
                url = tpl.format(repo=repo, ref=ref, path=quoted)
                try:
                    data = _try_one(url)
                    if not data:
                        raise IOError("空响应")
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    tmp = dest + ".part"
                    with open(tmp, "wb") as f:
                        f.write(data)
                    os.replace(tmp, dest)
                    return "ok", len(data)
                except Exception as e:
                    last = e
        time.sleep(0.8 * (i + 1))
    raise last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", help="owner/repo")
    ap.add_argument("--dest", required=True)
    ap.add_argument("--include", action="append", default=[])
    ap.add_argument("--exclude", action="append", default=[])
    ap.add_argument("--branch", default="main")
    ap.add_argument("--max-kb", type=float, default=0,
                    help="单文件体积上限（KB），0=不限。挡掉 4K 源贴图之类")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    tree, branch = get_tree(a.repo, a.branch)
    if tree.get("truncated"):
        print("  ⚠ 树被截断，可能有遗漏")
    blobs = [t for t in tree["tree"] if t["type"] == "blob"]
    refs = [tree["sha"], branch]

    inc = [re.compile(p, re.I) for p in a.include] or [re.compile(".")]
    exc = [re.compile(p, re.I) for p in (DEFAULT_EXCLUDE + a.exclude)]
    picked = [b for b in blobs
              if any(r.search(b["path"]) for r in inc)
              and not any(r.search(b["path"]) for r in exc)]
    dropped = []
    if a.max_kb:
        lim = a.max_kb * 1024
        dropped = [b for b in picked if b.get("size", 0) > lim]
        picked = [b for b in picked if b.get("size", 0) <= lim]

    total = sum(b.get("size", 0) for b in picked)
    print("%s @%s" % (a.repo, branch))
    print("  仓库共 %d 文件 / 命中 %d 文件 / %.1f MB"
          % (len(blobs), len(picked), total / 1048576))
    if dropped:
        print("  ⚠ 超过 %.0f KB 被挡下 %d 个（合计 %.1f MB）："
              % (a.max_kb, len(dropped), sum(b.get("size", 0) for b in dropped) / 1048576))
        for b in sorted(dropped, key=lambda x: -x.get("size", 0))[:8]:
            print("       %8.1f KB  %s" % (b.get("size", 0) / 1024, b["path"]))
    if a.dry:
        for b in sorted(picked, key=lambda x: -x.get("size", 0))[:25]:
            print("     %8.1f KB  %s" % (b.get("size", 0) / 1024, b["path"]))
        return

    t0 = time.time()
    failures = []

    def work(b):
        dest = os.path.join(a.dest, b["path"])
        try:
            st, n = download(a.repo, refs, b["path"], dest)
            with _lock:
                _stat[st] += 1
                _stat["bytes"] += n
        except Exception as e:
            with _lock:
                _stat["fail"] += 1
                failures.append((b["path"], "%s: %s" % (type(e).__name__, str(e)[:70])))
        with _lock:
            _stat["done"] += 1
            if _stat["done"] % 25 == 0 or _stat["done"] == len(picked):
                dt = max(0.01, time.time() - t0)
                print("     %4d/%4d  新下 %d 跳过 %d 失败 %d  %.1f MB  %.0f KB/s"
                      % (_stat["done"], len(picked), _stat["ok"], _stat["skip"],
                         _stat["fail"], _stat["bytes"] / 1048576,
                         _stat["bytes"] / dt / 1024))
                sys.stdout.flush()

    with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        list(ex.map(work, picked))

    print("  完成：新下 %d / 跳过 %d / 失败 %d，%.1f MB，%.0fs"
          % (_stat["ok"], _stat["skip"], _stat["fail"],
             _stat["bytes"] / 1048576, time.time() - t0))
    if failures:
        print("  !! 失败清单（前 20）:")
        for p, e in failures[:20]:
            print("     ", p, e)
        sys.exit(1)


if __name__ == "__main__":
    main()
