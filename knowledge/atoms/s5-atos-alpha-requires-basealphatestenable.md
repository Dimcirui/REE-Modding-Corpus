---
id: s5-atos-alpha-requires-basealphatestenable
title: 贴图做了透明但游戏里不透明——MDF 里没开 BaseAlphaTestEnable
stage: S5_material
problem_type: 报错排查
knowledge_kind: 排错
game: [MHWs, RE4, RE9]
engine: [RE_Engine]
format: [mdf2, tex]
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
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Custom-Texture-Setup-Guide"}
  - {type: 插件源码, ref: "RE-Mesh-Editor/modules/mdf/file_re_mdf.py:65-97（MDFFlags_bits：BaseAlphaTestEnable 是 flag int32 的**第 1 位**，同组还有 AlphaMaskUsed/ForcedAlphaTestEnable/AlphaTestEnable）· :99-122（MDFFlagsB_bits：AlphaUsed 等）· :339-344（**flagsB 只在 version ≥ 31 时才读**）"}
edges:
  references: [s5-unused-channels-must-be-white]
aliases: [BaseAlphaTestEnable, 透明不生效, 镂空没用, alpha 不透明, 半透明做不出来,
  AlphaTestEnable, ForcedAlphaTestEnable, AlphaMaskUsed, AlphaUsed,
  找不到这个 flag, 材质 flag 在哪]
---

## 症状

按规范把 Alpha 透明图放进了 ATOS / ATOC / ACOT 的 R 通道，但游戏里模型仍然不透明。

## 原因

**贴图只是数据，透明还需要材质开关。** 必须在 MDF 里启用材质 flag
**`BaseAlphaTestEnable`**，而且**所用的材质本身要支持透明**。

## ATOS / ATOC / ACOT 的通道布局

| 通道 | 放什么 |
|---|---|
| R | **Alpha 透明图** |
| B | 环境光遮蔽（AO） |
| 其余未使用通道 | **全部留纯白** → [[s5-unused-channels-must-be-white]] |

（三种类型的 G / A 通道语义不同，查
[reference/re-texture-types.yaml](../../reference/re-texture-types.yaml)）

## 但 `BaseAlphaTestEnable` 不是唯一那个开关

源码里材质 flag 是一个 int32 的位域，**和 alpha 相关的位有五个**：

| 位 | 名字 | 在哪些版本有 |
|---|---|---|
| 1 | **`BaseAlphaTestEnable`** | 全部 |
| 7 | `AlphaMaskUsed` | 全部 |
| 25 | `ForcedAlphaTestEnable` | 全部 |
| 26 | `AlphaTestEnable` | 全部 |
| flagsB 位 1 | `AlphaUsed` | **仅 version ≥ 31** |

插件自己就是**三选一**判断的（`blender_re_mesh_mdf.py:455`）：

```python
hasAlpha = (mdfMaterial.flags.flagValues.BaseAlphaTestEnable
            or mdfMaterial.flags.flagValues.AlphaTestEnable
            or mdfMaterial.flags.flagValues.AlphaMaskUsed)
```

判据：**`BaseAlphaTestEnable` 已经开了还是不透明时，去看另外两个。**
原文只提第一个，实践中三个任一都算"这个材质有 alpha"。

**第二组 flag（flagsB）在 RE2 / RE3 / RE8 / RE2RT / MHRSB 上根本不存在** ——
源码只在 `version >= 31` 时才读它。
所以「照着 RE4 的教程去 RE3 里找 `AlphaUsed`」必然找不到，
**不是你没找到，是那个字段在那个版本里没有。**

## 别手算 flag 整数

那个 int32 里夹着两个**非布尔**字段：`TessFactor`（5 位）与 `PhongFactor`（8 位），
合起来占 13 位。**把 flags 当纯位掩码去异或翻转会把这两个数值改坏，且不报错。**
要改 flag 就用插件的属性面板。

位定义全表见
[reference/re-mdf2-versions-and-flags.yaml](../../reference/re-mdf2-versions-and-flags.yaml)

## 排查顺序

1. R 通道确实是 Alpha 透明图？
2. MDF 里 `BaseAlphaTestEnable` 开了吗？←**最常漏的一步**
3. 该版本有没有 `flagsB`？（< 31 就别找 `AlphaUsed` 了）
4. 该材质支持透明吗？（不支持的材质开了 flag 也没用）

## 相关
[[s5-unused-channels-must-be-white]] · [[s5-albm-albd-channel-setup]]
