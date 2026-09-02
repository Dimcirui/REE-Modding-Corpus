---
id: s6-mod3-vertex-block-paging
title: mod3 按顶点块大小给网格分页——这解释了导出后网格顺序变了，以及为什么整个文件能超过 65535 顶点
stage: S6_export
problem_type: 原理概念
knowledge_kind: 概念
game: [MHWI]
engine: [MT_Framework]
format: [mod3]
toolchain_era: era_agnostic
audience_level: L5
severity: 无影响
necessity: 可选
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mod3/mod3_parser.py:410-430（`caculateBlock`：blockSize 变化时 `state[\"vertexOffset\"] += (vertexBase + vertexSub) * state[\"currentBlockSize\"]` 并把两个计数器归零；`vertexSub + vertexCount > 65536` 时 base += sub 并归零。**变量名以此处实际字符串为准**：现行插件叫 `currentBlockSize`，`prevBlockSize` 是 **279 插件**里同一角色的名字（`Mod3-MHW-Importer/mod3/Mod3Mesh.py:160-187`，那边写成 `if h.blockSize != prevBlockSize`）—— 机制两代一致，名字不同）· :118-120 与 :360-362（面索引 ∓ vertexSub）· :257（顶点缓冲定位公式）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Mod3-Structure-Notes#vertex-base-sub-and-offset"}
edges:
  references: [s6-mod3-hard-limits, s6-mod3-blocktype-selection]
aliases: [VertexBase, VertexSub, VertexOffset, vertexBase, vertexSub, 顶点分页, 65536, 网格顺序变了, 网格被重排, 面索引偏移, vertMinIndex, 顶点缓冲]
---

## 为什么有这套东西

为了 GPU 渲染优化，**mod3 把网格按顶点块大小（blockSize）归堆**——
同样 blockSize 的网格排在一起，可以用固定步长的缓冲一次处理最多的那批。

为此每个网格头里存三个值：

| 字段 | 单位 | 含义 |
|---|---|---|
| `VertexBase` | 顶点数 | 已翻页掉的顶点累计数 |
| `VertexSub` | 顶点数 | **当前页内**在本网格之前的同 blockSize 顶点数 |
| `VertexOffset` | **字节** | 已结束的 blockSize 段占用的字节总量 |

定位一个网格的顶点数据：

```
vertexOffset + blockSize × (vertexSub + vertexBase)
```

## 两条状态机规则（源码与旧文完全一致）

```python
# 1) blockSize 变了 → 结算上一段的字节量，页计数归零
if blockSize != currentBlockSize:
    vertexOffset += (vertexBase + vertexSub) * currentBlockSize
    vertexBase = 0; vertexSub = 0; currentBlockSize = blockSize

# 2) 当前页要撑爆 2^16 → 翻页
if vertexSub + vertexCount > 65536:
    vertexBase += vertexSub; vertexSub = 0
```

## 由此得到两条实用结论

**一、整个文件可以远超 65535 个顶点。**
`MAX_VERTICES_PER = 65535` 是**单个网格对象**的上限
（见 [[s6-mod3-hard-limits]]）。分页机制让文件级总量不受 16 位限制——
所以"整套装备顶点数很多"本身不是问题，**单个网格超限才是**。

**二、导出后网格顺序变了是正常的。**
网格必须按 blockSize 归堆写出，所以你在 Blender 里的排列顺序不会被保留。
**这不是插件出错**，别去手动调顺序对抗它。

## 面索引是相对的

面索引**以当前页起点为基准**，不是全局顶点编号。
所以读的时候要减 `vertexSub`，写的时候要加回去：

```python
faceBuffer = faceBuffer - vertexSub      # 导入
face_array = np.array(faceList) + vertexSub   # 导出
```

**实用含义**：任何**手改 mod3 二进制**里的面索引的做法（旧世代的十六进制流程），
都必须先弄清这个网格的 `vertexSub` —— 直接照全局编号改必然错。

## 相关
[[s6-mod3-hard-limits]] · [[s6-mod3-blocktype-selection]] · [[s6-mod3-uv-layers-skin-limit]]
