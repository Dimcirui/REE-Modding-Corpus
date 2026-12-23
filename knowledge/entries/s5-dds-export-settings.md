---
id: s5-dds-export-settings
title: DDS 导出设置怎么填（类型 / Mip / 压缩格式）
stage: S5_material
problem_type: 操作步骤
knowledge_kind: 参数
game: [MHWs, RE4, RE9]
engine: [RE_Engine]
format: [dds, tex]
toolchain_era: current
audience_level: L2
severity: 显示异常
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
verification_status: 源码已定案
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Custom-Model-Importing-Guide#converting-textures · Textures#dds-to-tex"}
  - {type: 插件源码, ref: "RE-Mesh-Editor/modules/tex/re_tex_operators.py:170-173（自动选压缩格式：文件名含 `_alb` 或 `_emi.` → `BC7_UNORM_SRGB`，否则 `BC7_UNORM`）· :95-98（`generateMipmaps` 默认 True，说明里写「除非是 UI 贴图否则别关」）"}
edges:
  requires: [intel-texture-works]
aliases: [DDS 导出设置, BC7 sRGB, BC7 Linear, Mip Maps, Color + Alpha, 压缩格式选哪个,
  BC7_UNORM_SRGB, BC7_UNORM, 自动选了线性, 贴图颜色发灰]
---

## 三项设置

| 设置 | 值 |
|---|---|
| Texture Type | **始终** `Color + Alpha` |
| Mip Maps | **始终** `Auto Generate` |
| Compression | **albedo（ALBD/ALBM）→ `BC7 sRGB`；其余一切 → `BC7 Linear`** |

sRGB / Linear 的分界就是**颜色数据 vs 数据数据**：只有 albedo 和自发光是给人眼看的颜色，
法线、粗糙度、遮罩都是数值，必须走线性空间。

## 这条有三个互相独立的来源都同意

| 来源 | 说的 |
|---|---|
| 社区 wiki（RE 侧） | albedo → BC7 sRGB，其余 → BC7 Linear |
| **RE-Mesh-Editor 源码** | 文件名含 `_alb` / `_emi.` → `BC7_UNORM_SRGB`，否则 `BC7_UNORM` |
| 本项目作者答复 D1.2（**MHWI 侧**） | 色彩贴图用 `BC7S`、非色彩（含法线）用 `BC7L` |

第三条是**另一个引擎**上的判断，不能当作 RE 侧的直接证据——
但三者在**同一条原则**（色彩 vs 数据）上一致，这条原则本身可以放心用。

## 工具的自动判断是**按文件名字符串**的

源码就这两行：

```python
if "_alb" in lowerFileName or "_emi." in lowerFileName:
    item.ddsCompressionType = "BC7_UNORM_SRGB"
else:
    item.ddsCompressionType = "BC7_UNORM"
```

所以：**albedo 文件名里没有 `_alb`，就会被静默按线性处理**，
表现是**颜色发灰 / 偏暗**，而不是报错。
自发光判的是 `_emi.`（**带点**）——`xxx_emi.png` 命中，`xxx_emim.png` 不命中。

判据：**贴图整体颜色不对但形状正常时，先看文件名有没有 `_alb`**，
再去怀疑色彩空间设置。
（转换对话框里那一列压缩格式是**可以手改的**，自动判断只是默认值。）

## 保存路径

Photoshop 里 `File > Save a Copy`（`Alt + Ctrl + S`）→ 选 Intel Texture Works 的 DDS。
文件名随意，因为贴图路径稍后在 MDF 里单独设。

## 必须用 Intel 插件，不要用 Nvidia 的

Nvidia DDS 插件**无法保存 sRGB 与 Linear 两种 DDS**，而上面那一栏正是必须区分的。
详见 [[s5-intel-vs-nvidia-dds-plugin]]。

## TGA 路线的对应设置

若走 TGA（无损但体积大）：Targa Options 里**始终选 `32 bits/pixel`**，否则 alpha 通道会丢。

## 相关
[[s5-intel-vs-nvidia-dds-plugin]] · [[s5-export-over-original-tex]] · [[s5-albedo-compression-format-conflict]]
