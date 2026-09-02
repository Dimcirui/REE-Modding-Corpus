---
id: s5-mrl3-cmm-support-by-master-material
title: 控制吃不吃 CMM 的是「透明系数」的第三个数（alphaCoef[2]）；有 CMM 槽的不止 PL_Mt
stage: S5_material
problem_type: 兼容性
knowledge_kind: 参数
game: [MHWI]
engine: [MT_Framework]
format: [mrl3]
toolchain_era: era_agnostic
audience_level: L4
severity: 效果缺失
necessity: 可选
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mrl3/dict/master_material_dict.json：103 个带 resourceDict 的主材质中 38 个有 tColorMaskMap；角色类里只有 PL_Mt / PL_Skin_Mt / NPC_Mt / NPC_Skin_Mt 有"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mrl3/dict/property_dict.json：全部 290 个 cbuffer 中 7 个含 bUseCMM（PL/PL_Skin/NPC/NPC_Skin/EMS/Uber/UberIce），角色类正好是那 4 个有 tColorMaskMap 的；fShininess 仅 2 个（PLHair/NPCHair）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Hair-Models-and-Materials#coloring-hair（红框里的值 0 = 不使用 CMM、4 = 使用 CMM）"}
  - {type: 领域作者判断, ref: "本项目作者 2026-08-02 校对答复 A3.2：那个值在 CrAs-T 里是 **Unknown Parameters 的第四个数**，在 MHWME 里是**透明系数的第三个数**；A3.1：PL_Mt 只是最常用，实际还有很多材质有 CMM 槽（如 Npc_Mt、Uber_Mt）；A3.3：游戏实际分布不清楚，但做 mod 最常用 PL_Mt"}
  - {type: 插件源码, ref: "MHW_Model_Editor：i18n/dictionary.py:1213 「Alpha Coef」= 透明系数 · mrl3_panels.py:248-251 面板按 index 0-3 显示四个数 · file_mrl3.py:81 默认 alphaCoef = [150, 112, 4, 0] —— **第三个数（index 2）正好是 4**，与旧文的「4 = 使用 CMM」吻合"}
edges:
  references: [s5-mrl3-master-material-type-vs-instance-name, s5-mrl3-player-hair-color-system]
  conflicts_with: []
aliases: [CMM, ColorMaskMap, tColorMaskMap, bUseCMM, alphaCoef, 透明系数, Alpha Coef, 第三个数, Unknown Parameters, 颜色遮罩, 上色, 染色, 防具染色, 头发上色, CMM 不生效, 为什么改了颜色没反应, PL_Mt]
---

## 那个「0 / 4」终于定位到了：`alphaCoef[2]`

旧文只在**截图的红框**里标出这个值（正文没给字段名），悬了两页。作者答复：

| 工具 | 它在哪 |
|---|---|
| **CrAs-T** | `Unknown Parameters` 的**第四个数** |
| **MHW Model Editor** | **透明系数**（`Alpha Coef`）的**第三个数** |

源码三处互证：

```
i18n/dictionary.py:1213     "Alpha Coef" → 「透明系数」
mrl3_panels.py:248-251      面板按 index 0..3 显示四个数
file_mrl3.py:81             默认 alphaCoef = [150, 112, 4, 0]
                                                    ↑ 第三个数 = 4
```

**默认值的第三个数就是 4** —— 与旧文说的「4 = 使用 CMM」完全吻合。

| `alphaCoef[2]` | 含义 |
|---|---|
| `0` | **不使用 CMM** |
| `4` | **使用 CMM** |

> **同一个字节，两个工具的序号不同**（CrAs-T 第 4 个 / MHWME 第 3 个）。
> 这正是纪律 31 说的「序号的基准是什么」——
> **拿着旧教程的序号去 MHWME 里数，会数错一位。**
>
> 顺带：`alphaCoef` 这个名字有误导性。它是一个 4 字节块，
> **各字节角色不同** —— `[0]` 与真正的透明度有关
> （源码 `hasAlpha = bool(alphaCoef[0] < 255)`），`[2]` 管 CMM。

## 哪些角色类主材质有 CMM 槽

| 主材质 | `tColorMaskMap` | 说明 |
|---|---|---|
| **`PL_Mt`** | ✓ | 玩家主材质（防具主力） |
| **`PL_Skin_Mt`** | ✓ | 玩家皮肤 |
| **`NPC_Mt`** | ✓ | NPC 主材质 |
| **`NPC_Skin_Mt`** | ✓ | NPC 皮肤 |
| **`Uber_Mt`** | ✓ | **武器实际用的就是它** → [[s5-mrl3-weapon-uses-uber-mt]] |
| **`Uber_Ice_Mt`** | ✓ | Uber 系的冰/雪变体 |
| `PL_Hair_Mt` / `NPC_Hair_Mt` | ✗ | 头发 |
| `Standard_Mt` / `Standard_Chain_Mt` | ✗ | |
| `Standard_Blend_Mt` / `Standard_Blend_NoFur_Mt` | ✗ | |
| `PL_Eye_Mt` / `PL_EditFace_Mt` / `NPC_Face_Mt` | ✗ | 眼睛 / 捏脸 / NPC 脸 |

全游戏 103 个带资源表的主材质里，**38 个有 CMM 槽**。

> **一处更正**：本原子早先写「角色类里**只有** PL_Mt / PL_Skin_Mt / NPC_Mt / NPC_Skin_Mt」。
> **`Uber_Mt` 与 `Uber_Ice_Mt` 也有**，而武器用的正是 `Uber_Mt` ——
> 我把它们排除在"角色类"之外，而那个划分是我自己定的，太窄。
>
> 作者的说法（A3.1）：**「`PL_Mt` 只是最常用的主材质，实际还有很多其他材质都有 CMM 槽位。」**
> **做 mod 时最常用 PL_Mt，但别把"最常用"当成"唯一"。**

## 贴图槽与开关是严格配对的

全部 **290 个 cbuffer** 里有 **7 个**含 `bUseCMM`（bbool）开关：
`PL` · `PL_Skin` · `NPC` · `NPC_Skin` · `EMS` · `Uber` · `UberIce`。

**在角色类里，它们正好就是那 4 个有 `tColorMaskMap` 槽的主材质。**

即：**有 CMM 贴图槽 ⟺ 有 `bUseCMM` 开关**，一个不多一个不少。
Hair 与 Standard 两边都没有 —— 不是「有槽但没开关」或反过来，
是**整套 CMM 能力在这些主材质上根本不存在**。

> 这种「槽位与开关严格配对」本身是个有用的判据：
> 想知道某主材质支不支持某能力，查它的 cbuffer 有没有对应的 `bUseXXX`
> 与查它有没有对应贴图槽，**应当得到同一个答案**；
> 若不一致，说明你查错了主材质（→ [[s5-mrl3-master-material-type-vs-instance-name]]）。

## 那处「Standard 材质也能设 0」的张力怎么收

旧文说「**Standard** 材质通常不把那个值设成 0，但可以设成 0 让它作为玩家发型时能被上色」。

现在看清楚了：**那个值（`alphaCoef[2]`）是每个材质都有的字段**
（`MaterialInfo` 的固定结构，不依赖主材质类型），
所以**任何材质都能把它设成 0 或 4** —— 包括 `Standard_Mt`。

但**设成 4 不等于真的能吃 CMM**：

> **`alphaCoef[2] = 4` 是「开关」，`tColorMaskMap` 槽是「线路」。**
> 开关打开而线路不存在，什么也不会发生。

所以旧文那句话**在操作层面成立**（Standard 材质确实能设那个值），
**在效果层面不成立**（`Standard_Mt` 没有 CMM 槽，设了也不吃）。
两层混在一起看就矛盾，分开看就没有矛盾了。

**A3.3 的答案**：`Ch_Pl_Standard_Mt__NN` 这类实例的主材质，
作者说「游戏实际分布不清楚，但**做 mod 最常用 `PL_Mt`**」。
所以旧文那些实例很可能确实指向 `PL_Mt`（有 CMM 槽）——
**我最初的倾向是对的**，中途被命名启发式带偏了一次。

## 实用推论（不依赖上面那处张力）

- **想让一个部件吃 CMM 上色 → 它的主材质必须是 `PL_Mt` 那一档。**
  用 Hair 或 Standard 主材质时，CMM 文件路径填得再对也不会生效
  ——**槽位根本不存在**；
- 反过来，「改了 CMM 游戏里没反应」的第一嫌疑不是路径，
  而是**这个材质有没有 CMM 槽**；
- 旧文提到的另一个用法——「不想让某材质吃 CMM 时，把值设 0 比把 CMM 涂黑省事」
  ——在 `PL_Mt` 上是成立的（`bUseCMM` 就在那里）。


## 「还有很多」已经算成了确切清单（2026-08-08）

作者两轮都强调 **「不是必须用 `PL_Mt`，只是最常用」**。
拿 `master_material_dict.json` 逐个主材质数 `tColorMaskMap`：

> **112 个主材质里，38 个带 CMM 槽。**

角色/武器相关的那几个：

| 主材质 | CMM | |
|---|---|---|
| `PL_Mt` | ✓ | 做 mod 最常用的一个 |
| `PL_Skin_Mt` | ✓ | |
| `NPC_Mt` · `NPC_Skin_Mt` | ✓ | 作者点名的 `Npc_Mt` |
| `Uber_Mt` · `Uber_Ice_Mt` | ✓ | 作者点名的 `Uber_Mt`（武器用的那个） |
| **`Standard_Mt`** | ✗ | **没有 CMM** —— 见下，这是个陷阱 |
| `PL_Hair_Mt` | ✗ | 头发走发色系统，不走 CMM |

（其余 30 个绝大多数是怪物 `EM*` 与场景类。）

## 一个由「按名字推主材质」引出的具体错误

把 A3.1 与 A3.3 两条答复并在一起看，会撞出一个很实的坑：

| | |
|---|---|
| 材质**实例名**常见形如 | `Ch_Pl_Standard_Mt__12` |
| 去掉前缀的**启发式**指向 | `Standard_Mt` —— **它没有 CMM** |
| 而做 mod 时**实际用的**是 | `PL_Mt` —— **它有 CMM** |

⇒ **按名字推的人会得出「这个材质不支持变色」这个错误结论**，
然后放弃一条其实走得通的路。

> 所以「不能从材质名推主材质」这条**不是洁癖，是有具体代价的**
> → [[s5-mrl3-master-material-type-vs-instance-name]]。
> **永远看 MHWME 面板上的 `Master Material Type` 那一行。**

另需分清两个层次（作者答复 A3.3）：
**「做 mod 最常用 `PL_Mt`」是实践惯例，不是游戏文件里的分布** ——
原版资产里各实例名指向什么，**作者也说不清楚**。

## 相关
[[s5-mrl3-master-material-type-vs-instance-name]] · [[s5-mrl3-player-hair-color-system]] ·
[[s5-mrl3-hair-vs-standard-material]] · [[s5-mrl3-cmm-channels]] ·
[[s5-mrl3-weapon-uses-uber-mt]] · [[s5-mrl3-transparency-enabled-in-material]]
