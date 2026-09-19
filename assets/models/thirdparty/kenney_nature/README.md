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

### 第 2 步：换成本项目调色板（必做）

`python .workbuddy/tools/recolor_glb.py <本目录>`

Kenney 的配色是**青绿树叶 + 橙棕树干**，与本项目按 Len's Island 调好的
深绿/暖棕不一致，直接用会风格打架。
好在这些模型**没有贴图**（颜色全在材质里，一个模型 5~30 KB），换皮就是改几个数值。

调色板**不从别处复制**，而是从 `tools/blender/make_lowpoly_assets.py` 的 `PALETTE`
解析出来 —— 单一数据源，避免两边漂移。

⚠️ **`colorRed` / `colorRedDark` 故意不映射**：本项目的调色板里没有强调色，
花与帐篷暂时保留 Kenney 原本的珊瑚红。**这是个待定的美术决策**，不是遗漏。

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
