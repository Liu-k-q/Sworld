"""Sworld 低多边形风格化资产生成器（Blender 4.5 / bpy）

方法论依据：`3d-modeling-professional` skill（已装到 ~/.workbuddy/skills/）——
剪影优先于细节、大→中→小分层、只在形体变化处加几何、每阶段强制自检。

风格规则（改之前先读，这些是「低多边形」能看的关键，不是随手建的方块）：

1. 面数预算：小道具 **200~800 三角面**。低于下限显得粗陋，高于上限就不像低多边形了。
2. 全流程 **flat shading**，绝不开 auto-smooth。一旦平滑，低多边形就变成「廉价」。
3. 只用**低细分**基元。注意 Blender icosphere 的 subdivisions 语义：
   1=二十面体(20面) / 2=80面 / 3=320面。低多边形用 **2**。
4. **有机感靠相干波瓣，不靠随机噪声**。逐顶点随机扰动会让模型变成「烂掉的球」；
   用「方位角 × 低频正弦」做出的 3~5 个相干波瓣才是树冠该有的起伏。
5. **绝不沿垂直方向堆球**。垂直堆叠必然读成雪人。要做茂密感就**横向错开**多个小冠。
6. 全局配色控制在 4~6 色，跨资产复用统一调色板（PALETTE）。
7. **原点约定**：
   - 道具（树/石头）：原点在**地面中心**，摆放时 y 直接写 0
   - 建筑件：原点在**占地中心**且底面贴地，正好对上 1 米网格（与 grid_ground.gdshader 一致）
8. 真实世界尺度，单位米。角色 1.8 米 → 树 4~6 米、石头 0.5~1.5 米、地基块 1×1×0.2 米。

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
PALETTE = {
    "bark": (0.42, 0.29, 0.19),
    "leaf": (0.27, 0.52, 0.24),
    "needle": (0.19, 0.43, 0.29),
    "rock": (0.50, 0.52, 0.55),
    "wood_plank": (0.62, 0.44, 0.26),
    "wood_edge": (0.46, 0.31, 0.18),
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


def make_material(name: str, rgb, roughness: float = 0.85):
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
    """把 object scale 烘进网格，保证导出尺寸就是真实尺寸。"""
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)


def tri_count(obj) -> int:
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def join(objs, name: str):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.active_object
    joined.name = name
    return joined


def bounds(obj):
    bpy.context.view_layer.update()
    cs = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [c.x for c in cs]
    ys = [c.y for c in cs]
    zs = [c.z for c in cs]
    return (min(xs), max(xs)), (min(ys), max(ys)), (min(zs), max(zs))


def export_glb(obj, out_path: str):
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
    """在两点间生成锥台。做树干与树枝用锥台而不是等粗圆柱 ——
    有收放的剪影才像枝干。"""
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


# ---------------------------------------------------------------- 树冠形变
def deform_crown(obj, seed: int, flatten=None):
    """把 UV 球揉成树冠。

    两个要点，缺一个就会退回「堆球感」：
    1. **径向剖面**：底部收、约 1/3 高处最宽、顶部收 —— 这是树冠的形状，不是球的形状
    2. **角向相干波瓣**：用「方位角 × 低频正弦」做 3~5 个波瓣。逐顶点随机噪声
       只会得到「烂掉的球」，相干波瓣才有有机起伏
    """
    me = obj.data
    rng = random.Random(seed)
    k = rng.choice([3, 4, 5])
    amp = rng.uniform(0.12, 0.20)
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
        if flatten is not None:
            v.co.z *= flatten
    me.update()


def make_crown(radius: float, seed: int, segments: int = 10, rings: int = 5,
               flatten: float = 0.86):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings,
                                         radius=radius, location=(0.0, 0.0, 0.0))
    obj = bpy.context.active_object
    deform_crown(obj, seed, flatten=flatten)
    return obj


# ---------------------------------------------------------------- 资产
def make_tree_broadleaf(name: str, height: float = 5.5, seed: int = 1):
    """阔叶树。原型是「一根带锥度的干 + 一顶横向散开的冠」，
    不是「一根棍顶着一个球」。原点在地面中心。"""
    rng = random.Random(seed)
    objs = []
    bark = make_material("Bark", PALETTE["bark"], 0.9)
    leaf = make_material("Leaf", PALETTE["leaf"], 0.95)

    trunk_r = height * 0.050
    trunk_top = height * 0.46
    objs.append(tapered_between(name + "_trunk", Vector((0, 0, 0)),
                                Vector((0, 0, trunk_top)),
                                trunk_r * 1.35, trunk_r * 0.62, 7, bark))

    crown_r = height * 0.30
    flatten = 0.86
    main_z = height - crown_r * flatten * 0.92

    main_crown = make_crown(crown_r, seed, flatten=flatten)
    main_crown.name = name + "_crown_main"
    main_crown.location = Vector((rng.uniform(-0.09, 0.09) * crown_r,
                                  rng.uniform(-0.09, 0.09) * crown_r, main_z))
    assign(main_crown, leaf)
    flat_shade(main_crown)
    objs.append(main_crown)

    # 侧冠：**横向**错开营造茂密感。
    # 这里是修掉「堆球感」的关键 —— 垂直堆叠 = 雪人，横向错开 = 树冠。
    for i in range(3):
        ang = math.tau * i / 3.0 + rng.uniform(-0.35, 0.35)
        r = crown_r * rng.uniform(0.50, 0.62)
        side = make_crown(r, seed * 17 + i, segments=9, rings=4, flatten=0.82)
        side.name = "%s_crown_side_%d" % (name, i)
        side.location = Vector((
            math.cos(ang) * crown_r * 0.70,
            math.sin(ang) * crown_r * 0.70,
            main_z - crown_r * rng.uniform(0.14, 0.30),
        ))
        assign(side, leaf)
        flat_shade(side)
        objs.append(side)

    # 主枝：从树干上部斜插进树冠。没有它，冠看着像悬空的球
    branch_top = Vector((0.0, 0.0, trunk_top * 0.86))
    for i in range(3):
        ang = math.tau * i / 3.0 + rng.uniform(-0.30, 0.30)
        reach = crown_r * rng.uniform(0.62, 0.80)
        tip = Vector((math.cos(ang) * reach, math.sin(ang) * reach,
                      main_z - crown_r * rng.uniform(0.05, 0.22)))
        br = tapered_between("%s_branch_%d" % (name, i), branch_top, tip,
                             trunk_r * 0.52, trunk_r * 0.22, 5, bark)
        if br is not None:
            objs.append(br)

    return join(objs, name)


def make_tree_pine(name: str, height: float = 6.0, seed: int = 3):
    """针叶树。这里**堆锥是对的** —— 层叠锥体本来就读作冷杉，和「堆球」是两回事：
    球没有方向性所以读成雪人，锥有方向性所以读成树。原点在地面中心。"""
    rng = random.Random(seed)
    objs = []
    bark = make_material("Bark", PALETTE["bark"], 0.9)
    needle = make_material("Needle", PALETTE["needle"], 0.95)

    trunk_r = height * 0.038
    objs.append(tapered_between(name + "_trunk", Vector((0, 0, 0)),
                                Vector((0, 0, height * 0.92)),
                                trunk_r * 1.3, trunk_r * 0.15, 6, bark))

    tiers = 4
    bottom_z = height * 0.20
    for i in range(tiers):
        t = i / (tiers - 1)
        r = height * (0.255 - 0.150 * t)
        h = height * (0.34 - 0.055 * t)
        z = bottom_z + (height * 0.94 - bottom_z) * t
        bpy.ops.mesh.primitive_cone_add(
            vertices=8, radius1=r, radius2=r * 0.12, depth=h,
            location=(rng.uniform(-0.02, 0.02), rng.uniform(-0.02, 0.02), z))
        tier = bpy.context.active_object
        tier.name = "%s_tier_%d" % (name, i)
        # 每层转个角度，避免四层棱线对齐成一根直线
        tier.rotation_euler = (0.0, 0.0, math.radians(rng.uniform(0, 45)))
        assign(tier, needle)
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

    # 石头用「相干波瓣 + 少量噪声」：纯噪声的石头棱角杂乱，相干波瓣才有整块感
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
    建筑件必须**精确** 1.0×1.0，否则铺多块会累积缝隙。"""
    objs = []
    tiles = 3
    tile = 1.0 / tiles
    gap = 0.035
    plank_mat = make_material("WoodPlank", PALETTE["wood_plank"], 0.9)
    edge_mat = make_material("WoodEdge", PALETTE["wood_edge"], 0.9)

    for ix in range(tiles):
        for iy in range(tiles):
            cx = -0.5 + tile * (ix + 0.5)
            cy = -0.5 + tile * (iy + 0.5)
            size = tile - gap
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, cy, 0.075))
            plank = bpy.context.active_object
            plank.name = "%s_plank_%d_%d" % (name, ix, iy)
            plank.scale = (size, size, 0.15)
            apply_scale(plank)
            # 偏移只取正值：取负会把底面压到 z<0，铺到地上就陷进去
            plank.location.z += random.Random(ix * 31 + iy).uniform(0.0, 0.024)
            assign(plank, plank_mat if (ix + iy) % 2 == 0 else edge_mat)
            flat_shade(plank)
            objs.append(plank)

    frame_h = 0.19
    for (cx, cy, sx, sy) in [
        (0.0, 0.5 - 0.035, 1.0, 0.07),
        (0.0, -0.5 + 0.035, 1.0, 0.07),
        (0.5 - 0.035, 0.0, 0.07, 1.0),
        (-0.5 + 0.035, 0.0, 0.07, 1.0),
    ]:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, cy, frame_h * 0.5))
        bar = bpy.context.active_object
        bar.name = "%s_frame" % name
        bar.scale = (sx, sy, frame_h)
        apply_scale(bar)
        assign(bar, edge_mat)
        flat_shade(bar)
        objs.append(bar)

    return join(objs, name)


def main():
    argv = sys.argv
    out_dir = argv[argv.index("--") + 1] if "--" in argv else "."
    os.makedirs(out_dir, exist_ok=True)
    log("输出目录:", out_dir)

    specs = [
        ("tree_oak_01", lambda: make_tree_broadleaf("tree_oak_01", 5.6, seed=11)),
        ("tree_oak_02", lambda: make_tree_broadleaf("tree_oak_02", 4.3, seed=23)),
        ("tree_pine_01", lambda: make_tree_pine("tree_pine_01", 6.4, seed=5)),
        ("tree_pine_02", lambda: make_tree_pine("tree_pine_02", 4.8, seed=13)),
        ("rock_01", lambda: make_rock("rock_01", 1.3, seed=7)),
        ("rock_02", lambda: make_rock("rock_02", 0.8, seed=19)),
        ("foundation_1x1", lambda: make_foundation("foundation_1x1")),
    ]

    for name, builder in specs:
        reset_scene()
        obj = builder()
        export_glb(obj, os.path.join(out_dir, name + ".glb"))

    log("完成，共 %d 个资产" % len(specs))


if __name__ == "__main__":
    main()
