---
id: s5-mrl3-master-material-type-vs-instance-name
title: 材质实例名 ≠ 主材质类型——别从名字推断，插件面板直接显示 Master Material Type
stage: S5_material
problem_type: 原理概念
knowledge_kind: 概念
game: [MHWI]
engine: [MT_Framework]
format: [mrl3]
toolchain_era: era_agnostic
audience_level: L3
severity: 显示异常
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mrl3/mrl3_panels.py:228-231（面板直接显示 Master Material Type: {mmtrName}，取不到时显示 Unknown）· file_mrl3.py:306（mmtrName 由 mmtrHash 查 master_material_dict 得到）"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mrl3/dict/various_hash_dict.json（Ch_Pl_Standard_Mt 与 Ch_PL_Hair_Mt 各约 1000 个编号变体 —— 都是实例名）· master_material_dict.json（112 个主材质类型）"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mrl3/blender_mod3_mrl3.py:799（按 mmtrName == \"Standard_Mt\" 分支处理 —— 印证主材质类型之间参数集不同）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Material-Previews（173 行材质预览目录，列出 Ch_ 前缀的实例名；本项目据此对 Ch_ 前缀启发式做了全量核对）"}
  - {type: 领域作者判断, ref: "本项目作者 2026-08-03 补充：命名有 Ch_Pl_Standard_Mt 特征，只能说明这个材质**极大概率**用的主材质是 Ch_Pl，不能保证一定是 —— 材质名和材质没有必然联系，有可能有人根本不知道还有材质区分，于是全部命名成这种形式。一般来讲常见的主材质表现都近似，所以这点不重要"}
edges:
  root_cause_of: [s5-mrl3-hair-vs-standard-material, s5-mrl3-cmm-support-by-master-material]
aliases: [Master Material Type, mmtrName, mmtrHash, 主材质, 材质实例, 材质名, Ch_Pl_Standard_Mt, Ch_PL_Hair_Mt, 材质类型怎么看, 这是什么材质, shaderHash]
---

## 两个层级，别混

| 层级 | 例子 | 数量 |
|---|---|---|
| **材质实例名**（写在 mrl3 里的那个名字） | `Ch_Pl_Standard_Mt__12`、`Ch_PL_Hair_Mt__00` | 每族约 **1000** 个编号变体 |
| **主材质类型**（Master Material Type，决定能力） | `Standard_Mt`、`PL_Hair_Mt`、`PL_Mt` | 全游戏共 **112** 个 |

**决定这个材质有哪些贴图槽、哪些参数的是主材质类型，不是实例名。**

实例名只是资产里的一个标签，可以有一千个 `Ch_Pl_Standard_Mt__NNN`，
它们各自指向哪个主材质由 mrl3 里的 `mmtrHash` 决定。

## 怎么看：插件面板直接写着

MHW Model Editor 的材质面板有一行：

```
Master Material Type: {mmtrName}
```

取不到时显示 `Unknown`。**这一行就是答案，不需要从名字猜。**

原理是插件用 mrl3 里的 `mmtrHash` 去查 `master_material_dict.json`
（该字典来自游戏解包的 `ShaderPackage.sdf`，`shaderHash1` 与 `shaderHash` 一一对应）。

## 一个**可用但不完备**的启发式：去掉 `Ch_` 前缀

`Material-Previews` 页列出了大量 `Ch_` 前缀的实例名。
拿它们与源码的主材质名做全量核对，得到一条启发式：

> **实例名去掉 `Ch_` / `Ch_Pl_` / `Ch_PL_` 前缀，往往就是主材质名。**

| 实例名 | 去前缀后 | 是主材质吗 |
|---|---|---|
| `Ch_PL_Hair_Mt` | `PL_Hair_Mt` | ✓ |
| `Ch_Skin_Mt` | `PL_Skin_Mt` | ✓ |
| `Ch_Wp_Mt` | `PL_Wp_Mt` | ✓ |
| `Ch_Pl_Standard_Mt` | `Standard_Mt` | ✓ |
| **`Ch_Emblem_Mt`** | `Emblem_Mt` | **不存在** |
| **`Ch_OT_Mt`** / **`Ch_Trace_Mt`** / **`Ch_Pg_Mt`** | — | **都不存在** |

**23 条角色类名字里 17 条对得上，4 条完全对不上**
（另 6 条 `NPC_*` 本身就是主材质名，没有 `Ch_` 前缀）。

反方向也不完备：**112 个主材质里只有 35 个存在 `Ch_<主材质名>` 形式的实例名。**

> **所以这条启发式只能用来「猜一下再去核对」，不能当结论。**
> 它的价值在于：手上没有 mrl3 文件时，可以据此**预判**该去查哪个主材质；
> 一旦能打开文件，**永远看面板那一行**。

### 还有一层：名字连「作者的意图」都不一定代表（作者补充）

上面那 4 条对不上是**表本身**的不完备。但还有一层更软的不确定性：

> **「材质名和材质没有必然的联系。有可能有的人根本不知道还有材质区分，
> 于是全部命名为 `Ch_Pl_Standard_Mt` 这种形式了。」**

也就是说，看到 `Ch_Pl_Standard_Mt` 特征，能得到的只是
**「这个材质极大概率用的主材质是 `Ch_Pl`」** —— 而不是保证。
因为**材质名可以在不非法的情况下任取**（→ [[s5-material-lookup-chain]]），
名字是**做这个 mod 的人写下的标签**，它反映的是那个人的习惯甚至无知，
不是文件的属性。

**为什么实践中这很少咬人**：常见的几个主材质**表现都近似**，
所以按错的那个去理解，看起来也大致对。
—— **这也正是它危险的地方**：它不会立刻报错，只会在你去找某个
不存在的参数时才暴露（上面 `AnimEmitMin` 那个例子）。

> 归类：这是一条**关于信号强度的知识**，不是关于格式的知识。
> `Ch_` 前缀是「弱证据 + 高先验」，不是「弱证据 + 未知先验」，
> 所以拿它做预判是合理的，拿它下结论不是。

## 为什么这条标 `necessity: 必须`

**因为从实例名推断主材质是一个会出错的习惯，而它出错时症状不明显。**

社区文档普遍按实例名讨论材质（旧 wiki 就写「Standard，例如 `Ch_Pl_Standard_Mt_12`」），
读者很自然会以为「名字里带 Standard 就是 `Standard_Mt`」。
名字**通常**对得上，但那是命名习惯不是保证——
而一旦对不上，你会按错误的参数集去找一个根本不存在的字段，
然后以为是插件的问题。

源码里也印证了主材质之间参数集确实不同：
`blender_mod3_mrl3.py:799` 专门为 `Standard_Mt` 开了一个分支，
注释写着「Standard_Mt 主材质没有 AnimEmitMin 参数」。

## 实用流程

1. 在 MHWME 里打开 mrl3，看面板的 `Master Material Type`；
2. 拿这个名字去查它的贴图槽与参数集
   （→ [[s5-mrl3-hair-vs-standard-material]]、[[s5-mrl3-cmm-support-by-master-material]]）；
3. **不要**拿实例名去查。

## 相关
[[s5-mrl3-hair-vs-standard-material]] · [[s5-mrl3-cmm-support-by-master-material]] ·
[[s5-mrl3-param-naming-convention]] · [[s5-mrl3-surface-coef]]
