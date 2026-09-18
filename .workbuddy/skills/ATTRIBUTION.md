# .workbuddy/skills 第三方来源与许可

本目录下的智能体技能（SKILL.md）不是本项目原创，而是从两个开源仓库中筛选、重命名后引入的
开发辅助资料。此处保留来源与许可声明，满足上游的署名要求。

## 来源

| 上游仓库 | 许可 | 引入内容 |
|---|---|---|
| [jame581/GodotPrompter](https://github.com/jame581/GodotPrompter) | MIT | 29 个技能（主力） |
| [gamedev-skills/awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills) | Apache-2.0 | 4 个技能（`survival-crafting` / `create-game-assets` / `level-design` 及其引用） |

## 本地的改动（相对上游原文）

引入时做了三处机械改动，**未修改知识内容本身**：

1. **目录名与 frontmatter `name` 统一加 `godot-` 前缀**，避免与用户级技能重名。
   例：上游 `event-bus` → 本地 `godot-event-bus`。
2. **补 `allowed-tools` 字段**（WorkBuddy 惯例）：
   `allowed-tools: Bash(*), Read, Write, Edit, Grep, Glob`
3. **对引用未安装兄弟技能的文档追加「本机技能映射」表**，把上游技能名映射到本地实际技能名。
   涉及文件：`godot-brainstorming`、`godot-create-game-assets`、`godot-survival-crafting`、`godot-level-design`。
   例：正文写 `godot-resources` → 本机实际为 `godot-resource-pattern`。

## 两包重叠说明（引入时已去重，勿全装）

两个上游包在通用领域高度重叠，本项目按主题只保留一份：

| 主题 | 保留 | 弃用 |
|---|---|---|
| 3D 基础 | `godot-3d-essentials`（Prompter） | awesome-gamedev 的 `godot-3d-essentials` |
| 存档 | `godot-save-load`（Prompter） | `save-systems` |
| 性能 | `godot-optimization`（Prompter） | `performance-optimization` |
| 相机 | `godot-camera-system`（Prompter） | `camera-systems` |
| 输入 | `godot-input-handling`（Prompter） | `input-systems` |
| 物理 | `godot-physics-system`（Prompter） | `physics-tuning` |
| UI | `godot-ui`（Prompter） | `game-ui-ux` |

## 未引入的其它引擎技能

上游包含 Unity / Unreal / Roblox / Bevy / Phaser / PixiJS / three.js / LÖVE / pygame 的技能，
本项目为 Godot 4.7 + GDScript，已全部排除，不要按上游 README 整包安装。

## 上游源码副本

`../tmp/` 下保留了两个仓库的完整克隆（已删 `.git`），便于后续按需补装技能。
该目录已在 `.gitignore` 中排除。
