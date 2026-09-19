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
├── scenes/        场景文件（characters / environment / levels / props / screens / ui / tests / tools）
├── scripts/       脚本（autoloads / camera / characters / components / resources / ui / tools / tests）
├── resources/     数据驱动资源 .tres（items / recipes / buildings）—— 玩法数值不写死在代码里
├── docs/          截图与说明（screenshots/ 放画面留档）
└── addons/        第三方插件
```

- `scenes/tests/` + `scripts/tests/` = 无头验收
- `scenes/tools/` + `scripts/tools/` = 开发工具（截图、脚手架），不是游戏内容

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
- `Environment` 常量：BG_SKY=2 / AMBIENT_SOURCE_SKY=3 / TONE_MAPPER_AGX=4。
- **shader 里网格线的宽度单位必须是「像素」，不是「格子」**。`d = abs(fract(c-0.5)-0.5) / fwidth(c)`
  已经把量纲归一化到像素；再除以"以格子为单位"的宽度（如 `0.035`）会让线宽掉到亚像素级，
  **网格看起来完全没画出来，且不报任何错**。正解：`minor_width_px = 1.0` / `major_width_px = 1.8`。
- **`--headless` 下不能截图**：渲染驱动被切成 dummy，`get_viewport().get_texture().get_image()`
  拿出来是空白图。要截图必须用真实渲染驱动跑（窗口会闪一下），见 `scenes/tools/capture_view.tscn`。
- **`save_png` 到不存在的目录会报 `File not found`**，不会自动建目录。截图前先确保目录存在。

---

## 构建 / 运行 / 验收

```bash
GODOT="F:/Programs/Godot/godot_console.exe"
PROJ="F:/AIproject/myproject/game/Sworld"

# 导入资源（改过资产后跑一次）
"$GODOT" --headless --path "$PROJ" --import

# 语法检查（单文件）
"$GODOT" --headless --path "$PROJ" --check-only --script res://path/to/file.gd

# 跑游戏
"$GODOT" --path "$PROJ"

# 截图（必须用真实渲染驱动，不能加 --headless）
"$GODOT" --path "$PROJ" res://scenes/tools/capture_view.tscn -- "$PROJ/docs/screenshots/xxx.png"

# 无头验收（M1 运动验收，5 项断言）
"$GODOT" --headless --path "$PROJ" res://scenes/tests/motion_test.tscn
```

**一键启动**：项目根目录的 `Sworld 启动.lnk`（直指 `godot.exe`，参数 `--path .`，靠 WorkingDirectory 定位）
或 `run_game.bat`（带控制台，出错不闪退）。改过配置或换机器后跑一次 `.workbuddy/tools/make_launcher.py` 重建。

**纪律：每个阶段结束必须跑一次无头验收，全绿才算交付。** 不接受「编译通过就算完成」——
必须验证运行时行为。新增功能时同步往 `scenes/tests/` 加断言。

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
