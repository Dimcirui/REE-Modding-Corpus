---
id: s_use-fluffy-first-run-verify-pak
title: 首次用 Fluffy 前**建议**确认游戏 PAK 未被改动过（不是必须）
stage: S_use
problem_type: 环境配置
knowledge_kind: 操作
game: [MHWs, RE4, RE9]
engine: [RE_Engine]
format: [pak]
toolchain_era: current
audience_level: L1
severity: 崩溃/黑屏
necessity: 必须
confidence: 已验证
verified_by: 领域作者判断
status: current
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "REEngine-Modding-Documentation/wiki/Installing-Mods"}
  - {type: 本项目作者, ref: "2026-08-08 校对 G14（判定：**部分对**）：「不是必须，有能力建议检查。」"}
edges:
  requires: [fluffy-mod-manager]
aliases: [Fluffy 怎么用, 装 mod 步骤, 校验文件完整性, PAK 被改过]
---

## 规则

**第一次运行 Fluffy Mod Manager 之前**，最好确保游戏安装目录里的所有 PAK 文件都是未被修改的原版。

## 是"建议"，不是"必须"

本项目作者 2026-08-08 校对 G14（判定 **部分对**）：

> **「不是必须，有能力建议检查。」**

⇒ 所以措辞要收一收：**别写成"必须先验证完整性否则会出问题"**。
它是一条**降低风险的建议** —— 做了更稳，没做也未必出事。
「有能力」这个限定也要保留：验证完整性会重新下载被改动的文件，
**网络或流量受限的用户可能做不了这一步**，不该被这句"必须"卡住。

最简做法：Steam 里右键游戏 → **验证文件完整性**。

## 为什么

Fluffy 的工作方式是**修改 PAK 归档**使游戏加载归档外的 loose 资产。它会记录 PAK 的原始状态
作为基线。如果首次运行时 PAK 已被别的工具改过，这个基线就是错的，后续装卸 mod 都会出问题。

## 安装流程

1. 从 FluffyQuack 官网下载最新版，解压到任意位置
2. **先做上面的完整性校验**
3. 运行一次，选择目标游戏
4. 把 `RAR` / `7Zip` / `ZIP` 格式的 mod 拖进管理器窗口
   （或手动复制到 `[ModManager]\Games\[GameName]\Mods`）
5. 在列表里点击 mod 即安装，再点一次即卸载

## 相关
[[s_use-game-patched-with-mods]] · [[s_use-game-patched-without-mods]]
