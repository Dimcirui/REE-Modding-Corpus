---
id: s0-identify-rt-vs-nonrt-version
title: 怎么判断自己装的是 RT 版还是 Non-RT 版
stage: S0_env
problem_type: 兼容性
knowledge_kind: 概念
game: [RE2, RE3, RE7]
engine: [RE_Engine]
format: []
toolchain_era: era_agnostic
audience_level: L1
severity: 崩溃/黑屏
necessity: 必须
confidence: 已验证
verified_by: 领域作者判断
status: current
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Converting-RE-Engine-mods-from-Non-RT-to-RT#identifying-the-game-version"}
  - {type: 本项目作者, ref: "2026-08-08 校对 G11（判定：**对**）"}
edges: {}
aliases: [dx11_non-rt, RT 版, 非 RT, 光追版, 版本怎么看, Game Version & Betas]
---

## 判据：看 Steam 库里的标题

| 库中显示 | 版本 |
|---|---|
| `Resident Evil 2` | **RT 版**（DirectX 12 / 光线追踪） |
| `Resident Evil 2 [dx11_non-rt]` | **Non-RT 版**（DirectX 11） |

**没有 `[dx11_non-rt]` 后缀的就是 RT 版。** RE2 / RE3 / RE7 三作都是这个规则。

## 关键前提

> **不手动降级的话，你装的一定是 RT 版。** RT 是默认。

切换方式：右键游戏 → **Properties > Game Version & Betas**。

## 为什么这条是环境类知识而不是小细节

RE2 / RE3 的 RT 更新是**完全独立的构建**，不是补丁。两个版本的资产互不兼容——
装错版本做的 mod 完全不工作，甚至崩溃。做任何事之前先确认版本。

## 例外

**RE7 的 Non-RT 版本不被大多数 modding 工具支持**，因此被排除在 Non-RT ↔ RT 转换流程之外。

## 相关
[[s7-natives-x64-vs-stm]] · [[s6-mesh-version-dropdown-conversion]] · [[s5-mdf-cannot-convert-across-games]]
