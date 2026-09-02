---
id: s7-mhwilds-re9-texture-requires-patch-pak
title: Wilds / RE9 的贴图曾经必须打进 patch pak——现在（配新版 REFramework）已支持 loose file
stage: S7_package
problem_type: 兼容性
knowledge_kind: 操作
game: [MHWs, RE9]
engine: [RE_Engine]
format: [tex, pak]
toolchain_era: current
audience_level: L2
severity: 效果缺失
necessity: 必须
confidence: 已验证
verified_by: 领域作者判断
status: current
verification_status: 只能实测
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Custom-Model-Importing-Guide · MH Wilds/RE9+ Requirement —— 这一页的说法**已过时**"}
  - {type: 本项目作者, ref: "2026-08-08 校对 G12（判定：**错**）：「**从前段时间起，wilds 和 re9 均支持 loose file 加载贴图了。**（但这也需要新版本的 ref 才能加载，**这属于 ref 的功能而不是游戏自身的功能**）」"}
  - {type: 论坛帖, supports: 旁证, ref: "两篇社区教程给这次变化做了**时间上的夹逼**（2026-08-20 补）：① caimogu.cc/post/1915212（诸葛不太亮，2025-03-13）：「目前**贴图资产只能通过 pak 文件加载**，未来可能会支持作为松散文件加载，主要看 praydog 了」——变化**之前**的状态，且他同时写着「注意一定要开启 ref 的 loosefileloader 功能」⇒ 那时松散加载对模型可用、对贴图不可用；② caimogu.cc/post/2367797（安拾零，2026-07-05）：「**在最新的 ref 版本，贴图可以不封包被读取**」——变化**之后**。⇒ 两条独立佐证了本原子那句「这属于 ref 的功能而不是游戏自身的功能」，并把窗口夹在 2025-03 与 2026-07 之间"}
  - {type: 论坛帖, supports: 旁证, ref: "2026-08-20 再补两处「变化之前」的独立佐证，把窗口的左端夹得更紧：③ caimogu.cc/post/1898548（诸葛不太亮《Mod解包与制作工具资源汇总帖》，封包工具一节）：「**目前只有贴图文件需要封包，其他文件均可按松散文件加载。**」④ caimogu.cc/post/1923741（腹黑淼淼，2025-03-26）：「**目前贴图必须封包才能读取，所以必须进行这一步骤**」，并给出当时的做法「直接把整个 natives 文件夹拖进 ree-pak-cli」。⇒ 现在共有**四个独立来源**给出这条时间线。**注意 ③ 所在的帖子仍在维护（2026-08 仍有新评论），而那句「目前」已经不成立** —— 长期维护的汇总帖里照样会留下过期的句子（纪律 1）"}
edges:
  exception_to:
    - target: s7-package-natives-mirror-structure
      dimension: engine_generation
  requires: [reframework]
aliases: [loose file 不生效, 贴图没换上, pak_mods, Create Pak Patch, Wilds 贴图,
  Wilds 贴图要不要打包, loose file 能不能用, ref 版本, REFramework 版本]
---

## 先说结论：这条约束**已经不成立了**

> **从 2026 年年中起，MH Wilds 与 RE9 都支持用 loose file 加载贴图。**
> 已不再"必须"打进 patch pak。

**但这个能力来自 REFramework，不是游戏自己给的**（作者 2026-08-08 校对 G12）：

| 这一层 | 谁提供 |
|---|---|
| 游戏本体 | **不支持** loose file 贴图 |
| **新版 REFramework（ref）** | **它才是让 loose file 生效的那一层** |

⇒ 由此得到两条实用判据：

1. **「贴图放了 loose file 但没生效」的第一嫌疑是 ref 版本太旧**，不是路径写错。
2. 要**不依赖 ref** 地分发 mod，仍然得走 patch pak —— 下面那套做法没有过时。

而 ref 过时本身还会引起别的症状（无限加载）→ [[s8-infinite-loading-symptom]]

## 仍然有效：打进 patch pak 的做法

较早的作品（RE4 等）一直可以用 loose file。
现在 Wilds/RE9 也可以了 —— 但打 pak 这条路**始终可用且不依赖 ref 版本**，
所以在"要给别人用"的场合它反而更稳。

## 做法（RE Mesh Editor）

**前置：必须先装 [RE Asset Library](https://github.com/NSACloud/RE-Asset-Library)，
`Create Pak Patch` 选项才会出现。** 这是最容易卡住的一步——找不到按钮往往是缺这个依赖。

1. 先按**做 loose file mod 的方式**把文件准备好（目录结构照 [[s7-package-natives-mirror-structure]]）
2. RE Mesh 标签页靠下 → **`Create Pak Patch`**
3. 把**包含 `natives` 文件夹的那一级**选为 mod 目录 → OK
4. 把生成的 `.pak` 放进游戏目录下的 **`pak_mods/`**（扩展名必须**小写** `.pak`）
5. 需要 **REFramework** 才能加载

`pak_mods` 这一步的机制、支持哪些游戏、多个 pak 谁覆盖谁 ——
见 [[s7-re-pak-mods-directory]]（源码已定案）。
注意它与本条的**默认值方向相反**：`pak_mods` 加载**默认开**，
而让 loose file 生效的那个开关**默认关** → [[s7-re-loose-file-beats-pak]]
⇒ 所以「loose file 没生效」的第一嫌疑其实有两个，**先查开关再查 ref 版本**。

`Create Mod Workspace` 也能设好这里的路径，但**不建议主动推荐它**
（那个功能没开发完就停止维护了）→ [[s7-create-mod-workspace]]

## 澄清触发器

本原子的 `exception_to.dimension = engine_generation`。当用户问"贴图怎么打包"
而未说明游戏时，Agent 应先问**做哪个游戏**——因为答案在世代分界线两侧完全不同。

## 相关
[[s7-package-natives-mirror-structure]]
