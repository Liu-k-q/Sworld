"""把候选素材按「对比主题」暂存到 res:// 下，供 Godot 对比台渲染。

## 为什么必须落进 res://
Godot 会**跳过点开头的目录**，`.workbuddy/tmp/...` 里的模型 `load()` 不到。
所以暂存目录用 `assets/models/thirdparty/_stage/<主题>/`（非隐藏），
并写进 .gitignore —— 这只是评审用暂存区，用户拍板后才搬进正式目录。

## 为什么要加包前缀 + 序号
1. **重名**：KayKit props 有 `tent`/`target`，Quaternius 有 `Tent`，
   城市件有 `base`/`bush`。Windows 文件系统大小写不敏感，铺平到一个目录会互相覆盖。
   加前缀后 `kmed_tent` / `qtsurv_Tent` 各自独立。
2. **顺序**：对比台的 `_collect()` 按文件名排序，
   文件名前缀 `NN_` 保证渲染顺序 == 这里的编排顺序，标注才不会错位。

## 为什么 .gltf 要重写 uri
KayKit 的 gltf 引用同目录的 `X.bin` 和共享图集 `hexagons_medieval.png`。
重命名文件后必须同步改 gltf 里的 `buffers[].uri` / `images[].uri`，
否则 Godot 导入报「找不到 buffer」。

用法:
    python stage_assets.py            # 暂存全部主题
    python stage_assets.py A C        # 只暂存指定主题
"""

import io
import json
import os
import shutil
import sys

ROOT = r"F:\AIproject\myproject\game\Sworld"
TMP = os.path.join(ROOT, ".workbuddy", "tmp", "assets")
STAGE_ROOT = os.path.join(ROOT, "assets", "models", "thirdparty", "_stage")

# 各素材包的模型根目录
KK_MED = os.path.join(TMP, "gh_kaykit_medieval", "addons",
                      "kaykit_medieval_hexagon_pack", "Assets", "gltf")
KK_CITY = os.path.join(TMP, "gh_kaykit_citybits", "addons",
                       "kaykit_city_builder_bits", "Assets", "gltf")
KK_PROTO = os.path.join(TMP, "gh_kaykit_prototype", "addons",
                        "kaykit_prototype_bits", "Assets", "gltf")
QT_SURV = os.path.join(TMP, "gh_quaternius", "quaternius", "survival",
                       "Survival Pack - Sept 2020", "FBX")
QT_NAT = os.path.join(TMP, "gh_quaternius", "quaternius", "ultimatenature",
                      "Ultimate Nature Pack - Jun 2019", "FBX")
KN = os.path.join(ROOT, "assets", "models", "thirdparty", "kenney_nature")
OWN = os.path.join(ROOT, "assets", "models")


def kk_med(path, tag="kmed"):
    """KayKit 中世纪包里的一个相对路径。"""
    return (tag, os.path.join(KK_MED, path))


# ---------------------------------------------------------------- 主题编排
# (tag, 源文件路径)；tag 会写进文件名前缀，用来区分来源包。
# ⚠️ tag 里**不能带下划线** —— 文件名用 `_` 分隔，对比台靠 `split("_")` 取 tag。
SHEETS = {}

# ---- A. 建筑与建造件（M2 家园建造的核心，最决定采不采用）----
_A = []
_A.append(("own", os.path.join(OWN, "foundation_1x1.glb")))          # 现有基线
for n in ["building_castle", "building_church", "building_home_A", "building_home_B",
          "building_tavern", "building_market", "building_mine", "building_lumbermill",
          "building_watermill", "building_windmill", "building_tower_A", "building_tower_base",
          "building_well", "building_blacksmith", "building_barracks", "building_archeryrange"]:
    _A.append(("kmed", os.path.join(KK_MED, "buildings", "blue", n + "_blue.gltf")))
for n in ["wall_straight", "wall_corner_A_outside", "wall_straight_gate",
          "fence_wood_straight", "building_bridge_A", "building_scaffolding",
          "building_stage_A", "projectile_catapult"]:
    _A.append(("kmed", os.path.join(KK_MED, "buildings", "neutral", n + ".gltf")))
for n in ["building_A", "building_B", "building_C", "building_D",
          "building_E", "building_F", "building_G", "building_H"]:
    _A.append(("kcity", os.path.join(KK_CITY, n + ".gltf")))
for n in ["base", "bench", "watertower", "streetlight"]:
    _A.append(("kcity", os.path.join(KK_CITY, n + ".gltf")))
SHEETS["A_buildings"] = ("建筑与建造件", _A)

# ---- B. 生存道具 ----
_B = []
for n in ["Bonfire", "Tent", "FirstAidKit", "Backpack", "Axe", "Knife", "Shovel",
          "WaterBottle_1", "Can_Closed", "WoodLog", "Pot", "Pan", "Torch",
          "BearTrap_Open", "Radio", "PropaneTank", "Raft", "Compass_Open",
          "Matchbox", "FlareGun"]:
    _B.append(("qtsurv", os.path.join(QT_SURV, n + ".fbx")))
for n in ["Barrel_A", "Box_A", "Pallet_Large", "table_medium", "Floor",
          "Wall", "Door_A", "Primitive_Stairs", "Coin_A", "target"]:
    _B.append(("kproto", os.path.join(KK_PROTO, n + ".gltf")))
for n in ["campfire_logs", "tent_smallOpen", "log_stack",
          "pot_large", "fence_simple", "bridge_wood"]:
    _B.append(("kn", os.path.join(KN, n + ".glb")))
SHEETS["B_survival"] = ("生存道具", _B)

# ---- C. 自然植被（决定要不要替换现在用的 Kenney Nature）----
_C = []
for n in ["tree_oak_01", "tree_pine_02", "rock_01", "grass_tuft"]:
    _C.append(("own", os.path.join(OWN, n + ".glb")))
for n in ["tree_default", "tree_detailed", "tree_cone", "rock_largeA", "plant_bush"]:
    _C.append(("kn", os.path.join(KN, n + ".glb")))
for n in ["tree_single_A", "trees_A_large", "tree_single_A_cut",
          "rock_single_A", "rock_single_C", "waterlily_A", "mountain_A_grass"]:
    _C.append(("kmed", os.path.join(KK_MED, "decoration", "nature", n + ".gltf")))
for n in ["CommonTree_1", "CommonTree_Autumn_1", "BirchTree_1", "PineTree_1",
          "Willow_1", "CommonTree_Dead_1", "Bush_1", "Cactus_1", "Rock_1", "Grass",
          "TreeStump", "Rock_Moss_1"]:
    _C.append(("qtnat", os.path.join(QT_NAT, n + ".fbx")))
# 曾有一组 qtnats（Quaternius 自然包的「Godot 移植贴图版」），已撤掉：
# 那个移植版的 .fbx **内部不含任何贴图引用**，贴图挂在它自己的 .tres 材质与 .tscn
# 预制体上，单拿 FBX 一定渲染成灰白 —— 摆进对比图只会误导判断。
# 官方那套带贴图的 Stylized Nature MegaKit 只在 Google Drive 分发（本机被拦），
# GitHub 上也搜不到镜像。Quaternius 自然包就以 regnaio 的**材质色原版**为准。
SHEETS["C_nature"] = ("自然植被", _C)

TAG_LABEL = {
    "own": "自建", "kn": "Kenney", "kmed": "KayKit中世纪",
    "kcity": "KayKit城市", "kproto": "KayKit原型",
    "qtsurv": "Quaternius生存", "qtnat": "Q自然",
}


def copy_gltf(src, dst):
    """复制 .gltf 并把它引用的 .bin / 贴图一起复制过去（重写 uri 前缀）。

    dst 形如 `12_kmed_building_castle_blue.gltf`，其引用文件也要带上
    `12_kk_med_` 这段前缀，否则不同包里同名的 `hexagons_medieval.png`
    会在铺平后互相覆盖，而 gltf 里的 uri 又指向旧名 —— 两头对不上。
    """
    with io.open(src, encoding="utf-8") as f:
        doc = json.load(f)
    base = os.path.dirname(src)
    stem = os.path.basename(dst)
    head = stem.split("_", 1)[0] + "_" + stem.split("_", 2)[1] + "_"   # "12_kk_med_"
    for group in ("buffers", "images"):
        for entry in doc.get(group, []):
            uri = entry.get("uri")
            if not uri or uri.startswith("data:") or "/" in uri:
                continue
            new_uri = head + uri
            entry["uri"] = new_uri
            s = os.path.join(base, uri)
            if os.path.exists(s):
                shutil.copy2(s, os.path.join(os.path.dirname(dst), new_uri))
    with io.open(dst, "w", encoding="utf-8") as f:
        json.dump(doc, f)


def main():
    want = sys.argv[1:]
    manifest = {}
    total_ok = total_missing = 0

    for key, (title, entries) in SHEETS.items():
        if want and not any(key.startswith(w) or w == key for w in want):
            continue
        outdir = os.path.join(STAGE_ROOT, key)
        if os.path.isdir(outdir):
            shutil.rmtree(outdir)
        os.makedirs(outdir, exist_ok=True)

        rows = []
        missing = []
        for i, (tag, src) in enumerate(entries):
            if not src or not os.path.exists(src):
                missing.append((tag, src))
                continue
            ext = os.path.splitext(src)[1].lower()
            name = os.path.splitext(os.path.basename(src))[0]
            dst = os.path.join(outdir, "%02d_%s_%s%s" % (i, tag, name, ext))
            if ext == ".gltf":
                copy_gltf(src, dst)
            else:
                shutil.copy2(src, dst)
            rows.append({"i": i, "tag": tag, "pack": TAG_LABEL[tag],
                         "name": name, "file": os.path.basename(dst)})

        manifest[key] = {"title": title, "items": rows}
        print("  %-14s %-10s 暂存 %2d 个" % (key, title, len(rows)), end="")
        if missing:
            print("   ⚠ 缺 %d 个: %s" % (len(missing),
                  ", ".join(os.path.basename(m[1] or "?") for m in missing)))
            for m in missing:
                print("        缺 %s  %s" % (m[0], m[1]))
        else:
            print()
        total_ok += len(rows)
        total_missing += len(missing)

    with io.open(os.path.join(STAGE_ROOT, "stage_manifest.json"), "w",
                 encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print("\n合计暂存 %d 个，缺 %d 个 -> %s" % (total_ok, total_missing, STAGE_ROOT))


if __name__ == "__main__":
    main()
