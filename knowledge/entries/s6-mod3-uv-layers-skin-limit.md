---
id: s6-mod3-uv-layers-skin-limit
title: 带骨架的网格最多 2 层 UV，3–4 层只有无骨架网格能用且必须带顶点色
stage: S6_export
problem_type: 兼容性
knowledge_kind: 参数
game: [MHWI]
engine: [MT_Framework]
format: [mod3]
toolchain_era: era_agnostic
audience_level: L3
severity: 效果缺失
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mod3/mod3_functions.py:676-700（UV3/UV4 仅在 armatureObj == None 且有顶点色时读取；无 UV1 报 NoUVMapOnSubMesh）"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mrl3/dict/block_format_dict.json（14 个 valid blocktype 中，全部 IASkin* 只有 1UV / 2UV 变体）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Mod3-Structure-Notes#vertex-structure（14 个 blocktype 一览表）"}
edges:
  exception_to:
    - target: s6-mod3-hard-limits
      dimension: asset_type          # 4 层 UV 是格式上限，带骨架的网格只能 2 层 —— 差异维度是**有无骨架**
  references: [s6-mod3-blocktype-selection]
aliases: [UV 层数, 4 层 UV, 2 层 UV, UV3, UV4, 第二套 UV, UV2 没了, 多套 UV, NoUVMapOnSubMesh,
  湿身 UV, 带骨架 UV 限制, uv, 几层 uv]
---

## 精确的上限

[[s6-mod3-hard-limits]] 里那句「mod3 最多 4 层 UV」**只对无骨架网格成立**。
按 blocktype 一览表（`reference/mod3-blocktypes.yaml`）：

| 网格类型 | 可用 UV 层数 | 附加条件 |
|---|---|---|
| **带骨架**（有权重，`IASkin*`） | **1 或 2** | — |
| 无骨架（`IANonSkin*`） | 1 或 2 | — |
| 无骨架 + 顶点色 | 1 / 2 / 3 / **4** | 3 层以上**必须**同时带顶点色 |

**角色模型的可动部分全都带骨架，所以实际能用的就是 2 层。**

## 源码里的对应实现

```python
if len(evaluatedData.vertex_colors) > 0:
    ...
    if armatureObj == None:   # 仅在网格对象有顶点色，且没有骨架时尝试获取 UV3 和 UV4
```

即：**有骨架时插件根本不去读第 3、4 层 UV**——不报错，直接静默忽略。
这是最容易踩的形态：你在 Blender 里做了 4 套 UV，导出没有任何提示，进游戏发现只有 2 套生效。

## 下限也有

**每个网格至少要有 1 层 UV**，否则报 `NoUVMapOnSubMesh`。
没有任何 blocktype 是零 UV 的。

## 顶点色只能 1 层

同理，`Color` 在所有 blocktype 里都只出现一次（4 字节）。第 2 层顶点色无处可放。

## 为什么这条是 `exception_to` 而不是修正

[[s6-mod3-hard-limits]] 说的「4 层」本身没错——格式确实存在 4 层 UV 的 blocktype。
它只是**没有说明适用范围**。按规则，这属于范围限定（`exception_to`），
不是依据错误（`superseded_by`）。

## 相关
[[s6-mod3-hard-limits]] · [[s6-mod3-blocktype-selection]] · [[s6-mesh-validation-errors]]
