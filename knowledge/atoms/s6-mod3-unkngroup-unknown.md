---
id: s6-mod3-unkngroup-unknown
title: mod3 里仍未解的字段清单——UnknGroupStuff、boneUnkn、weightDynamics=5 等
stage: S6_export
problem_type: 原理概念
knowledge_kind: 未知
game: [MHWI]
engine: [MT_Framework]
format: [mod3]
toolchain_era: current
audience_level: L5
severity: 无影响
necessity: 可选
confidence: 存疑
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mod3/file_mod3.py:107-202（头部 unkn1..unkn5 与 unknOffset，只读写不解析）· :211（boneUnkn 注释）· :299-375（MeshInfo.unkn1/unkn3、shadowFlag、renderMode 的默认值）· mod3_functions.py:727（weightDynamics 的 TODO）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Mod3-Structure-Notes#unkngroupstuff（原文：Used by the game for controlling miscellaneous details）"}
  - {type: 领域作者判断, ref: "本项目作者 2026-08-02 校对答复 C2：**部分知道** —— 建议直接看 MHWME 源码；若需要对照，旧插件在 https://github.com/AsteriskAmpersand/Mod3-MHW-Importer"}
edges:
  references: [s6-mod3-blocktype-selection, s2-mod3-bone-struct-fields]
aliases: [UnknGroupStuff, unknOffset, unkn1, unkn2, unkn3, unkn4, unkn5, boneUnkn, weightDynamics, shadowFlag, renderMode, mod3 未知字段, 这个字段是干什么的]
---

## 这条原子的用途：护栏

有人问「mod3 里 XX 字段是干什么的」时，如果答案在下面这张表里，
**正确回答是「不知道」**，而不是编一个听起来合理的解释。

## 未知字段清单

| 字段 | 类型 / 默认值 | 已知的一点点 |
|---|---|---|
| **UnknGroupStuff** | 一整个区段，插件只记 `unknOffset`（uint64），**从不解析** | 旧文：「游戏用它控制一些杂项细节」 |
| 头部 `unkn1` | uint，插件写 65535 | 无 |
| 头部 `unkn2` | float，插件写 15000 | 数量级像距离/半径，纯猜测 |
| 头部 `unkn3` | ushort，插件写 1 | 无 |
| 头部 `unkn4` | 88 字节（22 个 float） | 无 |
| 头部 `unkn5` | 64 字节（signed byte） | 无 |
| `MeshInfo.unkn1` | ushort | 无 |
| `MeshInfo.unkn3` | ubyte[4]，默认 `[0,0,0,48]` | 无 |
| `boneUnkn` | float | **无权重顶点组的骨骼为 0** → [[s2-mod3-bone-struct-fields]] |
| ~~`weightDynamics`~~ | 由 `8 × maxWeights + 1` 算出 | **语义已解**（= 每顶点最大权重数的编码，越高形变越平滑）→ [[s6-mod3-weight-dynamics-resolved]]。**仍未解的只剩「为什么会出现 5」** |
| ~~`shadowFlag`~~ | 默认 19 | **已解**：四个取值 `0`/`1`/`14`/`19`，**低两位 = 渲染模型 / 渲染阴影** → [[s6-mod3-shadowflag-bits]] |
| `renderMode` | 默认 195（`0b11000011`） | **仍未解。** 注意「Visible Condition」已确认是 `groupID`、不是它 → [[s6-mod3-mesh-visible-condition-sheathed]]，**所以这个字段现在没有任何候选语义** |

## 为什么大多数用不到

插件对这些字段的处理是**原样读、原样写**（或写一个已知可用的默认值）。
只要你不去动它们，替换模型就不会因此出问题。

**它们是「想做更深的事才会撞到的墙」**，不是日常流程的一部分。

## 一条已经解开了（记录过程）

`weightDynamics` **已从「完全未知」升级为「语义已解」**
—— 而且**解开它的是旧 wiki，不是源码**：
源码给了公式没给语义，旧文给了语义没给公式，两边各一半
→ [[s6-mod3-weight-dynamics-resolved]]。

剩下的未知缩小成一个具体问题：**为什么游戏文件里会出现 5**
（公式只能产出 1, 9, 17…）。

> 这印证纪律 3：`未知` 原子必须能被降级/拆分。
> 若不定期重跑待查证队列，Agent 会一直说「这个字段没人知道」
> ——而实际上它已经解了大半。

## 这里有一条纪律

`weightDynamics = 5` 与 `renderMode` 的取值语义
是**当前世代的未知**，不是旧世代遗留。
所以本条 `toolchain_era: current`，且必须留在待查证队列里定期重跑——
`未知` 是关于我们此刻认知状态的断言，会过期。

> **这条清单在本轮又缩短了一格**：`shadowFlag` 从「很可能是某几位」
> 升级为「四个取值全知、位定义已解」→ [[s6-mod3-shadowflag-bits]]。
>
> **关掉它的不是实测，是一份把取值列全了的一手素材。**
> 本清单原先给的路径是「导入一把带鞘武器比对位差」—— 那条路没错，
> 但**先去翻有没有人已经写下来，比自己做实验省事得多**。
> 待查证队列应当先过一遍「已有素材里是否已有答案」，再排实测。
>
> 仍然值得实测的：`unkn4`（22 个 float）更可能是包围盒 / LOD 距离一类，
> 值得先统计游戏文件里的分布。

## 作者给的查法（C1 / C2）

> **「建议直接看 MHWME 源码。如果不知道对照，可以看
> https://github.com/AsteriskAmpersand/Mod3-MHW-Importer ——这个是旧插件。」**

即：这些字段**不是完全没人知道**，而是**知识只存在于源码里、没有被文档化**。
两份实现互为对照 —— 旧插件（Asterisk 的 Mod3 Importer）与 MHWME
对同一字段的处理方式差异，本身就是线索。

已把旧插件仓库登记进 `reference/id-lookup-sources.yaml` 作为外部对照源。

## 相关
[[s6-mod3-blocktype-selection]] · [[s2-mod3-bone-struct-fields]] · [[s6-mod3-vertex-block-paging]]
