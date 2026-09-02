---
id: s9-ree-content-editor-file-search
title: 反查「哪些 MDF 用了这个 shader」——REE Content Editor 的 File Search
stage: S9_advanced
problem_type: 效率技巧
knowledge_kind: 操作
game: [RE2, RE3, RE4, MHWs, RE9]
engine: [RE_Engine]
format: [mdf2, mmtr]
toolchain_era: current
audience_level: L4
severity: 无影响
necessity: 可选
confidence: 经验
verified_by: 领域作者判断
status: current
verification_status: 待查证
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Converting-RE-Engine-mods-from-Non-RT-to-RT#finding-specific-materials"}
  - {type: 本项目作者, ref: "2026-08-08 校对 G33（判定：**没人知道**）：作者未用过这个工具 —— 本条仍只有社区 wiki 一个来源"}
edges:
  requires: [ree-content-editor]
aliases: [File Search, 反查材质, 找用了这个 shader 的 MDF, Configure games, mmtr 反查]
---

## 能做什么

按 **master material（`.mmtr`）文件**或**贴图路径**，反查出游戏里**所有**使用它的 MDF 文件。

这解决的是一个很实际的问题：想用某个 shader，但不知道游戏里哪个现成 MDF 用了它、可以拿来当基底。

## 来源状态：**本项目作者没用过这个工具**

2026-08-08 校对 G33 的判定是 **没人知道**。
⇒ 本条仍然只有**社区 wiki 一个来源**，`verification_status: 待查证`。

回答用户时说清：**这是文档里的说法，我们没有实际验证过。**
尤其不要把它当成"推荐工具"去引导 —— 一旦功能不存在或位置变了，
用户会在一个我们没验证过的路径上浪费时间。

## 配置（有个必踩的坑）

1. **Game > Configure games**
2. `Games` 下拉选系列（如 Resident Evil）→ 选具体条目（如 **Resident Evil 2 (RT)**）
3. 设 **Game Path**（游戏安装目录）与 **File List**（`.list` 文件，可与 REasy 共用同一份）
4. **必须关闭 REE Content Editor，配置才会生效**

## 查询

重新打开 → **Windows > File Search** → **先把类型选成 `MDF2`** → 输入查询 → `Search`。

> 路径太长看不到 `Copy` / `Open` 按钮时，把 File Search 窗口拉宽。

找到想用的材质 → `Open` 在编辑器里打开 → `Save As` 存到任意位置。

## 配套策略

> **总是在你要转入的那个游戏里，找一个用了相似材质的现有 MDF 作基底。**

这是 [[s5-mdf-cannot-convert-across-games]] 的正解——不转换，而是就地找替代。

## 相关
[[s5-mdf-cannot-convert-across-games]] · [[s_extract-reasy-pak-browser-selective]]
