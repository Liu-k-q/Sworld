extends Node
## 全局事件总线（Autoload 名：EventBus）
##
## 约定：跨系统通信只走这里。发射方不知道谁在听，监听方不知道谁在发。
## 系统之间不互相 get_node()、不持有对方引用。
##
## 订阅方写法（先取一次初值，再连信号，避免错过 _ready 之前的广播）：
##     func _ready() -> void:
##         _on_stat_changed(Stats.hunger, Stats.hunger, 100.0)   # 先初始化一次
##         EventBus.stat_changed.connect(_on_stat_changed)
##
## 新增信号时只在这里加，不要在别处定义跨系统信号。

# --- 玩家 ---
signal player_spawned(player: Node3D)
signal player_died
signal player_respawned(player: Node3D)

# --- 生存属性（饥饿 / 口渴 / 体温 / 体力 / 生命）---
signal stat_changed(stat_id: StringName, value: float, max_value: float)
signal stat_depleted(stat_id: StringName)

# --- 资源与制造 ---
signal resource_gathered(item_id: StringName, amount: int)
signal item_crafted(recipe_id: StringName, amount: int)
signal recipe_unlocked(recipe_id: StringName)

# --- 家园建造 ---
signal building_placed(building_id: StringName, cell: Vector3i)
signal building_removed(building_id: StringName, cell: Vector3i)
signal building_upgraded(building_id: StringName, level: int)

# --- 角色成长 ---
signal experience_gained(amount: int)
signal level_changed(level: int)
signal ability_unlocked(ability_id: StringName)

# --- 世界 ---
signal day_phase_changed(phase: int)
signal game_time_changed(seconds: float)

# --- 战斗 ---
signal damage_dealt(target: Node3D, amount: float)
signal actor_killed(actor: Node3D)
