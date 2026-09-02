---
id: s5-roughness-invert-forgotten
title: 材质光泽异常（过亮或过暗）——粗糙度忘记反相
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
verified_by: 游戏内实测
status: current
last_verified: 2026-08
source:
  - {type: 游戏内实测, ref: "本项目作者制作教程视频时的实测记录（ModPilot 文档 plan.md）—— 粗糙度反相是**通用材质事实**，不是 ModPilot 自身行为，见 REE-ModPilot/docs/user/plan.md#视频5-易错点"}
edges: {}
aliases: [光泽不对, 太亮了, 太暗了, 粗糙度反相, 平滑度, 光泽度]
---

## 症状

材质在游戏内光泽异常，整体过亮或过暗。

## 原因

来源贴图存的是**平滑度/光泽度**（smoothness/glossiness），而游戏要的是**粗糙度**（roughness）。
两者是互为反相的关系。

## 解决

在 MDF2 处理器中为粗糙度输入**选择正确来源通道 + 开启反相**。

同类陷阱：

| 来源贴图实际内容 | 正确做法 |
|---|---|
| R 通道存平滑度 | 选 R 通道 + **反相** = 粗糙度 |
| A 通道存绝缘度（dielectric） | 选 A 通道 + **反相** = 金属度 |
| 金属度贴图 A 通道存 AO | 直接选 A 通道，**不反相** |

## 相关
[[s5-normal-gl-dx-flip]]
