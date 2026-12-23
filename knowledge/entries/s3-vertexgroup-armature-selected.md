---
id: s3-vertexgroup-armature-selected
title: 点了重命名顶点组但顶点组没有任何变化
stage: S3_vertexgroup
problem_type: 报错排查
knowledge_kind: 排错
game: [ALL]
engine: [RE_Engine, MT_Framework]
format: []
toolchain_era: current
audience_level: L2
severity: 效果缺失
necessity: 必须
confidence: 已验证
verified_by: 工具作者
status: current
last_verified: 2026-08
source:
  - {type: 工具作者, ref: "本项目作者的 ModPilot 文档 —— 讲的是 **ModPilot「重命名顶点组」按钮**的行为，属设计意图级（F185），见 REE-ModPilot/docs/user/plan.md#视频3-易错点"}
edges: {}
aliases: [顶点组没变, 重命名没反应, 改顶点组没用, 顶点组, 顶点组没变化]
---

## 症状

在通用标准转换区点击「重命名顶点组 [X+Y]」，顶点组名称没有任何变化。

## 原因

选中的是骨架对象（Armature），而不是网格对象（Mesh）。顶点组属于网格数据，
选中骨架时插件没有可操作的目标。

## 解决

选中**全部网格对象**（Mesh）后再执行。骨架不需要选中。

## 相关
[[s3-vertexgroup-name-occupied-old-suffix]]
