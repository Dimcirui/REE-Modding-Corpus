---
id: s5-mrl3-sampler-cbuffer-unknown
title: mrl3 的 sampler 与 cbuffer 是什么（结构已明，部分语义仍未知）
stage: S5_material
problem_type: 原理概念
knowledge_kind: 概念
game: [MHWI]
engine: [MT_Framework]
format: [mrl3]
toolchain_era: era_agnostic
audience_level: L4
severity: 崩溃/黑屏
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 本项目作者, ref: "2026-08-21 作者确认：`null_RMT` 的实际数值是纯红色，即 R=1 / G=0 / B=0。按 [[s5-mrl3-rmt-channels]] 的通道语义（R=粗糙度、G=金属度白=金属、B=半透）换算，等于粗糙度拉满、非金属、不半透——这正是让一个 RMT 槲位『看起来像没接』所需要的中性组合。"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mrl3/mrl3_properties.py:178-208（Mrl3MapPG / Mrl3SamplerPG / Mrl3PropPG）· blender_mrl3.py:190-194 · dict/propname.py 首行注释"}
  - {type: 论坛帖, ref: "教程资料/旧材质教程.html（原始记录：作者当时不知道 sampler/cbuffer 是什么）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Interesting-and-Important-Mrl3（SS 项注释：samplers 并不接收贴图）"}
edges:
  references: [s5-mrl3-param-naming-convention]
  analogous_to: [s5-null-textures-never-blank]
aliases: [sampler, cbuffer, Unknowns, 这几个参数是什么, 能不能改, 采样列表, Constant Buffer, sampler binding, null_black, null_RMT, null_NM, 文件坏了, mrl3 打不开, 关掉一个贴图槽]
---

## 最要紧的一条：绝对不要改 sampler binding

旧文的原话是**「It is very important you do not mess with the sampler bindings」**，
后果是：

> **往往会导致整个文件损坏，必须从头再做一遍。**

这比「改了没效果」严重得多 —— 它**没有可回退的中间状态**。
所以本原子 `severity: 崩溃/黑屏`、`necessity: 必须`：
你不需要懂 sampler 是什么，但**必须知道别碰**。

### 顺带：不想用某个 binding 时绑 null 贴图

这才是"关掉一个贴图槽"的正确做法——**不是清空路径**（那会炸），
而是绑到专门的 null 贴图上：

| 用哪个 null | 场合 | 数值 |
|---|---|---|
| `null_black` | 一般情况 | 纯黑 |
| **`null_RMT`** | RMT 类 binding | **纯红色，即 R=1 / G=0 / B=0**——按 [[s5-mrl3-rmt-channels]] 的通道语义，等于**粗糙度拉满、非金属、不半透**（2026-08-21 本项目作者确认） |
| **`null_NM`** | 法线类 binding | 未在本条登记 |

**某些 binding 需要专用的 null**，不能一律用 `null_black`。
这与 RE 侧「路径绝不能留空」是同一个模式
→ [[s5-null-textures-never-blank]]。

（出处：Walkthrough-of-a-Weapon-Import 的 Materials 一节。）

## 本原子的来历：从「完全不知道」到「结构已明」

旧材质教程里的原话是「sampler 和 cbuffer 我也不知道是什么，只知道不要碰」。
这条曾是我们最早的一条 `未知` 护栏原子。**插件源码解答了其中的结构部分。**

## cbuffer = Constant Buffer（常量缓冲区）

它不是某个参数，而是**参数的分组容器**——图形 API 里向着色器传递常量的标准结构。
mrl3 里的分组名形如：

```
CBMaterialCommon__disclosure
CBSpeedTreeCollision__disclosure
CBMhMaterialIvyFloorLocal__disclosure
CBMhMaterialSlantFloorLocal__disclosure
```

`CB` 前缀 = Constant Buffer，`__disclosure` 是 UI 折叠标记（它们是**组头，不是参数**，
所以被排除在参数名集合之外）。

所以「不要碰 cbuffer」的准确含义是：**不要动参数的分组结构**，
而组内的具体参数是可以改的（→ [[s5-mrl3-param-naming-convention]]）。

## sampler：存的是整数索引，不是路径

关键在于 sampler 与贴图槽（Map）的**数据类型不同**：

| | 数据类型 | 含义 |
|---|---|---|
| **Map**（贴图槽） | 字符串，**上限 256 字符** | 贴图**路径** |
| **Sampler** | **非负整数** | 某个**索引**，不是路径 |

两者都带 `name` 与 `code`，`code` 是 `resourceDict` 里的**哈希键**。
即：sampler 是资源字典里的一项，值是个整数。

**结论：sampler 不是"另一种贴图"**，它是采样器状态的索引引用。
这解释了为什么改它会出问题——它指向的是一张表里的条目，随便改就指飞了。

## 一个独立来源的印证

旧流程 wiki 在描述瀑布材质的资源绑定时，对 `SS` 项的注释是：

> "**Do Not Touch This, This are samplers they aren't actually taking a texture.**"
> （别碰，这些是 samplers，它们其实并不接收贴图。）

这与源码结论**完全一致**：sampler 不是贴图槽。
两个**互相独立**的来源（旧社区实践 + 插件源码）得出同一结论，
置信度比任何单一来源都高。

## 仍然未知

- **整数具体指向什么**（采样器状态表在哪、有哪些合法值）源码未体现；
- `Unknowns` 区的字段仍无资料；
- mod3 侧还有一批 `Mod3_Header_Unkn1..5` / `unknAttrFlag1/2` / `unknByte1/2` / `ver32Unknown*`
  等命名即「未知」的字段。

**所以「不要碰」这条经验仍然有效**——只是现在我们知道了它为什么危险，
以及边界在哪（分组结构与 sampler 索引别动，组内参数可以调）。

## 待查证

`resourceDict` 的构造处（`file_mrl3.py`）应能看出 sampler 索引的取值范围与来源。

## 相关
[[s5-mrl3-param-naming-convention]] · [[s5-mrl3-texture-slot-albedo]]
