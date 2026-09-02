---
id: s4-chain-angle-limits-undocumented
title: chain 角度限制怎么调（六种 Angle Mode 与各字段含义）
stage: S4_physics
problem_type: 原理概念
knowledge_kind: 概念
game: [MHWs, RE4, RE9, RE2, RE3]
engine: [RE_Engine]
format: [chain, chain2]
toolchain_era: current
audience_level: L4
severity: 显示异常
necessity: 可选
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "RE-Chain-Editor/modules/re_chain_propertyGroups.py:1835-1920（`chainNodePropertyGroup` —— 类声明在 `:1835`，本条原写 `:1836`，差一行）· :570-575"}
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Custom-Model-Importing-Guide 文末「TODO Angle limits, chain links」（文档侧仍为空白）"}
  - {type: 插件源码, ref: "2026-08-16 复核 RE-Chain-Editor @ `54ed5d4`，把「那个 XYZ 轴对象到底是什么」定案：`modules/blender_re_chain.py:699-705` —— `_ANGLE_LIMIT` 是一个 `empty_display_type = 「ARROWS」` 的空对象，而它的 `rotation_quaternion` **被直接赋成节点的 `angleLimitDirection{W,X,Y,Z}`**（导入时逐字段读进来），位置/缩放再由 COPY_LOCATION / COPY_SCALE 约束跟随节点。⇒ **旋转那个箭头对象，就是在写文件里的角度限制方向四元数**，不是「辅助显示」。· `:716,724`（另一个 `_ANGLE_LIMIT_HELPER` 才是可视化：一盏 SPOT 灯，`light_data.spot_size = angleLimitRad` —— **半径被当成锥的开口角**）· `re_chain_operators.py:1469-1476`（一个**内置的角度限制递增算子**：`angleLimitStep = maxAngleLimit / maxIteration`，第 i 个节点取 `step*(i+1)`，超过 maxIteration 之后一律取 maxAngleLimit，提示语 `Applied angle limit ramp ...`）"}
  - {type: 论坛帖, ref: "踩蘑菇 caimogu.cc/post/916666（赛博龙舌兰《从零开始的手搓物理-Chain.48文件的生成》，2023-12-30，全文）里一个**极端值对照实验**：「假如说极端情况下**弹性直接拉满，x 轴朝向改成 120° 放飞自我**，但实际上在极高弹性下它**还是保持着原本的骨骼角度**，和原本 T-pose 时的模型动作一样，所以 struct chainsettings 其实本身是**模型运动的角度限制**，其中的**四元数朝向只是为了控制角度限制的参考，并不会直接控制骨骼方向**（当然你要把角度限制调成 0.1° 另说）」⇒ 与源码侧的结论方向一致，但它证的是**游戏侧行为**，源码证不到那一层"}
  - {type: 插件源码, ref: "`RE-Chain-Editor/modules/re_chain_propertyGroups.py:1725-1731`（`angleLimitDirectionMode` 挂在 **chainGroup** 上，枚举只有两项：`0 = AngleLimitDirectionMode_BasePose` / `1 = AngleLimitDirectionMode_MotionPose`；`description` 写着 `Version 35 and above only` ⇒ **版本闸门是硬的**，但**两者行为差别源码没写**，description 正文只有一句 `Apply Data to attribute.`）· `:1732-1736`（同一结构上的 `colliderQualityLevel` 标着 `Version 48 and above only`，可见这类版本注记是作者惯例）"}
  - {type: 插件源码, ref: "RE-Chain-Editor/modules/re_chain_propertyGroups.py:1836-1844（`angleLimitRad` 声明为 `subtype = \"ANGLE\"`，`soft_min=0.0` / `soft_max=180.0`）· file_re_chain.py:630,662（`read_float` / `write_float` 原样读写，无单位换算）· blender_re_chain.py:724（`light_data.spot_size = angleLimitRad`，而 Blender 的 `spot_size` 本就是弧度）⇒ **文件里存弧度、面板按角度显示**，这一处 2026-08-20 补"}
  - {type: 论坛帖, ref: "踩蘑菇 caimogu.cc/post/261738（诸葛不太亮《chain.48文件概述讲解》，全文）给出 chain 侧同族参数的**逐条读法，且每条都自带对冲**：「参数 angleLimitRad，**可能**代表骨骼的旋转限制弧度，数值 **0.78 为弧度，转换为角度则为 45 度左右**」·「参数 angleLimitDistance，**可能**代表骨骼的旋转距离限制，**一般不用管，所以我也没测过效果**」·「参数 angleLimitRestitution，**可能**代表骨骼的旋转恢复限制，紧接着的 speed 代表恢复停止速度」·对四元数本身：「至于四元数它到底是怎么个运作方式，**笔者也没完全弄明白**」"}
  - {type: 社区权威 wiki, ref: "mhvuze/MonsterHunterRiseModding wiki 的 `Editing-Chains-with-RE-Chain-Editor`（`sources/raw/mhrise-wiki/`）：「This process involves lots of trial and error, as **angle limits are not fully understood** as of writing this.」「Make sure **「Angle Limit Radius」 is not set to 0** on the chain node or the angle limit will have no effect.」「Generally **the X axis of the angle limit should be facing in either the same direction or the opposite direction as the tail of the bone**.」后两条只有这一个来源"}
edges:
  references: [s4-chain-port-angle-limit-rotation-must-relocalise]
aliases: [Angle Limit, 角度限制怎么调, AngleMode, LimitCone, LimitHinge, 角度限制模式, _ANGLE_LIMIT,
  angleLimitRad, Angle Limit Rad, 锥角, 锥的开口角, angleLimitDistance, angleLimitRestitution,
  angleLimitDirectionMode, Angle Limit Direction Mode, 角度限制朝向模式, BasePose, MotionPose]
---

## 本原子的来历：文档空着，源码答了

NSACloud 的自定义模型导入指南在这一节标着 **`TODO Angle limits, chain links`**，
至今未写。以下内容全部**来自 `RE-Chain-Editor` 源码的字段定义与枚举**，
`verified_by: 插件源码`——权威度仅次于作者亲述，且比任何社区经验都可靠。

> 这是「用源码填连权威文档都空着的洞」的第一个成功案例。

## Angle Mode：六种角度限制模式

`chainNode.angleMode`，括号内是源码里的说明文字：

| 值 | 模式 | 含义 |
|---|---|---|
| 0 | `AngleMode_Free` | **任意方向**（不限制） |
| 1 | `AngleMode_LimitCone` | 把节点方向**限制在一个锥体内** |
| 2 | `AngleMode_LimitHinge` | **绕 Z 轴铰接**（像门轴，只能单轴摆动） |
| 3 | `AngleMode_LimitConeBox` | （源码无说明） |
| 4 | `AngleMode_LimitOval` | 锥体**沿 Y 轴压扁** |
| 5 | `AngleMode_LimitElliptic` | 锥体**沿 Z 轴压扁** |

选型直觉：头发/裙摆一般用 `LimitCone`；只该单向摆动的部件（如挂饰、开合结构）
用 `LimitHinge`；需要「左右能晃、前后不能」这类各向异性时用 `LimitOval` / `LimitElliptic`。

## 角度限制相关字段

| 字段 | 含义 | 取值 |
|---|---|---|
| `angleLimitRad` | **节点相对角度限制方向可旋转的量** | 角度值，惯用区间 **0–180°** |
| `angleLimitDirectionMode` | 角度限制锥体的朝向模式（在 **Chain Group** 上，不在 Node 上） | `0 = BasePose` / `1 = MotionPose`，**仅 chain 版本 ≥ 35 存在** |
| `angleLimitInteractionRatio` | 角度限制的交互比率（在 **Chain Settings** 上） | 浮点 |

### `BasePose` 与 `MotionPose` 的差别：**源码没写，本库未验证**

枚举名与版本闸门是硬的（源码里就这两项，且描述写着「Version 35 and above only」），
但**两者行为上差在哪，源码的 description 一个字都没说**（那一格是 `Apply Data to attribute.`）。

从命名能推的只有方向：一个以**绑定姿态**为锥体基准，另一个以**当前动画姿态**为基准
—— 后者意味着锥体会随动作转。**这是命名层推断，判据优先级低于拓扑与常数（纪律 20），
本库没有验证过。** 实践侧的观察是：绝大多数情况用 `BasePose`，偶尔见到有人用 `MotionPose`
（作者 2026-08-22 的说法），而用它的人也说不清含义。

每个节点有一个对应的 `_ANGLE_LIMIT` 对象，用于在 Blender 里可视化锥体朝向。
锥体颜色可在插件偏好里改（`Angle Limit Color`，默认橙黄）。

## 2026-08-16 定案：那个 XYZ 轴对象**就是**方向本身

原来本原子只写了「每个节点有一个 `_ANGLE_LIMIT` 对象，用于可视化锥体朝向」。
源码给出的关系比"可视化"强得多：

```
_ANGLE_LIMIT（空对象，显示成 ARROWS）
    └ rotation_quaternion  ←→  节点的 angleLimitDirection{W,X,Y,Z}   就是同一个东西
_ANGLE_LIMIT_HELPER（一盏 SPOT 灯）
    └ spot_size            ←→  angleLimitRad                        半径 = 锥的开口角
```

⇒ **旋转那个箭头对象，就是在写文件里的四元数** —— 不是摆个参考物。
⇒ 而 `angleLimitRad` 在插件里被当成**锥的开口角**在画。

### 所以「Radius 设成 0 则角度限制完全不生效」有了机制侧的解释

`angleLimitRad = 0` ⇒ 那盏灯的 `spot_size = 0` ⇒ **一个开口角为零的锥**。
这与 wiki 的说法一致：

> 「Make sure "Angle Limit Radius" is not set to 0 on the chain node
> or **the angle limit will have no effect**.」

但要说清证据的边界：**源码只证明"插件把 0 画成零开口锥"**，
**没有证明游戏在 0 时的行为**。⇒ 「不生效」这个结论仍是 wiki 的说法，`只能实测`。

### 朝向怎么摆（wiki，单来源）

> 「Generally **the X axis** of the angle limit should be facing in either
> the same direction **or the opposite direction** as **the tail of the bone**.」

⇒ 即：让 `_ANGLE_LIMIT` 的 **X 轴与骨骼尾端同向或反向**。
「同向或反向都行」这个措辞值得留意 —— 说明**要紧的是轴线，不是正负朝向**。

## 2026-08-20 补：一个极端值实验，把「限制」与「驱动」分干净了

源码说的是**「四元数就是角度限制方向」**；有人拿极端值验了**游戏侧**：

> 弹性拉满 + 把 X 轴朝向改成 120°「放飞自我」 ——
> **骨骼还是保持原本的角度**，和 T-pose 时一样。

⇒ **四元数是限制锥的参考系，不是驱动力的方向。**
把它转到别处，只是把「允许摆动的范围」搬走了，不会把骨骼拽过去。

原作者自己补的例外：**「当然你要把角度限制调成 0.1° 另说」** ——
锥收得足够窄时，限制在观感上就等同于固定朝向了。照录这句，别把结论说死。

> 这与源码侧结论**方向一致但证的不是同一层**：
> 源码只证明了「插件在写哪个字段」，
> 这个实验证明的是「**游戏拿它做限制、不做驱动**」（纪律 4）。

### 顺带：chain 侧同族参数的读法，全部自带「可能」

诸葛不太亮讲 `chain.48` 时逐条标了不确定，照录：

| 参数 | 原话 |
|---|---|
| `angleLimitRad` | **可能**代表旋转限制弧度；**0.78 弧度 ≈ 45°** |
| `angleLimitDistance` | **可能**代表旋转距离限制；「一般不用管，**我也没测过效果**」 |
| `angleLimitRestitution` | **可能**代表旋转恢复限制；紧跟的 `speed` 是恢复停止速度 |
| 四元数本身 | 「**笔者也没完全弄明白**」 |

`0.78 rad × 180/π = 44.7°` —— 与他写的「45 度左右」对得上（纪律 45）。

**而这一句去源码里核，核出了本表上面那行的一个隐含前提**：

```
re_chain_propertyGroups.py:1836-1844   angleLimitRad: FloatProperty(
        soft_min = 0.0, soft_max = 180.0, subtype = "ANGLE" )
file_re_chain.py:630 / :662            read_float / write_float —— 原样读写
blender_re_chain.py:724                light_data.spot_size = angleLimitRad
```

Blender 的 `subtype = "ANGLE"` 是**界面按角度显示、内部按弧度存**；
`spot_size` 也本就是弧度。⇒ **文件里是弧度，你在面板上看到的是角度**，
两者相差 `180/π ≈ 57.3` 倍。

- 上面参数表里那句「角度值，惯用区间 0–180°」说的是**面板读数**，没错；
- 但**拿 010 或模板直接读文件时看到的是 0.78 这种数**，别按角度理解。

> 顺带一处可疑：`soft_max = 180.0` 是按属性的**原生单位**（弧度）给的，
> 照字面就是约 10313°。**这更像是作者按角度写的一个滑手**，
> 效果是这个软上界实际上不起作用。**只是观察，没去问过作者。**
单来源，且 wiki 自己承认「angle limits 尚未被完全理解」。

## 一个 wiki 没写的功能：**内置的角度限制递增**（源码）

插件里有一个算子，能对选中的 Chain Group **一键铺一条递增的角度限制**：

```
angleLimitStep = maxAngleLimit / maxIteration
第 i 个节点  →  angleLimitRad = step × (i+1)
超过 maxIteration 的节点 → 一律取 maxAngleLimit
```

⇒ 也就是说「**靠根部限制紧、越往末端越松**」这种做法是被插件当成常见需求内置的。
对着 wiki 那句「angle limits 全靠反复试错」，这个算子是**省事的起点**：
先铺一条 ramp，再逐个微调，而不是从零开始一个个填。

## 一个很实用的细节

插件默认开启 **`Hide Last Node Cone`**，源码里的理由是：

> 最后一个节点**通常是不用的，并且带着一个假的旋转值**（dummy rotation value）。

所以**不要花时间调最后一个节点的角度限制**——那个值本来就没意义。

## 仍然未知（源码里也是 TODO）

以下三个字段在源码中的 description 就写着 `#TODO Add description`
——**作者本人也没确定它们的作用**：

- `angleLimitDistance`
- `angleLimitRestitution`
- `angleLimitRestituteStopSpeed`

从命名**推测**（未验证）：后两个与「撞到角度上限后的回弹」有关
（restitution = 弹性恢复系数，stop speed = 停止阈值）。
**这只是命名推测，不要当结论用。**

**`chain links` 仍然完全没有资料** —— 文档没写，本次源码勘探也未覆盖到。

## 相关
[[s4-chain-collision-filter-flags]] · [[s4-chain-settings-need-multiple]] · [[s4-chain-node-collision-shapes]] ·
[[s4-chain-port-angle-limit-rotation-must-relocalise]]
