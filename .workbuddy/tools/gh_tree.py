"""打印 GitHub 仓库的递归文件树摘要（按扩展名统计 + 关键目录）。"""
import json, sys, urllib.request, collections

UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/vnd.github+json"}

def tree(repo, branch="main"):
    url = "https://api.github.com/repos/%s/git/trees/%s?recursive=1" % (repo, branch)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

for repo in sys.argv[1:]:
    print("=" * 74)
    print(repo)
    try:
        d = tree(repo)
    except Exception as e:
        print("   FAIL", type(e).__name__, str(e)[:90]); continue
    if d.get("truncated"):
        print("   (树被截断)")
    items = d["tree"]
    blobs = [t for t in items if t["type"] == "blob"]
    ext = collections.Counter()
    for b in blobs:
        e = "." + b["path"].rsplit(".", 1)[-1].lower() if "." in b["path"].rsplit("/", 1)[-1] else "(noext)"
        ext[e] += 1
    total = sum(t.get("size", 0) for t in blobs)
    print("   文件 %d 个 / 合计 %.1f MB" % (len(blobs), total / 1048576))
    print("   扩展名:", ", ".join("%s×%d" % kv for kv in ext.most_common(10)))
    # 顶层目录 + 每个目录里的样例模型
    dirs = collections.Counter()
    for b in blobs:
        p = b["path"].split("/")
        dirs["/".join(p[:-1]) if len(p) > 1 else "(根)"] += 1
    print("   目录:")
    for dd, n in sorted(dirs.items())[:24]:
        print("     %-52s %d 文件" % (dd, n))
    models = [b for b in blobs if b["path"].lower().endswith((".glb", ".gltf", ".fbx", ".obj"))]
    print("   模型样例:")
    for m in sorted(models, key=lambda x: x["path"])[:14]:
        print("     %-58s %8.1f KB" % (m["path"], m.get("size", 0) / 1024))
