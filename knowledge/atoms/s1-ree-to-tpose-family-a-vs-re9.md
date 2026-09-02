---
id: s1-ree-to-tpose-family-a-vs-re9
title: 为什么生化9（RE9）的骨骼朝向要单独处理——RE4重制版/荒野/崛起共用同一套约定，RE9不在这一族里
stage: S1_pose
problem_type: 原理概念
knowledge_kind: 概念
game: [RE9, RE4, MHWs, MHRise]
engine: [RE_Engine]
format: []
toolchain_era: current
audience_level: L4
severity: 显示异常
necessity: 可选
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "Modding-Toolkit/core/pose_ops.py @ `arbiters/Modding-Toolkit` `4ef1dbd`（2026-08-19，作者本地提交，尚未 push GitHub，作者 2026-08-20 授权直接同步钉版）。`_REE_ZERO_BASIS`（:127-131）是归零目标基；`_detect_ree_game`（:368-380）按各游戏私有骨骼名单（`_REE_TPOSE_BONES`，:302-351）的覆盖率自动判定游戏，DMC5/RE4R 因骨骼名完全相同额外靠 `_REE_SIGNATURE_BONES`（:360-362，DMC5 独有 `Stomach`）定案。RE4R（:234-245 注释 + :340）、MHWS（:302-339）、街霸6/SF6（:256-271）、崛起/MHRise（源码内部命名 `MHRS`，:273-293）、DMC5（:344-350，与 RE4R 共用骨骼名单）实测均直接落在 `_REE_ZERO_BASIS` 上（0.00°~0.352°），**这五作共享同一朝向约定，源码注释称其为 \"family A\"**。RE9 独立一族：`_build_re9_correction`（:175-189）与 `_build_re9_c_supplement`（:196-228）给出逐骨骼修正矩阵 C，归零目标变成 `_REE_ZERO_BASIS @ C`（`zero_pose_bone_rotations`，:456-459）；`_REE_BONE_CORRECTION = {\"RE9\": ...}`（:193）是**唯一**登记了修正表的游戏，其余游戏该表为空即直接退回 family A 行为（:494-495）。"}
  - {type: 插件源码, ref: "Modding-Toolkit/core/mesh_port_ops.py:152-175（`_fallback_table` / `_tpose`）+ core/bone_correction.py:384-397（`derive_bone_correction`）：这套 T-Pose 归零同时是跨游戏骨骼移植的前置步骤——源骨架与目标骨架各自 `bpy.ops.modder.ree_to_tpose()`（`mesh_port_ops.py:206`）后处于同一物理姿态，再逐骨反解旋转差 `C = R_src⁻¹ · R_dst`（`bone_correction.py:415`），吸附到最近的带符号置换阵。RE9 的修正表在这里被反着用：从 RE9 移植出去时查目标游戏的表，移植进 RE9 时若目标查不到就取源游戏（RE9）的表求逆——`mesh_port_ops.py:157-160` 的注释明确这就是为什么早期实现只处理了一个方向，锁骨移植进 RE9 曾因此错 179.8°、拇指错 89-106°。"}
edges:
  references: [s1-matrix-zero-usage, s2-cross-game-preset-detect-genuine-tie-re4-mhws]
  exception_to:
    - target: s1-matrix-zero-usage
      dimension: game   # RE9 与 family A（RE4R/MHWS/MHRise 等）需要的处理不同，仍是按「作品」分岔——
                         # 只是现行版本的分岔结果是"自动加修正"而不是"完全不支持"，见正文
aliases: [RE9 矩阵归零, 生化9 骨骼方向不对, family A, 骨骼朝向约定族, RE9 除外, 归零基, REE to T-Pose,
  跨游戏移植骨骼, 骨骼修正矩阵, 逐骨骼修正, C矩阵, 生化9 骨骼修正, RE4R 转 RE9, RE9 转 RE4R]
---

## 结论

**这不是"RE9 特殊"，是"RE9 不在大多数作品所在的那一族里"。**

插件把每根骨骼在 T-Pose 下的世界朝向强制覆写成一个固定目标（`_REE_ZERO_BASIS`，骨骼 Y 轴对准
世界 +Z）。这个目标只在**同一朝向约定**下才直接成立——而 RE4 重制版、荒野（MHWS）、
生化危机崛起/曙光（MHRise，插件源码内部叫 `MHRS`）、街霸6、DMC5 这五部作品的标准 T-Pose，
实测**逐骨骼都精确落在这同一个目标上**（最大偏差 0.352°）。源码把这一族称为 **"family A"**。

**生化9（RE9）不属于这一族。** 它的原生骨骼朝向平均偏离这个目标 118.8°，且左右不对称——
没法只靠"换一个统一目标"解决。

## 机制：怎么处理 family A 之外的游戏

对 family A，直接把每根骨骼摆到 `_REE_ZERO_BASIS`。对 RE9，每根骨骼额外带一个**修正矩阵 C**，
真正的目标变成 `_REE_ZERO_BASIS @ C`。C 只有 6 个不同的值，按部位+左右分组
（手臂/手部同侧一致、对侧整体翻转，腿部另成一组，脚趾自成一组），且都是**带符号置换阵**
（每行只有一个 ±1，其余为 0）——因为这类修正在几何上就是"整体转 90°/180°"这种坐标轴互换，
不是任意角度的微调。

**唯二例外**（不是带符号置换阵）：

| 部位 | 为什么特殊 |
|---|---|
| **拇指** | 天生就不轴对齐（不是工具的近似误差），只能用第三方实测矩阵，不能吸附成整数置换阵 |
| **中轴骨**（髋/脊/颈/头） | 见 [[s1-ree-to-tpose-torso-correction-unstable]]——这部分的修正**不稳定**，换参考骨架结果会变 |

## 这套机制不只是给"矩阵归零"按钮用的

同一套 `_REE_ZERO_BASIS` / 逐骨骼 C 也是**跨游戏骨骼移植**的底层依据：源骨架与目标骨架各自先
做一次 T-Pose 归零，让两者处于同一个"标准姿势"，再逐骨反解两者的旋转差、吸附成置换阵——
这正是 [[s1-matrix-zero-usage]] 里"矩阵归零是为了造一个可比较的参照"这条结论的具体应用对象。

RE9 的修正表在这里是**双向**使用的：从 RE9 移植出去时用它，移植进 RE9 时把它求逆再用。
早期实现只处理了前一个方向，导致移植进 RE9 的模型锁骨错 179.8°、拇指错 89-106°——
这两个数字后来就是 `_build_re9_c_supplement` 里明确要消灭的对象。

## 澄清触发器

本原子挂 `exception_to` 且例外维度为 `game`。用户提问涉及"矩阵归零"/"REE to T-Pose"而未说明
游戏时，Agent 应先问「你做的是哪个游戏？」——因为 family A（RE4 重制版/荒野/崛起等）与
RE9 走的不是同一条计算路径，只是现行版本两条路径都有结果，不像旧版本那样 RE9 直接不可用。
见 taxonomy.yaml 的 clarification_rules。

## 边界

- 本条讲的是**当前**（`4ef1dbd`）插件的行为。旧版本插件没有这套修正表，RE9 因此完全不适用
  矩阵归零——那条历史结论见 [[s1-matrix-zero-re9-exception]]（已标 `superseded`）。
- 街霸6、DMC5 不是本库覆盖的角色模型替换目标游戏，这里的数据来自源码注释里的实测记录，
  仅作为"family A 的范围有多大"的佐证，不代表本库准备覆盖这两部作品。
- 中轴骨（髋/脊/颈/头）不适用本条"置换阵稳定可靠"的结论，见专门的边界原子
  [[s1-ree-to-tpose-torso-correction-unstable]]。

## 相关
[[s1-matrix-zero-usage]] · [[s1-matrix-zero-re9-exception]] · [[s1-ree-to-tpose-torso-correction-unstable]] ·
[[s2-cross-game-preset-detect-genuine-tie-re4-mhws]]
