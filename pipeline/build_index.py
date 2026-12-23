#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从 knowledge/entries/*.md 构建 index/documents.jsonl。

一个条目 = 一条断言 = 一个可检索单元。构建器**不做 chunk**：条目本身就是手写的
语义单位，切开只会把「一个完整回答」拆成两半。

## 构建期检查

检查分两档，界线是**有没有判断成分**：

- **硬拦**（写不出索引）：uid 撞车、枚举取值未在 taxonomy 里声明过。
  两者都零判断成分，且都修得掉。uid 撞车尤其危险 —— 重复 uid 写得进 jsonl、
  行数照样对，只有下游按 uid 建字典时才**静默**丢条目。
- **只报不拦**：样例外的边、缺 aliases。样例外的边在完整语料里是**信号**而不是错误
  （知识结构自己指出了缺口），拿它拦提交会逼人删掉正确的边去迎合检查。
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ENTRIES = ROOT / "knowledge" / "entries"
TAXONOMY = ROOT / "schema" / "taxonomy.yaml"
OUT = ROOT / "index" / "documents.jsonl"

# 需要对 taxonomy 校验取值的字段 → taxonomy 里的键名
ENUM_FIELDS = {
    "stage": "stages",
    "engine": "engines",
    "knowledge_kind": "knowledge_kinds",
    "toolchain_era": "toolchain_eras",
    "audience_level": "audience_levels",
    "problem_type": "problem_types",
    "necessity": "necessities",
    "severity": "severities",
}


def split_front_matter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    fm = yaml.safe_load(text[3:end]) or {}
    return fm, text[end + 4:].lstrip("\n")


def load_enums() -> dict[str, set[str]]:
    """从 taxonomy 抽出每个枚举字段的合法取值。

    未在 taxonomy 里声明的维度直接跳过 —— 本仓只带了样例 schema，
    不假装校验了它其实没校验的东西。
    """
    tx = yaml.safe_load(TAXONOMY.read_text(encoding="utf-8")) or {}
    enums: dict[str, set[str]] = {}
    for field, key in ENUM_FIELDS.items():
        node = tx.get(key)
        if isinstance(node, dict):
            vals = set(node.keys())
        elif isinstance(node, list):
            vals = set()
            for v in node:
                if isinstance(v, str):
                    vals.add(v)
                elif isinstance(v, dict):
                    for k in ("id", "key", "name"):
                        if isinstance(v.get(k), str):
                            vals.add(v[k])
                            break
        else:
            continue
        if vals:
            enums[field] = vals
    return enums


def as_list(v) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def main() -> int:
    enums = load_enums()
    docs: list[dict] = []
    seen: dict[str, Path] = {}
    hard: list[str] = []
    soft: list[str] = []

    for path in sorted(ENTRIES.glob("*.md")):
        fm, body = split_front_matter(path.read_text(encoding="utf-8"))
        aid = fm.get("id", path.stem)
        uid = f"entry:{aid}"

        # ── 硬拦 1：uid 撞车 ──
        if uid in seen:
            hard.append(f"uid 重复 {uid}：{seen[uid].name} 与 {path.name}")
        seen[uid] = path

        # ── 硬拦 2：枚举取值必须已声明 ──
        for field, allowed in enums.items():
            for val in as_list(fm.get(field)):
                if isinstance(val, str) and val != "ALL" and val not in allowed:
                    hard.append(
                        f"{path.name}: {field}='{val}' 未在 taxonomy.{ENUM_FIELDS[field]} 声明"
                    )

        # ── 只报不拦：缺别名 ──
        # YAML 会把纯数字别名（版本号、常数）解析成 int/float —— 统一成字符串，
        # 否则下游拼接文本时会炸，而且那是运行到一半才炸。
        aliases = [str(a) for a in as_list(fm.get("aliases")) if a is not None]
        if not aliases:
            soft.append(f"{path.name}: 没有 aliases，只能靠标题召回")

        docs.append({
            "uid": uid,
            "kind": "entry",
            "title": str(fm.get("title", aid)),
            "text": body,
            "meta": fm,
            "aliases": aliases,
            "source_file": str(path.relative_to(ROOT)).replace("\\", "/"),
        })

    # ── 只报不拦：样例外的边 ──
    known = set(seen)
    dangling = 0
    for d in docs:
        for kind, targets in (d["meta"].get("edges") or {}).items():
            for t in as_list(targets):
                if isinstance(t, str) and f"entry:{t}" not in known:
                    dangling += 1

    if hard:
        print("硬失败，未写出索引：", file=sys.stderr)
        for m in hard:
            print("  ✗", m, file=sys.stderr)
        return 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")

    print(f"→ {OUT.relative_to(ROOT)}：{len(docs)} 个单元")
    stages = Counter(str(d["meta"].get("stage")) for d in docs)
    print("  阶段分布：" + " · ".join(f"{k}={v}" for k, v in sorted(stages.items())))
    print(f"  平均正文长度：{sum(len(d['text']) for d in docs) // max(len(docs), 1)} 字符")

    if soft or dangling:
        print(f"\n报告（不拦）：缺别名 {len(soft)} · 样例外的边 {dangling}")
        for m in soft[:10]:
            print("  ·", m)
        if dangling:
            print("  · 样例外的边全部指向样例之外的条目 —— 见 README「Scope」，切片的必然结果")
    return 0


if __name__ == "__main__":
    sys.exit(main())
