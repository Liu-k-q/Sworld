"""Sworld 低多边形风格化资产生成器（Blender 4.5 / bpy）

方法论依据：
- `3d-modeling-professional` skill：剪影优先于细节、大→中→小分层、只在形体变化处加几何
- 公开的风格化树木制作经验（见下方各条注释中标注的来源）

风格规则（改之前先读 —— 这些是「低多边形」能看的关键，不是随手建的方块）：

1. 面数预算：小道具 **200~800 三角面**。低于下限显得粗陋，高于上限就不像低多边形。
2. 全流程 **flat shading**，绝不开 auto-smooth。
3. 只用**低细分**基元。Blender icosphere subdivisions：1=20面 / 2=80面 / 3=320面，低多边形用 **2**。
4. **有机感靠相干波瓣，不靠随机噪声**。「方位角 × 低频正弦」做出连成片的起伏；
   逐顶点随机扰动只会得到「烂掉的球」。
5. **绝不沿垂直方向堆球**。垂直堆叠必然读成雪人。茂密感靠**横向错开**。
6. **树冠必须有明暗分离**（三色调：暗/中/亮）。一片纯绿会让树冠读成一堆绿色石块 ——
   这是「看起来不像树」的头号原因。暗压底部、亮浮顶部。
7. **树干要略微弯折偏离轴线**。笔直的树干读起来是「机器做的」，不是长出来的。
8. **树冠是「一圈波瓣 + 中心填充」**，不是一个大球：波瓣排成一圈并抖动角度，
   中心填充把波瓣之间的缝补上，让树冠读成**一整团**而不是几个分开的球。
9. **分支尖端要探出树冠轮廓**。很小，但决定了它读起来是「椭圆」还是「树」。
10. 全局配色控制在 6~8 色（同一色相的三档明度也算一套），跨资产复用统一调色板。
11. **原点约定**：道具原点在**地面中心**；建筑件原点在**占地中心且底面贴地**，
    正好对上 1 米网格（与 grid_ground.gdshader 的 cell_size 一致）。
12. 真实世界尺度，单位米。角色 1.8 米 → 树 4~7 米、石头 0.5~1.5 米、地基块 1×1×0.2 米。

⚠️ Blender 的 Base Color 是**线性空间**。调色板里写的是 sRGB 数值，必须经 srgb_to_linear()
转换后再写入 —— 直接写会让显示亮度虚高约 1.5 档，整套资产发灰发淡。

用法：
    blender.exe --background --python make_lowpoly_assets.py -- <输出目录>
"""

import math
import os
import random
import sys

import bpy
from mathutils import Vector

# ---------------------------------------------------------------- 调色板
# sRGB 数值（拾色器里看到的那种）。写入 Blender 前必须转线性。
# 叶子的三档明度是「三色调分离」用的：同一色相、明度拉开。
# 注意三档要拉得够开 —— 微妙差别在这个尺度下根本看不见。
PALETTE = {
    # ================= 来自 Kenney Nature Kit（CC0）=================
    # 2026-09-19 决定**全面采用 Kenney 素材，项目配色以 Kenney 为准**，
    # 于是把它整套配色收进来，供我们自己的脚本（地形 / 杂物 / 将来的建筑件）参照。
    # 值直接从包内 329 个 .glb 的 baseColorFactor 枚举而来，
    # 完整表见 assets/models/thirdparty/kenney_nature/PALETTE_kenney_nature.md。
    #
    # ⚠️ 注意 Kenney 的配色**明度普遍偏高**（0.67~1.00），而我们旧的一套在 0.16~0.41。
    #   换成 Kenney 色之后**光照必须重新配平**，否则整体过曝 —— 这是实测踩过的。
    "k_grass": (0.173, 0.847, 0.722),      # #2CD8B8  H 169° S 0.80 V 0.85  ← 用得最多(129)
    "k_leafs_dark": (0.169, 0.651, 0.667), # #2BA6AA  H 182° S 0.75 V 0.67
    "k_leafs_green": (0.161, 0.788, 0.671),# #29C9AB  H 169° S 0.80 V 0.79
    "k_leafs_fall": (1.000, 0.573, 0.255), # #FF9241  H  26° S 0.75 V 1.00  秋色
    "k_dirt": (0.886, 0.514, 0.341),       # #E28357  H  19° S 0.62 V 0.89
    "k_dirt_dark": (0.710, 0.408, 0.271),  # #B56845  H  19° S 0.62 V 0.71
    "k_wood_bark": (0.886, 0.514, 0.341),  # #E28357  与 k_dirt 同值
    "k_wood_bark_dark": (0.800, 0.463, 0.369),  # #CC765E
    "k_wood": (1.000, 0.557, 0.384),       # #FF8E62  H  17° S 0.62 V 1.00
    "k_wood_dark": (0.769, 0.427, 0.294),  # #C46D4B
    "k_wood_inner": (0.961, 0.843, 0.733), # #F5D7BB  木头断面
    "k_wood_birch": (1.000, 0.949, 0.871), # #FFF2DE
    "k_stone": (0.722, 0.886, 0.910),      # #B8E2E8  H 188° S 0.21 V 0.91
    "k_stone_dark": (0.604, 0.710, 0.729), # #9AB5BA
    "k_water": (0.690, 0.957, 1.000),      # #B0F4FF
    "k_corn": (0.961, 0.737, 0.392),       # #F5BC64
    # ---- 强调色。**旧调色板里一个都没有**，是这次新加的 ----
    "k_red": (0.878, 0.290, 0.314),        # #E04A50  花 / 帐篷
    "k_red_dark": (0.757, 0.212, 0.231),   # #C1363B
    "k_purple": (0.624, 0.537, 1.000),     # #9F89FF
    "k_yellow": (0.996, 0.694, 0.278),     # #FEB147
    "k_tan": (1.000, 0.682, 0.435),        # #FFAE6F

    # ================= 旧的一套（程序化资产生成用）=================
    # 2026-09-19 起项目配色以 Kenney 为准，这一套**只服务于仍在用的程序化资产**
    # （地基块等）。等 KayKit 的建筑件到位后大概率会一起退役。
    # 目标曾是：各色 HSL 饱和度落在 0.45~0.55（参考整图 0.51），明度整体比旧版低一档。
    "bark": (0.36, 0.23, 0.12),          # S 0.46  L 0.24
    "bark_dark": (0.24, 0.14, 0.07),     # S 0.55  L 0.16
    "leaf_dark": (0.09, 0.22, 0.07),     # S 0.52  L 0.15
    "leaf_mid": (0.17, 0.40, 0.11),      # S 0.57  L 0.26
    "leaf_light": (0.34, 0.62, 0.18),    # S 0.55  L 0.40
    "needle_dark": (0.07, 0.20, 0.13),   # S 0.48  L 0.14
    "needle_mid": (0.12, 0.32, 0.19),    # S 0.46  L 0.22
    "needle_light": (0.18, 0.54, 0.20),  # S 0.50  L 0.36
    # 石头故意留成低饱和：全场都需要一个"无色"元素做对比，全饱和反而会腻
    "rock": (0.38, 0.40, 0.44),          # S 0.07  L 0.41
    "wood_plank": (0.56, 0.37, 0.19),    # S 0.49  L 0.38
    # 地基板的板缝。用**冷灰石色**而不是深木色：整场都是暖土 + 绿树，
    # 需要一块冷色才不腻（参考游戏正是用石材基座做冷暖对比）。
    "wood_edge": (0.30, 0.32, 0.36),     # S 0.09  L 0.33

    # 地表杂物。草叶比地面的草色更亮一档 —— 否则撒在地上完全看不见。
    "grass_dark": (0.15, 0.30, 0.08),    # S 0.53  L 0.19
    "grass_light": (0.30, 0.56, 0.14),   # S 0.66  L 0.35
    "pebble": (0.36, 0.38, 0.42),        # S 0.09  L 0.39
}


def srgb_to_linear(c: float) -> float:
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def srgb3(rgb):
    return (srgb_to_linear(rgb[0]), srgb_to_linear(rgb[1]), srgb_to_linear(rgb[2]))


# ---------------------------------------------------------------- 工具
def log(*a):
    print("[assets]", *a)
    sys.stdout.flush()


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_material(name: str, rgb, roughness: float = 0.88):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    # ⚠️ 必须按 **type** 找节点，不能按名字 —— 节点名随 Blender UI 语言变化，
    # 中文界面下 nodes.get("Principled BSDF") 直接返回 None
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = mat.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
        out = next((n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out is None:
            out = mat.node_tree.nodes.new("ShaderNodeOutputMaterial")
        mat.node_tree.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    lin = srgb3(rgb)
    bsdf.inputs["Base Color"].default_value = (lin[0], lin[1], lin[2], 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if "Metallic" in bsdf.inputs:
        bsdf.inputs["Metallic"].default_value = 0.0
    return mat


def assign(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def flat_shade(obj):
    for poly in obj.data.polygons:
        poly.use_smooth = False


def apply_scale(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)


def tri_count(obj) -> int:
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def join(objs, name: str):
    objs = [o for o in objs if o is not None]
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.active_object
    joined.name = name
    # join 会保留 active 物体的变换。若它带了旋转，后面按「局部 z」做的贴地校正
    # 就会沿错方向平移 —— 实测草叶底面留在 -0.004（叶片带外倾角）。
    # 统一 apply 掉，让局部坐标轴 == 世界坐标轴，后续所有基于 z 的处理才成立。
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return joined


def bounds(obj):
    bpy.context.view_layer.update()
    cs = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [c.x for c in cs]
    ys = [c.y for c in cs]
    zs = [c.z for c in cs]
    return (min(xs), max(xs)), (min(ys), max(ys)), (min(zs), max(zs))


def ground_align(obj):
    """把网格整体沿 Z 平移，使最低点正好落在 z=0。

    为什么需要它：树干加了弯折之后，根部端面跟着倾斜，一部分顶点会扎到 z<0；
    树枝/树冠的探尖也可能伸出更低。靠「建模时注意别低于 0」是守不住的 ——
    让代码在导出前统一校正，约定才是真的被强制执行（实测未校正时底面到 -0.091）。
    原点保持在地面中心不变，只是网格整体上移。
    """
    bpy.context.view_layer.update()
    cs = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    zmin = min(c.z for c in cs)
    if abs(zmin) < 1e-6:
        return 0.0
    me = obj.data
    for v in me.vertices:
        v.co.z -= zmin
    me.update()
    return -zmin


def export_glb(obj, out_path: str):
    ground_align(obj)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=out_path, export_format="GLB", use_selection=True, export_apply=True)
    (bx, by, bz) = bounds(obj)
    log("导出 %-20s %4d 面  %.2f x %.2f x %.2f m  底面 z=%.3f"
        % (os.path.basename(out_path), tri_count(obj),
           bx[1] - bx[0], by[1] - by[0], bz[1] - bz[0], bz[0]))


def tapered_between(name, p0: Vector, p1: Vector, r0: float, r1: float, sides: int, mat):
    """两点之间的锥台。枝干用锥台而不是等粗圆柱 —— 有收放的剪影才像枝干。"""
    d = p1 - p0
    length = d.length
    if length < 1e-5:
        return None
    bpy.ops.mesh.primitive_cone_add(vertices=sides, radius1=r0, radius2=r1,
                                    depth=length, location=(0.0, 0.0, 0.0))
    obj = bpy.context.active_object
    obj.name = name
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector((0.0, 0.0, 1.0)).rotation_difference(d.normalized())
    obj.location = (p0 + p1) * 0.5
    assign(obj, mat)
    flat_shade(obj)
    return obj


# ---------------------------------------------------------------- 树冠
def deform_crown(obj, seed: int, flatten: float = 0.86, squeeze_lower: float = 0.72):
    """把 UV 球揉成树冠。三个要点，缺一个都会退回「堆球感」：

    1. **径向剖面**：底部收、约 1/3 高处最宽、顶部收
    2. **角向相干波瓣**：方位角 × 低频正弦。逐顶点随机噪声只会得到「烂掉的球」
    3. **垂直压缩下半部**：把冠的质量往上推，形成树冠而不是圆球
       （来源：markshtat「Every Spruce is Sacred」里对树冠形状的处理）
    """
    me = obj.data
    rng = random.Random(seed)
    k = rng.choice([3, 4, 5])
    amp = rng.uniform(0.10, 0.16)
    phase = rng.uniform(0.0, math.tau)
    pw = rng.uniform(0.50, 0.72)

    zs = [v.co.z for v in me.vertices]
    zmin, zmax = min(zs), max(zs)
    span = max(1e-6, zmax - zmin)

    for v in me.vertices:
        t = (v.co.z - zmin) / span
        profile = 0.26 + 0.74 * math.sin(math.pi * (t ** pw))
        theta = math.atan2(v.co.y, v.co.x)
        lobe = 1.0 + amp * math.sin(k * theta + phase)
        s = profile * lobe
        v.co.x *= s
        v.co.y *= s
        v.co.z *= flatten
        if v.co.z < 0.0:
            v.co.z *= squeeze_lower      # 下半部压扁 → 质量上移
    me.update()


def puff(radius: float, seed: int, segments: int = 8, rings: int = 3,
         flatten: float = 0.86):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings,
                                         radius=radius, location=(0.0, 0.0, 0.0))
    obj = bpy.context.active_object
    deform_crown(obj, seed, flatten=flatten)
    return obj


# ---------------------------------------------------------------- 资产
def make_tree_broadleaf(name: str, height: float = 5.6, seed: int = 1):
    """阔叶树。原点在地面中心。

    树冠结构 = **一圈波瓣 + 中心填充**（不是一个大球，也不是垂直堆叠的球）：
    - 5 个波瓣排成一圈，角度抖动，各占冠半径的约 62%
    - 1 个中心填充，把波瓣之间的缝补上，让树冠读成**一整团**
    - 波瓣按高度分三档材质：底部暗、中部中、顶部亮 → 明暗分离
    """
    rng = random.Random(seed)
    objs = []
    bark = make_material("Bark", PALETTE["bark"], 0.9)
    bark_dark = make_material("BarkDark", PALETTE["bark_dark"], 0.9)
    mats = [
        make_material("LeafDark", PALETTE["leaf_dark"], 0.95),
        make_material("LeafMid", PALETTE["leaf_mid"], 0.95),
        make_material("LeafLight", PALETTE["leaf_light"], 0.95),
    ]

    trunk_r = height * 0.048
    trunk_top = height * 0.50

    # 树干分两段，中间**轻微偏移** —— 笔直的树干读起来是机器做的，不是长出来的
    lean = Vector((rng.uniform(-0.10, 0.10) * trunk_r * 2.2,
                   rng.uniform(-0.10, 0.10) * trunk_r * 2.2, 0.0))
    mid = Vector((lean.x, lean.y, trunk_top * 0.55))
    top = Vector((lean.x * 1.6, lean.y * 1.6, trunk_top))
    objs.append(tapered_between(name + "_trunk_a", Vector((0, 0, 0)), mid,
                                trunk_r * 1.45, trunk_r * 0.95, 6, bark_dark))
    objs.append(tapered_between(name + "_trunk_b", mid, top,
                                trunk_r * 0.95, trunk_r * 0.55, 6, bark))

    crown_r = height * 0.30
    main_z = height - crown_r * 0.78
    center = Vector((top.x, top.y, main_z))

    # --- 一圈波瓣：5 个，角度抖动，避免排得像钟面 ---
    lobe_n = 5
    base_ang = rng.uniform(0.0, math.tau)
    tips = []
    for i in range(lobe_n):
        ang = base_ang + math.tau * i / lobe_n + rng.uniform(-0.28, 0.28)
        r = crown_r * rng.uniform(0.52, 0.64)
        # 各波瓣高度略有起伏，但**都在同一层附近** —— 这是横向错开而非垂直堆叠
        dz = crown_r * rng.uniform(0.04, 0.26)
        p = puff(r, seed * 31 + i)
        p.name = "%s_lobe_%d" % (name, i)
        # 每瓣自身也压扁一点，叠在一起才像一顶冠
        p.scale = (1.0, 1.0, rng.uniform(0.72, 0.90))
        apply_scale(p)
        p.location = center + Vector((math.cos(ang) * crown_r * 0.62,
                                      math.sin(ang) * crown_r * 0.62, dz))
        # 三色调分离：位置越低的波瓣越暗
        idx = 0 if dz < crown_r * 0.13 else 1
        assign(p, mats[idx])
        flat_shade(p)
        objs.append(p)
        tips.append((ang, p.location))

    # --- 中心填充：补上波瓣之间的缝，让树冠读成一整团 ---
    fill = puff(crown_r * 0.72, seed * 7 + 1, segments=9, rings=4)
    fill.name = name + "_fill"
    fill.scale = (1.0, 1.0, 0.82)
    apply_scale(fill)
    fill.location = center + Vector((0.0, 0.0, crown_r * 0.20))
    assign(fill, mats[2])          # 顶部的填充用最亮那档
    flat_shade(fill)
    objs.append(fill)

    # --- 主枝：从树干上部斜插进树冠。没有它，冠看着像悬空的球 ---
    branch_top = Vector((top.x, top.y, trunk_top * 0.82))
    for i in range(4):
        ang = base_ang + math.tau * i / 4.0 + rng.uniform(-0.30, 0.30)
        reach = crown_r * rng.uniform(0.55, 0.75)
        tip = Vector((center.x + math.cos(ang) * reach,
                      center.y + math.sin(ang) * reach,
                      main_z - crown_r * rng.uniform(0.05, 0.22)))
        objs.append(tapered_between("%s_branch_%d" % (name, i), branch_top, tip,
                                    trunk_r * 0.50, trunk_r * 0.20, 5, bark))

    # --- 分支尖端探出树冠轮廓。很小，但决定了它读起来是「椭圆」还是「树」 ---
    for i in range(3):
        ang, loc = tips[rng.randrange(len(tips))]
        ang += rng.uniform(-0.25, 0.25)
        p0 = Vector((loc.x * 0.55, loc.y * 0.55, loc.z - crown_r * 0.10))
        p1 = Vector((math.cos(ang) * crown_r * 1.02,
                     math.sin(ang) * crown_r * 1.02,
                     loc.z + crown_r * rng.uniform(0.05, 0.20)))
        objs.append(tapered_between("%s_tip_%d" % (name, i), p0, p1,
                                    trunk_r * 0.34, trunk_r * 0.10, 4, bark_dark))

    return join(objs, name)


def make_tree_pine(name: str, height: float = 6.4, seed: int = 5):
    """针叶树。这里**堆锥是对的** —— 锥有方向性所以读作冷杉，和堆球是两回事。
    每层半径递减、垂直重叠约 35%，**并且自下而上逐层变亮**（三色调分离）。
    原点在地面中心。"""
    rng = random.Random(seed)
    objs = []
    bark = make_material("Bark", PALETTE["bark"], 0.9)
    mats = [
        make_material("NeedleDark", PALETTE["needle_dark"], 0.95),
        make_material("NeedleMid", PALETTE["needle_mid"], 0.95),
        make_material("NeedleLight", PALETTE["needle_light"], 0.95),
    ]

    trunk_r = height * 0.036
    objs.append(tapered_between(name + "_trunk", Vector((0, 0, 0)),
                                Vector((0, 0, height * 0.95)),
                                trunk_r * 1.35, trunk_r * 0.14, 6, bark))

    tiers = 6
    bottom_z = height * 0.18
    top_z = height * 0.95
    tier_h = (top_z - bottom_z) / tiers * 1.55      # 1.55 倍 -> 相邻层约 35% 重叠
    for i in range(tiers):
        t = i / (tiers - 1)
        r = height * (0.255 - 0.185 * t)
        z = bottom_z + (top_z - bottom_z) * t
        bpy.ops.mesh.primitive_cone_add(
            vertices=10, radius1=r, radius2=r * 0.14, depth=tier_h,
            location=(rng.uniform(-0.015, 0.015), rng.uniform(-0.015, 0.015), z))
        tier = bpy.context.active_object
        tier.name = "%s_tier_%d" % (name, i)
        # 每层转个角度，避免棱线对齐成一根直线
        tier.rotation_euler = (0.0, 0.0, math.radians(rng.uniform(0, 36)))
        # 逐层变亮：底部暗、顶部亮
        assign(tier, mats[0] if t < 0.34 else (mats[1] if t < 0.67 else mats[2]))
        flat_shade(tier)
        objs.append(tier)

    return join(objs, name)


def rng_uniform(seed: int, lo: float = 0.8, hi: float = 1.15) -> float:
    return random.Random(seed).uniform(lo, hi)


def make_rock(name: str, size: float = 1.2, seed: int = 7):
    """低多边形石头。原点在地面中心。

    两个坑：
    1. 球体必须建在**局部原点**再削底。`v.co` 是局部坐标，若把球体建在 z=size*0.36
       再削「局部下半球」，世界坐标里整个球会悬在半空
    2. 削底只削约 1/3。从球心平切会得到一块「烧饼」（1.35 米宽只有 0.4 米高）
    """
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=size * 0.5,
                                          location=(0.0, 0.0, 0.0))
    rock = bpy.context.active_object
    rock.name = name
    rock.scale = (1.0, rng_uniform(seed), rng_uniform(seed + 1) * 0.85)
    apply_scale(rock)

    me = rock.data
    rng = random.Random(seed)
    k = rng.choice([2, 3])
    phase = rng.uniform(0.0, math.tau)
    for v in me.vertices:
        d = v.co.normalized()
        if d.length < 1e-6:
            continue
        theta = math.atan2(d.y, d.x)
        lobe = 0.17 * math.sin(k * theta + phase)
        v.co *= 1.0 + lobe + rng.uniform(-0.040, 0.040)

    cut_z = -size * 0.5 * 0.35
    for v in me.vertices:
        if v.co.z < cut_z:
            v.co.z = cut_z
        v.co.z -= cut_z
    me.update()

    assign(rock, make_material("Rock", PALETTE["rock"], 0.92))
    flat_shade(rock)
    return rock


def make_foundation(name: str = "foundation_1x1"):
    """1×1 米木质地基块。原点在占地中心，底面 z=0 —— 正好对上 1 米网格。

    建筑件必须**精确** 1.0×1.0，否则铺多块会累积缝隙。

    ⚠️ 版式必须与**世界网格**对齐，不能每块地基各用一套随机布局。
    上一版是「9 个小方块 + 四周边框」：每铺一块就多出一圈灰色边框，
    于是地板上每隔 1 米出现一道明显的分割痕，看起来像一块块独立的砖。
    用户反馈「有明显的缝隙」指的其实就是那圈边框。

    现在：
      - 底板整块 1.00×1.00，边缘齐平 —— 相邻两块直接贴合，中间没有缝
      - 上面铺**通长的整条木板**，板宽 0.25
      - 0.25 能整除 1.0，所以板缝正好落在格子边界上，
        相邻两块各出一半、拼起来是一条完整均匀的缝 —— 跨地基完全连续
      - 板缝露出下面的冷灰底板，形成细而连续的白色勾缝（冷暖对比还在，
        但它不再是「围边」）
    """
    base_h = 0.158          # 底板厚
    plank_h = 0.032         # 木板凸出底板的高度，合计 0.19
    board_w = 0.25          # 板宽（沿 z）。**必须能整除 1.0**
    # 板缝宽。第一版 0.03 在 1080p 下不到 2 像素，等于看不见 ——
    # 台面因此还是一块平板。加宽到 0.05（约 3.5 像素）缝才读得出来。
    gap = 0.05

    plank_mat = make_material("WoodPlank", PALETTE["wood_plank"], 0.9)
    base_mat = make_material("FoundationBase", PALETTE["wood_edge"], 0.92)

    objs = []
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, base_h * 0.5))
    base = bpy.context.active_object
    base.name = name + "_base"
    base.scale = (1.0, 1.0, base_h)
    apply_scale(base)
    assign(base, base_mat)
    flat_shade(base)
    objs.append(base)

    n = int(round(1.0 / board_w))
    for k in range(n):
        z0 = -0.5 + board_w * k + gap * 0.5
        z1 = -0.5 + board_w * (k + 1) - gap * 0.5
        bpy.ops.mesh.primitive_cube_add(
            size=1.0, location=(0.0, (z0 + z1) * 0.5, base_h + plank_h * 0.5))
        plank = bpy.context.active_object
        plank.name = "%s_board_%d" % (name, k)
        plank.scale = (1.0, z1 - z0, plank_h)
        apply_scale(plank)
        assign(plank, plank_mat)
        flat_shade(plank)
        objs.append(plank)

    return join(objs, name)


def make_grass_tuft(name: str = "grass_tuft", seed: int = 5, blades: int = 6):
    """一小丛草。原点在根部中心，底面 z=0（由 ground_align 兜底）。

    为什么叶片用「三边锥台」而不是平面四边形：
      1. 平面片从背面看会被背面剔除，45 度俯视绕着走会时有时无
      2. 薄楔形在俯视下的剪影更实，也和低多边形的整体语言一致
    叶片一律向外倾斜 —— 全部竖直会像一撮刷子。
    """
    rng = random.Random(seed)
    objs = []
    mat_dark = make_material("GrassDark", PALETTE["grass_dark"], 0.95)
    mat_light = make_material("GrassLight", PALETTE["grass_light"], 0.95)

    for i in range(blades):
        a = math.tau * i / blades + rng.uniform(-0.35, 0.35)   # 方位角
        r0 = rng.uniform(0.01, 0.06)                           # 根部离中心的距离
        h = rng.uniform(0.14, 0.28)                            # 叶长
        tilt = rng.uniform(0.15, 0.45)                         # 外倾角（弧度）
        rad = rng.uniform(0.014, 0.026)

        bpy.ops.mesh.primitive_cone_add(
            vertices=3, radius1=rad, radius2=rad * 0.12, depth=h,
            location=(0.0, 0.0, 0.0))
        blade = bpy.context.active_object
        blade.name = "%s_b%d" % (name, i)
        # 绕「垂直于方位角」的水平轴旋转 tilt，叶子就朝 a 方向倒
        blade.rotation_mode = "AXIS_ANGLE"
        blade.rotation_axis_angle = (tilt, -math.sin(a), math.cos(a), 0.0)

        # 旋转后叶轴方向；把根部放回 (r0*cos a, r0*sin a, 0)
        ax = math.cos(a) * math.sin(tilt)
        ay = math.sin(a) * math.sin(tilt)
        az = math.cos(tilt)
        blade.location = (r0 * math.cos(a) + ax * h * 0.5,
                          r0 * math.sin(a) + ay * h * 0.5,
                          az * h * 0.5)
        assign(blade, mat_light if i % 2 == 0 else mat_dark)
        flat_shade(blade)
        objs.append(blade)

    return join(objs, name)


def make_pebble(name: str = "pebble_01", size: float = 0.26, seed: int = 41):
    """地面小石子。用来打破平坦地面的均匀感 —— 单靠材质做不到。

    扰动沿用石头那套「相干波瓣」而不是逐顶点随机：随机扰动得到的是
    「一颗碎掉的球」，而低频波瓣得到的是「一块整体不规则的石头」。
    """
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=size * 0.5,
                                          location=(0.0, 0.0, 0.0))
    p = bpy.context.active_object
    p.name = name
    # 压扁 + 拉长，让它不像球
    p.scale = (rng_uniform(seed, 1.05, 1.40), rng_uniform(seed + 1, 0.75, 1.05), 1.0)
    apply_scale(p)

    me = p.data
    rng = random.Random(seed)
    k = rng.choice([2, 3])
    phase = rng.uniform(0.0, math.tau)
    for v in me.vertices:
        d = v.co.normalized()
        if d.length < 1e-6:
            continue
        theta = math.atan2(d.y, d.x)
        v.co *= 1.0 + 0.20 * math.sin(k * theta + phase) + rng.uniform(-0.05, 0.05)

    # 压到很扁：石子应该贴着地，立着会像个小土堆
    for v in me.vertices:
        v.co.z *= 0.45

    # 削底让它坐得住。切在 40% 高度处，比石头切得浅
    zs = [v.co.z for v in me.vertices]
    lo, hi = min(zs), max(zs)
    cut = lo + (hi - lo) * 0.40
    for v in me.vertices:
        v.co.z -= cut
        if v.co.z < 0.0:
            v.co.z = 0.0
    me.update()

    assign(p, make_material("Pebble", PALETTE["pebble"], 0.9))
    flat_shade(p)
    return p


def main():
    argv = sys.argv
    out_dir = argv[argv.index("--") + 1] if "--" in argv else "."
    os.makedirs(out_dir, exist_ok=True)
    log("输出目录:", out_dir)

    specs = [
        ("tree_oak_01", lambda: make_tree_broadleaf("tree_oak_01", 5.6, seed=11)),
        ("tree_oak_02", lambda: make_tree_broadleaf("tree_oak_02", 4.3, seed=23)),
        ("tree_oak_03", lambda: make_tree_broadleaf("tree_oak_03", 6.2, seed=37)),
        ("tree_pine_01", lambda: make_tree_pine("tree_pine_01", 6.6, seed=5)),
        ("tree_pine_02", lambda: make_tree_pine("tree_pine_02", 4.9, seed=13)),
        ("rock_01", lambda: make_rock("rock_01", 1.3, seed=7)),
        ("rock_02", lambda: make_rock("rock_02", 0.8, seed=19)),
        ("foundation_1x1", lambda: make_foundation("foundation_1x1")),
        # 地表杂物：靠材质做不出「地面不是一张平面」的效果，必须有真实几何。
        ("grass_tuft", lambda: make_grass_tuft("grass_tuft", seed=5)),
        ("pebble_01", lambda: make_pebble("pebble_01", 0.26, seed=41)),
    ]

    for name, builder in specs:
        reset_scene()
        obj = builder()
        export_glb(obj, os.path.join(out_dir, name + ".glb"))

    log("完成，共 %d 个资产" % len(specs))


if __name__ == "__main__":
    main()
