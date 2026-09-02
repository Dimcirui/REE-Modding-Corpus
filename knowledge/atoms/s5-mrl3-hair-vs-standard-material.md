---
id: s5-mrl3-hair-vs-standard-material
title: 头发用 Hair 还是 Standard 材质——差别是一整套双层高光参数，旧文说的「光泽度值」就是 fShininess
stage: S5_material
problem_type: 参数配置
knowledge_kind: 参数
game: [MHWI]
engine: [MT_Framework]
format: [mrl3]
toolchain_era: era_agnostic
audience_level: L3
severity: 显示异常
necessity: 可选
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mrl3/dict/property_dict.json（CBMhMaterialPLHairLocal / CBMhMaterialNPCHairLocal 各 36 字段含 fShininess 与 Primary/Secondary 双层高光；CBMhMaterialStdLocal 30 字段无 fShininess）"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mrl3/dict/master_material_dict.json（PL_Hair_Mt / NPC_Hair_Mt / Standard_Mt / Standard_Blend_Mt / Standard_Blend_NoFur_Mt / Standard_Chain_Mt 的贴图槽与参数集）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Hair-Models-and-Materials#which-materials-to-use（Hair 更亮更顺滑、有可调光泽度的值；Standard 更哑光、无光泽度值、更颗粒真实）"}
edges:
  references: [s5-mrl3-master-material-type-vs-instance-name, s5-mrl3-cmm-support-by-master-material]
aliases: [头发材质, Hair 材质, Standard 材质, PL_Hair_Mt, NPC_Hair_Mt, Standard_Mt, Ch_Pl_Hair_Mt, Ch_Pl_Standard_Mt, fShininess, 光泽度, 头发发亮, 头发太油, 头发哑光, 双层高光, 各向异性高光]
---

## 两类材质的实际差别

旧文的描述是感性的（Hair「更亮更顺滑」、Standard「更哑光更颗粒真实」）。
源码给出了原因——**Hair 主材质独有一整套双层高光参数**：

| 参数（`CBMhMaterialPLHairLocal`） | 作用 |
|---|---|
| **`fShininess`** | **旧文说的「一个可调光泽度的值」就是它** |
| `fPrimaryColor` / `fSecondaryColor` | 两层高光各自的颜色 |
| `fPrimaryExpo` / `fSecondaryExpo` | 两层高光的锐度（指数） |
| `fPrimaryShift` / `fSecondaryShift` | 两层高光沿发丝方向的偏移 |
| `fFakeLight` | 假光方向（不依赖场景光的补光） |
| `fFurNMHeight` | 绒毛法线高度 |

**这是标准的头发双层高光模型**（一层贴近发色、一层偏白的位移高光），
所以它天然「更亮、更顺滑」——不是玄学，是多了一个专门的着色模型。

`CBMhMaterialStdLocal` **没有这一整套**（30 字段，无 `fShininess`），
它多的是别的东西：`fUVTransformA/B`、`fBaseMapModulation`、
`fWetBlendDir` / `fWetNormalBlend`（湿身相关）、`bFakeRefraction`。

> **旧文说 Standard「没有可调光泽的值」—— 源码完全印证**：
> 不是藏在别处，是这个 cbuffer 里根本没有该字段。

## 贴图槽对照（源码字典）

| 主材质 | Albedo | Normal | RMT | Fur | CubeMap | Emissive | **CMM** |
|---|---|---|---|---|---|---|---|
| `PL_Hair_Mt` | ✓ | ✓ | ✓ | +Velocity | — | — | **无** |
| `NPC_Hair_Mt` | ✓ | ✓ | ✓ | +Velocity | — | — | **无** |
| `Standard_Mt` | ✓ | ✓ | ✓ | +Velocity | ✓ | ✓ | **无** |
| `Standard_Chain_Mt` | ✓ | ✓ | ✓ | +Velocity | ✓ | ✓ | **无** |
| `Standard_Blend_Mt` | ✓ | ✓ | ✓ | +Normal+Mask | — | ✓ | **无** |
| `Standard_Blend_NoFur_Mt` | ✓ | ✓ | ✓ | **无** | — | ✓ | **无** |

三条读出来的事实：

1. **两个 Hair 主材质都支持 FM（毛发贴图）** —— 旧文说的「支持 fur map」成立；
2. **`Standard_Blend_NoFur_Mt` 是唯一不支持 FM 的**，名字里的 `NoFur` 就是这个意思
   —— 说明「不支持毛发」在 MT 里是需要专门开一个主材质的特例；
3. **Hair 与 Standard 都没有 CMM 贴图槽** ——
   这与旧文关于 CMM 的说法有张力，见 [[s5-mrl3-cmm-support-by-master-material]]。

## 选材质的实用判据

- 想要**头发的丝状高光、能调光泽** → Hair 主材质；
- 想要**哑光、颗粒、且要发光或环境反射**（`tEmissiveMap` / `tCubeMap`）→ Standard；
- **要吃 CMM 上色** → 两类都不行 → [[s5-mrl3-cmm-support-by-master-material]]。

> **别从材质名推断主材质类型。** 旧文写的 `Ch_Pl_Hair_Mt_00` /
> `Ch_Pl_Standard_Mt_12` 是**材质实例名**，不是主材质类型
> → [[s5-mrl3-master-material-type-vs-instance-name]]。

## 相关
[[s5-mrl3-master-material-type-vs-instance-name]] · [[s5-mrl3-cmm-support-by-master-material]] ·
[[s5-mrl3-param-naming-convention]] · [[s5-mrl3-rmt-channels]]
