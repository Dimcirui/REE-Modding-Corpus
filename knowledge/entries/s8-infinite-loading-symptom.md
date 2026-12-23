---
id: s8-infinite-loading-symptom
title: 装上 mod 后游戏卡在加载界面进不去
stage: S8_ingame
problem_type: 报错排查
knowledge_kind: 症状
game: [MHWs, RE4, RE9, MHRise]
engine: [RE_Engine]
format: []
toolchain_era: current
audience_level: L1
severity: 崩溃/黑屏
necessity: 必须
confidence: 已验证
verified_by: 领域作者判断
status: current
verification_status: 只能实测
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Troubleshooting #3"}
  - {type: 本项目作者, ref: "2026-08-08 校对 G8（判定：**部分对**）：「基本覆盖，但是**可能还有更多原因**。其中一种可能是 **「reframework 过时了」，可能需要检查 ref 是否最新**。」"}
edges:
  root_cause_of_reverse:
    - s6-texture-path-conventions
    - s_extract-pfb-user-file-outdated
    - s_extract-patch-pak-priority
aliases: [无限加载, 卡加载, 进不去游戏, 加载转圈, ref 过时, REFramework 版本,
  reframework 要不要更新, 更新 ref]
---

## 症状

安装 mod 后游戏无限加载，进不去。

## 鉴别要点

**根本原因通常是：游戏找不到被引用的资源。** 常见触发方式有 6 种：

| # | 具体原因 | 检查方法 |
|---|---|---|
| 1 | 贴图路径拼写错误 | 如 `_jacet_albd.tex` ← 应为 `_jacket_albd.tex` |
| 2 | 缺少 `.tex` 扩展名 | 路径必须以 `.tex` 结尾 |
| 3 | 误含次级数字扩展名 | `.tex.143221013` 的数字部分不能写进引用 |
| 4 | 误含 `natives/stm` 或 `natives/x64` 前缀 | 引用路径要**去掉**开头的这段 |
| 5 | PFB 或 USER 文件过时 | 与实际文件名核对；重新提取 → [[s_extract-pfb-user-file-outdated]] |
| **6** | **REFramework（ref）过时了** | **检查 ref 是不是最新版** |
| **7** | **pfb 引用的文件还没做**（只做了一个部位就进游戏） | **崛起侧**：pfb 会给每个部位指定 chain ⇒ 缺文件的那个部位转圈。解法是拿**空模板占位** → [[s7-mhrise-pfb-pins-filenames-per-slot]] |

## 第 6 条是本轮新增的，而且它不属于"路径写错"那一族

作者 2026-08-08 补充：「其中一种可能是 **reframework 过时了**，
可能需要检查 ref 是否最新。」

值得单独记住的原因：**1–5 都是"你做错了什么"，第 6 条是"环境过时了"**。
⇒ 判据：**排查前先问一句「ref 是最新的吗」** ——
这一条不需要看任何文件就能排除，成本最低，却最容易被跳过。

而 ref 的版本还牵动另一件事：**Wilds/RE9 的 loose file 贴图加载能力就来自新版 ref**
→ [[s7-mhwilds-re9-texture-requires-patch-pak]]

## 第 7 条只在**做 mod 的中途**发生

它不是「路径写错」，是**路径对、但那个文件你还没做**。
成品 mod 不会有这个问题 ⇒ **所以它几乎不出现在教程里**，
但每个做 mod 的人都会在只做完一个部位、想进游戏看一眼时撞上。

⇒ 判据：**「引用清单写死」的结构里，「未完成」和「做错了」的表现是一样的。**
放空模板占位就能把这一类排除掉。

## 这 7 条不是穷举

作者明确说「**可能还有更多原因**」。
所以 Agent 不能说"查完这 7 条就一定能定位" ——
应当给出这个**排查顺序**，并说明它是常见项而非全集。

## 本条目的用法

这是一条**症状汇聚条目**，正文不含解法。检索命中它时，Agent **必须**沿
`root_cause_of` 反向边把全部候选根因带出，逐条引导排除。

1–4 详见 [[s6-texture-path-conventions]]（注意它与打包路径规则的对照，极易搞混）。
第 5 条详见 [[s_extract-pfb-user-file-outdated]] —— **它的坏法与 1–4 是同一个根本原因
（引用指不到东西）的另一个层级**：1–4 改 mdf2 里的贴图路径，第 5 条改 pfb 的引用清单。

## 相关
[[s6-texture-path-conventions]] · [[s_extract-pfb-user-file-outdated]] ·
[[s7-package-natives-mirror-structure]] · [[s_extract-patch-pak-priority]]
