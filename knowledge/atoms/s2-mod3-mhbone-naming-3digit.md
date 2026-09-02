---
id: s2-mod3-mhbone-naming-3digit
title: MhBone_XXX 必须是严格三位数字并补零——MhBone_4 不合法，要写 MhBone_004
stage: S2_skeleton
problem_type: 操作步骤
knowledge_kind: 操作
game: [MHWI]
engine: [MT_Framework]
format: [mod3, ctc, ccl]
toolchain_era: current
audience_level: L2
severity: 效果缺失
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/ccl/ccl_functions.py:160 · modules/ccl/ccl_operators.py:60,72 · modules/ctc/ctc_operators.py:1168（三处同一个正则 ^MhBone_\\d{3}$，注释写「严格匹配」）· modules/ccl/file_ccl.py:60-61（写文件时 str(id).zfill(3)）"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mod3/mod3_export_errors.py:179-182 · blender_mod3.py:288（报错文案与 511 上限）"}
edges:
  root_cause_of: [s4-mod3-physics-bone-id-range-150]
aliases: [MhBone, MhBone_, 骨骼命名, 骨骼名称格式, 补零, zfill, 三位数, MhBone_004, MhBone_150, 骨骼名字不对, 创建碰撞失败, 骨骼后缀]
---

## 规则

骨骼名必须完全匹配：

```
^MhBone_\d{3}$
```

三条含义，每一条都会卡人：

| 要求 | 合法 | 不合法 |
|---|---|---|
| **恰好三位数字** | `MhBone_004` | `MhBone_4`、`MhBone_04` |
| **不能有后缀** | `MhBone_150` | `MhBone_150.001`（Blender 复制骨骼自动加的） |
| **不能有前缀/别名** | `MhBone_070` | `MhBone_070_L`、`Bone_Waist` |

写文件时插件用 `str(id).zfill(3)`，所以**读出来的一定是补零的**——
问题只出在你自己新建或重命名骨骼的时候。

## 为什么这条值得单独记

这个正则在**三个模块里各出现一次**（mod3 / ctc / ccl），
意味着它会以三种不同的报错形态出现：

- 导出 mod3 时：「骨骼名称不符合 MhBone_xxx 格式」；
- 创建 ctc 链时：链里有不合格命名的骨骼 → 拒绝创建；
- 创建 ccl 碰撞时：「所选骨骼的名称必须为 MhBone_xxx 的格式」——
  **选中骨骼却点不动创建碰撞按钮**，最容易被当成插件坏了。

## `MhBone_150.001` 是最高频的一种

Blender 里复制骨骼（Shift+D）或合并骨架时会自动加 `.001` 后缀。
**这个后缀让名字直接不匹配**，而 Blender 界面上看起来只是多了三个字符。

裙摆/头发这类需要一串骨骼的场合尤其容易踩到——
你复制了一条链，整条链的名字全带上了后缀。
MHWME 有「把一条链里的骨骼批量重命名成 `MhBone_xxx` 格式」的功能，用它而不是手改。

## 顶点组名 = 骨骼名

权重与骨骼是**靠同名关联的**：网格上的顶点组必须与骨架里的骨骼**同名**，
即顶点组也要叫 `MhBone_XXX`。

所以这条命名规则不只影响骨架，**也影响顶点组**：
顶点组名带 `.001` 后缀 → 关联不上那根骨骼 → 那部分权重等于没刷。

> 旧流程的做法是「新建一个顶点组，命名成与原网格的骨骼相同」
> ——原理一样，只是当年的骨骼名是 `Bone.003` 这类旧命名。

## 数字部分的取值

- 上限 **511**（超了报「name suffix index exceeds the maximum limit of 511」）；
- 自定义物理骨骼常用 **150–199**，身体部位可超出到 **256–511**
  → [[s4-mod3-physics-bone-id-range-150]] · [[s4-mod3-body-physics-bones-beyond-199]]；
- **编号 255 本身合法**（哨兵 255 在重映射表的**值**里，不在编号里）。
  真正的天花板是**骨骼总数 255 根** → [[s2-mod3-bone-count-limit-255]]。

## 相关
[[s4-mod3-physics-bone-id-range-150]] · [[s2-mod3-bone-count-limit-255]] ·
[[s2-mod3-bone-function-two-tables-conflict]]
