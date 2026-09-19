# Sworld — 给 AI 智能体的项目规则

45° 俯视角 3D 游戏，主题是**生存 / 家园建造 / 角色实力提升**。

本文件是项目的唯一规则来源。`CLAUDE.md` 只是它的引用入口。

---

## 技术栈

| 项 | 值 |
|---|---|
| 引擎 | Godot **4.7.2** stable（`F:/Programs/Godot/godot_console.exe`） |
| 渲染器 | **Forward+**（`config/features` 里的 `"Forward Plus"`；该值是引擎默认，故未显式写进 `[rendering]`） |
| 语言 | **GDScript**（不用 C#） |
| 模型资产 | 低多边形风格化，Blender 4.5.12 + `mcp-for-blender`（glTF/GLB 导出） |
| 版本控制 | GitHub 私有仓库，LF 换行，二进制资产标记为 binary |

---

## 目录约定

```
res://
├── assets/        外部创作资产，按类型（models / materials / textures / shaders / audio / fonts）
│                  `models/thirdparty/<包名>/` 放第三方素材，授权文件必须一起放（见「第三方素材」）
├── scenes/        场景文件（characters / environment / levels / props / screens / ui / tests / tools）
├── scripts/       脚本（autoloads / camera / characters / components / resources / ui / tools / tests / world）
├── resources/     数据驱动资源 .tres（items / recipes / buildings）—— 玩法数值不写死在代码里
├── docs/          截图与说明（screenshots/ 放画面留档）
├── tools/blender/ 资产生成脚本（不属于 res://，是开发工具）
└── addons/        第三方插件
```

- `scenes/tests/` + `scripts/tests/` = 无头验收
- `scenes/tools/` + `scripts/tools/` = 开发工具（截图、脚手架），不是游戏内容
- `scenes/levels/` 里 **`level_01.tscn` 是可玩关卡**（= `run/main_scene`）；
  `test_ground.tscn` 是它的基础关卡（只有地形 + 玩家 + 相机，供 M1 验收用最小场景）。
  摆件与杂物都是**运行时组件**，不再有「生成出来的观察场景」这种东西。

新增文件必须放进对应目录，不要堆在根目录。

---

## 架构决策（已定，改动需先讨论）

1. **跨系统通信只走 `EventBus`**（Autoload）。系统之间不互相 `get_node()`、不持有对方引用。
   订阅方在 `_ready()` 里**先取一次初值再连信号**，避免错过广播。
2. **组合优于继承**。血量、饥饿、体温、体力这类横切能力做成 Node 组件挂上去，不做继承树。
3. **数据驱动**。物品 / 配方 / 建筑定义走 `resources/` 下的 `.tres`，不硬编码在脚本里。
4. **基地建造用混合方案**（重要，返工代价大）：
   - 关卡**静态地形**用 `GridMap` + `MeshLibrary`（正好配合「手工关卡 + 分区」的世界生成方案）
   - 玩家**建造的结构**用独立 `Node3D` 场景实例 + 坐标哈希索引（`Vector3i` → 实例）
   - 理由：GridMap 省 draw call 但改一格要重建、每格挂不了独立脚本；建造玩法需要每格可交互
5. **不使用 `class_name`** 声明新类型。headless 与直接运行时读不到全局类名缓存
   （`.godot/global_script_class_cache.cfg` 只有编辑器导入才刷新），会连带让引用它的脚本编译失败。
   需要跨文件复用时用 `preload()` 常量或 `node.set()` / `node.call()`。

---

## 编码规范

- **缩进用 Tab**（Godot 默认），行尾 LF。
- **变量与函数一律加类型注解**。有些项目把 Variant 推断警告升级成错误：
  `var x := dict.get(k)` 会编译失败，写成 `var x: T = dict.get(k)`。
- 节点名 PascalCase，变量/函数 snake_case。
- **输入一律走 InputMap action**，不写 `event.keycode == KEY_W` 这种硬编码。
- **InputMap 必须用 `physical_keycode`**。中文输入法会吞掉按字母的 keycode 事件，物理键码不受影响。
  事件还必须显式设 `device = -1`。
- `Input.get_axis(负动作, 正动作)` —— **参数顺序是负在前**。写反会让方向整个颠倒。
- 场景树保持浅（≤ 5 层），优先组合。
- 信号在脚本顶部用 `signal` 声明。

---

## 已踩的坑（别重复踩）

- **`Camera3D.PROJECTION_ORTHOGRAPHIC` 在 Godot 4.7 里不存在**，改名成了
  `PROJECTION_ORTHOGONAL`。完整常量表：PERSPECTIVE=0 / ORTHOGONAL=1 / FRUSTUM=2。
  查不到 API 时用 `ClassDB.class_get_integer_constant_list()` 直接问引擎，别猜。
- **`PackedScene.pack()` 只收录 owner 指向「打包根」的节点**。用代码搭场景树再 pack 时，
  每个后代节点都要 `owner = 根`，漏一个就会被静默丢弃（表现为碰撞体消失、角色穿地）。
  从 `PackedScene.instantiate()` 来的子场景**只设它自己的 owner**，往内部递归会把子场景内联展开。
- **ProjectSettings.save() 会丢掉等于默认值的项**。`rendering/renderer/rendering_method` 是
  `forward_plus` 默认值，所以不会出现在文件里 —— 这是正常的，不是没写进去。
- `Environment` 常量：BG_SKY=2 / AMBIENT_SOURCE_SKY=3 / TONE_MAPPER_FILMIC=2 / TONE_MAPPER_AGX=4。
- **`.tscn` 里 `Transform3D` 的 9 个数是「行主序」，不是三根轴向量**。
  写成 `Transform3D(v0..v8, ox,oy,oz)`，则轴向量要按**列**取：
  `X=(v0,v3,v6)`、`Y=(v1,v4,v7)`、`Z=(v2,v5,v8)`。
  按 `(v0,v1,v2)/(v3,v4,v5)/(v6,v7,v8)` 分组读会把方向算反 ——
  实测同一个太阳文件，错读法算出「高度角 -23.2°，光从地下往上照」，正确读法是 +36.0°。
  **判据**：引擎写入时你指定的角度是多少，哪种读法能还原出来就是哪种。
  结论仍然是「不要手改光照 transform」，统一用 `scripts/tools/tune_lighting.gd` 让引擎写。
- **`get_global_transform()` 在节点未加入场景树时返回单位矩阵**。
  在 `SceneTree` 脚本里改完 transform 想自检方向，必须先 `root.add_child(...)` 再读，
  否则会得到 `(0,0,-1)` 这种恒定假值。或者直接读文件用上面的行列规则算。
- **shader 里网格线的宽度单位**：`terrain.gdshader` 用**世界单位**（`minor_width = 0.018` 米），
  抗锯齿靠 `fwidth()` 自适应；历史上 `grid_ground.gdshader` 用**像素单位**
  （`d / fwidth(c)` 已经把量纲归一化到像素，再除以"以格子为单位"的宽度会掉到亚像素级，
  **网格完全不显示且不报任何错**）。两种写法都可行，但**不能混**——单位搞错只会静默失效。
- **`--headless` 下不能截图**：渲染驱动被切成 dummy，`get_viewport().get_texture().get_image()`
  拿出来是空白图。要截图必须用真实渲染驱动跑（窗口会闪一下），见 `scenes/tools/capture_level.tscn`。
  ⚠️ 截图场景必须**就是**玩家启动的那个场景。另建一份「观察场景」会让两者悄悄脱节 ——
  实测栽过（截图满屏树木、一键启动只有空地面），详见「关卡结构」一节。
- **`save_png` 到不存在的目录会报 `File not found`**，不会自动建目录。截图前先确保目录存在。
- **`PackedScene.pack()` 不保存 `MultiMesh` 的实例数据**。实测产物里只有
  `transform_format` / `instance_count` / `mesh`，那几百个实例的 `buffer` **整段丢失**，
  而且**不报任何错**（一个 700 实例的 MultiMesh 所在场景只有 23KB 就是征兆）。
  加载后实例全不见、地面空空如也。
  → 需要 MultiMesh 的东西一律**运行时构建**，见 `scripts/components/clutter_scatter.gd`
  （这也顺带让同一套逻辑能直接用在真实关卡里）。
- **取子节点的资源后 `free()` 父节点，不能返回那个子节点**。`free()` 会连带释放整棵子树，
  返回的节点变成已释放对象，而 `对已释放对象 == null` **判真** ——
  表现为「明明有网格却报找不到」。要返回的是 `Mesh` 这类**资源**（有独立引用计数）。
- **`bpy.ops.object.join()` 会保留 active 物体的变换**。若它带了旋转，之后按「局部 z」做的
  `ground_align()` 就会沿错方向平移（实测草叶底面停在 -0.004 而不是 0）。
  `join()` 末尾统一 `transform_apply(rotation=True, scale=True)`，让局部轴 == 世界轴。
- **地形网格的三角形绕序**：Godot 前面是 `(a,b,c)` / `(b,d,c)` 这一组
  （a=(i,j), b=(i+1,j), c=(i,j+n), d=(i+1,j+n)）。
  按 `cross(b-a, c-a)` 推出来的"朝 +Y"结论是**反的**，配 `cull_back` 会整片地形被剔除，
  **且不报任何错**。更阴的是：地表那块"棕色地面"看起来完全正常 —— 其实那是
  **天空材质的地面半球**，地形一个像素都没画。
  **排查手法**：把 `ALBEDO` 临时设成纯红，再全图统计红色像素占比。
  实测翻转前 0.04%（等于没画）→ 翻转后 97.8%。
- **`render_mode cull_disabled` 会毁掉地形光照**：它让阴影贴图把背面也写进去，
  地形于是遮挡自己的深度，表现为**整片地形全黑**（只吃环境光），
  而站在上面的树和草完全正常。着色器不报错、法线也正确，极具迷惑性。
  地形一律用默认的 `cull_back`。
- **Godot 着色语言不接受 `mat2(f, f, f, f)` 这种四浮点构造**。报
  `Invalid arguments for the built-in function: "mat2(float,float,float,float)"`，
  并让**整份着色器编译失败**。要用矩阵就写 `mat2(vec2, vec2)`；本项目干脆写成显式函数
  （`terrain.gdshader` 的 `rot_a` / `rot_b` / `rot_c`），最不容易踩坑。
- **`value_noise`（值噪声）会在平坦表面上显出方块 / 棋盘格**。它是**格点插值**，
  每个格心都是一块平台；一旦被 `smoothstep` 量化成「土 / 草」的硬边界，
  就会得到成片的**方形色块**（实测广角下能清楚看到约 3 米见方的格子）。
  ⚠️ **换域旋转打不干净** —— 旋转只是把方块转个角度，方块还在。
  正解是换成**梯度噪声**（Perlin 式，格点处取值为 0、没有平台），
  同样量化强度下得到的是不规则团块。
  另外 fbm 必须**逐倍频换域**，否则各倍频共轴，会在同一方向累积出可见纹理。
- **需要严丝合缝拼接的东西不能加朝向抖动**。给地基块也加了「避免克隆感」的 yaw 抖动后，
  4x4 的地台被转成歪斜的一堆，互相重叠还漏缝，看起来像建模事故。
  抖动只适合树、石头这类天然散乱的东西 —— `prop_layout.gd` 用分组的 `jitter_yaw` 区分。
- **`pack()` 的快照语义会让「用来截图的场景」和「玩家启动的场景」脱节**。
  实测栽过：截图里满屏树木和地台，用户一键启动后只有光秃秃的地面 ——
  因为 `run/main_scene` 指向的场景里根本没摆件（摆件被烘进了另一个只服务截图的场景）。
  → **能变成运行时组件的东西就不要烘成场景**；场景之间要复用就用**实例引用**，
  不要 pack 成快照。详见「关卡结构」一节。
- **第三方 glTF 的 `baseColorFactor` 可能是 sRGB 值**（规范要求线性）。
  导入后颜色会整体提亮、饱和度掉一半（实测树叶饱和 0.80 → 0.51），而**不报任何错**。
  导入任何外部模型后必须和它自带的官方预览图对色，
  修正用 `.workbuddy/tools/patch_glb_colorspace.py`。详见「第三方素材」一节。
  ⚠️ 这个修正是**不幂等**的（转两次会越来越暗，且看不出来），
  所以工具在 GLB 里写了标记位，重复运行会跳过；重来必须**从原始 zip 重新解压**。
- **换素材包之后，地表杂物的数量与缩放必须重新调**。新模型的大小、亮度、繁茂度都不同，
  沿用旧值会翻车 —— 实测 Kenney 的 `grass` 比我们原来的 `grass_tuft` 更大更亮，
  同样 2000 个铺在 90×90 米里变成**满屏青白碎点，像撒了纸屑**。降到 700 / 缩小一档才正常。
  判断方法：看**广角视图**，不要只看游戏视角。

---

## 地形（2026-09-19 加）

**为什么不是台阶式**：用户明确要「有斜面、有平滑，陡处也不要台阶」，参考 Len's Island。
所以用**连续高度场**：1 米采样的 HeightMap，顶点共享 + 中心差分解析法线，
得到连续过渡的坡面；剪影仍是低多边形硬边。

**实现**：`scripts/world/terrain.gd`（运行时生成）
- 网格：`ArrayMesh.add_surface_from_arrays`，129×129 顶点 / 32768 面 / 约 30ms
- 碰撞：`HeightMapShape3D`，与渲染共用同一张高度表
  ⚠️ 它**没有 `map_scale`**（4.7 实测），采样间距固定 1 个世界单位 —— 所以 `cell_size` 必须是 1.0
- 材质：`assets/shaders/terrain.gdshader`，按**高度**与**坡度**混合草/土/岩

**建造网格默认关闭（`grid_alpha = 0`）。**
网格是**建造模式的操作反馈**，不是地表纹理 —— 常驻显示会把地面读成「贴了格线的平板」，
地形起伏和草土斑驳全被那层格线盖掉（用户反馈「还是能看见地面上有网格」就是这一项）。
M2 进入建造模式时把 `grid_alpha` 拉到 0.6~1.0、退出时归零即可：
着色器里格线的颜色与刻痕法线共用 `grid_alpha`，归零后两者一起消失，**不留残余凹痕**。
⚠️ 它等于脚本默认值时会被 `.tscn` 省略（Godot 序列化会丢掉默认值），这是正常的。

**关键参数经验**：
- **平坦度掩码**：直接拿噪声乘 amplitude 只会得到均匀起伏，**永远没有真正的平地**。
  必须再用一路更低频的噪声决定「这一片是平地还是丘」，掩码为 0 处高度归零
- **波长必须匹配相机视野**：相机 ortho=17 只看得到约 24 米纵深。
  第一版 frequency 0.011（波长 90 米）→ 画面里根本看不到地形
- **出生点压平半径必须明显小于视野**，否则视野中心整片被压掉
- **陡坡露岩是「地形读成山」的关键**，只按高度上色会得到同心色环（等高线感）

**给 M2 建造系统的接口**（设计这个类时最要紧的部分）：
```gdscript
height_at(x, z)   # 世界坐标处的地面高度。纯函数，节点未入树也能调
normal_at(x, z)   # 地面法线
slope_at(x, z)    # 0 = 水平，1 = 垂直
```
`terrain.gd` 的 `_build()` 会打印**可建面积占比**与**陡坡占比**，
M2 挑平地阈值时先看这两个数。

**调参入口**：`scripts/tools/setup_terrain.gd` 顶部的 `PARAMS`。改完重跑该脚本即可 ——
地形是**运行时**生成的，不需要重建任何场景。

**看地形的两个视角**（同一个关卡，只是相机视野不同）：
```bash
# 游戏内手感（相机用场景里的默认值）
"$GODOT" --path "$PROJ" res://scenes/tools/capture_level.tscn -- "$PROJ/docs/screenshots/game_view.png"
# 广角鸟瞰（命令行第二参数覆盖正交视野）
"$GODOT" --path "$PROJ" res://scenes/tools/capture_level.tscn -- "$PROJ/docs/screenshots/game_overview.png" 64
```
**地形起伏从游戏视角看不出来** —— 视野跨不到半个丘，必须用广角看。

---

## 关卡结构（2026-09-19 重构）

```
scenes/levels/level_01.tscn   ← run/main_scene，玩家一键启动看到的就是它
  └ Base      = test_ground.tscn 的**实例**（地形 / 环境 / 太阳 / 玩家 / 45° 相机）
  └ Props     = prop_layout.gd    运行时按 1 米网格摆树木、石头、地基平台
  └ Clutter_* = clutter_scatter.gd 运行时用 MultiMesh 撒草与石子

scenes/levels/test_ground.tscn ← 基础关卡（地形 + 玩家 + 相机，**无摆件**）
                                  M1 运动验收用的最小场景
```

**为什么摆件是运行时组件，而不是生成一份 .tscn**：

最初的做法是用 `build_showcase.gd` 把摆件烘成 `showcase.tscn` 供截图用。那是**快照**语义
（`pack()` 会把基础关卡整棵内联），结果**截图场景和玩家启动的场景变成了两个东西**——
截图里满屏树木和地台，用户一键启动后只有光秃秃的地面，因为 `run/main_scene` 指向的
`test_ground.tscn` 里根本没有这些摆件。

改成「基础关卡用**实例引用**、摆件与杂物在**运行时构建**」之后：
- 关卡只有一个，**截图与游戏不可能走偏**（它们加载的是同一份东西）
- 改基础关卡不必重跑任何生成脚本（旧的快照语义要求「改一次重跑一次」，容易漏）
- 顺带绕开 `pack()` 不保存 MultiMesh 实例数据那个坑

摆件的摆放数据在 `scripts/world/prop_layout.gd` 的 `groups` 导出默认值里，
要按关卡调整就在 Inspector 覆盖。

**摆件目前没有碰撞体**，M2 做建造系统时和建筑件一起加。

---

## 美术方向（已定，2026-09-19）

**主参考 = Len's Island。** 选它的理由不是"最好看"，而是**相机同构**：
它也是高角度俯视 3D，构图可以直接对位；而且它不依赖天空
（其全地面构图的主色相是 橙 34% / 黄 28% / 红 27%，全部来自地面与建筑）。

**排除 Valheim（虽然它最好看）**：它三张官方截图的主色相是 青 90% / 青 86% ——
那是**极光与天空**。它的相机低角度能看到地平线，而本项目是固定 45° 正交俯视看不到天空。
把它那套调色搬进俯视视角，得到的就是一片冷灰地面（这正是改造前的画面）。

**DYSMANTLE 只作时段氛围，不作基调**：它的本质是「全局调色 + 距离雾 + 压低对比」
（实测对比 0.136、暗部 57.6%）。成本最低，但会把画面压平 ——
对需要看清地面格子的建造玩法是负面的。适合"夜晚 / 危险区"。

### 目标值（`analyze_style.py` 对 Len's Island 官方截图的实测）

| 指标 | 目标 | 改造前 | 当前 |
|---|---|---|---|
| 平均明度 | 0.338 | 0.464 | 0.367 |
| 明度标准差（对比） | 0.173 | 0.083 | 0.148 |
| 动态范围 p95-p05 | 0.521 | 0.278 | **0.522（打平）** |
| 暗部占比 <0.25 | 39.8% | 5.5% | 18.5% |
| 亮部占比 >0.70 | 5.5% | 0.0% | 2.4% |
| 平均饱和度 | 0.510 | 0.170 | 0.466 |

**暗部占比与参考差距最大，但那一项高度依赖构图** ——
参考那张有一整栋建筑 + 大量树木，画面里 40% 是物体；本项目目前只有地面 + 树。
不要靠往画面里塞树去凑这个数，那是指标游戏不是画面改进。
真正的差距在**内容**（建筑构件、贴图细节），由 M2 及之后补。

### 做法与纪律

- **先测再调，不要凭感觉调参数。** 工具：`.workbuddy/tools/analyze_style.py`
  （把本项目截图放进 `reference/shots/our_sworld/` 与参考一起跑，输出对比板 + JSON）。
  它把「我觉得不够好」变成「我差在哪一项、差几倍」。
- **交叉验证能定位到具体改造点**：改造前地面 shader 的 `base_color` 实测 HSL 饱和度
  0.173，与整图测得的 0.170 几乎相等 → 证明整幅画面的色彩就是地面材质的色彩。
  所以只改地面就够，不需要动模型。
- **几个已经验证有效的杠杆**（按收益排序）：
  1. 材质本身的**饱和度与明度**（地面是第一大头，它占了大半个画面）
  2. **环境光能量**是「暗部占比」的主开关（0.55 → 0.20）
  3. **`tonemap_white`**（Filmic 默认 1.0；设成 3.0 会把高光整个压没，实测亮部 0.0%）
  4. 地面用 fbm 噪声做「土 × 草」斑驳 + **高频颗粒**替代贴图；纯平涂会像塑料
  5. 参与斑驳的两个颜色，**明度必须拉开**（相对亮度 0.338 vs 0.194）——
     只差色相的话，整块地面在明度上仍是一个中间调，明度标准差上不去
  6. **地面「像一张平面贴图」有两个原因，都要治**：
     - **只写 ALBEDO 的 shader 在光照里没有起伏** —— 程序化噪声全部不可见，
       渲染出来就是画了花纹的平板。必须**算梯度改 NORMAL**（世界空间算法线后
       用 `VIEW_MATRIX` 转到视图空间），同一套噪声才会真的接光。
     - **缺真实几何**：草、石子这类地表杂物是材质替代不了的。
       几百个实例用 MultiMesh，只占 1 个绘制批次；摆放用确定性哈希，
       截图对比才有意义。注意 pack() 不保存 MultiMesh，必须运行时构建（见下）
  7. 网格线用**世界单位**宽度（不是像素），这样同一条线既能画暗、也能做出刻痕的法线；
     抗锯齿改由 `fwidth` 自适应。线宽量纲若掉到亚像素级，网格会完全看不见且不报错。
- **调光走脚本不走手改**：`scripts/tools/tune_lighting.gd` 改完由引擎自己序列化，
  并打印自检。改完必须重跑 `build_showcase.gd`（`pack()` 是快照语义，见下）。

### 画面检验的纪律（判断「改好了没有」）

**不许用肉眼说「看起来好了」。** 缩略图、显示器 Gamma、注意力偏差都会骗人 ——
用户反馈的那些「还是能看见网格」恰恰是我肉眼以为已经没有了的时候。
工具：`.workbuddy/tools/check_grid.py`（周期纹理）、`analyze_style.py`（色彩指标）。

三条实测踩出来的方法论，缺一条就会得出错误结论：

1. **先校准，再下判决。** 拿合成图做对照：纯噪声合成图的定向得分是 **0.177 / 0.306**，
   画上格线的合成图是 **11.95**。不知道噪声底在哪，"0.9 算不算有网格"根本无从判断。
2. **统计量必须用箱内中位数，不能用均值。** `|梯度|` 序列是**重尾分布** ——
   石子、草叶、阴影边缘会产生很高的尖峰，用均值时随便什么周期折叠后总会有某个相位箱
   「捡到」几根尖峰，得分被抬到 1.5 以上，**修复后照样被误报成「有格线」**。
3. **判定要看定向得分，不要看「全周期扫描的最大值」。** 扫描要在几百个周期里取最大，
   天生带多重比较偏差，任何图都能扫出一个 0.3~0.8 的峰。
   只有事先假定「就是 1 米这一档」的定向测试是无偏的。

另外：**取样窗口必须真的干净**。在地面上做周期检测时，窗口里只要有一棵树、
一块石头或一道长阴影，它产生的强梯度就会污染结果（实测一根贯穿窗口全高的树干
能把得分抬到 1.1）。找不出干净窗口时，**换尺度更大的视图**
（广角 ortho=64 下 1 米只有 16.9 像素，1600 像素宽的窗口就有 95 个样本/相位箱）。

---

## 第三方素材（2026-09-19 引入）

**结论先写**：自然与生存道具已**全面采用 Kenney Nature Kit**（CC0，2026-09-19 决定），
树木 / 岩石 / 植被 / 道具全部替换，程序化脚本只保留地基块占位件（等 KayKit 到位后一并替换）。
理由不是它的模型更精致 —— 实测它的树并不明显强过我们的 —— 而是**覆盖面**：
我们有 0 个道具，它一次给到 329 个模型，且**整套 20 多个精选只有 200 多 KB**。
**项目配色随之以 Kenney 为准**，见下方「配色」小节。

### 已核实的可用来源（本机可达性也测过）

| 来源 | 授权 | 备注 |
|---|---|---|
| **OpenGameArt** | 逐包核实 | ✅ **首选**：匿名直链 zip，不用登录。它还**镜像了 Kenney / Quaternius 的包** |
| Kenney | CC0 | 官网 `kenney.nl` 握手不稳定，改从 OGA 镜像取 |
| Quaternius | CC0 | 同上 |
| KayKit (Kay Lousberg) | CC0 | 模块化建筑件，**支持方形网格**，M2 用 |
| Poly Pizza | CC0/CC-BY | 备用 |
| itch.io | — | ❌ 本机被出站代理拦（502），**别在上面找包** |

**授权必须逐包核实**，用 `fetch_assets.py` 抓 OGA 页面的 `license-icon` 链接判断，
别看搜索结果摘要。CC0 可商用、可改、无需署名；CC-BY 必须署名；
**见到 `by-nc` / `by-nd` 直接排除**。

### ⚠️ 最大的坑：第三方 glTF 的 `baseColorFactor` 可能是 sRGB 值

glTF 规范要求 `pbrMetallicRoughness.baseColorFactor` 存**线性**数值，
但 Kenney Nature Kit 把 **sRGB 数值原样写了进去**。Godot 按规范当线性处理，
于是又多做一次 linear→sRGB，结果**颜色整体提亮、饱和度大幅下降**。

实测数据（`tree_default` 的 `leafsGreen` = (0.161, 0.788, 0.671)）：

| 解读 | 显示结果 | 色相 | 饱和 | 明度 |
|---|---|---|---|---|
| Kenney 官方预览图 | rgb(40, 210, 170) | 165.9° | **0.81** | 0.82 |
| 当 sRGB 直接显示 | rgb(41, 201, 171) | 168.8° | **0.80** | 0.79 ← 吻合 |
| 当线性（Godot 默认行为） | rgb(112, 230, 214) | 171.9° | **0.51** | 0.90 ← 发白发灰 |

→ 导入任何第三方模型后，**先和它自带的官方预览图对色**，别等到摆进场景才发现不对。
修正工具：`.workbuddy/tools/patch_glb_colorspace.py`（就地把 sRGB 值转成线性，BIN 块原样保留）。
**这个坑不是 Kenney 独有的**，任何外包/下载的 glTF 都要先验一次。

### 配色：**以 Kenney 为准**（已定，2026-09-19）

决定是「全面采用 Kenney，**完全依照 Kenney 的配色**，我们目前没有的颜色就补进调色板」。
所以流程是：**修色彩空间 → 保留 Kenney 原色**（不做我们自己的换皮）。

Kenney 整套配色已枚举进 `tools/blender/make_lowpoly_assets.py` 的 `PALETTE`
（键以 `k_` 开头），完整表见 `assets/models/thirdparty/kenney_nature/PALETTE_kenney_nature.md`。
其中**强调色（红 / 紫 / 黄 / 褐）是我们原来一个都没有的**，这次新加。

`recolor_glb.py` 保留在库里但**当前不启用** —— 换别的素材包（配色与项目冲突时）还会用到。

**⚠️ 一个我预判错了的地方，记下来免得再犯**：Kenney 的配色明度普遍偏高
（`grass` #2CD8B8 明度 0.85、`stone` #B8E2E8 明度 0.91、`wood` #FF8E62 明度 1.00），
而我方旧的一套在 0.16~0.41，所以我断言「直接换会整体过曝」。
**实测不成立**：换完平均明度 0.284（此前 0.367，目标 0.338），饱和度 0.532（此前 0.466，目标 0.510）。
本项目的场景光本来就压得低（环境光 0.20 + Filmic），吃得住高反照率。
→ 教训：**别用「albedo 更亮」直接推「画面更亮」**，中间隔着光照与色调映射，必须实测。

**hue 的位移是真实存在的、要留意的**：Kenney 的树叶是 **青绿（H 169°）**，
我们旧的是**深绿（H≈110°）**。换完整体观感从「温带、沉静」偏向「热带、明亮」。
这是 Kenney 的签名色，也是这次最大的观感变化 —— 与 Len's Island 那种温带调子不同路。
要不要把色相往绿的方向拉一点（拉完就不再是严格的「Kenney 原色」），是**待用户确认的美术决策**。

### 新增文件的落位

```
assets/models/thirdparty/<包名>/    第三方模型，**保持原文件名**
  LICENSE_<包名>.txt                授权原文必须一起放进来
```
`.workbuddy/tools/` 下四个工具（都在库里，可复现）：
`fetch_assets.py`（下载）· `patch_glb_colorspace.py`（色彩空间）·
`recolor_glb.py`（改色）· `asset_compare.gd`（对比台）

### 对比台：判断「能不能用」的唯一方法

`scenes/tools/asset_compare.tscn` —— 把候选模型摆在**我们的地形、相机与光照**下渲染成一张图。
**不要看素材包的官方宣传图**：那是作者自己的镜头和打光，换个镜头就完全不是那回事。

```bash
"$GODOT" --path "$PROJ" res://scenes/tools/asset_compare.tscn -- \
    "res://assets/models/thirdparty/kenney_nature,res://assets/models" \
    "$PROJ/docs/screenshots/asset_compare.png"
```
两个实测踩出来的细节：
- **归一化基准必须取最大边长，不能取高度**。桥、栅栏、石板这类扁平件高度只有几厘米，
  按高度归一化会放大几十倍，整张图被几块巨大的板子占满。
- 网格**正中那一格留给玩家**（脚本会跳过它），否则玩家会正好挡住一个模型。

---

## 构建 / 运行 / 验收

```bash
GODOT="F:/Programs/Godot/godot_console.exe"
PROJ="F:/AIproject/myproject/game/Sworld"

# 导入资源（改过资产后跑一次）
"$GODOT" --headless --path "$PROJ" --import

# 语法检查（单文件）
"$GODOT" --headless --path "$PROJ" --check-only --script res://path/to/file.gd

# 跑游戏（= 跑 run/main_scene，也就是 level_01.tscn）
"$GODOT" --path "$PROJ"

# ---- 第三方素材（见「第三方素材」一节）----
# 下载（只下决策必需的三个；--all 才下全部。本机下行约 25 KB/s，别一次下太多）
"$PY" .workbuddy/tools/fetch_assets.py download
"$PY" .workbuddy/tools/fetch_assets.py report      # 看已下载包的结构与授权文件

# 导入外部模型后：先修色彩空间，再换成本项目调色板
"$PY" .workbuddy/tools/patch_glb_colorspace.py "$PROJ/assets/models/thirdparty/kenney_nature"
"$PY" .workbuddy/tools/recolor_glb.py "$PROJ/assets/models/thirdparty/kenney_nature"
"$GODOT" --headless --path "$PROJ" --import

# 素材对比台：摆在我们的相机与光照下渲染（参数是 <模型目录[,目录]> <输出png> [正交视野]）
"$GODOT" --path "$PROJ" res://scenes/tools/asset_compare.tscn -- \
    "res://assets/models/thirdparty/kenney_nature,res://assets/models" \
    "$PROJ/docs/screenshots/asset_compare.png"

# ---- 工程侧 ----
# 重建低多边形资产（改过 tools/blender 里的调色板或形状后）
F:/app/Blender/blender.exe --background --python "$PROJ/tools/blender/make_lowpoly_assets.py" -- "$PROJ/assets/models"

# 调灯光 / 环境 / 基础关卡材质（改完由引擎写回 test_ground.tscn）
# ✅ 改基础关卡**不需要**重建任何东西：level_01 是它的实例引用，不是快照。
"$GODOT" --headless --path "$PROJ" --script res://scripts/tools/tune_lighting.gd

# 换装 / 更新地形（参数在 setup_terrain.gd 顶部的 PARAMS）
"$GODOT" --headless --path "$PROJ" --script res://scripts/tools/setup_terrain.gd

# 截图（必须用真实渲染驱动，不能加 --headless）。
# 永远截**同一个可玩关卡**；第二参数是正交视野，用来拍广角鸟瞰，
# 不需要（也不允许）再维护一份独立的「观察场景」。
"$GODOT" --path "$PROJ" res://scenes/tools/capture_level.tscn -- "$PROJ/docs/screenshots/game_view.png"
"$GODOT" --path "$PROJ" res://scenes/tools/capture_level.tscn -- "$PROJ/docs/screenshots/game_overview.png" 64

# 画面指标量化（把自己放进同一把尺子和参考比）
"$PY" .workbuddy/tools/analyze_style.py lens_island valheim dysmantle our_sworld

# 网格 / 周期纹理检测（判断「地面上还有没有格线」，不要靠肉眼）
# ppm = 每米多少像素。相机正交视野 ortho=N 时 横 = 1080/N、纵 = 横 × cos(45°)：
#   游戏视角 ortho=10 → 横 108.0 / 纵 76.4
#   广角     ortho=64 → 横  16.9 / 纵 11.9
# **必须给 ppm**，否则只能做全周期扫描，而扫描有严重的选择偏差（见「画面检验的纪律」）。
"$PY" .workbuddy/tools/check_grid.py "$PROJ/docs/screenshots/game_view.png" \
    --box 200,800,800,1040 --ppm-x 108.0 --ppm-y 76.4

# 无头验收
"$GODOT" --headless --path "$PROJ" res://scenes/tests/level_test.tscn    # 关卡组成（8 项）
"$GODOT" --headless --path "$PROJ" res://scenes/tests/motion_test.tscn   # M1 运动（5 项）
```

**一键启动**：项目根目录的 `Sworld 启动.lnk`（直指 `godot.exe`，参数 `--path .`，靠 WorkingDirectory 定位）
或 `run_game.bat`（带控制台，出错不闪退）。改过配置或换机器后跑一次 `.workbuddy/tools/make_launcher.py` 重建。

**纪律：每个阶段结束必须跑一次无头验收，全绿才算交付。** 不接受「编译通过就算完成」——
必须验证运行时行为。新增功能时同步往 `scenes/tests/` 加断言。

**验收必须针对「玩家真正加载的那个场景」**：`level_test.tscn` 从
`ProjectSettings.application/run/main_scene` 读路径再载入，**不写死**。
写死路径的验收会和启动场景悄悄脱节 —— 已经栽过一次：截图场景里满屏摆件、
玩家一键启动后只有空地面。**凡是「我以为用户看得见」的东西，都要有一条自动断言盯着。**

`--check-only` 只做语法解析、不做符号分析，单文件过不代表整体能编译。新增 `class_name`
或改过全局类型后要跑一次编辑器导入（`--headless --editor --import --quit`）才算验证过。

---

## 禁止事项

- 不要提交 `.godot/`、`build/`、`.workbuddy/tmp/`。
- 不要手改 `*.import`、`*.uid` 文件。
- 不要在未跑验收的情况下声称功能完成。
- 不要为「小改动」引入新的 `class_name`。
- 不要擅自回滚或提交与当前任务无关的改动。

---

## 当前进度

- **M1（已完成，2026-09-19）**：工程骨架 + Forward+ + 输入映射 + 45° 正交俯视相机 + 可走动角色
  + 程序化网格地面 + 一键启动入口。验收 `scenes/tests/motion_test.tscn` 5/5 通过。
  画面留档 `docs/screenshots/m1_grid.png`。
  正交视野 `ortho_size = 10`（≈14 米地面纵深，角色占屏高约 13%）；地面网格 `cell_size = 1.0`，
  **建造系统的网格必须与它对齐**。

- **M2（进行中）基地建造放置系统**：放置预览、网格吸附、旋转、合法性判定（占用 / 边界 / 地面）、
  拆除返还、坐标哈希索引。用 `BoxMesh` 占位，零资产依赖。
  **本阶段不做结构支撑**（悬空塌落是独立的一整套连通性算法，单独一个子阶段做）。
  这一步的目标是用最小实现验证「静态地形走 GridMap、玩家建筑走独立 Node3D + 坐标哈希」这个
  返工代价最大的架构决策。

- **M3（未开始）最小资源闭环**：资源节点 + 背包 + 配方，接上建造花费，做出「砍树 → 拿木头 → 造墙」完整一环。
- **M4（未开始）地形与关卡分区**：MeshLibrary + GridMap + 手工铺场景。
  注意它依赖 Blender 出模型，**开工前必须先打通美术管线**（见下方旁线）。
- **M5（未开始）生存压力与昼夜循环。**
- **M6（未开始）角色成长与数值曲线。**
- **M7（未开始）存档与版本迁移。**

**旁线（与主线并行）**：打通 Blender 低多边形管线 —— 产出一个 GLB，端到端验证
Blender → GLB → Godot 导入。这是所有美术资产的前置，且至今零验证。
已知前置：本机 addon 协议过期，需 `uvx blender-mcp install-addon` 后在 Blender 里关掉再启用插件。

> **顺序调整记录（2026-09-19）**：原计划 M2 = 地形，已改为建造优先。原因是硬依赖链——
> `GridMap` 的地块来自 `MeshLibrary`，`MeshLibrary` 来自模块化网格，网格得从 Blender 出，
> 而美术管线尚未验证，按原顺序 M2 会一开工就卡住。而建造系统零资产依赖、可直接复用现成 1m 网格，
> 且是架构风险最高的一环，应最先用最小实现证伪或证实。
