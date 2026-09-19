"""实测 GitHub 各通路的下载速度（决定能不能整包拉）。"""
import ssl, time, urllib.request

UA = {"User-Agent": "Mozilla/5.0"}
CTX = ssl.create_default_context()

TESTS = [
    ("raw 单个模型",
     "https://raw.githubusercontent.com/walterpalladino/godot-quaternius-ultimate-stylized-nature/main/ultimate-stylized-nature/sources/FBX/BirchTree_1.fbx"),
    ("raw 单个模型2",
     "https://raw.githubusercontent.com/KayKit-Game-Assets/KayKit-City-Builder-Bits-1.0/main/addons/kaykit_city_builder_bits/Assets/fbx/building_E.fbx"),
    ("codeload 整包 zip",
     "https://codeload.github.com/KayKit-Game-Assets/KayKit-City-Builder-Bits-1.0/zip/refs/heads/main"),
]

for name, url in TESTS:
    try:
        req = urllib.request.Request(url, headers=UA)
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
            total = int(r.headers.get("Content-Length") or 0)
            got = 0
            # 最多读 6 MB 就够估速度了
            while got < 6 * 1048576:
                c = r.read(262144)
                if not c:
                    break
                got += len(c)
        dt = time.time() - t0
        print("  %-16s %8.2f MB / %5.1fs = %7.0f KB/s   (声称 %s)"
              % (name, got / 1048576, dt, got / dt / 1024,
                 ("%.2f MB" % (total / 1048576)) if total else "?"))
    except Exception as e:
        print("  %-16s FAIL %s: %s" % (name, type(e).__name__, str(e)[:80]))
