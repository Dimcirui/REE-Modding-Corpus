---
id: s6-export-target-collection
title: 导入了多个 mesh 时，导出必须设 Target Collection
stage: S6_export
problem_type: 报错排查
knowledge_kind: 排错
game: [MHWs, RE4, RE9]
engine: [RE_Engine]
format: [mesh, mdf2]
toolchain_era: current
audience_level: L2
severity: 效果缺失
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
verification_status: 源码已定案
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Custom-Model-Importing-Guide#testing-in-game"}
  - {type: 插件源码, ref: "RE-Mesh-Editor/modules/mesh/re_mesh_export_errors.py:124-131（NoMeshesInCollection 的修法原文：指定一个含网格的目标集合，**或者留空并把网格与骨架都移进 Scene Collection**）· :133-140（MoreThanOneArmature：一个集合只能有一个骨架）"}
edges: {}
aliases: [Target Collection, 导出了错的模型, 导出内容不对, 多个 mesh,
  NoMeshesInCollection, 留空会怎样, Scene Collection]
---

## 症状

导出的 mesh / mdf2 内容不是想要的那个模型。

## 原因

场景里导入了**多个 mesh 文件**（各自在自己的集合里），导出器不知道该导哪一个。

## 解决

导出选项里设 **`Target Collection`**，指向要导出的那个 `.mesh` / `.mdf2` 集合。

只导入了一个 mesh 时不必设，用默认设置即可。

## 「留空」不是"随便导一个"，是有确切含义的

源码里 `NoMeshesInCollection` 这条错误的修法原文是二选一：

> 指定一个**含网格的**目标集合，**或者留空并把网格与骨架都移进 Scene Collection**。

⇒ **留空 = 导出 Scene Collection**。所以「留空导出了空文件 / 报没有网格」时，
真正的问题是**东西不在 Scene Collection 里**，而不是"必须填这一栏"。

另一条相关的硬约束：**一个集合里只能有一个骨架**（`MoreThanOneArmature`）。
这个坑常出现在"把两个模型导进同一个集合想合并"的时候。

导出会被拦下的全部 19 种原因见
[reference/re-mesh-export-errors.yaml](../../reference/re-mesh-export-errors.yaml)

## 顺带：导出去哪里

导到 Fluffy mod 文件夹里**与它在 chunk 里相同的路径**下
→ [[s7-package-natives-mirror-structure]]

`File > Export > RE Mesh/MDF`，其余用默认设置。

## 相关
[[s7-package-natives-mirror-structure]] · [[s7-create-mod-workspace]]
