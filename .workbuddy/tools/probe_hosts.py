"""多主机连通性探测。

OGA 在 2026-09-19 傍晚对本站出口 IP 全面 TLS 握手失败（连已下成功的
Kenney 链接也一样），所以必须换分发主机。这里逐个打点，找出还活着的源。

判据只看 **HTTP 状态码 / 是否能读完响应头**，不看内容对不对
（403/404 也说明「网络层通」，只要不是 TLS 层 EOF）。
"""

import ssl
import sys
import time
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "Chrome/124.0 Safari/537.36")
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE   # 只为探连通性，不校验证书

# 主机 -> 探测 URL（越接近真实下载地址越好）
HOSTS = {
    # --- 原始分发源 ---
    "opengameart.org      ": "https://opengameart.org/content/kaykit-medieval-builder-pack-10",
    "dev.opengameart.org  ": "http://dev.opengameart.org/content/kaykit-medieval-builder-pack-10",
    "kenney.nl            ": "https://kenney.nl/assets/nature-kit",
    "quaternius.com       ": "https://quaternius.com/packs/survival.html",
    "poly.pizza           ": "https://poly.pizza/",
    "itch.io              ": "https://kaylousberg.itch.io/kaykit-medieval-builder-pack",
    # --- 通用镜像 / 存档 ---
    "web.archive.org      ": "https://web.archive.org/",
    "archive.org          ": "https://archive.org/",
    "cdn.jsdelivr.net     ": "https://cdn.jsdelivr.net/gh/madjin/awesome-cc0@master/README.md",
    # --- GitHub 三条通路（本机已知可用） ---
    "api.github.com       ": "https://api.github.com/rate_limit",
    "raw.githubusercontent": "https://raw.githubusercontent.com/madjin/awesome-cc0/master/README.md",
    "codeload.github.com  ": "https://codeload.github.com/madjin/awesome-cc0/zip/refs/heads/master",
    # --- 其他可能的 CC0 分发 ---
    "github.com           ": "https://github.com/",
}

TIMEOUT = 15
only = [a.lower() for a in sys.argv[1:]]

for name, url in HOSTS.items():
    if only and not any(o in name.lower() for o in only):
        continue
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=CTX) as r:
            # 只读少量字节，避免把 zip 拉下来
            head = r.read(64)
            print("  OK    %s  status=%s  clen=%-12s  %.2fs  %dB"
                  % (name, r.status, r.headers.get("Content-Length"),
                     time.time() - t0, len(head)))
    except urllib.error.HTTPError as e:
        print("  HTTP  %s  status=%s  %.2fs   (网络层通)"
              % (name, e.code, time.time() - t0))
    except Exception as e:
        print("  FAIL  %s  %s: %s  %.2fs"
              % (name, type(e).__name__, str(e)[:60], time.time() - t0))
    sys.stdout.flush()
