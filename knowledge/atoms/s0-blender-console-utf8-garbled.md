---
id: s0-blender-console-utf8-garbled
title: Blender 控制台中文显示乱码
stage: S0_env
problem_type: 环境配置
knowledge_kind: 操作
game: [ALL]
engine: [RE_Engine, MT_Framework]
format: []
toolchain_era: current
audience_level: L1
severity: 无影响
necessity: 必须
confidence: 已验证
verified_by: 插件行为
status: current
last_verified: 2026-08
source:
  - {type: 论坛帖, ref: "教程资料/新物理插件1.html（MHW Model Editor 发布帖·功能介绍）"}
  - {type: 本项目作者, ref: "2026-08-08 校对 G32（判定：**对**）"}
edges:
  requires: []
aliases: [控制台乱码, 中文乱码, 看不懂报错, blender_utf8_console]
---

## 症状

Blender 控制台输出的中文是乱码，看不懂插件的报错信息。

## 解决

先安装 `blender_utf8_console` 插件。这是使用中文版 MHW Model Editor 的前置条件。

## 为什么这条重要

它是排错的**元前提**：控制台乱码时用户无法提供有效报错原文，Agent 也就拿不到诊断信息。
任何需要用户「把报错贴过来」的排查流程都应先经过本原子。
