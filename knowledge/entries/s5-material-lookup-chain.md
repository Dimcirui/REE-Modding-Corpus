---
id: s5-material-lookup-chain
title: 材质查找链是怎么走的——mod3 / mrl3 / tex 三者的关系
stage: S5_material
problem_type: 原理概念
knowledge_kind: 概念
game: [MHWI]
engine: [MT_Framework]
format: [mod3, mrl3, tex]
toolchain_era: era_agnostic
audience_level: L3
severity: 崩溃/黑屏
necessity: 必须
confidence: 已验证
verified_by: 领域作者判断
status: current
last_verified: 2026-08
source:
  - {type: 论坛帖, ref: "教程资料/旧材质教程.html（mrl3 不完全讲解）"}
  - {type: 领域作者判断, ref: '本项目作者 2026-08-02 校对答复 B5：① 路径省略规则 —— 省略开头的 nativePC 目录，且省略所有文件类型后缀（这里是 .tex）；② 材质名可在不非法的情况下任取'}
  - {type: 领域作者判断, ref: "本项目作者 2026-08-18 纠正一次实测答复：「**mod3 是模型文件，mrl3 是材质文件**。要改贴图调用和亮度等参数，需要改的是 **mrl3 内的材质**，而不是 mod3。**mod3 除了一个名字上的『材质名』指向 mrl3 的材质外，本身不包含任何材质信息**」"}
  - {type: 插件源码, supports: 子断言, ref: "MHW_Model_Editor/modules/mod3/blender_mod3.py:489-495（导出时 mod3 侧只维护 `materialNameList` 与每个网格的 `materialID`，无任何贴图或参数字段）· :205（导入时 `createMaterialDict(parsedMod3.materialNameList)`）⇒ 「mod3 不含材质信息」得源码印证。标 `supports: 子断言`（2026-08-18 补来源后按 F186 重跑检查时定的）—— 它只印证**链条 mod3 那一端**（也就是新补的反面断言「mod3 改不了材质」），**对 mrl3→tex 那一半一个字说不上**：路径省略开头的 `nativePC` 目录与 `.tex` 后缀、材质名可任取，这两条仍然只有论坛帖 + 作者校对。⇒ 整条链的档位仍是 `领域作者判断`，升成 `插件源码` 会变成过度声称"}
edges:
  references: [s5-mrl3-texture-slot-albedo, s5-mrl3-material-objects-in-outliner]
  root_cause_of: [s8-mhwi-checkerboard-material-name-mismatch]
  analogous_to: [s5-re-material-lookup-chain]
aliases: [mod3 mrl3 tex 关系, 材质名对不上, 贴图怎么找到的,
  材质是什么, 材质在哪, 材质存在哪个文件, 改贴图改哪个文件, 改亮度改哪个文件,
  mod3 里能改材质吗, mod3 和 mrl3 的区别, mod3 存不存材质, 一个模型有几份材质]
---

## 结论

```
mod3（每个网格带一个材质名）
   └─ 按材质名去 mrl3 里查找对应材质
        └─ 材质绑定一系列贴图槽位 → 各自指向一个 .tex 路径
             └─ 路径省略了开头的 nativePC\ 和结尾的 .tex
```

**关键约束**：只要保证 mod3 与 mrl3 中的材质名一一对应即可，材质名本身可以随便取
（不必是 `Ch_Pl_Standard_Mt__0` 这种官方格式，也支持中文）。

## 分工是单向的：**mod3 里除了那个名字，没有任何材质信息**

> 「**mod3 是模型文件，mrl3 是材质文件。**要改贴图调用和亮度等参数，需要改的是
> **mrl3 内的材质**，而不是 mod3。mod3 除了一个名字上的『材质名』指向 mrl3 的材质外，
> **本身不包含任何材质信息**。」（作者 2026-08-18）

| 想改的东西 | 改哪个文件 |
|---|---|
| 贴图指向哪张 `.tex`（换贴图 / 换掉 `null_black`） | **mrl3** |
| 亮度、系数、透明、自发光强度等所有参数 | **mrl3** |
| 主材质类型、采样器 | **mrl3** |
| 「这个网格用哪个材质」这一条对应关系 | **mod3**（只有名字） |

⇒ 源码侧印证：导出时 mod3 只写 `materialNameList` 加每网格一个 `materialID`。
⇒ 工具侧的直接后果是 **「点网格找不到材质面板」**
（材质在插件里是大纲中的独立物体）→ [[s5-mrl3-material-objects-in-outliner]]。

> 留痕（2026-08-18 实测）：有一次回答把两者说成了
> 「导入 `.mod3` → 点选网格 → 打开材质面板改 AlbedoMap」，
> 被作者判为**混淆了两个文件的概念**。值得注意的是**本条目当时就已经写着
> 「mod3 每个网格带一个材质名」** —— 缺的不是这条知识，
> 是没有把它的**反面**（"所以 mod3 里改不了任何材质内容"）写成一句能被检索到的话。
> 判据：**一条链式关系条目，要把「谁不负责什么」也写出来** ——
> 只写"谁指向谁"时，读者会默认起点也能改终点的内容。

## 失败后果（严重度分级）

| 情况 | 后果 | 有症状条目吗 |
|---|---|---|
| mrl3 中找不到对应材质名 | **轻则丢贴图，重则游戏报错** | [[s8-mhwi-checkerboard-material-name-mismatch]] |
| 找得到材质但**贴图路径无效** | 丢贴图，模型变成灰白格子 | **还没有** —— 与上一行**不是同一个成因**，别混答 |

## 置信度已升级（作者答复 B5）

原作者在出处里明确对冲过：「叠个甲，实际的关系很可能不是这样的，我只是这样子说一下方便理解」，
本条目因此长期挂 `confidence: 推测`。

**2026-08-02 已由本项目作者确认**（答复 B5）：
① 路径省略规则 = 省略开头的 nativePC 目录 + 省略所有文件类型后缀；
② 材质名可在不非法的情况下任取。
→ 故 frontmatter 为 `confidence: 已验证` / `verified_by: 领域作者判断`。
此处原先标 `工具作者` —— 那是 F155 的误标：**本项目作者不是 MHWME 的作者**
（MHWME 作者是诸葛不太亮），他只对 Modding-Toolkit 自身的行为有设计意图级权威。

> 名字 hash 那一层由源码独立印证 → [[s5-mrl3-material-name-hash-algorithm]]。

## 相关
[[s5-mrl3-texture-slot-albedo]] · [[s5-mrl3-sampler-cbuffer-unknown]] ·
[[s8-mhwi-checkerboard-material-name-mismatch]] · [[s5-mrl3-material-name-hash-algorithm]]
