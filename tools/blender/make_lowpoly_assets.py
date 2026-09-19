"""Sworld 低多边形风格化资产生成器（Blender 4.5 / bpy）

风格规则（改之前先读，这些是「低多边形」能看的关键，不是随手建的方块）：

1. 面数刻意压低且**可数**：道具 80~400 三角面。棱角要看起来是「设计出来的」，不是「面不够」。
2. 全流程 **flat shading**，绝不开 auto-smooth。一旦平滑，低多边形就变成「廉价」。
3. 只用**低细分**基元：icosphere subdiv=1（80 面）、cone/cylinder 5~7 边。不用 subdiv>=2。
4. **顶点随机微扰**（固定种子）：让重复实例之间有差异，避免一片树长得一模一样。扰动要小
   （半径的 ±8%），大了会变成「烂掉的几何」。
5. 全局配色控制在 4~6 色，跨资产复用统一调色板（PALETTE 字典）。
6. **原点约定**：
   - 道具（树/石头）：原点在**地面中心**，让摆放时 y 直接写 0
   - 建筑件：原点在**占地中心**且底面贴地，正好对上 1 米网格（cell_size 与 grid_ground.gdshader 一致）
7. 真实世界尺度，单位米。角色 1.8 米，所以树 5~7 米、石头 0.8~1.5 米、地基块 1×1×0.2 米。

用法：
    blender.exe --background --python make_lowpoly_assets.py -- <输出目录>
"""

import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Vector

# ---------------------------------------------------------------- 调色板
# 跨资产复用，改色只改这里。
#
# ⚠️ 这里写的是 **sRGB** 数值（就是你在拾色器里看到的那种）。
# Blender 的 Base Color 是**线性空间**，必须用 srgb_to_linear() 转换后再写进去。
# 直接写会导致显示亮度虚高约 1.5 档 —— 整套资产看起来发灰发淡，就是踩了这个坑。
PALETTE = {
    "bark": (0.42, 0.29, 0.19),
    "leaf_dark": (0.19, 0.42, 0.20),
    "leaf_mid": (0.27, 0.52, 0.24),
    "leaf_light": (0.36, 0.62, 0.28),
    "rock": (0.55, 0.57, 0.60),
    "rock_dark": (0.42, 0.44, 0.48),
    "wood_plank": (0.62, 0.44, 0.26),
    "wood_edge": (0.46, 0.31, 0.18),
}


def srgb_to_linear(c: float) -> float:
    """sRGB 分量 -> 线性。Blender 的 Base Color / 顶点色都吃线性值。"""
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

    # ⚠️ 必须按 **type** 找节点，绝不能按名字（nodes.get("Principled BSDF")）。
    # 节点名会随 Blender 的 UI 语言变化，中文界面下就是另一个名字，get() 直接返回 None。
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        # 极端情况：use_nodes 没建出原理化 BSDF，自己补一个并接到输出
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


def jitter_verts(obj, amount: float = 0.08, seed: int = 0):
    """沿法线方向随机推拉顶点。量要小 —— 目的是打破重复感，不是打碎形体。"""
    rng = random.Random(seed)
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    for v in bm.verts:
        d = v.co.normalized()
        if d.length < 1e-6:
            continue
        v.co += d * rng.uniform(-amount, amount)
    bm.to_mesh(me)
    bm.free()
    me.update()


def apply_scale(obj):
    """把 object scale 烘进网格，保证导出的几何尺寸就是真实尺寸。"""
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)


def tri_count(obj) -> int:
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


# ---------------------------------------------------------------- 资产
def make_tree(name: str, height: float = 5.5, seed: int = 1):
    """低多边形风格化树。原点在地面中心。"""
    rng = random.Random(seed)
    objs = []

    trunk_h = height * 0.5
    # 树干：7 边锥体，上细下粗。边数低是为了让棱线可见；锥度大一点才有风格化感
    bpy.ops.mesh.primitive_cone_add(
        vertices=7, radius1=height * 0.062, radius2=height * 0.036,
        depth=trunk_h, location=(0.0, 0.0, trunk_h * 0.5),
    )
    trunk = bpy.context.active_object
    trunk.name = name + "_trunk"
    assign(trunk, make_material("Bark", PALETTE["bark"], 0.9))
    flat_shade(trunk)
    objs.append(trunk)

    # 树冠：3 个低细分球体错开堆叠，形成下宽上窄的锥形轮廓。
    # 只给一个材质 —— 每个小部件单独开材质会把 draw call 拉爆（join 后每个材质槽
    # 在 Godot 里就是一个 surface 一次绘制）。用尺寸和位置做变化，不用颜色做变化。
    # subdivisions：1=二十面体(20 面，太粗)、2=80 面（这一档的甜点）、3=320 面（不像低多边形）
    blob_count = 3
    base_r = height * 0.30
    leaf_mat = make_material("Leaf", PALETTE["leaf_mid"], 0.95)
    for i in range(blob_count):
        t = i / (blob_count - 1)
        r = base_r * (1.0 - 0.42 * t)
        z = trunk_h * 0.80 + (height * 0.36) * t
        ox = rng.uniform(-0.22, 0.22) * r
        oy = rng.uniform(-0.22, 0.22) * r

        bpy.ops.mesh.primitive_ico_sphere_add(
            subdivisions=2, radius=r, location=(ox, oy, z))
        blob = bpy.context.active_object
        blob.name = "%s_crown_%d" % (name, i)
        blob.scale = (1.0, 1.0, rng.uniform(0.70, 0.88))
        apply_scale(blob)
        jitter_verts(blob, 0.09, seed * 10 + i)
        assign(blob, leaf_mat)
        flat_shade(blob)
        objs.append(blob)

    return join(objs, name)


def make_rock(name: str, size: float = 1.2, seed: int = 7):
    """低多边形石头。原点在地面中心（底面对齐 z=0）。

    关键：球体必须建在**局部原点**上再削底。若把球体直接建在 z=size*0.36，
    顶点坐标 v.co 是局部坐标（球心为 0），削的是局部下半球，世界坐标里整个球就悬在半空。
    """
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=size * 0.5,
                                          location=(0.0, 0.0, 0.0))
    rock = bpy.context.active_object
    rock.name = name
    rock.scale = (1.0, rng_uniform(seed), rng_uniform(seed + 1) * 0.8)
    apply_scale(rock)
    jitter_verts(rock, 0.13, seed)
    # 削底但只削掉约 1/3：从球心平切会得到一块「烧饼」（1.3 米宽只有 0.4 米高）。
    # 切在 -0.35r 处保留 2/3，再把底面平移到局部 z=0，原点即底面中心。
    me = rock.data
    cut_z = -size * 0.5 * 0.35
    for v in me.vertices:
        if v.co.z < cut_z:
            v.co.z = cut_z
        v.co.z -= cut_z
    me.update()
    assign(rock, make_material("Rock", PALETTE["rock"], 0.92))
    flat_shade(rock)
    return rock


def rng_uniform(seed: int, lo: float = 0.8, hi: float = 1.15) -> float:
    return random.Random(seed).uniform(lo, hi)


def make_foundation(name: str = "foundation_1x1"):
    """1×1 米木质地基块。原点在占地中心，底面 z=0 —— 正好对上 1 米网格。

    建筑件必须精确 1.0×1.0，不能『大概一米』，否则铺多块之后会累积缝隙。
    """
    objs = []
    tiles = 3  # 3x3 板条，看出木纹方向又不至于太碎
    tile = 1.0 / tiles
    gap = 0.035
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
            # 每块板条高度略有不同，侧看有层次。
            # 偏移只取正值：取负值会把底面压到 z<0，铺到地上就陷进去了
            dz = random.Random(ix * 31 + iy).uniform(0.0, 0.024)
            plank.location.z += dz
            assign(plank, make_material(
                "WoodPlank" if (ix + iy) % 2 == 0 else "WoodEdge",
                PALETTE["wood_plank"] if (ix + iy) % 2 == 0 else PALETTE["wood_edge"],
                0.9))
            flat_shade(plank)
            objs.append(plank)

    # 四条边框，把板条框住，铺多块时接缝更清楚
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
        assign(bar, make_material("WoodEdge", PALETTE["wood_edge"], 0.9))
        flat_shade(bar)
        objs.append(bar)

    return join(objs, name)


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
        filepath=out_path,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
    )
    (bx, by, bz) = bounds(obj)
    log("导出 %-22s %4d 面  尺寸 %.2f x %.2f x %.2f m  底面 z=%.3f"
        % (os.path.basename(out_path), tri_count(obj),
           bx[1] - bx[0], by[1] - by[0], bz[1] - bz[0], bz[0]))


def main():
    argv = sys.argv
    out_dir = argv[argv.index("--") + 1] if "--" in argv else "."
    os.makedirs(out_dir, exist_ok=True)
    log("输出目录:", out_dir)

    specs = [
        ("tree_01", lambda: make_tree("tree_01", 5.8, seed=11)),
        ("tree_02", lambda: make_tree("tree_02", 4.2, seed=23)),
        ("rock_01", lambda: make_rock("rock_01", 1.3, seed=7)),
        ("rock_02", lambda: make_rock("rock_02", 0.75, seed=19)),
        ("foundation_1x1", lambda: make_foundation("foundation_1x1")),
    ]

    for name, builder in specs:
        reset_scene()
        obj = builder()
        export_glb(obj, os.path.join(out_dir, name + ".glb"))

    log("完成，共 %d 个资产" % len(specs))


if __name__ == "__main__":
    main()
