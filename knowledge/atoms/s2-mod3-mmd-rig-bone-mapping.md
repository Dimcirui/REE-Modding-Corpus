---
id: s2-mod3-mmd-rig-bone-mapping
title: 三次元模型移植：MMD 日文骨名与通用绑定名到 MhBone 编号的对应表
stage: S2_skeleton
problem_type: 操作步骤
knowledge_kind: 操作
game: [MHWI]
engine: [MT_Framework]
format: [mod3]
toolchain_era: era_agnostic
audience_level: L3
severity: 显示异常
necessity: 必须
confidence: 经验
verified_by: 领域作者判断
status: current
last_verified: 2026-08
source:
  - {type: 领域作者判断, ref: "本项目作者（辅助工具作者；**不是 MHW Model Editor 的作者**，MHWME 作者是诸葛不太亮）修订表《身体ID及对应部位.xlsx》的「日文别称(MMD)」与「英文别称」两列，31 / 34 行有值"}
edges:
  requires: [s2-mod3-mhbone-naming-3digit]
  references: [s2-mod3-bone-role-taxonomy]
aliases: [MMD, 三次元, 三次元模型, 移植, 骨骼对应, 骨架对齐, 上半身, 下半身, 首, 肩, 腕, ひじ, 手首, 足, ひざ, 足首, spine1, clavicle, scapula, wrist, ankle, 权重迁移, 骨骼改名]
---

## 用途

把 MMD 模型或其它来源的三次元模型移植到 MHWI 时，
最费时的一步是**把外来骨架对齐到 MHWI 的骨骼编号**。
修订表给出了两套外部命名标准到 `MhBone_XXX` 的对应，这里是主干部分。

## 逐行对照已在参考表里

**MMD 日文骨名 / 通用绑定名 → `MhBone_XXX` 的逐行对应**：
→ `reference/mod3-bone-functions.yaml` 的 `mmd` / `rig_alias` 字段
（31 / 34 行有值，**每个编号一条可独立检索的条目**，
日文骨名与通用名都进了别名 —— 直接搜「上半身」或「spine1」就能命中）。

> 本原子此前**重复抄了一份"主干部分"摘录**。两份拷贝会各自漂移，
> 而参考表那份才是从修订表直出的。已删除摘录（F128）。

**本原子留下的是那张表逐行放不进去的东西 —— 三条映射规则。**

## 三个必须注意的地方

**一、MMD 的「腕捩」「手捩」是扭转骨，不要映射到主干。**
MMD 里 `腕` 与 `腕捩` 是两根不同的骨骼；MHWI 侧对应关系是
**`006` 上臂（主干）+ `080` 上臂扭转（旁挂派生骨）**。
表里 `006` 一栏同时列了「腕/腕捩」，那是"这一段对应 MMD 的这两根"，
**不是说两根都映射到 006**。

> 006 是主干这一点由**骨骼层级拓扑**确定（作者：「006 直接连接着 007 和 005」）
> —— 它在 005(肩) → 007(前臂) 的父子链中间，主链里不会插扭转骨。

**二、`root` 在通用命名里对应两个编号。**
`000`（原点，定位骨）与 `013`（骨盆，主控骨）。
外来骨架的根骨要看它实际驱动什么：**驱动身体形变的进 `013`，纯定位的进 `000`**。

**三、名字必须改成 `MhBone_XXX` 格式，严格三位补零。**
对齐编号之后还得改名，`MhBone_004` 而不是 `MhBone_4`
→ [[s2-mod3-mhbone-naming-3digit]]。

## 面部另算

MMD 模型的表情骨/面部骨与 MHWI 的 `300–418` 段是另一套对应，
本表未覆盖 → [[s2-mod3-face-bone-ids]]。

## 相关
[[s2-mod3-mhbone-naming-3digit]] · [[s2-mod3-bone-role-taxonomy]] ·
[[s2-mod3-face-bone-ids]] · [[s3-transfer-weights-method]]
