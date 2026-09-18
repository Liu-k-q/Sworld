#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通过 GitHub Git Database API 把本地提交重建到远端。

用途：沙箱环境的 git 传输层（github.com 的 smart HTTP 端点）被出站代理
拦截，git push 静默失败（exit 0 但远端 ref 不变），而 api.github.com 放行。

原理：blob -> tree -> commit -> ref 四步，全部走 api.github.com。
远端对象与本地二进制级一致（blob / tree sha 逐一 assert 校验），
只有 commit sha 可能不同——GitHub 会规范化掉 message 末尾换行。

用法：
    python api_push.py --dry-run            # 只打印计划，不动远端
    python api_push.py                      # 执行推送
    python api_push.py --verify-only        # 只做远端 vs 本地全量比对
"""
import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

GIT = shutil.which("git") or r"D:\Git\cmd\git.exe"
REPO = "Liu-k-q/Sworld"
BRANCH = "main"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 要推送的本地提交，从旧到新
COMMITS = [
    "06ebe05e2c8d0b0d4f0ad4ec4d1a4a4b6a5f0000",  # 占位，运行时由 --commits 覆盖
]


def git(*args, binary: bool = False):
    p = subprocess.run([GIT, "-C", ROOT, *args], capture_output=True)
    if p.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (args, p.stderr.decode("utf-8", "replace")))
    return p.stdout if binary else p.stdout.decode("utf-8", errors="surrogateescape")


# 可重试的错误：GitHub 次级速率限制 + 沙箱代理的瞬时网络抖动。
# 这两类都会自行恢复，绝不能当成硬失败放弃。
RETRYABLE = (
    "secondary rate limit",    # GitHub 短时高频写保护
    "HTTP 403", "HTTP 429",
    "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504",
    "dial tcp", "connectex", "connection reset", "connection refused",
    "no such host", "i/o timeout", "EOF", "TLS handshake",
    "server closed abruptly",
)


def _is_retryable(err: str) -> bool:
    return any(p in err for p in RETRYABLE)


def gh_api(method: str, endpoint: str, payload=None, retries: int = 8):
    """调 gh api。GitHub 对短时高频写操作有「次级速率限制」，返回 403
    并提示稍候。这不是配额耗尽，退避重试即可；不能当成硬失败放弃——
    已上传的 blob 是内容寻址的，重试不会重复占用空间。"""
    inp = None
    cmd = ["gh", "api", "-X", method, endpoint]
    if payload is not None:
        cmd += ["--input", "-"]
        inp = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    delay = 8.0
    for attempt in range(retries):
        p = subprocess.run(cmd, input=inp, capture_output=True)
        out = p.stdout.decode("utf-8", errors="replace")
        if p.returncode == 0:
            return json.loads(out) if out.strip() else None
        err = p.stderr.decode("utf-8", "replace")
        if not _is_retryable(err):
            # 400/404/422 这类是请求本身有问题，重试没有意义
            raise RuntimeError("gh api %s %s failed: %s" % (method, endpoint, err))
        if attempt == retries - 1:
            raise RuntimeError("gh api %s %s 超过重试上限：%s" % (method, endpoint, err))
        print("[api]   可恢复错误，%.0f 秒后重试（第 %d/%d 次）" % (delay, attempt + 1, retries))
        time.sleep(delay)
        delay = min(delay * 1.8, 120.0)
    raise RuntimeError("unreachable")


def ls_tree(rev: str) -> dict:
    """{path: (mode, blob_sha)}"""
    out = git("ls-tree", "-r", "-z", rev)
    entries = {}
    for rec in out.split("\0"):
        if not rec:
            continue
        meta, _, path = rec.partition("\t")
        mode, _otype, sha = meta.split(" ")
        entries[path] = (mode, sha)
    return entries


def remote_tree(sha: str) -> dict:
    d = gh_api("GET", "repos/%s/git/trees/%s?recursive=1" % (REPO, sha))
    if d.get("truncated"):
        raise RuntimeError("remote tree truncated, 需要分页处理")
    return {e["path"]: (e["mode"], e["sha"]) for e in d["tree"] if e["type"] == "blob"}


AUTHOR_RE = re.compile(r"^(?P<name>.*) <(?P<email>.*)> (?P<ts>\d+) (?P<off>[+-]\d{4})$")


def _iso8601(ts: str, off: str) -> str:
    sign = -1 if off[0] == "-" else 1
    tz = timezone(sign * timedelta(hours=int(off[1:3]), minutes=int(off[3:5])))
    return datetime.fromtimestamp(int(ts), tz).isoformat()


def read_commit(sha: str) -> dict:
    raw = git("cat-file", "commit", sha, binary=True).decode("utf-8", errors="surrogateescape")
    head, _, msg = raw.partition("\n\n")
    info = {"tree": None, "parents": []}
    for line in head.split("\n"):
        key, _, val = line.partition(" ")
        if key == "tree":
            info["tree"] = val
        elif key == "parent":
            info["parents"].append(val)
        elif key in ("author", "committer"):
            m = AUTHOR_RE.match(val)
            if not m:
                raise RuntimeError("无法解析 %s 行：%s" % (key, val))
            info[key] = {
                "name": m.group("name"),
                "email": m.group("email"),
                "date": _iso8601(m.group("ts"), m.group("off")),
            }
    info["message"] = msg
    return info


def upload_blob(sha: str) -> str:
    raw = git("cat-file", "blob", sha, binary=True)
    r = gh_api("POST", "repos/%s/git/blobs" % REPO, {
        "content": base64.b64encode(raw).decode("ascii"),
        "encoding": "base64",
    })
    if r["sha"] != sha:
        raise RuntimeError("blob sha 不符：本地 %s，远端 %s" % (sha, r["sha"]))
    return sha


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--commits", default="")  # 逗号分隔，从旧到新
    ap.add_argument("--base", default="")  # 远端当前 main sha
    args = ap.parse_args()

    local_head = git("rev-parse", "HEAD").strip()
    commits = [c.strip() for c in args.commits.split(",") if c.strip()]
    if not commits:
        raise SystemExit("必须传 --commits")

    print("[api] 仓库 %s  分支 %s" % (REPO, BRANCH))
    print("[api] 本地 HEAD = %s" % local_head)
    print("[api] 待推送 %d 个提交：%s" % (len(commits), ", ".join(c[:8] for c in commits)))

    base_sha = args.base.strip() or gh_api(
        "GET", "repos/%s/git/refs/heads/%s" % (REPO, BRANCH))["object"]["sha"]
    base_tree = gh_api("GET", "repos/%s/git/commits/%s" % (REPO, base_sha))["tree"]["sha"]
    print("[api] 远端 main = %s (tree %s)" % (base_sha[:8], base_tree[:8]))

    # 1) 收集需要上传的 blob（内容未变的文件直接复用远端 blob）
    trees = {c: ls_tree(c) for c in commits}
    remote_map = remote_tree(base_tree)
    # remote_map.values() 是 (mode, sha) 元组，必须解构出 sha 才能和 all_shas 比。
    # 直接 set(remote_map.values()) 得到的是元组集合，与字符串 sha 永不相等 →
    # 增量复用完全失效，每次都会重传全部 blob（Sworld 实测 189 个全传）。
    remote_shas = {sha for (_mode, sha) in remote_map.values()}
    all_shas = {sha for c in commits for (_m, sha) in trees[c].values()}
    need: list[str] = sorted(all_shas - remote_shas)

    print("[api] 需上传 blob：%d 个（远端已有 %d 个可复用）" % (len(need), len(remote_shas)))
    if args.dry_run:
        for c in commits:
            info = read_commit(c)
            prev = remote_map if c == commits[0] else trees[commits[commits.index(c) - 1]]
            cur = trees[c]
            add = [p for p in cur if p not in prev or prev[p] != cur[p]]
            dele = [p for p in prev if p not in cur]
            print("[dry] %s  %s   +%d -%d" % (c[:8], info["message"].split("\n")[0], len(add), len(dele)))
            for p in sorted(dele)[:5]:
                print("[dry]     删除 %s" % p)
        return 0

    if args.verify_only:
        return verify(local_head)

    # 2) 并发上传 blob（带断点续传：已上传的 sha 落盘，中断后重跑直接跳过）
    done_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".uploaded.txt")
    already: set[str] = set()
    if os.path.exists(done_file):
        with open(done_file, "r", encoding="utf-8") as f:
            already = {ln.strip() for ln in f if ln.strip()}
    todo = [s for s in need if s not in already]
    print("[api] 待上传 %d 个（断点续传跳过 %d 个）" % (len(todo), len(need) - len(todo)))

    done = 0
    with open(done_file, "a", encoding="utf-8") as log:
        with ThreadPoolExecutor(max_workers=2) as ex:  # 保守并发，避免再次触发次级限速
            for sha in ex.map(upload_blob, todo):
                log.write(sha + "\n")
                done += 1
                if done % 50 == 0 or done == len(todo):
                    log.flush()
                    print("[api]   已上传 %d/%d" % (done, len(todo)))
    print("[api] blob 上传完成：%d 个" % len(todo))

    # 3) 逐个建 tree + commit
    prev_tree_sha = base_tree
    prev_commit_sha = base_sha
    prev_map = remote_map
    created = []
    for c in commits:
        info = read_commit(c)
        cur = trees[c]
        entries = []
        for path, (mode, sha) in sorted(cur.items()):
            if path not in prev_map or prev_map[path] != (mode, sha):
                entries.append({"path": path, "mode": mode, "type": "blob", "sha": sha})
        for path in sorted(set(prev_map) - set(cur)):
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": None})

        tree = gh_api("POST", "repos/%s/git/trees" % REPO,
                      {"base_tree": prev_tree_sha, "tree": entries})
        if tree["sha"] != info["tree"]:
            raise RuntimeError("tree sha 不符：本地 %s，远端 %s（内容有偏差，已中止）"
                               % (info["tree"], tree["sha"]))

        newc = gh_api("POST", "repos/%s/git/commits" % REPO, {
            "message": info["message"],
            "tree": tree["sha"],
            "parents": [prev_commit_sha],
            "author": info["author"],
            "committer": info["committer"],
        })
        created.append(newc["sha"])
        tag = "一致" if newc["sha"] == c else "不一致（GitHub 规范化了 message 末尾换行）"
        print("[api]   %s -> %s  %s  [%s]" % (
            c[:8], newc["sha"][:8], info["message"].split("\n")[0][:40], tag))

        prev_tree_sha = tree["sha"]
        prev_commit_sha = newc["sha"]
        prev_map = cur

    # 4) 快进 ref（非 force，若远端有并发改动会报错）
    gh_api("PATCH", "repos/%s/git/refs/heads/%s" % (REPO, BRANCH),
           {"sha": prev_commit_sha, "force": False})
    print("[api] ref 已更新：%s -> %s" % (BRANCH, prev_commit_sha[:8]))

    # 5) 全量校验
    return verify(local_head)


def verify(local_head: str) -> int:
    remote_sha = gh_api("GET", "repos/%s/git/refs/heads/%s" % (REPO, BRANCH))["object"]["sha"]
    remote = remote_tree(remote_sha)
    local = ls_tree(local_head)
    only_local = sorted(set(local) - set(remote))
    only_remote = sorted(set(remote) - set(local))
    diff = sorted(p for p in set(local) & set(remote) if local[p][1] != remote[p][1])
    print("[verify] 远端 %s：本地 %d 个文件，远端 %d 个文件" % (remote_sha[:8], len(local), len(remote)))
    if only_local or only_remote or diff:
        print("[verify] 差异：远端缺 %d，远端多 %d，内容不同 %d" % (len(only_local), len(only_remote), len(diff)))
        for p in (only_local + only_remote + diff)[:20]:
            print("[verify]   %s" % p)
        return 1
    print("[verify] 全量比对通过：0 差异")
    print("[verify] 远端 HEAD = %s（本地 %s）" % (remote_sha, local_head[:8]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
