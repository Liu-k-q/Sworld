#!/usr/bin/env python3
"""美术参考图抓取：从 Steam 官方商店 API 取候选游戏的截图清单。

为什么走 Steam：
  1. 官方商店截图 = 官方发布的宣传素材，用于风格研究/内部参考是常规做法
  2. 画质稳定、无水印、无第三方站点劫持
  3. 有公开 JSON API，不需要爬 HTML

用法：
  python ref_shot_fetch.py meta            # 只抓元数据，输出清单（快）
  python ref_shot_fetch.py download        # 按 manifest.json 下载截图
"""
import io
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
CTX = ssl.create_default_context()

ROOT = r"F:\AIproject\myproject\game\Sworld"
OUT = os.path.join(ROOT, ".workbuddy", "reference")
SHOTS = os.path.join(OUT, "shots")
MANIFEST = os.path.join(OUT, "manifest.json")

# 搜索会误匹配的词，直接钉死 appid。
# 实测踩到的：Outpath 匹到「First Journey」、Islets 匹到「Islets Defense」、
# Eastshade 匹到原声带、Moonlighter 匹到 2 代、Tunic 匹到原声带。
EXACT = {
    "Outpath": 2237970,
    "Islets": 1669420,
    "Eastshade": 715560,
    "Moonlighter": 606150,
}

# (搜索词, 归组, 为什么值得看)
CANDIDATES = [
    # ---- A 组：直接同类同视角（45 度俯视 3D 生存建造），最该模仿 ----
    ("Valheim", "A", "低多边形风格化生存建造的教科书。强对比、低饱和、剪影清晰"),
    ("Len's Island", "A", "等距俯视 3D 生存建造，视角与玩法几乎一比一对应"),
    ("Dysmantle", "A", "45 度俯视 3D 末日生存，风格化取向明确"),
    ("Outpath", "A", "低多边形 cozy 建造，画面干净克制"),
    ("Dinkum", "A", "明快饱和的澳式 cozy 生存建造"),
    ("My Time at Sandrock", "A", "风格化 3D 生活模拟，材质与配色成熟"),
    ("Aloft", "A", "低多边形浮岛生存建造，天空氛围强"),
    ("Towers of Aghasba", "A", "风格化 3D 建造，地形与植被处理有参考价值"),
    ("Wildmender", "A", "低多边形生存建造，环境色阶干净"),
    ("Lightyear Frontier", "A", "低多边形 3D 建造，色调统一度高"),
    ("ASKA", "A", "维京生存建造，写实偏风格化的打光"),
    ("Bellwright", "A", "中世纪生存建造，村落与地形层次"),
    ("Smalland", "A", "微观尺度生存建造，比例与景深有趣"),
    ("Grounded 2", "A", "风格化 3D 生存，材质与光照成熟"),
    ("Raft", "A", "明亮风格化生存建造，水面与天空处理"),
    ("The Planet Crafter", "A", "生存建造，环境色随进度演变"),
    ("Necesse", "A", "俯视建造生存，2D 但构图与配色可参考"),
    ("Core Keeper", "A", "俯视建造生存，光照氛围出色"),
    ("Astroneer", "A", "极简风格化 3D，形体与配色高度统一"),
    # ---- B 组：剪影/色阶方法论（学方法，视角不必相同）----
    ("Sable", "B", "无贴图平面色块 + 强剪影，形体语言最纯粹"),
    ("Tunic", "B", "等距视角，色彩分层极干净"),
    ("Death's Door", "B", "等距视角，明暗对比与色阶控制"),
    ("Monument Valley", "B", "几何纯粹度与配色克制"),
    ("Townscaper", "B", "程序化建筑的色彩逻辑，直接对口网格建造"),
    ("Dorfromantik", "B", "低多边形地块拼接，色彩柔和统一"),
    ("Islets", "B", "手绘风格化，色彩层次丰富"),
    ("Cult of the Lamb", "B", "高对比平面风格化，辨识度极强"),
    ("Eastshade", "B", "手绘感 3D 世界，氛围营造"),
    ("GRIS", "B", "色彩渐变与氛围表达的上限"),
    ("Moonlighter", "B", "俯视视角，房间与道具的清晰度"),
    ("Hades II", "B", "等距视角，高对比风格化与打光"),
    # ---- C 组：3D 风格化植被/地形专项 ----
    ("Yonder The Cloud Catcher Chronicles", "C", "低多边形植被与地形，色彩明亮"),
    ("Grow Song of the Evertree", "C", "低多边形植被塑形，树形处理"),
    ("Coral Island", "C", "风格化植被与作物，色彩饱和"),
    ("Kynseed", "C", "手绘低多边形，纹理与植被"),
]


def get_json(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:
            if i == tries - 1:
                print("      ! %s %s" % (type(e).__name__, str(e)[:80]))
                return None
            time.sleep(1.5 * (i + 1))


def resolve(term):
    """搜索词 -> appid。有 EXACT 覆盖时直接用 appid，避开搜索误匹配。"""
    if term in EXACT:
        appid = EXACT[term]
        d = details(appid)
        return appid, (d.get("name") if d else None)
    url = ("https://store.steampowered.com/api/storesearch/?term=%s&cc=us&l=en"
           % urllib.parse.quote(term))
    d = get_json(url)
    if not d or not d.get("items"):
        return None, None
    it = d["items"][0]
    return it["id"], it["name"]


def details(appid):
    url = ("https://store.steampowered.com/api/appdetails?appids=%d&cc=us&l=en"
           % appid)
    d = get_json(url)
    if not d:
        return None
    node = d.get(str(appid)) or {}
    return node.get("data") if node.get("success") else None


def cmd_meta():
    os.makedirs(OUT, exist_ok=True)
    manifest = []
    print("%-38s %-34s %-9s %s" % ("搜索词", "匹到的游戏", "appid", "截图数"))
    print("-" * 96)
    for term, group, why in CANDIDATES:
        appid, matched = resolve(term)
        if not appid:
            print("%-38s %s" % (term[:37], "  ! 未解析到"))
            continue
        time.sleep(0.35)
        data = details(appid)
        if not data:
            print("%-38s %-34s %-9s %s" % (term[:37], str(matched)[:33], appid, "  ! 无详情"))
            continue
        shots = data.get("screenshots") or []
        print("%-38s %-34s %-9s %d" % (term[:37], str(data.get("name"))[:33], appid, len(shots)))
        manifest.append({
            "term": term,
            "group": group,
            "why": why,
            "appid": appid,
            "name": data.get("name"),
            "released": (data.get("release_date") or {}).get("date"),
            "genres": [g.get("description") for g in (data.get("genres") or [])],
            "header": data.get("header_image"),
            "capsule": data.get("capsule_image"),
            "short": (data.get("short_description") or "")[:220],
            "screenshots": [s.get("path_full") for s in shots][:8],
        })
        time.sleep(0.35)

    with io.open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print()
    print("已写入", MANIFEST, "共", len(manifest), "个条目")
    total = sum(len(m["screenshots"]) for m in manifest)
    print("可用截图总数:", total)


def cmd_download():
    with io.open(MANIFEST, encoding="utf-8") as f:
        manifest = json.load(f)
    os.makedirs(SHOTS, exist_ok=True)
    got = 0
    for m in manifest:
        slug = m["term"].lower().replace(" ", "_").replace("'", "").replace(":", "")
        d = os.path.join(SHOTS, slug)
        os.makedirs(d, exist_ok=True)
        for i, url in enumerate(m["screenshots"][:3]):
            dest = os.path.join(d, "%02d.jpg" % (i + 1))
            if os.path.exists(dest) and os.path.getsize(dest) > 20000:
                got += 1
                continue
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
                    blob = r.read()
                if len(blob) < 20000:
                    print("  ! 过小", slug, i + 1, len(blob))
                    continue
                with open(dest, "wb") as f:
                    f.write(blob)
                got += 1
            except Exception as e:
                print("  ! %s #%d %s %s" % (slug, i + 1, type(e).__name__, str(e)[:70]))
            time.sleep(0.2)
        print("  %-32s %d 张" % (slug, len(os.listdir(d))))
    print()
    print("共下载/命中", got, "张 ->", SHOTS)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "meta"
    if cmd == "meta":
        cmd_meta()
    elif cmd == "download":
        cmd_download()
    else:
        print("用法: ref_shot_fetch.py [meta|download]")
