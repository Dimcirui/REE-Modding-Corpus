---
id: s5-mdf-cannot-convert-across-games
title: MDF 绝对不能跨游戏/跨 RT 版本转换（会崩游戏）
stage: S5_material
problem_type: 兼容性
knowledge_kind: 概念
game: [RE2, RE3, RE7, RE4, MHWs, RE9]
engine: [RE_Engine]
format: [mdf2, mmtr]
toolchain_era: era_agnostic
audience_level: L3
severity: 崩溃/黑屏
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
verification_status: 源码已定案
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Converting-RE-Engine-mods-from-Non-RT-to-RT#converting-your-materials"}
  - {type: 插件源码, ref: "RE-Mesh-Editor/modules/mdf/file_re_mdf.py:45-61（SIZEDATA：材质条目在 <19 / 19-30 / 31-50 / ≥51 四个档位上分别是 64 / 80 / 100 / 108 字节）· :288-383（Material.read 里 >=13 / >=19 / >=31 / >=51 四层版本分支，字段逐版本增加）· :204-235（贴图绑定 24 → 32 字节）—— 把「不能转」从经验法则变成**二进制布局不兼容**"}
edges:
  conflicts_with: [s6-mesh-version-dropdown-conversion]
  references: [s5-re-mdf-port-archetype-by-shader-not-name]
aliases: [MDF 能不能转, 材质跨游戏, 材质转换崩溃, mmtr, shader 不存在,
  mdf2 版本号, 材质条目大小, 为什么 mesh 能转 mdf 不能]
---

## 铁律

> **不要把 MDF 从一个游戏（或一个 RT 版本）转到另一个。**
> 即使两边的 material shader 名字相同也不行——会出问题，**甚至直接崩游戏**。

RE Engine 的材质是**游戏专属**的，shader 只存在于使用它的那个游戏里。

## 这不是经验法则，是**二进制布局不兼容**

源码里材质条目的大小**随版本变了四次**：

| mdf2 版本 | 材质条目大小 | 代表游戏 |
|---|---|---|
| < 19 | **64** 字节 | RE2/DMC5(10) · RE3(13) |
| 19–30 | **80** 字节 | RE8(19) · RE2RT/RE3RT(21) · MHRSB(23) |
| 31–50 | **100** 字节 | SF6(31) · RE4(32) · DD2(40) · Wilds(45) · ONI2(46) |
| ≥ 51 | **108** 字节 | PRAG / RE9(51) |

字段也是逐版本**增加**的：

- `≥13`：属性头字段顺序改了；**贴图绑定条目 24 → 32 字节**
- `≥19`：多出 GPBF 相关的三个字段
- `≥31`：多出 `bakeTextureArraySize` / **第二组 flag（flagsB）** / `shaderLODNum` / `mmtrsDataOffset`
- `≥51`：多出一个未知结构指针

> 所以把 v10 的材质当 v51 读，**从第三个字段起就全错位了**。
> 「shader 名字一样所以能转」这种说法可以直接否掉 ——
> 结构对不对，跟名字没有关系。

完整版本表与 flag 位定义见
[reference/re-mdf2-versions-and-flags.yaml](../../reference/re-mdf2-versions-and-flags.yaml)

## 有几个游戏连"编辑"这一步都没有

插件的 tex 版本表有 20 个游戏，mdf2 版本表只有 **14** 个。
少的那几个里有 **MHRise 本体（非曙光）**、**RE7 / RE7RT**、**MHS3** ——
**这些游戏能用插件转贴图，但不能用它编辑材质。**

## 与 mesh 的强烈对比

这是本流程里最反直觉的一点：

| | 能不能转 |
|---|---|
| **mesh** | 能，导入后改 `Mesh Version` 重新导出即可 → [[s6-mesh-version-dropdown-conversion]] |
| **tex** | 能，改 `Active Game` 重新转换 → [[s5-tex-conversion-active-game-direction]] |
| **MDF** | **绝对不能** |

## 正确做法：重建，不是转换

1. 从**目标版本**的游戏文件里，找到并提取你原本用的**同一批材质**；
2. 把 **Non-RT 的 MDF 当参考**，把参数值、贴图路径、**以及 material flags**
   逐项搬到新 MDF 上，保持材质一致；
3. 找不到完全对应的，就**在目标游戏里找一个用相似材质的现有 MDF** 作基底改
   → [[s9-ree-content-editor-file-search]]（Modding-Toolkit 对 RE4/RE9/荒野/崛起互转
   把这一步自动化了，靠 shader 精确匹配而非材质名猜测 → [[s5-re-mdf-port-archetype-by-shader-not-name]]）

磁盘空间不够全量提取时，用 REasy 的 PAK Browser 只取需要的文件
→ [[s_extract-reasy-pak-browser-selective]]

## 搬完务必核对贴图路径

拼写错误会导致后面测试时无限加载 → [[s8-infinite-loading-symptom]]。
没有对应贴图的槽位用 [[s5-nullify-texture-bindings]] 处理，**不要留空**。

## 相关
[[s5-hybrid-format-family-not-interchangeable]] · [[s6-mesh-version-dropdown-conversion]] ·
[[s5-re-mdf-port-archetype-by-shader-not-name]]
