---
id: s3-zero-weight-vertex-spikes
title: 动画时模型局部拉出长尖刺
stage: S3_vertexgroup
problem_type: 报错排查
knowledge_kind: 排错
game: [MHWs, RE4, RE9]
engine: [RE_Engine, MT_Framework]
format: [mesh, mod3]
toolchain_era: current
audience_level: L3
severity: 显示异常
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
verification_status: 源码已定案
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Custom-Model-Importing-Guide Phase 3 & Critical Warnings"}
  - {type: 插件源码, ref: "RE-Mesh-Editor/modules/mesh/file_re_mesh.py:62-67（`SIX_WEIGHT_GAMES` 序数版 = {SF6, MHWILDS, MHS3, PRAGDEMO}，普通 6 / 扩展 12）· modules/mesh/blender_re_mesh.py:1016（**同名常量的另一处定义** = {\"SF6\",\"MHWILDS\",\"PRAG\"}，两处不一致且都不含 RE9）· modules/mesh/re_mesh_export_errors.py:247-274 · :313-325（InvalidWeights 的三条自检）"}
  - {type: 本项目作者, ref: "2026-08-08 校对：**「这个要取决于游戏，更新的游戏支持更高的权重，比如 wilds、re9、pragmata 都支持 12 权重总限值。」** —— 纠正了本条原来那句无条件的「最多 8 个权重」，方向是**往上**放宽而非收紧"}
edges: {}
aliases: [拉丝, 尖刺, 顶点飞出去, vertex spikes, 零权重, 权重上限是多少,
  6 权重, 8 权重, Wilds 权重上限, InvalidWeights]
---

## 症状

模型在游戏内做动作时，局部顶点被拉成长长的尖刺（俗称"拉丝"）。

## 原因

存在**零权重顶点**（没有被任何骨骼绑定的顶点）。播放动画时这些顶点缺少变换依据，
位置失控。

## 解决

导出前三件事必须做全：

1. **权重上限**：见下表 → Weights > Limit Total
2. **归一化**：Weights > Normalize All
3. **消除零权重顶点**

三件事可以一键做完：RE Mesh 面板的 `Limit Total and Normalize All Weights`。

## 「上限 8」不是一个通用数字——**上限随游戏而变，而且新游戏更高**

> 作者 2026-08-08：「这个要取决于游戏，**更新的游戏支持更高的权重**，
> 比如 **wilds、re9、pragmata 都支持 12 权重总限值**。」

| | 单顶点权重总限值 |
|---|---|
| 老一批（RE2 / RE3 / RE8 / RE4 / MHRSB…） | **8** |
| **MH Wilds · RE9 · Pragmata** | **12** |

**所以做 Wilds 时按 8 去做不是"安全"，是白白少用了 4 个权重。**
方向是**往上**的：新游戏放宽，不是收紧。

### 插件里这件事被拆成了两档，容易看反

源码把它写成「普通模式 / 扩展模式」两个上限，
`SIX_WEIGHT_GAMES` 那一档是 **普通 6 / 扩展 12**，其余是 **普通 8 / 扩展 16**。
作者说的 **12** 对应的是那一档的**扩展上限** ——
**别把里面的"6"当成"Wilds 的上限比别人低"**，那是普通模式的数，不是天花板。

而且插件的错误提示文字与常量对不上（提示只说「SF6 是 6」），
**两处 `SIX_WEIGHT_GAMES` 定义本身也不一致**：
一处是 `{SF6, MHWILDS, MHS3, PRAGDEMO}`，另一处是 `{"SF6","MHWILDS","PRAG"}`。
而 **RE9 两处都不在里面** —— 按作者的说法它该在。
实用含义：**RE9 上导出时插件可能不会按 12 去校验**，做 RE9 时自己盯紧这个数。

## 权重非法（`InvalidWeights`）的三条自检

零权重之外还有一类「权重非法」，源码给的排查顺序是：

1. 骨架**在不在**网格集合里；
2. 被刷到的骨头**是不是都在那个骨架上**（刷到不存在的骨头上最常见）；
3. Limit Total、Normalize All、**删掉没刷权重的顶点组**。

## 相关约束（同源）

- 绑定到 RE 骨架时用 `Ctrl+P` > **Armature Deform**，**不要**用 automatic weights；
- 权重迁移推荐设置：Mode = `Nearest Face Interpolated`，Layer = `By Name`；
  腿间与腋下通常需要手工补修；
- **不要用改变拓扑的雕刻工具**（dyntopo）——会破坏游戏网格。

## 跨引擎说明

8 权重上限 MT Framework 侧同样成立（黑话「8wt」）。
但**别把 MT 侧的「8wt」当成 RE 侧的通用值** —— RE 侧有上面那四个 6 权重的例外，
而 MT 侧（MHWI）没有这套分档。

## 相关
[[s8-uv2-fbx-exporter-stutter]]
