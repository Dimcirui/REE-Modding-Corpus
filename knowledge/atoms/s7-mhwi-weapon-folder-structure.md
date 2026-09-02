---
id: s7-mhwi-weapon-folder-structure
title: 武器 mod 的目录结构，以及为什么贴图要单独放一个文件夹
stage: S7_package
problem_type: 操作步骤
knowledge_kind: 操作
game: [MHWI]
engine: [MT_Framework]
format: [mod3, mrl3, tex]
toolchain_era: era_agnostic
audience_level: L2
severity: 效果缺失
necessity: 必须
confidence: 已验证
verified_by: 领域作者判断
status: current
verification_status: 只能实测
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Walkthrough-of-a-Weapon-Import#materials-and-folder-setup（以 ham031 / ZenobiaGreataxe 为例；并说明把贴图移出武器文件夹的理由：weapon mods can be easily moved from one weapon model to another）"}
  # A1.3/A1.4 已由作者答复确认
  - {type: 本项目作者, ref: "2026-08-08 校对 G3（判定：**部分对**）：「便于共用只是一个很小的原因。主要原因是整洁便于管理。」"}
edges:
  analogous_to: [s7-package-natives-mirror-structure]
  references: [s_use-mhwi-stracker-loader-nativepc]
aliases: [武器 mod 目录, nativePC/wp, wp 文件夹, ham031, swo001, mod 文件夹, 武器编号, 武器类型缩写, 贴图放哪, 武器 mod 结构, Global Replace]
---

## 目录结构

```
<游戏安装目录>/
└─ nativePC/
   └─ wp/
      ├─ <武器类型>/            例：ham（大锤）
      │  ├─ <武器编号>/         例：ham031  ← 你要替换的那把
      │  │  └─ mod/             ← .mod3 与 .mrl3 放这里
      │  └─ <你的 mod 名>/      例：ZenobiaGreataxe  ← 贴图放这里
```

三件事各就各位：

| 文件 | 放哪 |
|---|---|
| `.mod3` | `wp/<类型>/<编号>/mod/` |
| `.mrl3`（**复制原武器的那份来改**） | 同上 |
| `.tex` 贴图 | **`wp/<类型>/<你的 mod 名>/`** —— 不在武器文件夹里 |

## 「便于共用」不是主要理由——**整洁便于管理**才是

本项目作者 2026-08-08 校对 G3（判定 **部分对**）：

> **「便于共用只是一个很小的原因。主要原因是整洁便于管理。」**

⇒ 所以介绍这条做法时，**别把"换目标武器时省事"当成主卖点** ——
那个好处真实存在但很小。**主要理由就是目录清爽、找得到东西。**

这也意味着：**别用"你以后可能要换武器"来说服用户** ——
多数人不会换，用这个理由会显得这条建议无关紧要。
该说的是「**贴图和模型分开放，目录不乱**」。

## 贴图放哪：其实随意，但建议固定习惯

**作者答复（A1.4）**：

> 贴图是通过 mrl3 内的路径来指引的（**路径可修改**），
> 所以只要路径和实际文件对应上，**怎么放都随意**，
> 但**最好养成放一个固定位置的习惯**。

所以下面这个「另建一个与武器无关的文件夹」的做法是**一种好习惯，不是硬规则**：

> 贴图不在武器编号目录里，整个 mod 就能轻松搬到另一把武器上。

因为 mrl3 里的资源路径指向 `wp/<类型>/<你的 mod 名>/...`，
与"哪把武器"无关。换目标武器时只需：

1. 把 `mod/` 目录挪到新武器编号下；
2. **贴图文件夹一动不动**；
3. mrl3 里的贴图路径**不用改**。

反过来，如果贴图放在 `ham031/` 里，换到 `ham045` 就得把
mrl3 里每一条路径都重写一遍。

## 改路径用 Global Replace

旧文的做法是在材质编辑器里用 **Global Replace** 批量替换：

```
wp/ham/ham031/ham031_    →    wp/ham/ZenobiaGreatAxe/ZenobiaGreataxe
```

**这是一次性动作**——按上面的结构摆好之后，以后换武器不再需要改。

> **大小写不敏感**（作者答复 B14），**但建议保持一致**。
> 所以旧文示例里 `ZenobiaGreatAxe` vs `ZenobiaGreataxe` 的不一致不会导致问题。

## 一处更正：MT 侧的默认规则同样是「镜像」

本原子早先写过「MT 侧故意不镜像贴图路径」，**把例外说成了通则**。

**MT 侧的基本规则与 RE 侧一样是镜像**：
`nativePC/` 里的结构 = 解包后 `chunkN/` 里的结构（去掉 chunk 前缀）
→ [[s7-mhwi-nativepc-mirrors-chunk-layout]]。

**贴图另放是有意的例外**，不是不同的规则。它之所以成立，是因为：

> **贴图不是被游戏按固定路径加载的，而是被 mrl3 指着的。**
> 受"必须镜像"约束的是前者（mod3、mrl3），不是后者。

判据一句话：**这个文件是被游戏直接找的，还是被另一个文件指着的？**

## 与 RE Engine 侧的对照

RE 侧是 `natives/<STM|x64>/` 下镜像原始资产结构
→ [[s7-package-natives-mirror-structure]]。

**两侧原则相同**（路径即引用；被引用的文件跟着引用走），
差别只在根目录名与分叉规则（RE 侧还有 STM/x64 之分）。

但**具体路径不能照抄**。RE 侧贴图能否自定义到任意位置
仍是部分缺口 → 见 `q050`。

## 各武器类型的目录

**已由作者补齐**：14 种武器的目录缩写全集在
`reference/mhwi-weapon-types.yaml`。

> **我猜错了一个**：`swo` **专指太刀**，不是泛指剑
> （大剑是 `two`、片手剑是 `one`）。`ham` = 大锤猜对了。
> 只观测到两个就去猜展开 —— 正是纪律 16 说的「候选可能不全」。

## 相关
[[s7-package-natives-mirror-structure]] · [[s2-mhwi-weapon-single-bone-weights]] ·
[[s_use-mhwi-stracker-loader-nativepc]] · [[s5-mrl3-cmm-weapon-gameplay-indicators]]
