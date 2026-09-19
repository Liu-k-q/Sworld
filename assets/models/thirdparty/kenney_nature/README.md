# Kenney Nature Kit（第三方素材）

**来源**：Kenney — Nature Kit 2.1
**下载**：`https://opengameart.org/content/nature-kit`
（OpenGameArt 镜像；作者官网 kenney.nl 在本机握手不稳定）
**授权**：**CC0 1.0（公有领域）** — 可商用、可修改、**无需署名**。原文见 `LICENSE_kenney_nature_kit.txt`。
虽然不要求署名，这里仍保留作者信息，方便日后追溯。

## ⚠️ 这些文件已不同于上游，改过两轮

上游的 `.glb` **不能直接拖进引擎就用**。两轮修改都由库里可复现的脚本完成：

### 第 1 步：修色彩空间（必做）

`python .workbuddy/tools/patch_glb_colorspace.py <本目录>`

Kenney 把 **sRGB 数值**写进了 glTF 的 `baseColorFactor`，而规范要求那里是**线性**值。
Godot 按规范处理 → 又多做一次 linear→sRGB → 颜色整体提亮、饱和度掉一半（且不报错）。

实测：树叶原色饱和 **0.81**，不修的话渲染出来是 **0.51**（发白发灰）。
判据是**和素材包自带的官方预览图对色** —— 包里每个模型都有
`Isometric/<名字>_NE.png`，那就是 ground truth。

### 第 2 步：换成本项目调色板（**当前不需要**）

~~`python .workbuddy/tools/recolor_glb.py <本目录>`~~

**这一步现在不跑。** 2026-09-19 的决定是「**完全依照 Kenney 的配色**，我们目前没有的颜色
就补进调色板」—— 所以保留 Kenney 原色，项目配色向它靠拢，而不是反过来。
Kenney 整套配色已枚举进 `tools/blender/make_lowpoly_assets.py` 的 `PALETTE`（键以 `k_` 开头），
完整表见同目录的 `PALETTE_kenney_nature.md`。

`recolor_glb.py` 留在库里是给**将来换别的素材包**用的（配色与项目冲突时才需要）。

### ⚠️ 这个修正不幂等

srgb→linear 转两次会越来越暗，而且**看不出来**（实测栽过：同一批文件被转了两次）。
所以工具在 GLB 里写了标记位 `asset.extras.sworld_colorspace_patched`，
重复运行会跳过。**要重来必须先从原始 zip 重新解压**，别在原文件上反复跑。

## 当前收录

精选 20 个（合计约 211 KB），不是全套 329 个：

| 类别 | 模型 |
|---|---|
| 树 | `tree_default` `tree_detailed` `tree_oak` `tree_cone` `tree_fat` |
| 岩石 | `rock_largeA` `rock_tallA` `rock_smallFlatA` |
| 植被 | `grass` `grass_large` `plant_bush` `flower_redA` `stump_round` |
| 生存道具 | `campfire_logs` `tent_smallOpen` `log_stack` `pot_large` |
| 建筑件 | `fence_simple` `bridge_wood` `path_stone` |

**没有收录全套**是因为还没确定采用范围。全套 329 个（含 61 棵树 / 60 块石头 /
作物 / 蘑菇 / 雕像 / 更多建筑件）都在 `.workbuddy/tmp/assets/kenney_nature_kit.zip`，
需要哪个再解哪个 —— 用 `.workbuddy/tools/fetch_assets.py report` 看清单。

## 怎么判断「摆进我们的场景好不好看」

```bash
godot_console.exe --path . res://scenes/tools/asset_compare.tscn -- \
    "res://assets/models/thirdparty/kenney_nature,res://assets/models" \
    docs/screenshots/asset_compare.png
```
**不要看素材包的官方宣传图** —— 那是作者自己的镜头和打光。
