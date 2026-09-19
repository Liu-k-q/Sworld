"""用 Python 拉 GitHub raw（curl 在本机 schannel 吊销检查会失败）。"""
import ssl, sys, urllib.request
CTX = ssl.create_default_context()
for u in sys.argv[1:]:
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
        print("--- %s  (%s B)" % (u.split("/")[-1], r.headers.get("Content-Length")))
        sys.stdout.write(r.read().decode("utf-8", "replace"))
        print()
