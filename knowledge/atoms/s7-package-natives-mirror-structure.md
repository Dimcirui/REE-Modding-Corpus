---
id: s7-package-natives-mirror-structure
title: Fluffy 用的 mod 包目录结构怎么搭
stage: S7_package
problem_type: 操作步骤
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
# 2026-08-16 审阅：原写 `源码已定案`，但本条 source 里**一个源码来源都没有**
#    （只有社区 wiki + 作者校对）。schema 对该取值的要求是「把源码位置写进 source」。
#    ⇒ 降回 `待查证`。modinfo.ini 只被 Fluffy 读这件事应在 Fluffy 侧可查，
#      但 Fluffy 不在仲裁者清单里，所以是降档而不是去补。
verification_status: 待查证
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Packaging-Mods"}
  - {type: 本项目作者, ref: "2026-08-08 校对 G16（判定：**对**）：「modinfo.ini 仅起到给 fluffy 读取的作用，里面记载的是 mod 信息，和 mod 本身的文件无关。」"}
edges:
  requires: [s6-texture-path-conventions]
aliases: [modinfo.ini, thumbnail.png, mod 怎么打包, Fluffy 包结构, natives 目录]
---

## 文件替换类 mod

```
MyModName/
├── modinfo.ini
├── thumbnail.png          ← 文件名必须精确是这个
└── natives/
    └── <精确镜像原始游戏路径>/
        └── 你改过的文件
```

`natives/` 下必须**精确镜像**原始游戏的目录层级。整个 `MyModName` 文件夹打成 zip 即可。

`modinfo.ini` 含 `[Mod Info]`（name / version / author / description / screenshot）
与 `[Options]`（category / addonfor / requirement）两节。
`thumbnail.png` 为 PNG 或 JPEG，用于 Fluffy 浏览界面显示。

## `modinfo.ini` 只给 Fluffy 看，与 mod 能不能生效无关

本项目作者 2026-08-08 校对 G16：

> **「modinfo.ini 仅起到给 Fluffy 读取的作用，里面记载的是 mod 信息，
>  和 mod 本身的文件无关。」**

⇒ 两条实用推论：

| 问题 | 答案 |
|---|---|
| `modinfo.ini` 写错了会导致 mod 不生效吗 | **不会** —— 只影响 Fluffy 里的显示 |
| 不用 Fluffy（手动放文件）需要它吗 | **不需要** |

所以「mod 装了没反应」**不要往 modinfo.ini 上查**
→ 去 [[s8-no-changes-duplicate-assets]]。
真正决定生效的只有 `natives/` 下那段**精确镜像的路径**。

## Lua 脚本类 mod

```
MyModName/
├── modinfo.ini
├── thumbnail.png
└── reframework/
    ├── autorun/MyScript.lua              ← 游戏启动时自动执行
    └── data/MyScriptSettings/*.json      ← 脚本设置
```

## 注意

这里的 `natives/` **要**写；但 mdf2 内部的贴图引用路径**不要**带 `natives/stm` 前缀。
见 [[s6-texture-path-conventions]]。

**2026-08-16 审阅修正**：这里原本写的是「MH Wilds / RE9 及更新的作品，
贴图**不能**作为 loose file，必须打进 patch pak」—— **那句无条件禁止已经不成立了。**

准确的说法：**不依赖 REFramework 分发时**，Wilds / RE9 的贴图仍需打进 patch pak；
但配新版 REFramework（散文件加载）之后**已经支持 loose file**
→ [[s7-mhwilds-re9-texture-requires-patch-pak]]（该原子标题即是这条更正）
→ 机制见 [[s7-re-loose-file-beats-pak]]

这处错误的形态值得记：**本条拿被链接的那条原子当证据，而那条原子正文写的是相反的结论。**
⇒ 判据：**链接不等于同意** —— 引用另一条原子时要读它现在说什么，不是记忆里它说什么。

## 相关
[[s6-texture-path-conventions]] · [[s7-mhwilds-re9-texture-requires-patch-pak]]
