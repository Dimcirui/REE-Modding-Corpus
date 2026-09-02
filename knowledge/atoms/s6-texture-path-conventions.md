---
id: s6-texture-path-conventions
title: mdf2 里的贴图路径怎么写（去前缀、留 .tex、不留数字尾）
stage: S6_export
problem_type: 操作步骤
knowledge_kind: 操作
game: [MHWs, RE4, RE9]
engine: [RE_Engine]
format: [mdf2, tex]
toolchain_era: current
audience_level: L2
severity: 崩溃/黑屏
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
verification_status: 源码已定案
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Troubleshooting #3 · Custom-Model-Importing-Guide Phase 6"}
  - {type: 插件源码, ref: "RE-Mesh-Editor/modules/tex/re_tex_operators.py:267-272（复制时把 `textureBinding.path` 与磁盘文件名对配：键是 `splitext(文件名)[0]`、输出路径是 `modDir + textureBinding.path + splitext(文件名)[1]`）—— 只有在 **MDF 路径以 `.tex` 结尾且不带版本号**时这个等式才成立"}
edges:
  root_cause_of: [s8-infinite-loading-symptom]
aliases: [贴图路径怎么写, natives/stm 要不要写, tex 扩展名, 路径写错,
  路径带不带数字, 贴图复制不过去, 路径末尾]
---

## 规则

路径**相对于 `natives/STM/`** 书写：

```
正确  _Chainsaw/Character/pl/pl30/pl3000/00/pl3000_00_body_albd.tex
错误  natives/STM/_Chainsaw/.../pl3000_00_body_albd.tex     ← 不要前缀
错误  .../pl3000_00_body_albd.tex.143221013                  ← 不要次级数字扩展名
错误  .../pl3000_00_body_albd                                ← 必须带 .tex
```

三条硬要求：**去掉 `natives/stm`（或 `natives/x64`）前缀**、**必须以 `.tex` 结尾**、
**不能带次级数字扩展名**。

## 后两条在插件源码里是可以直接验算的

`Copy Converted Tex` 的配对逻辑就三行：

```python
pathDict[os.path.split(textureBinding.path)[1]] = textureBinding.path
...
if os.path.splitext(entry.name)[0] in pathDict:                  # 键
    outPath = modDir / pathDict[…] + os.path.splitext(entry.name)[1]  # 拼回版本号
```

拿一个真实文件名代进去：

| | 值 |
|---|---|
| 磁盘上的文件 | `pl3000_00_body_albd.tex.143221013` |
| `splitext(…)[0]`（用来查表的键） | `pl3000_00_body_albd.tex` |
| `splitext(…)[1]`（末尾补回去的） | `.143221013` |

⇒ **MDF 里那条路径的末段必须正好是 `pl3000_00_body_albd.tex`** ——
带了数字尾就配不上，少了 `.tex` 也配不上。
这解释了为什么写错的直接后果是[[s5-convert-copy-count-must-match|复制数少一张]]，
而不是当场报错。

**另外：不要留空路径。** 空路径同样导致游戏加载失败。用不到的槽位写内置默认贴图
→ [[s5-null-textures-never-blank]]

## 与打包路径规则的对照（最易混淆处）

| 场合 | 要不要 `natives/` |
|---|---|
| **打包 mod 目录结构** | **要**，且必须精确镜像原始游戏路径 |
| **mdf2 内的贴图引用** | **不要**，去掉前缀 |

两条都对。搞混就是 [[s8-infinite-loading-symptom]]。

## 相关
[[s7-package-natives-mirror-structure]] · [[s8-infinite-loading-symptom]]
