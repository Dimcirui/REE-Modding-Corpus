---
id: s7-mhwi-nativepc-mirrors-chunk-layout
title: nativePC 里的目录结构就是解包后 chunk 的结构（去掉 chunk 前缀）
stage: S7_package
problem_type: 操作步骤
knowledge_kind: 操作
game: [MHWI]
engine: [MT_Framework]
format: [mod3, mrl3, tex]
toolchain_era: era_agnostic
audience_level: L1
severity: 效果缺失
necessity: 必须
confidence: 已验证
verified_by: 道听途说
status: current
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Basics-of-Exporting-Files-Into-the-.mod3-Format 第 5 步与第 24 步（原始资产在 chunk0/wp/swo/swo001/mod/；成品要 move the file into your nativePC folder that corresponds with the chunk layout and name it the same as before）"}
  - {type: 本项目作者, ref: "2026-08-08 校对 G1（判定：**对**）"}
edges:
  analogous_to: [s7-package-natives-mirror-structure]
  root_cause_of: [s8-no-changes-duplicate-assets]
aliases: [nativePC, chunk, chunk0, 目录结构, 放在哪, 文件放哪个文件夹, 路径怎么对, mod 不生效, 镜像结构, 解包路径]
---

## 规则

**把解包出来的路径去掉 `chunkN/` 前缀，剩下的原样搬进 `nativePC/`。**

```
解包后：  chunk0/wp/swo/swo001/mod/swo001.mod3
放进：    nativePC/wp/swo/swo001/mod/swo001.mod3
                  └───────── 一模一样 ─────────┘
```

两条附带要求：

1. **文件名必须与原来完全相同**（旧文原话：`name it the same as before`）；
2. **中间任何一层目录都不能少或改名**。

## 为什么这是「不生效」的头号原因

游戏是**按路径**去 `nativePC` 里找替换文件的。
路径差一层、少一级、拼错一个字母 —— 结果都是**静默使用原文件**：

- 不报错；
- 不崩溃；
- **进游戏就是"什么都没变"**。

→ [[s8-no-changes-duplicate-assets]]

**所以「改了半天没反应」的第一件事不是查模型，是核对路径。**

## 一个有意的例外：贴图

武器 mod 的**贴图**通常**故意不放在原始路径下**，
而是另建一个与武器无关的文件夹，为的是让 mod 能整体搬到别的武器上
→ [[s7-mhwi-weapon-folder-structure]]。

> **这不违反本条规则**：贴图的位置由 mrl3 里的资源路径决定，
> 你把它指到哪它就去哪找。
> **受"必须镜像"约束的是那些被游戏按固定路径加载的文件**（mod3、mrl3），
> 不是被别的文件引用的文件（tex）。
>
> 判据：**这个文件是被游戏直接找的，还是被另一个文件指着的？**
> 前者必须镜像，后者跟着引用走。

## 与 RE Engine 侧的对照

| | MT（MHWI） | RE Engine |
|---|---|---|
| 根目录 | `nativePC/` | `natives/STM/` 或 `natives/x64/` |
| 规则 | 镜像 chunk 布局 | 镜像原始资产结构 |
| 分叉 | — | 目录名因作品而异 → [[s7-natives-x64-vs-stm]] |

**原则相同，根目录名与分叉规则不同。** 这条可以跨引擎迁移直觉，
但**具体路径不能照抄**。

## 相关
[[s7-mhwi-weapon-folder-structure]] · [[s7-package-natives-mirror-structure]] ·
[[s8-no-changes-duplicate-assets]] · [[s_use-mhwi-stracker-loader-nativepc]]
