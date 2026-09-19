"""对素材直链做 HEAD/Range 探测：连通性、真实大小、是否支持断点续传。"""
import ssl, sys, time, urllib.request, urllib.error

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "Chrome/124.0 Safari/537.36")
CTX = ssl.create_default_context()

URLS = {
    "kaykit_medieval_builder": "https://opengameart.org/sites/default/files/kaykit_medieval_builder_pack_1.0.zip",
    "quaternius_survival": "https://opengameart.org/sites/default/files/survival_pack_-_sept_2020.zip",
    "kenney_nature_kit(对照)": "https://opengameart.org/sites/default/files/Nature%20Kit%20%282.1%29.zip",
}

for name, url in URLS.items():
    print("=" * 70)
    print(name)
    for mode, hdr in (("HEAD", {}), ("Range0-1023", {"Range": "bytes=0-1023"})):
        try:
            req = urllib.request.Request(url, headers=dict({"User-Agent": UA}, **hdr))
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
                body = r.read() if mode != "HEAD" else b""
                print("  %-13s %s  status=%s  len=%s  accept-ranges=%s  %.2fs  got=%dB"
                      % (mode, "OK ", r.status,
                         r.headers.get("Content-Length"),
                         r.headers.get("Accept-Ranges"),
                         time.time() - t0, len(body)))
        except Exception as e:
            print("  %-13s FAIL %s: %s" % (mode, type(e).__name__, str(e)[:110]))
        time.sleep(1)
