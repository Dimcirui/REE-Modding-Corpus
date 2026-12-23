---
id: s8-uv2-fbx-exporter-stutter
title: 角色 mod 在近距离射击、下雨、入水时严重卡顿
stage: S8_ingame
problem_type: 报错排查
knowledge_kind: 排错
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
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Troubleshooting #5"}
  - {type: 本项目作者, ref: "2026-08-08 校对 G29（判定：**对**，但重新定位）：「这里面也写到了『只有走 Blender → Noesis 的工作流才会遇到，用 RE Mesh Editor 不会。』，而**现在的主流工作流都是 RE Mesh Editor 了，所以这个不应当作为默认的原因**，而是一种只有走了 Blender → Noesis 传统工作流才有的可能。」"}
edges:
  root_cause_of: []
aliases: [卡顿, 掉帧, 下雨卡, 入水卡, 射击卡顿, UV2, 湿身效果卡, 血迹卡]
---

## 先说适用范围：**这条已经不是默认答案了**

作者 2026-08-08 的定位（判定为对，但要降权）：

> 「**现在的主流工作流都是 RE Mesh Editor 了，所以这个不应当作为默认的原因**，
>  而是一种**只有走了 Blender → Noesis 传统工作流才有的可能**。」

⇒ 判据：**回答"mod 导致卡顿"之前，先问一句「你是用 RE Mesh Editor 导出的吗」。**

| 用户的工作流 | 这条适用吗 |
|---|---|
| **RE Mesh Editor**（当今主流） | **不适用** —— 别往这条上引 |
| Blender → Noesis（传统） | 适用，且是很值得查的一条 |

这不是把本条降级为无用 —— 它的因果链仍然成立且极难自行发现，
**只是命中率随工具链迁移大幅下降了**。

## 症状

角色 mod 在**贴近射击敌人、下雨、进入水中**时出现严重卡顿。

## 原因（一条极难自行发现的因果链）

Blender **原生 FBX 导出器**会破坏 **UV2**（第二套 UV）的顶点数据。
而 RE Engine 用 UV2 承载**血迹与湿身效果**——UV2 损坏时这些效果的计算就会拖垮性能。

> 症状是**性能问题**，根因是**几何数据损坏**。这种跨领域因果链几乎不可能靠自己推出来，
> 是知识库价值最高的一类条目。

**只有走 Blender → Noesis 工作流才会遇到**，用 RE Mesh Editor 不会。

## 自检方法：可以亲眼看到损坏

把用 Blender 原生 FBX 导出器导出的 FBX 导入 Noesis，然后：

```
Tools > Data Viewer > Model > Meshes > 选任意 mesh 的 UV2
```

能直接看到 UV 的顶点数据是乱的。不用靠猜。

## 解决（三选一）

1. **改用 RE Mesh Editor 导出**——自动规避此问题（推荐）；
2. 用 **Better FBX Exporter** 插件导出 FBX；
3. **删掉第二套 UV**——Noesis 会从 UV1 自动重建，代价是血迹效果观感变差。

## 相关
[[s3-zero-weight-vertex-spikes]]
