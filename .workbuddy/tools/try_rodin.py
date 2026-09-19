"""直接从 Python 调 Hyper3D Rodin API 生成 3D 模型（绕开 Blender 与 MCP）

为什么绕开：blender-mcp 的这条链路需要「插件更新 + 启用 + 配 key + MCP 重启」，
而 Rodin 本身是个普通 HTTP 服务，直接调能马上拿到结果做评估。

逆向自 blender-mcp 的 bundled/addon.py（create_rodin_job_main_site /
poll_rodin_job_status_main_site / import_generated_asset_main_site）：

    POST https://hyperhuman.deemos.com/api/v2/rodin     multipart  → 拿 uuid / subscription_key
    POST https://hyperhuman.deemos.com/api/v2/status    json       → 轮询 jobs[].status
    POST https://hyperhuman.deemos.com/api/v2/download  json       → list[] 里的 .glb url

⚠️ 用的是插件里内置的**免费试用 key**（RODIN_FREE_TRIAL_KEY）。
   仅用于本次方案评估；正式生产要换成自己的 key（私钥的额度与质量档位不同）。
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://hyperhuman.deemos.com/api/v2"
TRIAL_KEY = "vibecoding"
OUT_DIR = r"F:\AIproject\myproject\game\Sworld\docs\ai_compare"


def log(*a):
    print("[rodin]", *a)
    sys.stdout.flush()


def post_json(url: str, payload: dict, key: str, timeout: int = 120):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Authorization", "Bearer " + key)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def post_multipart(url: str, fields, key: str, timeout: int = 180):
    boundary = "----SworldEvalBoundary9f3a"
    parts = []
    for name, value in fields:
        parts.append(("--" + boundary).encode())
        parts.append(('Content-Disposition: form-data; name="%s"' % name).encode())
        parts.append(b"")
        parts.append(str(value).encode("utf-8"))
    parts.append(("--" + boundary + "--").encode())
    parts.append(b"")
    body = b"\r\n".join(parts)

    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Authorization", "Bearer " + key)
    req.add_header("Content-Type", "multipart/form-data; boundary=" + boundary)
    req.add_header("Content-Length", str(len(body)))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def download(url: str, dest: str):
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=300) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            f.write(chunk)


def probe_key():
    """先确认试用 key 现在还有效（免费额度可能被用尽）"""
    try:
        d = post_json(BASE + "/status", {"subscription_key": "probe-invalid"}, TRIAL_KEY, 30)
        log("key 可用（返回了合法 JSON）")
        return True
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        log("HTTP %s: %s" % (e.code, body))
        # 401/403 = key 无效；其它状态码说明鉴权是过的
        return e.code not in (401, 403)
    except Exception as e:
        log("探测异常:", type(e).__name__, e)
        return None


def generate(prompt: str, out_name: str):
    log("提交任务:", prompt)
    job = post_multipart(BASE + "/rodin", [
        ("tier", "Sketch"),
        ("mesh_mode", "Raw"),
        ("texture_mode", "high"),
        ("prompt", prompt),
    ], TRIAL_KEY)
    log("提交返回:", json.dumps(job, ensure_ascii=False)[:500])

    if "error" in job:
        return None
    jobs = job.get("jobs") or {}
    sub_key = jobs.get("subscription_key") or job.get("subscription_key")
    uuids = jobs.get("uuids") or []
    if not sub_key:
        log("拿不到 subscription_key，中止")
        return None
    log("subscription_key:", sub_key, " uuids:", uuids)

    deadline = time.time() + 900     # 最多等 15 分钟
    last = None
    while time.time() < deadline:
        st = post_json(BASE + "/status", {"subscription_key": sub_key}, TRIAL_KEY)
        statuses = [j.get("status") for j in st.get("jobs", [])]
        if statuses != last:
            log("  状态:", statuses, " 已等 %.0fs" % (time.time() - (deadline - 900)))
            last = statuses
        if statuses and all(s == "Done" for s in statuses):
            break
        if any(s in ("Failed", "Error") for s in statuses):
            log("任务失败:", json.dumps(st, ensure_ascii=False)[:400])
            return None
        time.sleep(10)
    else:
        log("超时")
        return None

    # 取第一个成功任务的 uuid
    task_uuid = None
    for j in st.get("jobs", []):
        if j.get("status") == "Done":
            task_uuid = j.get("uuid")
            break
    if not task_uuid:
        log("没有 Done 的任务")
        return None

    log("下载 task_uuid:", task_uuid)
    dl = post_json(BASE + "/download", {"task_uuid": task_uuid}, TRIAL_KEY)
    os.makedirs(OUT_DIR, exist_ok=True)
    saved = []
    for item in dl.get("list", []):
        name = item.get("name", "")
        url = item.get("url")
        if not url:
            continue
        if name.endswith(".glb"):
            dest = os.path.join(OUT_DIR, out_name + ".glb")
            download(url, dest)
            saved.append((name, dest, os.path.getsize(dest)))
        elif name.endswith(".png") or name.endswith(".webp"):
            ext = os.path.splitext(name)[1]
            dest = os.path.join(OUT_DIR, out_name + "_preview" + ext)
            try:
                download(url, dest)
                saved.append((name, dest, os.path.getsize(dest)))
            except Exception as e:
                log("  预览图下载失败:", e)
    for n, d, s in saved:
        log("  已保存 %-28s %8d bytes  -> %s" % (n, s, os.path.basename(d)))
    return saved


if __name__ == "__main__":
    prompt = sys.argv[1] if len(sys.argv) > 1 else "a stylized cartoon tree, thick trunk, rounded green canopy, game asset"
    out = sys.argv[2] if len(sys.argv) > 2 else "rodin_tree"
    log("=== 先用无效 subscription_key 探一次鉴权 ===")
    ok = probe_key()
    log("试用 key 鉴权:", "通过" if ok else ("被拒" if ok is False else "未知"))
    if ok is False:
        log("试用 key 已失效，需要自备 key。中止。")
        sys.exit(1)
    log("=== 开始生成 ===")
    r = generate(prompt, out)
    log("=== 结束 ===", "成功" if r else "失败")
    sys.exit(0 if r else 1)
