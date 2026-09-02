---
id: s5-mrl3-param-naming-convention
title: mrl3 参数名是可解码的——前缀给类型，后缀给取值范围
stage: S5_material
problem_type: 原理概念
knowledge_kind: 概念
game: [MHWI]
engine: [MT_Framework]
format: [mrl3]
toolchain_era: era_agnostic
audience_level: L4
severity: 显示异常
necessity: 可选
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mrl3/dict/propname.py（459 个参数名全集）· mrl3_properties.py:196-208（数据类型枚举）"}
edges:
  references: [s5-mrl3-sampler-cbuffer-unknown]
aliases: [fRoughness, uiUNorm, uiColor, uiSNorm, uiDirection, mrl3 参数名, 参数怎么看, bUseCMM]
---

## 结论：不用逐个查表，参数名自带类型信息

`template.mrl3` 里共 **459 个参数**。命名遵循一套一致的约定，**看名字就能读出类型与取值范围**。

### 前缀 = 数据类型

| 前缀 | 类型 | 数量 |
|---|---|---|
| `f` | float | **376** |
| `b` | bool | **75** |
| `i` | int | 3 |
| `V` | 向量 | 1 |
| `CB` | **不是参数**，是 Constant Buffer 组头 → [[s5-mrl3-sampler-cbuffer-unknown]] | 4 |

### 后缀 = UI 呈现与取值范围

| 后缀 | 含义 | 取值范围 | 数量 |
|---|---|---|---|
| `__uiUNorm` | unsigned normalized | **0 ~ 1** | 146 |
| `__uiColor` | 颜色 | RGB(A) | 49 |
| `__uiSNorm` | signed normalized | **-1 ~ 1** | 17 |
| `__uiDirection` | 方向向量 | — | 10 |
| （无后缀） | 无 UI 约束的裸值 | 取决于类型 | 其余 |

### 读法示例

```
fRoughness__uiUNorm     → float，粗糙度，取值 0~1
fBaseMapFactor__uiColor → float 组，基础贴图系数，颜色形式
bUseCMM                 → bool，是否启用 CMM（变色贴图）
fPartsMaskW__uiUNorm    → float，部位遮罩 W 通道，0~1
```

**这套约定的实用价值**：遇到没见过的参数，先从名字判断它是开关还是数值、
数值是 0~1 还是 -1~1。填错范围是「参数看着改了但表现莫名不对」的常见来源。

## 插件支持的数据类型全集

`FLOAT` / `INT` / `UINT` / `BOOL` / `FLOAT[2]` / `FLOAT[3]` / `FLOAT[4]` / `COLOR`

## 这套规则的一次实证：波动自发光

社区在旧 wiki 里记录的「波动自发光」配方，用的**全是具名参数**
（而不是当年常见的 Unknown 编号）：

| 参数 | 作用 | 从命名可读出 |
|---|---|---|
| `bUseWaveEmit` | 把「呼吸式」自发光换成「波动式」 | `b` = 开关 |
| `fAnimEmitWave` | 每 UV 空间的波数，越大越密 | `f` = 浮点 |
| `fAnimEmitMin` | 蓝通道暗部的最低亮度 | `f` = 浮点 |
| `fAnimEmitSpeed` | 波的移动速度 | `f` = 浮点 |
| `fRefractBlend__uiUNorm` | 启用/禁用全景（panorama）；原作者怀疑这个标签可能标错了 | `f` + **0~1** |

**这六个名字全部能在 459 个参数名的全集里查到** —— 说明社区当年记录的配方
与插件解析出的参数集是同一套东西，规则可用。

（`fRefractBlend__uiUNorm` 紧邻 `fPanoramaTile`，所以原作者猜它其实是全景相关而非折射
——这是个**命名可能与实际作用不符**的例子，提醒：规则给的是类型与范围，不保证语义。）

## 一个顺带的发现

`bUseCMM` 是一个**布尔开关**，控制是否启用变色贴图。
也就是说 CMM 不只是"放不放那张贴图"，还有一个显式开关
—— 参见 [[s5-mrl3-texture-slot-albedo]] 里 CMM 与 EM 的耦合关系。

## 前缀就是类型（旧文明确给出）

CrAs-T 用户指南写得很直接：

| 前缀 | 类型 |
|---|---|
| `b` | **布尔** —— 0 或**非 0**（任何非零值都算真） |
| `f` | **浮点** |
| `i` | **整数** |

> 「非 0 即真」这一点值得记：**`bUseCMM` 填 4 与填 1 等效**。
> 旧文里那些「把某个开关设成 7」之类的说法，
> 若那是个 `b` 开头的参数，**7 与 1 没有区别**。

## 拼写陷阱：源码里是 `fMetalic`，少一个 l

**搜 `fMetallic` 会零匹配。** 正确拼法是 **`fMetalic`**（一个 `l`）
—— 出现在 92 个 cbuffer 里，是 Capcom 那边的拼写。

> 全库统计：`fMetallic` **0 个**，`fMetalic` **92 个**（290 个 cbuffer 中）。

社区文档普遍写成正确英文 `fMetallic`（旧 wiki 就是），
所以**照着教程去插件里搜会搜不到**，很容易以为"这个参数不存在"。

同类需要注意拼法的还有：`fRefraction`（旧文写作 `fRefraction_uiSNorm`，
但源码的后缀分隔符是**双下划线** `__uiSNorm`，写单下划线搜不到）。

**通用做法**：搜参数时**只搜词干**（`Metal`、`Refract`、`Emit`），
不要连后缀一起搜，也不要相信教程里的拼写。

## 相关
[[s5-mrl3-sampler-cbuffer-unknown]] · [[s5-mrl3-texture-slot-albedo]]
