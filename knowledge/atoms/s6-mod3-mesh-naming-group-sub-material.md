---
id: s6-mod3-mesh-naming-group-sub-material
title: mod3 的网格命名是 Group_X_Sub_Y__材质名——与 RE Mesh 侧完全同构
stage: S6_export
problem_type: 原理概念
knowledge_kind: 概念
game: [MHWI]
engine: [MT_Framework]
format: [mod3, mrl3]
toolchain_era: current
audience_level: L2
severity: 显示异常
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mod3/mod3_functions.py:226（导入命名 f\"{LODNum}Group_{groupID}_Sub_{submeshIndex}__{materialName}\"）· :213（LODNum = \"LOD_{n}_\"，仅在导入全部 LOD 时加）· :573-590（parseMeshGroupID 从名字里正则取 Group_(\\d+)）"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mod3/mod3_operators.py:126-175（Rename Meshes 一键改名，示例 Group_0_Sub_0__Ch_Pl_Standard_Mt__1；取不到 groupID 时落回 0，取不到材质名时写 NO_MATERIAL）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Basics-of-Exporting-Files-Into-the-.mod3-Format（旧命名示例：swo001 000 LOD1）"}
edges:
  analogous_to: [s6-re-mesh-naming-group-sub-material]
  references: [s6-mod3-mesh-visible-condition-sheathed]
aliases: [网格命名, mod3 网格名, Group_0_Sub_0, 双下划线, LOD_0_, Rename Meshes, NO_MATERIAL, 网格名怎么起, 网格改名]
---

## 格式

```
[LOD_<层级>_]Group_<组号>_Sub_<子号>__<材质名>

例：Group_0_Sub_0__Ch_Pl_Standard_Mt__1
    LOD_1_Group_0_Sub_2__Ch_PL_Hair_Mt__00
```

| 部分 | 含义 |
|---|---|
| `LOD_<n>_` 前缀 | **只在「导入全部 LOD」时才有**；只导主 LOD 时没有前缀 |
| 组号 Group | 从名字里正则解析（`Group_(\d+)`）。**解析不到就落回 0** |
| 子号 Sub | 子网格序号，防重名 |
| 材质名 | **必须与 mrl3 里的材质名一致**；没有材质时插件写 `NO_MATERIAL` |
| 分隔符 | 材质名前是**两个下划线** `__` |

> 材质名本身也可能带 `__`（如 `Ch_Pl_Standard_Mt__1`），
> 所以**不能靠 `__` 反向切分**名字——插件是从左往右解析的。

## 与 RE Engine 侧完全同构

```
RE:  Group_<组号>_Sub_<子号>__<材质名>     例：Group_0_Sub_1__pl307_body
MT:  Group_<组号>_Sub_<子号>__<材质名>     例：Group_0_Sub_0__Ch_Pl_Standard_Mt__1
```

**结构、分隔符、语义位置全部一致** → [[s6-re-mesh-naming-group-sub-material]]。

> 但要注意这**不是引擎层面的巧合**：mod3 与 mesh 是两种完全不同的格式。
> 这是**工具链层面的统一** —— MHW Model Editor 采用了与 RE-Mesh-Editor
> 相同的命名约定，好让两边的操作习惯能互通。
>
> **可以互通的**：命名习惯、`__` 分隔符、"材质名必须与材质文件一致"这条规则。
> **不可互通的**：组号的具体语义（见下）、材质名的取值空间。

## 这是旧命名被取代的一例

旧流程（Asterisk 插件）导入出来的网格名是：

```
swo001 000 LOD1          ← 文件名 + 索引 + LOD
```

**没有组号，也没有材质名。** 那套命名里材质关联是靠别处记录的。

现在**材质关联写在名字里**——所以改错网格名会直接导致材质对不上
（RE 侧同样的错会得到橙白棋盘 → [[s8-checkerboard-material-mismatch]]）。

## 别手改，用一键改名

MHWME 有 **`Rename Meshes`**（`WM_OT_Mod3_RenameMeshToMHWFormat`）：
按选中网格的第一个材质自动生成合规名字，并自动排 `Sub` 序号。

它有两个落回行为值得知道：

- 名字里解析不到 `Group_数字` → **groupID 落回 0**（会打印提示，但不报错）；
- 网格没有材质 → 材质名写 **`NO_MATERIAL`**。

**这两种落回都不会阻止导出**，但结果多半不对——
`NO_MATERIAL` 在 mrl3 里找不到对应材质。

## 相关
[[s6-re-mesh-naming-group-sub-material]] · [[s6-mod3-mesh-visible-condition-sheathed]] ·
[[s6-mod3-blocktype-selection]] · [[s5-mrl3-master-material-type-vs-instance-name]]
