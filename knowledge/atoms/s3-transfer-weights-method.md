---
id: s3-transfer-weights-method
title: 权重迁移怎么做（两种方法，最佳是组合用）
stage: S3_vertexgroup
problem_type: 操作步骤
knowledge_kind: 操作
game: [MHWs, RE4, RE9]
engine: [RE_Engine]
format: [mesh]
toolchain_era: current
audience_level: L3
severity: 显示异常
necessity: 必须
confidence: 已验证
verified_by: 领域作者判断
status: current
verification_status: 只能实测
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Custom-Model-Importing-Guide#rigging-basics"}
  - {type: 本项目作者, ref: "2026-08-08 校对 G26（判定：**部分对**）：「实际我个人用更多的是雕刻使模型差不多形状后用 data transfer（权重传递）」"}
edges:
  requires: [s3-clear-parent-before-transfer]
aliases: [Transfer Weights, Nearest Face Interpolated, By Name, Vertex Weight Mix, 权重怎么迁, 刷权重]
---

## 方法 A：重命名顶点组

把自己模型的顶点组名改成与原模型相近的名字。骨骼结构略有差异、需要把多个权重相加时，
用 **Vertex Weight Mix 修改器**合并。

## 作者自己更常用的是第三条路：**先雕形状，再 data transfer**

本项目作者 2026-08-08 校对 G26（判定 **部分对**）：

> **「实际我个人用更多的是雕刻使模型差不多形状后用 data transfer（权重传递）。」**

⇒ 这条改的是**顺序与重心**，不是否掉下面的设置：

| 我原来写的 | 作者的实际做法 |
|---|---|
| 两种方法**组合**用（改名 + Vertex Weight Mix / Data Transfer） | **先用雕刻把自己的模型改到和目标差不多的形状，再做一次 data transfer** |

为什么这个顺序更省事：**data transfer 是按空间距离找对应的**
（下面的 `Nearest Face Interpolated` 就是空间匹配）——
⇒ **形状越接近，传出来的权重越准**。
形状差很多时，再怎么调 data transfer 的选项都补不回来，
**而"改名 + 手工合并权重"是在为形状不匹配打补丁。**

所以推荐顺序应当是：**① 雕形状 → ② data transfer → ③ 手工补修**，
把改名/Vertex Weight Mix 当作骨骼结构确实不同时才用的手段。

优点：**可脚本化**。要从同一个来源游戏移植多个模型时，这条路能批量做。

## 方法 B：Transfer Weights

1. 先把**原始 mesh 的所有网格 `Ctrl + J` 合并**成一个 —— 这样结果明显更好
2. 先选合并后的原始网格，**再**选要接收权重的网格
3. 切到 **Weight Paint** 模式 → `Weights > Transfer Weights`
4. 设置：**Mode = `Nearest Face Interpolated`**，**Layer = `By Name`**

## 迁移前先锁住物理骨的顶点组

如果模型有物理骨，在顶点组列表里点它们旁边的**锁图标**锁定，
否则 Transfer Weights 会把这些物理骨权重一起改掉。

## 最佳实践：两种方法组合

先用重命名把能对上的顶点组处理掉，剩下对不齐的再用 Transfer Weights。
这样能省掉手部这类最难刷的部位。

> 但**没有免刷权重的路**。腿间与腋下几乎总要手工修。
> 边改姿态边找问题区域，是发现漏刷的有效办法。

模型与原模型形状越接近，迁移效果越好。

## 相关
[[s3-clear-parent-before-transfer]] · [[s3-find-zero-weight-vertices]] · [[s1-pose-must-precede-skeleton-align]]
