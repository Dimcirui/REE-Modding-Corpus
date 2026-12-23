---
id: s0-blender-version-requirements
title: Blender 该用哪个版本（低版本会少功能，4.2 装插件的位置也变了）
stage: S0_env
problem_type: 环境配置
knowledge_kind: 操作
game: [MHWs, RE4, RE9]
engine: [RE_Engine]
format: []
toolchain_era: current
audience_level: L1
severity: 效果缺失
necessity: 必须
confidence: 已验证
verified_by: 领域作者判断
status: current
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Custom-Model-Importing-Guide#setting-up"}
  - {type: 本项目作者, ref: "2026-08-08 校对 G31（判定：**对**）"}
  - {type: 插件源码, ref: "Modding-Toolkit/core/compat.py:1-51（模块 docstring 与各版本能力开关），`arbiters/Modding-Toolkit` `4ef1dbd`。这份文件是插件自己「哪个功能需要哪个 Blender 版本」的唯一权威来源，给出了一条具体、可验证的门槛：**「打包材质」（packed shader）这整个功能需要 Blender 4.0 以上**（`MTK_SHADER_AVAILABLE = HAS_NODE_PANELS and HAS_NODE_INTERFACE`，两者都要求 `_V >= (4, 0, 0)`），因为它依赖 `node_tree.interface.new_panel()`（4.0 起才有的、给节点组做可折叠 socket 分组的接口）——没有这个接口，打包材质节点组里 PBR 与各槽位的 socket 就没法在视觉上分组，而这正是这个布局设计的核心目的。文档字符串明确了处理低于门槛版本时的策略：**功能直接隐藏（register 提前返回、面板/算子的 poll 返回 False），不做跨版本兼容分支**——所以在 3.x 或早期 4.x 上，打包材质相关的按钮/面板会**完全不出现**，不会报错、也不会有任何提示说「版本太低」。"}
edges:
  requires: [blender, re-mesh-editor]
  references: [s5-toolkit-packed-shader-panel-neutral-combine]
aliases: [Blender 版本, 2.93, 4.2.1, 装插件在哪, Install Addon 找不到, 拖放导入,
  打包材质需要4.0, MTK_SHADER_AVAILABLE, node_tree.interface.new_panel, 找不到打包材质按钮]
---

## 版本要求

| 版本 | 状况 |
|---|---|
| **< 2.93** | 不支持 |
| **2.93+** | RE Mesh Editor 最低要求 |
| **4.1+** | 可**拖放** mesh / dds / tex 到 3D 视口直接导入或转换 |
| **4.2.1+** | **推荐**。部分功能只在较新版本可用 |

（Modding-Toolkit 侧推荐 4.3.2）

## 具体哪个功能卡在哪个版本：打包材质需要 4.0+

Modding-Toolkit 的「打包材质」（packed shader）功能整个需要 **Blender 4.0 以上**——
它依赖 4.0 才有的节点组「可折叠 socket 分组」接口，没有这个接口，打包材质节点组里
PBR 参数和各贴图槽位的 socket 就没法在视觉上分开。

**版本不够时这个功能会直接从界面上消失**，不报错、也不会提示「你的版本太低」——插件
的策略是隐藏不满足条件的功能，而不是做跨版本兼容分支。遇到「教程里提到的打包材质
按钮/面板，我这边完全找不到」，先检查 Blender 版本是不是低于 4.0。

## 装插件的位置随版本变了 —— 常见卡点

`Edit > Preferences > Addons`，然后：

- **Blender 4.2**：点**右上角的下箭头** → `Install`
- **4.2 之前**：`Install` 按钮直接在右上角

装完**记得勾上插件旁边的复选框启用它**。

## 从 Nexus 下载的必须查更新

Nexus 上的版本可能不是最新的。装完立刻检查：

```
Edit > Preferences > Addons > RE Mesh Editor > "Check now for re_mesh_editor update"
```

## 相关
[[s0-blender-console-utf8-garbled]] · [[s6-export-target-collection]]
