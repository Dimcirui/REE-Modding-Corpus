#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把三类存储压成统一的可检索单元 —— 解决 spike-00 F28。

背景（F28）：真实查询 q037（太刀能否做物理）与 q048（mdf2 能否热更新）的答案
分别在 reference/id-lookup-sources.yaml 与 reference/tools.yaml 里，
但那两份表**不参与检索**，导致两条真实问题答不出来。

本脚本产出 index/documents.jsonl —— 一个与具体检索器无关的中间层。
无论后面用 BM25、向量、ColBERT 还是 Recall，都消费这一份。
这样 spike-01 比较的是「检索器」，而不是「谁的索引建得全」。

粒度铁律：**一个可检索单元 = 一个可独立回答的事实。**
  · 原子      → 1 篇 = 1 单元
  · 参考表    → **每一行/每个条目 = 1 单元**（16 种贴图类型 = 16 个单元，不是 1 个）
  · 工具实体  → 每个工具 = 1 单元
把整张表当一个单元会让检索无法定位到具体那一行，等于没建索引。

用法：python pipeline/build_index.py
"""
import difflib
import json
import re
import sys
from pathlib import Path

import yaml

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "index" / "documents.jsonl"


def _dedup(items):
    """保序去重 + 去空白。别名列表常常由「原名 + 拆分形式 + 现名」拼出来，
    拼完必然有重复（如 `Weightiness` 只有一段，拆分后还是它自己）。
    保序是为了让原名留在最前 —— 别名前置进检索文本，顺序影响 BM25 的位置无关但可读性有关。
    """
    seen, out = set(), []
    for it in items:
        s = str(it).strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def parse_atom(path: Path) -> dict:
    """原子 = frontmatter + 正文。"""
    raw = path.read_text(encoding="utf-8")
    parts = raw.split("---", 2)
    fm_text, body = parts[1], parts[2]
    # yaml 的报错只说 `in "<unicode string>", line N` —— 不带文件名，
    # 250 篇里崩在哪一篇得靠猜。包一层，把路径贴回去。
    try:
        fm = yaml.safe_load(fm_text) or {}
    except yaml.YAMLError as e:
        rel = str(path.relative_to(ROOT)).replace("\\", "/")
        raise ValueError(f"{rel}: frontmatter YAML 解析失败 — "
                         f"{type(e).__name__}: {str(e).strip()}") from e
    # 防御：YAML 会把 .35 / 143221013 这类别名解析成数字，统一转回字符串
    fm["aliases"] = [str(a) for a in (fm.get("aliases") or [])]

    return {
        "uid": f"atom:{path.stem}",
        "kind": "atom",
        "title": fm.get("title", path.stem),
        # 检索文本 = 标题 + 别名 + 正文。别名前置，让 BM25 能吃到黑话
        "text": "\n".join([
            fm.get("title", ""),
            " ".join(fm.get("aliases") or []),
            body.strip(),
        ]).strip(),
        "meta": {k: v for k, v in fm.items() if k not in ("title", "aliases")},
        "aliases": fm.get("aliases") or [],
        "source_file": str(path.relative_to(ROOT)).replace("\\", "/"),
    }


def docs_from_texture_types(data: dict, rel: str):
    """每个贴图类型一个单元。跨引擎串味的高危区，engine 必须写死。"""
    engine = data.get("engine")
    shared = (f"法线格式: {data.get('normal_map_format', '')}。"
              f"{data.get('note_encoding', '') or ''}"
              # M6-A：G/A 到底哪个是「法线 X」，wiki 与源码变量名相反 —— 警告必须跟着每一条走
              f"{data.get('note_channel_labels', '') or ''}")
    for t in data.get("types") or []:
        ch = t.get("channels") or {}
        ch_text = "；".join(f"{k} 通道 = {v}" for k, v in ch.items()) if ch else "通道结构未详述"
        extra = " ".join(filter(None, [t.get("note"), t.get("exception")]))
        yield {
            "uid": f"ref:re-texture-types#{t['key']}",
            "kind": "reference",
            "title": f"{t['key']}（{t.get('full', '')}）贴图类型的通道分配",
            "text": f"{t['key']} {t.get('full', '')} 贴图类型。{ch_text}。{extra} {shared}".strip(),
            "meta": {
                "engine": [engine], "format": ["tex", "mdf2"], "stage": "S5_material",
                "knowledge_kind": "概念", "audience_level": "L3",
                "confidence": "已验证", "verified_by": "工具作者", "status": "current",
                # 通道结构未详述的条目本身就是一条「已知的未知」
                "is_gap": not bool(ch),
            },
            "aliases": [t["key"], t.get("full", "")],
            "source_file": rel,
        }
    # M6-A：源码里有、wiki 没收录的类型。**必须与上面那批分开标 verified_by**，
    #   因为它们答的是「工具往通道里写了什么」，不是「引擎怎么读」。
    for t in data.get("types_from_source_only") or []:
        ch = t.get("channels") or {}
        ch_text = "；".join(f"{k} 通道 = {v}" for k, v in ch.items()) if ch else ""
        keys = t.get("aliases_in_source") or [t["key"]]
        yield {
            "uid": f"ref:re-texture-types#src-{t['key']}",
            "kind": "reference",
            "title": f"{t['key']} 贴图类型（wiki 未收录，来自打包器源码）",
            "text": (f"{t['key']} 贴图类型。{ch_text}。{t.get('note', '')} "
                     f"这条来自 RE-Mesh-Editor 打包器源码，说的是**工具往各通道写了什么**，"
                     f"不是引擎侧的通道语义。{shared}").strip(),
            "meta": {
                "engine": [engine], "format": ["tex", "mdf2"], "stage": "S5_material",
                "knowledge_kind": "概念", "audience_level": "L3",
                "confidence": "已验证", "verified_by": "插件源码", "status": "current",
                "is_gap": not bool(ch),
            },
            "aliases": _dedup(keys + [t.get("full", ""), f"{t['key']} 通道"]),
            "source_file": rel,
        }

    # 只有社区来源、源码与 wiki 都没有的类型。档位必须比上面两批都低 ——
    #    它们答的是「有人这么用」，既不是引擎语义也不是工具行为。
    for t in data.get("types_from_community_only") or []:
        ch = t.get("channels") or {}
        ch_text = "；".join(f"{k} 通道 = {v}" for k, v in ch.items()) if ch else ""
        req = t.get("hard_requirement")
        yield {
            "uid": f"ref:re-texture-types#comm-{t['key']}",
            "kind": "reference",
            "title": f"{t['key']}{('（' + t['full'] + '）') if t.get('full') else ''} 贴图类型（仅社区来源）",
            "text": (f"{t['key']} {t.get('full', '')} 贴图类型。{ch_text}。{t.get('note', '')} "
                     + (f"硬性要求：{req} " if req else "")
                     + f"这条**只有社区来源**，源码与 wiki 都没有收录 —— "
                       f"比源码与工具作者两档都弱，用它之前先自己验一次。{shared}").strip(),
            "meta": {
                "engine": [engine], "format": ["tex", "mdf2"], "stage": "S5_material",
                "knowledge_kind": "概念", "audience_level": "L3",
                "confidence": "经验", "verified_by": "领域作者判断", "status": "current",
                "is_gap": not bool(ch),
            },
            "aliases": _dedup([t["key"], t.get("full", ""), f"{t['key']} 通道"]),
            "source_file": rel,
        }
    # 跨类型的对照（「这两个容易搞混」「这两个是混合使用的」）。
    #    它们不属于任何单个类型，逐条挂在某一类型下会让另一边检索不到 ⇒ 单独成条。
    for i, n in enumerate(data.get("cross_type_notes") or []):
        about = n.get("about") or []
        yield {
            "uid": f"ref:re-texture-types#cross-{i}",
            "kind": "reference",
            "title": f"{' 与 '.join(about)} 的关系与易混点",
            "text": " ".join(filter(None, [
                f"{'、'.join(about)} 之间的对照：", n.get("fact"), n.get("why_recorded"),
            ])),
            "meta": {
                "engine": [engine], "format": ["tex", "mdf2"], "stage": "S5_material",
                "knowledge_kind": "概念", "audience_level": "L3",
                "confidence": "经验", "verified_by": "领域作者判断", "status": "current",
            },
            "aliases": _dedup(about + [f"{'和'.join(about)} 的区别"] if len(about) > 1 else about),
            "source_file": rel,
        }

    # M6-A：工具侧疑似缺陷。单独成条，**别混进类型表** —— 它不是知识，是避坑
    for i, d in enumerate(data.get("tool_defects") or []):
        yield {
            "uid": f"ref:re-texture-types#defect-{i}",
            "kind": "reference",
            "title": f"打包器疑似缺陷：{d.get('where', '')}",
            "text": " ".join(filter(None, [
                d.get("observed"), d.get("why_it_looks_like_a_bug"),
                f"状态：{d.get('status', '')}", d.get("practical"),
            ])),
            "meta": {
                "engine": [engine], "format": ["tex"], "stage": "S5_material",
                "knowledge_kind": "操作", "audience_level": "L4",
                "confidence": "经验", "verified_by": "插件源码", "status": "current",
                "problem_type": "工具报错",
            },
            "aliases": ["SCOT", "打包器 bug", "贴图打包出错", "通道没写对",
                        "texturepacker", "生成的贴图不对"],
            "source_file": rel,
        }

    # F129：以前没被消费 —— 「高低两档分辨率放哪」是打包环节的高频问题
    tiers = data.get("resolution_tiers") or {}
    if tiers:
        parts = []
        for tier in ("low", "high"):
            d = tiers.get(tier) or {}
            if d:
                parts.append(f"{tier} 档放在{d.get('location','')}"
                             + (f"，典型上限 {d['typical_max']}" if d.get("typical_max") else ""))
        yield {
            "uid": "ref:re-texture-types#resolution-tiers",
            "kind": "reference",
            "title": "贴图的高低两档分辨率各放在哪",
            "text": "。".join(parts) + "。" + (tiers.get("guidance") or ""),
            "meta": {
                "engine": [engine], "format": ["tex"], "stage": "S7_package",
                "knowledge_kind": "概念", "audience_level": "L3", "confidence": "已验证",
                "verified_by": "工具作者", "status": "current",
            },
            "aliases": ["streaming", "Streaming 目录", "高分辨率贴图", "低分辨率贴图",
                        "贴图放哪", "分辨率档位"],
            "source_file": rel,
        }


#: 工具条目里**不该进正文**的键（结构性字段，另有去处）
_TOOL_STRUCTURAL_KEYS = {
    "key", "name", "role", "desc", "author", "source", "docs",
    "engine", "game", "used_in", "audience_level", "authority", "arbiter_for",
}


def docs_from_tools(data: dict, rel: str):
    """每个工具一个单元。q048（mdf2 热更新 → MDFXL）就靠这个才检索得到。

    F168：这里原先**白名单式**地只取 note/install/install_quirk/version_requirement
    四个键。于是 2026-08-08 给「变身插件」新加的 `critical_boundary`
    / `symptom_when_missing` / `unknowns` 三段**全被静默丢掉** ——
    而那张「哪些组号需要这个插件」的分界表正是那条记录里最有价值的部分。

    已改成**黑名单式**：除了结构性字段，**其余字符串一律进正文**。
    判据：**枚举"要什么"会漏，枚举"不要什么"才不会** ——
    因为新增字段总是内容，而结构性字段的集合是稳定的。
    """
    for t in data.get("tools") or []:
        bits = [t.get("name", ""), t.get("role", ""), t.get("desc", "")]
        for k, v in t.items():
            if k in _TOOL_STRUCTURAL_KEYS or not isinstance(v, str):
                continue
            bits.append(f"{k}: {v}")
        if t.get("author"):
            bits.append(f"作者 {t['author']}")
        # `blender_support` 是 dict ⇒ **上面那个黑名单循环会静默丢掉它**
        #   （`not isinstance(v, str)` 就 continue）。这里显式消费。
        #   2026-08-28 加这一维时就是这条路：数据在 tools.yaml、消费逻辑在这里
        #   —— 纪律 40 说的那种必然发生的静默失效，只能靠同一次改完两边来避免。
        #   反向测试量过（2026-08-28，把下面 note 那两行掐掉再跑）：**数据不会丢**，
        #   `docs_from_prose_notes` 会把它兜成 7 个自动起标题的散文单元
        #   （构建输出里 tools.yaml 的「兜底补漏」从 4 段跳到 11 段）。
        #   ⇒ 这里显式消费换来的不是「不丢」，是「落在工具自己那个检索单元上」，
        #   而**「落在哪个单元」目前没有守卫**。掐掉只会让构建输出的那个计数变化，
        #   不会有任何一条检查变红 —— 重构时留意。
        bs = t.get("blender_support")
        if isinstance(bs, dict):
            dmin = bs.get("declared_min")
            if dmin:
                bits.append(f"Blender 版本声明: 最低 {dmin}，上界未声明"
                            f"（{bs.get('declared_in')}）")
            else:
                bits.append(f"Blender 版本声明: 源码里没有这个键"
                            f"（declared_in: {bs.get('declared_in')}）"
                            f"—— 不是「没要求」，是这一档没有声明")
            if bs.get("source"):
                bits.append(f"版本声明出处 {bs['source']}")
            if bs.get("note"):
                bits.append(bs["note"])
        yield {
            "uid": f"tool:{t['key']}",
            "kind": "tool",
            "title": f"{t.get('name', t['key'])} —— {t.get('role', '工具')}",
            "text": "。".join(b for b in bits if b),
            "meta": {
                "engine": t.get("engine") or [], "stage": (t.get("used_in") or [None])[0],
                "knowledge_kind": "概念", "audience_level": t.get("audience_level", "L2"),
                "confidence": "已验证", "verified_by": t.get("authority", "工具作者"),
                "status": "current", "game": t.get("game") or ["ALL"],
                "arbiter_for": t.get("arbiter_for") or [],
            },
            # 名字里的括号限定要单独出一个别名 —— 用户搜「变身插件」而不是「变身插件（MHWI）」
            "aliases": _dedup([t.get("name", ""), t["key"]]
                              + [re.sub(r"[（(].*?[）)]", "", t.get("name", "")).strip()]
                              + (t.get("aliases") or [])),
            "source_file": rel,
        }


def docs_from_id_lookups(data: dict, rel: str):
    """外部数据源指针：每个游戏一个单元。q037 需要靠它定位「装备是否支持物理」。"""
    for s in data.get("sources") or []:
        names = "、".join(t["name"] for t in (s.get("tables") or []))
        yield {
            "uid": f"ref:id-lookup#{s['game']}",
            "kind": "reference_pointer",
            "title": f"{s['game']} 的 ID 查表数据源",
            "text": f"{s['game']} 可用的 ID 查表：{names}。{s.get('note', '') or ''} "
                    f"数据宿主在外部仓库，非内联。",
            "meta": {
                "engine": [], "stage": "S_extract", "knowledge_kind": "概念",
                "audience_level": "L3", "confidence": "已验证", "verified_by": "工具作者",
                "status": "current",
                "game": [s["game"]] if s.get("in_taxonomy") else ["ALL"],
                "in_taxonomy": s.get("in_taxonomy", False),
                "external": True,
            },
            "aliases": [f"{s['game']} ID", "装备编号", "道具ID"],
            "source_file": rel,
        }
    # F129：以下两段以前没被消费
    for i, g in enumerate(data.get("gaps") or []):
        yield {
            "uid": f"ref:id-lookup#gap-{i}",
            "kind": "reference",
            "title": "没有 ID 表的作品",
            "text": f"{g} ——「查不到 ID 表」本身是一条要如实告知的事实，"
                    f"不要让 Agent 顺着猜一个不存在的表。",
            "meta": {
                "engine": [], "stage": "S_extract", "knowledge_kind": "未知",
                "audience_level": "L3", "confidence": "已验证", "verified_by": "工具作者",
                "status": "current", "game": ["ALL"], "is_gap": True,
            },
            "aliases": ["没有 ID 表", "查不到装备编号", "ID 表缺失"],
            "source_file": rel,
        }
    for e in data.get("external_implementations") or []:
        yield {
            "uid": f"ref:id-lookup#ext-{e['key']}",
            "kind": "reference_pointer",
            "title": f"外部对照源：{e['name']}",
            "text": f"{e['name']}（{e.get('role','')}），{e.get('url','')}。"
                    f"{(e.get('why') or '').strip()} "
                    f"可用于对照的字段：{'、'.join(e.get('used_for') or [])}。",
            "meta": {
                "engine": [e.get("engine")] if e.get("engine") else [],
                "stage": "S9_advanced", "knowledge_kind": "概念",
                "audience_level": "L5", "confidence": "已验证",
                "verified_by": "工具作者", "status": "current",
                "game": [e.get("game", "ALL")], "external": True,
            },
            "aliases": [e["name"], e["key"], "旧插件", "两份实现对照"],
            "source_file": rel,
        }


def _fmt_dist(values: dict) -> str:
    return "、".join(f"{k}({n} 套)" for k, n in values.items())


def docs_from_re4_chain_vanilla(data: dict, rel: str):
    """每个字段一个单元。

    粒度判据（纪律 39 / 69）：提问者问的是**某一个字段**（"damping 该填多少"、
    "springCalcType 是什么"），不是"整张表"。所以按字段切，一格之内同质。

    `plugin_default` 与 `constant` 是这张表最值钱的两列，必须进正文文本
    —— 只写进 meta 的话检索不到（纪律 40 的同型：数据在 A、消费逻辑在 B）。
    """
    corpus = data.get("corpus") or {}
    n_set = corpus.get("settings_scanned", "?")
    n_file = corpus.get("files_scanned", "?")
    # 范围声明必须**从表里推**，不能写死。此前这句写的是「只覆盖角色与一个 UI
    # 展柜模型」——那是语料只有 10 份时的事实；扩到全量 190 份之后那句话变成假的，
    # 而它会跟着每一条原子一起进索引（纪律 5：适用范围声明必须跟着结论走）。
    dirs = data.get("corpus", {}).get("by_top_dir") or {}
    where = "、".join(f"{k} {v} 份" for k, v in dirs.items()) if dirs else "全量解包"
    scope = (f"语料是 RE4 Remake 本体解包里**全部** {n_file} 份 .chain.53 的 {n_set} 套 "
             f"Chain Settings（{where}）。取值集合是已观测部分，不是值域上下界。")
    base_meta = {
        "engine": ["RE_Engine"], "format": ["chain"], "stage": "S4_physics",
        "knowledge_kind": "参数", "audience_level": "L5", "confidence": "已验证",
        "verified_by": "原版文件解析", "status": "current", "game": ["RE4"],
    }

    for field, info in (data.get("settings") or {}).items():
        bits = [f"RE4 原版 .chain.53 里 Chain Settings 的 `{field}` 字段，"
                f"在 {n_set} 套里出现 {info.get('distinct')} 种取值："
                f"{_fmt_dist(info.get('values') or {})}。"]
        if info.get("constant"):
            bits.append(f"**{n_set} 套全同** —— 这份原版语料对 `{field}` "
                        f"不提供任何对照臂，想测它必须自己造测试链。")
        if "plugin_default" in info:
            bits.append(f"**RE Chain Editor 新建时填 {info['plugin_default']}，"
                        f"而原厂主流值不是这个** —— 从零新建一条链会静默拿到插件默认值。")
        cf = info.get("cube_family")
        if cf:
            roots = "、".join(str(r) for r in cf.get("roots") or [])
            bits.append(f"其中 {cf.get('count')} 套的取值恰为「两位小数的三次方」"
                        f"（立方根为 {roots}）—— 所以扫描区间不该等间距取点。")
        bits.append(scope)
        yield {
            "uid": f"ref:re4-chain-vanilla#{field}",
            "kind": "reference",
            "title": f"RE4 原版 chain 的 `{field}` 实际取值分布",
            "text": " ".join(bits),
            "meta": dict(base_meta),
            "aliases": [field, f"{field} 填多少", f"{field} 原版取值"],
            "source_file": rel,
        }

    # 按槽位分列。**不是"又一份分布"** —— 同一个字段在身体和头发上的用法能差
    # 一个数量级（motionForce：头发 42% 用、中位 40；身体 5% 用、中位 5），
    # 混在一起求分布会把两套习惯抹平成一个没用的数（纪律 69）。
    # 按槽位建单元而不是按字段，因为提问者问的是「做头发该填什么」。
    for slot, info in (data.get("by_slot") or {}).items():
        if not isinstance(info, dict):
            continue
        fields = info.get("fields") or {}
        if not fields:
            continue
        mean = info.get("meaning")
        rows = "；".join(
            f"`{k}` 用了 {v.get('use')}、中位 {v.get('median')}"
            f"（{v.get('min')}–{v.get('max')}）"
            for k, v in fields.items() if isinstance(v, dict))
        what = f"{slot}（{mean}）" if mean else slot
        yield {
            "uid": f"ref:re4-chain-vanilla#slot-{str(slot).strip('_')}",
            "kind": "reference",
            "title": f"RE4 原版 {what} 槽位的 chain 参数实际怎么填",
            "text": (f"RE4 原版里文件名以 `{slot}` 结尾的模型，其 "
                     f"{info.get('settings_count')} 套 Chain Settings 的实际用法："
                     f"{rows}。**这个槽位约定只在 RE4 成立**：`_00` 身体、`_10` 头、"
                     f"`_20` 头发，且只对 `cha0xx` / `cha2xx` / `cha3xx` / `cha8xx` 这几族"
                     f"（cha 系没有 `_10` 的 chain 文件，头发单独在 `_20`）。"
                     f"**别的 RE Engine 游戏各有各的编号规则，不要照搬** —— "
                     f"MHWilds 的分类走的是解包路径（Art/Model/Character 之类），不是这套后缀。"
                     f"用处是**按用途取参照值**，而不是把全库分布当成「通用默认值」。 {scope}"),
            "meta": dict(base_meta),
            "aliases": [f"{what} 参数", f"{slot} 该填多少",
                        "头发的链参数", "身体的链参数", "按部位取参数",
                        "做头发填什么", "原版头发怎么设置"],
            "source_file": rel,
        }

    link = data.get("chain_link") or {}
    for field, info in (link.get("fields") or {}).items():
        bits = [f"RE4 原版 .chain.53 里 ChainLink 的 `{field}` 字段，"
                f"在 {link.get('total_links')} 条 link 里的取值："
                f"{_fmt_dist(info.get('values') or {})}。"]
        if "plugin_default" in info:
            bits.append(f"**RE Chain Editor 新建时填 {info['plugin_default']}，"
                        f"与原厂主流值不同。**")
        bits.append(f"原版语料里只有 {link.get('files_with_links')} 份文件用到 chainlink。")
        yield {
            "uid": f"ref:re4-chain-vanilla#link-{field}",
            "kind": "reference",
            "title": f"RE4 原版 chainlink 的 `{field}` 实际取值",
            "text": " ".join(bits),
            "meta": dict(base_meta),
            "aliases": [field, f"chainlink {field}"],
            "source_file": rel,
        }

    hdr = (data.get("header") or {}).get("constant_across_corpus") or {}
    if hdr:
        yield {
            "uid": "ref:re4-chain-vanilla#header",
            "kind": "reference",
            "title": "RE4 原版 chain header 的固定取值（calculateMode / calculateStepTime 等）",
            "text": (f"RE4 原版 {n_file} 份 .chain.53 的 header 在这些字段上完全一致："
                     + "、".join(f"`{k}` = {v}" for k, v in hdr.items()) + "。"
                     "其中 calculateMode / calculateStepTime / modelCollisionSearch "
                     "三项与 RE Chain Editor 的新建默认值（1 / 2.0 / 0）都不一样"
                     " —— 从零新建的链会拿到一个 Capcom 从不出的 header。"),
            "meta": dict(base_meta),
            "aliases": ["calculateMode", "calculateStepTime", "modelCollisionSearch",
                        "chain header 默认值", "原版 header"],
            "source_file": rel,
        }

    mm = data.get("plugin_default_mismatch") or []
    if mm:
        yield {
            "uid": "ref:re4-chain-vanilla#plugin-default-mismatch",
            "kind": "reference",
            "title": f"RE Chain Editor 的默认值与 RE4 原厂不一致的 {len(mm)} 个字段",
            "text": ("从零新建一条 RE4 chain 时，插件填的默认值在这些字段上与原厂主流值不同："
                     + "；".join(
                         f"`{m['field']}` 插件填 {m['plugin_default']}、"
                         f"原厂主流 {m['vanilla_mode']}（{m['vanilla_mode_share']}）"
                         for m in mm)
                     + "。这不等于插件错了 —— 它填的是合法空值；但这些值不会报错，"
                       "所以不会有人提醒你。"),
            "meta": dict(base_meta),
            "aliases": ["插件默认值", "新建 chain 要改哪些字段", "默认值和原版不一样",
                        "plugin_default_mismatch"],
            "source_file": rel,
        }


def docs_from_chain_versions(data: dict, rel: str):
    """每个版本号一个单元。版本号是按格式编号的，engine/format 必须写死防串味。"""
    for v in data.get("versions") or []:
        games = "、".join(v.get("games") or []) or "（未纳入 taxonomy 的作品）"
        yield {
            "uid": f"ref:chain-versions#{v['ver']}",
            "kind": "reference",
            "title": f"chain 版本 .{v['ver']} 对应的游戏",
            "text": f"chain 文件版本 .{v['ver']} 用于 {games}。{v.get('note', '')}。"
                    f"版本号按格式编号，不可与 tex 等其它格式的版本号交叉套用。",
            "meta": {
                "engine": ["RE_Engine"], "format": ["chain", "chain2"], "stage": "S4_physics",
                "knowledge_kind": "概念", "audience_level": "L4", "confidence": "已验证",
                "verified_by": "插件源码", "status": "current",
                "game": v.get("games") or ["ALL"],
            },
            "aliases": [f".{v['ver']}", f"chain {v['ver']}"],
            "source_file": rel,
        }
    # chain2 是**独立的一套版本号**（.4 = DD2），与上面 chain 的编号无关。
    # 单独出单元，否则「chain2 的 .4」会被 chain 的版本表带偏。
    for v in data.get("chain2_versions") or []:
        games = "、".join(v.get("games") or []) or "（未纳入 taxonomy 的作品）"
        yield {
            "uid": f"ref:chain-versions#chain2-{v['ver']}",
            "kind": "reference",
            "title": f"chain2 版本 .{v['ver']} 对应的游戏",
            "text": f"chain2 文件版本 .{v['ver']} 用于 {games}。{v.get('note', '')}。"
                    f"chain2 的版本号与 chain 的版本号是两套独立编号，"
                    f"同一个数字在两者之间没有任何关系。",
            "meta": {
                "engine": ["RE_Engine"], "format": ["chain2"], "stage": "S4_physics",
                "knowledge_kind": "概念", "audience_level": "L4", "confidence": "已验证",
                "verified_by": "插件源码", "status": "current",
                "game": v.get("games") or ["ALL"],
            },
            "aliases": [f"chain2 .{v['ver']}", f"chain2 {v['ver']}"],
            "source_file": rel,
        }
    # 结构体尺寸：**每个版本一个单元**。逐版本出而不是出一张大表，理由是
    #    「崛起本体的 setting 是多少」与「荒野的 header 是多少」是两个独立问题，
    #    挤在一条里两边都捞不准 —— 而这正是它被从原子里迁出来的原因（纪律 38/39）。
    for z in data.get("struct_sizes") or []:
        games = "、".join(z.get("games") or []) or "（未纳入 taxonomy 的作品）"
        fields = " · ".join(f"{k} = {z[k]} 字节" for k in
                            ("header", "setting", "group", "node", "collision") if k in z)
        yield {
            "uid": f"ref:chain-versions#size-{z['fmt']}-{z['ver'].replace('>=', 'ge')}",
            "kind": "reference",
            "title": f"{z['fmt']} 版本 {z['ver']} 的结构体尺寸（{games}）",
            "text": (f"{z['fmt']} 文件版本 {z['ver']}（{games}）的结构体尺寸："
                     f"{fields}。{z.get('note', '')}。"
                     f"这些数**按版本而变**，不是「{z['fmt']} 的尺寸」——"
                     f"手工插入或删除定长数据前先读文件头前 4 字节确认版本号。"
                     + (data.get("struct_sizes_note") or "")),
            "meta": {
                "engine": ["RE_Engine"], "format": [z["fmt"]], "stage": "S4_physics",
                "knowledge_kind": "参数", "audience_level": "L5", "confidence": "已验证",
                "verified_by": "插件源码", "status": "current",
                "game": z.get("games") or ["ALL"],
            },
            "aliases": [f"{z['fmt']} {z['ver']} 尺寸", f"{z['fmt']}.{z['ver'].replace('>=','')} 结构体多大"],
            "source_file": rel,
        }
    # clsp 是**第三套**编号（既不跟 chain 也不跟 chain2）。单独出单元，
    #    否则「clsp 的 .3」会被上面两张表里的 3 带偏 —— 与 chain2 单列同一个理由。
    for v in data.get("clsp_versions") or []:
        games = "、".join(v.get("games") or []) or "（未纳入 taxonomy 的作品）"
        yield {
            "uid": f"ref:chain-versions#clsp-{v['ver']}",
            "kind": "reference",
            "title": f"clsp 版本 .{v['ver']} 对应的游戏",
            "text": f"clsp（碰撞形状）文件版本 .{v['ver']} 用于 {games}。{v.get('note', '')}。"
                    f"clsp 的版本号与 chain、chain2 都是各自独立的编号，"
                    f"三者之间同一个数字没有任何关系。"
                    + (data.get("clsp_versions_note") or ""),
            "meta": {
                "engine": ["RE_Engine"], "format": ["clsp"], "stage": "S4_physics",
                "knowledge_kind": "概念", "audience_level": "L4", "confidence": "经验",
                "verified_by": "领域作者判断", "status": "current",
                "game": v.get("games") or ["ALL"],
            },
            "aliases": [f"clsp .{v['ver']}", f"clsp {v['ver']}", "碰撞文件后缀"],
            "source_file": rel,
        }
    # 更正记录也要可检索：库里曾经写错过的说法，如果只留在文件里不进索引，
    #    Agent 就仍然可能从别处捡回旧说法。把「旧说法 + 为什么错」一起当成知识。
    for i, c in enumerate(data.get("corrections") or []):
        ev = c.get("evidence") or []
        yield {
            "uid": f"ref:chain-versions#correction-{i}",
            "kind": "reference",
            "title": f"已更正：{c.get('field', '')}（{c.get('date', '')}）",
            "text": f"本项目曾经写错的说法：{c.get('old', '')}。裁定：{c.get('verdict', '')}。"
                    f"证据：{' '.join(str(e) for e in ev)} 根因：{c.get('root_cause', '')}",
            "meta": {
                "engine": ["RE_Engine"], "format": ["chain", "chain2"], "stage": "S4_physics",
                "knowledge_kind": "概念", "audience_level": "L4", "confidence": "已验证",
                "verified_by": "插件源码", "status": "current", "game": ["ALL"],
            },
            "aliases": ["chain 和 chain2 怎么分", "chain2 从哪代开始", "DD2 用 chain 还是 chain2",
                        "两种 chain 格式并存吗", "chain2 是不是替代了 chain"],
            "source_file": rel,
        }
    for ft in data.get("file_types") or []:
        yield {
            "uid": f"ref:chain-versions#type-{ft['key']}",
            "kind": "reference",
            "title": f"{ft['name']} 适用范围",
            "text": f"{ft['key']}（{ft['name']}）适用于 {ft['applies_to']}。"
                    f"该字段决定 chain 对象上哪些字段可用。",
            "meta": {
                "engine": ["RE_Engine"], "format": [ft["key"]], "stage": "S4_physics",
                "knowledge_kind": "概念", "audience_level": "L3", "confidence": "已验证",
                "verified_by": "插件源码", "status": "current", "game": ["ALL"],
            },
            "aliases": [ft["key"], ft["name"]],
            "source_file": rel,
        }
    # F129：这一段以前没被消费 —— 版本号不对时的**后果**，比版本表本身更常被问
    for i, imp in enumerate(data.get("implications") or []):
        yield {
            "uid": f"ref:chain-versions#implication-{i}",
            "kind": "reference",
            "title": "chain 版本不匹配会怎样",
            "text": str(imp),
            "meta": {
                "engine": ["RE_Engine"], "format": ["chain", "chain2"], "stage": "S4_physics",
                "knowledge_kind": "排错", "audience_level": "L4", "confidence": "已验证",
                "verified_by": "插件源码", "status": "current", "game": ["ALL"],
            },
            "aliases": ["chain 版本不对", "Unsupported chain version", "预设版本不一致", "跨版本套预设"],
            "source_file": rel,
        }


def docs_from_mod3_blocktypes(data: dict, rel: str):
    """每个 blocktype 一个单元 + 推论 + 不支持分组。

    这张表本身是 M2 的头号产出：旧 wiki 列的 14 个 hash 与源码 valid 集合完全吻合，
    是「格式结构知识跨世代最长寿」的直接证据。
    """
    base_meta = {
        "engine": ["MT_Framework"], "format": ["mod3"], "stage": "S6_export",
        "knowledge_kind": "概念", "confidence": "已验证",
        "verified_by": "插件源码", "status": "current", "game": ["MHWI"],
    }
    for t in data.get("types") or []:
        skin = "带骨架（有权重）" if t["skin"] else "无骨架（无权重）"
        wt = f"{t['weights']} 个权重槽" if t["weights"] else "不含权重"
        yield {
            "uid": f"ref:mod3-blocktypes#{t['name']}",
            "kind": "reference",
            "title": f"mod3 blocktype {t['name']} 的构成",
            "text": f"{t['name']} 是 mod3 的顶点区块类型，hash 0x{t['hash_hex']}"
                    f"（十进制 {t['hash_dec']}），每顶点 {t['size']} 字节。"
                    f"{skin}，{wt}，{t['uv']} 层 UV，"
                    f"{'带' if t['color'] else '不带'}顶点色。"
                    f"网格属性组合必须整体落进某一个 blocktype，否则报 Blocktype Impossible。",
            "meta": {**base_meta, "audience_level": "L4"},
            "aliases": [t["name"], t["hash_hex"], str(t["hash_dec"])],
            "source_file": rel,
        }
    for c in data.get("derived_constraints") or []:
        yield {
            "uid": f"ref:mod3-blocktypes#constraint-{c['key']}",
            "kind": "reference",
            "title": f"mod3 blocktype 推论：{c['key']}",
            "text": f"{c['text']}。该约束由 14 个合法 blocktype 的集合推出，"
                    f"并在 MHW Model Editor 源码的导出逻辑里得到对应实现。",
            "meta": {**base_meta, "audience_level": "L3"},
            "aliases": [c["key"], "UV 层数", "顶点色层数"],
            "source_file": rel,
        }
    for g in data.get("unsupported_groups") or []:
        yield {
            "uid": f"ref:mod3-blocktypes#unsupported-{g['key']}",
            "kind": "reference",
            "title": f"mod3 不支持的 blocktype 分组：{g['key']}",
            "text": f"以下 blocktype 在格式里存在但插件标为不支持（valid=0）："
                    f"{'、'.join(g['names'])}。{g['note']}。"
                    f"它们不是缺失的功能，而是不属于角色模型的东西。",
            "meta": {**base_meta, "audience_level": "L5"},
            "aliases": g["names"][:4] + [g["key"]],
            "source_file": rel,
        }
    # F129：以前没被消费 —— 「每个分量占几字节」是逆向/写解析器时的高频查询
    for name, comp in (data.get("components") or {}).items():
        yield {
            "uid": f"ref:mod3-blocktypes#component-{name}",
            "kind": "reference",
            "title": f"mod3 顶点分量 {name}：{comp['bytes']} 字节（{comp['ctype']}）",
            "text": f"mod3 顶点区块里的分量 {name} 占 {comp['bytes']} 字节，"
                    f"C 类型 {comp['ctype']}。{comp.get('note','')} "
                    f"blocktype 的每顶点总字节数就是它包含的各分量字节数之和。",
            "meta": {
                "engine": ["MT_Framework"], "format": ["mod3"], "stage": "S6_export",
                "knowledge_kind": "概念", "audience_level": "L5", "confidence": "已验证",
                "verified_by": "插件源码", "status": "current", "game": ["MHWI"],
            },
            "aliases": [name, comp["ctype"], f"{name} 字节数"],
            "source_file": rel,
        }


# F155：这两张骨骼表的数据源是**本项目作者的修订表**，而他**不是 MHWME 作者**
#    （MHWME 作者是诸葛不太亮）—— 所以这里的 verified_by 一律是「领域作者判断」，
#    不是设计意图级的「工具作者」。见纪律 43。
_BONE_BASE = {
    "engine": ["MT_Framework"], "format": ["mod3"], "stage": "S2_skeleton",
    "knowledge_kind": "概念", "status": "current", "game": ["MHWI"],
}


def docs_from_bone_functions(data: dict, rel: str):
    """身体骨骼功能表（领域作者修订版）。

    粒度取舍：**逐个编号建单元会产出 83 个几乎同形的单元**，
    「拇指中L / L Thumb 2」这种没人会查，对 BM25 是纯噪声。
    所以只给**携带额外可检索价值**的行建单元：
      · 有 mmd / rig_alias 的行 —— 三次元模型移植时会按 MMD 骨名反查；
      · role 不是「主控骨」的行 —— 主干骨用途显然，其余（定位骨/辅助骨/物理骨）不显然。
    其余行由 region/range 单元与原子覆盖。
    """
    for r in data.get("roles") or []:
        yield {
            "uid": f"ref:bone-functions#role-{r['key']}",
            "kind": "reference",
            "title": f"mod3 骨骼角色：{r['key']}",
            "text": f"{r['key']}：{r['desc']}。典型例子：{'、'.join(r.get('examples') or [])}。"
                    f"骨骼角色这一维是领域作者修订表新增的，两张旧社区表都没有。",
            "meta": {**_BONE_BASE, "audience_level": "L3", "confidence": "已验证",
                     "verified_by": "领域作者判断"},
            "aliases": [r["key"], "骨骼角色", "骨骼分类"],
            "source_file": rel,
        }
    # F129：以前没被消费 —— 作者对两张旧表矛盾处的**裁定**，以及裁定所依据的判据
    for i, rv in enumerate(data.get("resolved_by_author") or []):
        ids = "、".join(str(x) for x in rv.get("ids") or [])
        yield {
            "uid": f"ref:bone-functions#resolved-{i}",
            "kind": "reference",
            "title": f"编号 {ids} 的中英文名矛盾：作者已裁定",
            "text": f"编号 {ids}。矛盾：{(rv.get('issue') or '').strip()} "
                    f"裁定：{(rv.get('verdict') or '').strip()} "
                    f"{(rv.get('note') or '').strip()}",
            "meta": {**_BONE_BASE, "audience_level": "L4", "confidence": "已验证",
                     "verified_by": "领域作者判断"},
            "aliases": [str(x) for x in rv.get("ids") or []]
                       + ["上臂扭转", "上臂", "中英文名矛盾", "两张表冲突"],
            "source_file": rel,
        }
    # M2 补：2026-08-08 那轮的裁定单独放在 `author_confirmed_2026_08_08` 下，
    #   与上面的 `resolved_by_author` 结构不同（有 `resolved` 没有 `verdict`），
    #   于是整段没被消费、只靠兜底补漏进索引。
    #   这类「同一件事分了两个 key」是最容易漏消费的形状 ——
    #   加新 key 时习惯性另起一段，而消费方只认老那段。
    for i, rv in enumerate(data.get("author_confirmed_2026_08_08") or []):
        ids = "、".join(str(x) for x in rv.get("ids") or [])
        yield {
            "uid": f"ref:bone-functions#confirmed-2026-08-08-{i}",
            "kind": "reference",
            "title": f"编号 {ids} 的命名疑点：作者 2026-08-08 已确认",
            "text": f"编号 {ids}。疑点：{(rv.get('issue') or '').strip()} "
                    f"结论：{(rv.get('resolved') or '').strip()}",
            "meta": {**_BONE_BASE, "audience_level": "L4", "confidence": "已验证",
                     "verified_by": "领域作者判断"},
            "aliases": [str(x) for x in rv.get("ids") or []]
                       + ["Calf", "R Calt", "小腿", "笔误", "命名疑点"],
            "source_file": rel,
        }
    for r in data.get("ranges") or []:
        verified = r.get("source_verified", False)
        is_gap = r["kind"] in ("未见记录", "编号合法但无记录")
        yield {
            "uid": f"ref:bone-functions#range-{r['from']}-{r['to']}",
            "kind": "reference",
            "title": f"boneFunction 编号 {r['from']}–{r['to']}：{r['kind']}",
            "text": f"boneFunction 编号 {r['from']} 到 {r['to']} 属于「{r['kind']}」。"
                    f"{r.get('note', '') or ''} "
                    + ("该区间用途已由插件源码交叉确认。" if verified
                       else "该区间语义来自领域作者修订表；源码不含骨骼语义，无法交叉验证。"),
            "meta": {**_BONE_BASE, "audience_level": "L3",
                     "confidence": "已验证",
                     "verified_by": "插件源码" if verified else "工具作者",
                     "is_gap": is_gap},
            "aliases": [str(r["from"]), str(r["to"]), r["kind"]],
            "source_file": rel,
        }
    for f in data.get("functions") or []:
        interesting = bool(f.get("mmd") or f.get("rig_alias")) or f.get("role") != "主控骨"
        if not interesting:
            continue
        bits = [f"boneFunction {f['id']}（骨骼名 MhBone_{f['id']}）是{f['cn']}，"
                f"英文 {f.get('en') or '（未命名）'}，角色 {f['role']}。"]
        if f.get("mmd"):
            bits.append(f"MMD（日文）标准骨名对应「{f['mmd']}」。")
        if f.get("rig_alias"):
            bits.append(f"通用绑定命名对应 {f['rig_alias']}。")
        if f.get("mmd") or f.get("rig_alias"):
            bits.append("移植三次元/外来模型时按这个对应关系对齐骨架。")
        if f.get("role_inherited"):
            bits.append("（角色一栏原表留空，按延续上一次标注推断。）")
        yield {
            "uid": f"ref:bone-functions#{f['id']}",
            "kind": "reference",
            "title": f"boneFunction {f['id']} = {f['cn']}",
            "text": "".join(bits),
            "meta": {**_BONE_BASE, "audience_level": "L3",
                     "confidence": "存疑" if f.get("role_inherited") else "已验证",
                     "verified_by": "领域作者判断"},
            "aliases": [str(f["id"]), f"MhBone_{f['id']}", f["cn"],
                        f.get("en") or "", f.get("mmd") or "", f.get("rig_alias") or ""],
            "source_file": rel,
        }
    for c in data.get("corrections_to_community_tables") or []:
        ids = "、".join(str(i) for i in c["ids"])
        yield {
            "uid": f"ref:bone-functions#correction-{c['ids'][0]}",
            "kind": "reference",
            "title": f"旧社区表对编号 {ids} 的说法已被修订",
            "text": f"编号 {ids}：旧社区表说「{c['community']}」，"
                    f"领域作者修订为「{c['revised']}」。{c['verdict']}",
            "meta": {**_BONE_BASE, "audience_level": "L4", "confidence": "已验证",
                     "verified_by": "领域作者判断"},
            "aliases": [str(i) for i in c["ids"]] + ["旧表", "Statyk", "Karbon"],
            "source_file": rel,
        }
    for u in data.get("unknown") or []:
        ids = u["ids"] if isinstance(u["ids"], str) else "、".join(str(i) for i in u["ids"])
        yield {
            "uid": f"ref:bone-functions#unknown-{ids.split('、')[0].split('-')[0]}",
            "kind": "reference",
            "title": f"boneFunction 编号 {ids} 仍然未知",
            "text": f"编号 {ids} 的用途未知。{u['note']} 不要使用这些编号。",
            "meta": {**_BONE_BASE, "audience_level": "L4", "confidence": "存疑",
                     "verified_by": "领域作者判断", "is_gap": True},
            "aliases": [ids],
            "source_file": rel,
        }
    for pc in data.get("pending_author_confirmation") or []:
        ids = "、".join(str(i) for i in pc["ids"])
        yield {
            "uid": f"ref:bone-functions#pending-{pc['ids'][0]}",
            "kind": "reference",
            "title": f"编号 {ids} 的记录有内部矛盾，待作者确认",
            "text": f"编号 {ids}：{pc['issue']}",
            "meta": {**_BONE_BASE, "audience_level": "L5", "confidence": "存疑",
                     "verified_by": "领域作者判断", "is_gap": True},
            "aliases": [str(i) for i in pc["ids"]],
            "source_file": rel,
        }


def docs_from_face_bones(data: dict, rel: str):
    """面部骨骼表。119 根逐个建单元同样是噪声（「上眼睑LL」不会被单查），
    所以按**解剖分区**建单元 —— 用户问的是「眉毛的骨骼是哪几个」而不是某一根。
    另加命名约定单元（读懂后缀就不必逐个查）与疑似笔误单元。
    """
    base = {**_BONE_BASE, "verified_by": "领域作者判断"}
    rng = data.get("id_range") or {}
    by_id = {b["id"]: b for b in data.get("bones") or []}

    yield {
        "uid": "ref:face-bones#overview",
        "kind": "reference",
        "title": f"MHWI 面部骨骼编号段 {rng.get('from')}–{rng.get('to')}",
        "text": f"MHWI 玩家模型的面部骨骼占用 boneFunction 编号 {rng.get('from')} 到 {rng.get('to')}，"
                f"共 {rng.get('count')} 根，编号完全连续无缺号。用于面部形变、表情与脸型修改。"
                f"两张旧社区表完全没有这一段——它们止于 254。"
                f"连续性本身说明这是一套完整枚举的面部绑定，不是零散发现。",
        "meta": {**base, "audience_level": "L4", "confidence": "已验证"},
        "aliases": ["面部骨骼", "脸部骨骼", "表情骨骼", "脸型", "改脸", "face bone",
                    str(rng.get("from")), str(rng.get("to"))],
        "source_file": rel,
    }
    yield {
        "uid": "ref:face-bones#naming",
        "kind": "reference",
        "title": "面部骨骼名字里的方位后缀怎么读",
        "text": "面部骨骼命名后缀：" +
                "；".join(f"{t['token']} = {t['means']}" for t in data.get("naming_convention") or [])
                + "。" + (data.get("naming_convention_note") or ""),
        "meta": {**base, "audience_level": "L3", "confidence": "已验证"},
        "aliases": ["LL", "RD", "方位后缀", "命名约定", "眉毛LLL", "上唇UM"],
        "source_file": rel,
    }
    for r in data.get("regions") or []:
        names = "、".join(by_id[str(i)]["cn"] for i in range(r["from"], r["to"] + 1)
                         if str(i) in by_id)
        yield {
            "uid": f"ref:face-bones#region-{r['from']}",
            "kind": "reference",
            "title": f"面部骨骼 · {r['name']}（编号 {r['from']}–{r['to']}）",
            "text": f"面部「{r['name']}」区域占编号 {r['from']}–{r['to']}，即 {r['cn']}。"
                    f"逐根为：{names}。改这一区域的形状时动这批骨骼。",
            "meta": {**base, "audience_level": "L4", "confidence": "已验证"},
            "aliases": [r["name"], r["cn"], f"{r['from']}-{r['to']}"],
            "source_file": rel,
        }
    # 这里原先读的是 `suspected_typos` —— 而作者裁定之后 yaml 的键
    #    已改名为 `corrected_typos`，于是这个循环一直在遍历空列表：
    #    「345 是人中不是虎口」这条更正**从来没进过索引**（F129）。
    #    键改名 + 构建器没跟上 = 数据静默消失，没有任何报错。
    for t in data.get("corrected_typos") or data.get("suspected_typos") or []:
        # 兼容两种形态：裁定后 {id, was, now, note} / 裁定前 {ids, issue, action}
        ids = t.get("ids") or [t.get("id")]
        ids = [str(i) for i in ids if i is not None]
        if t.get("now"):
            title = f"面部骨骼 {ids[0]} 的部位名已更正：{t['was']} → {t['now']}"
            text = (f"编号 {ids[0]} 旧社区表写「{t['was']}」，"
                    f"**正确部位是「{t['now']}」**（领域作者裁定）。"
                    f"{(t.get('note') or '').strip()} "
                    f"拿旧表来问的人会说「{t['was']}」，要能认出并纠正。")
            meta = {**base, "audience_level": "L4", "confidence": "已验证"}
        else:
            title = f"面部骨骼 {'、'.join(ids)} 的记录存疑"
            text = f"编号 {'、'.join(ids)}：{t.get('issue','')}。处理：{t.get('action','')}。"
            meta = {**base, "audience_level": "L5", "confidence": "存疑", "is_gap": True}
        yield {
            "uid": f"ref:face-bones#typo-{ids[0]}",
            "kind": "reference",
            "title": title,
            "text": text,
            "meta": meta,
            "aliases": ids + [t.get("was"), t.get("now")],
            "source_file": rel,
        }
    # F129：以下三段以前没被消费
    dirs = data.get("sequence_directions") or []
    for ab in data.get("adjacent_body_bones") or []:
        yield {
            "uid": f"ref:face-bones#adjacent-{ab['id']}",
            "kind": "reference",
            "title": f"面部段相邻的身体骨骼 {ab['id']}（{ab['cn']}）的编号走向",
            "text": f"编号 {ab['id']} 是{ab['cn']}，它在面部骨骼表里的编号走向是"
                    f"「{ab['seq']}」。{ab.get('note','')} "
                    f"面部骨骼的编号不是随意排的，各区段按固定走向递增"
                    f"（已知走向：{'、'.join(dirs)}）——"
                    f"知道走向就能从一个编号推出邻近编号大致在哪。",
            "meta": {**base, "audience_level": "L4", "confidence": "已验证"},
            "aliases": [str(ab["id"]), ab["cn"], ab["seq"], "编号走向", "编号顺序"],
            "source_file": rel,
        }
    for u in data.get("still_uncertain") or []:
        yield {
            "uid": f"ref:face-bones#uncertain-{u['id']}",
            "kind": "reference",
            "title": f"面部骨骼 {u['id']}（{u['cn']}）—— 作者本次未裁定",
            "text": f"编号 {u['id']} 标为「{u['cn']}」。{(u.get('note') or '').strip()} "
                    f"这是一条**明确的存疑**，回答时应如实说明未确定。",
            "meta": {**base, "audience_level": "L4", "confidence": "存疑", "is_gap": True},
            "aliases": [str(u["id"]), u["cn"], "418", "额头"],
            "source_file": rel,
        }

    # 已关闭的存疑：必须进索引，否则用户拿旧结论来问时只能召回到「存疑」那一版。
    #   （本表的 still_uncertain 曾长期挂着「418 = 额头？」，被作者另一篇教程顺带答上了。）
    for r in data.get("resolved_uncertainties") or []:
        yield {
            "uid": f"ref:face-bones#resolved-{r['id']}",
            "kind": "reference",
            "title": f"面部骨骼 {r['id']} 的存疑已关闭：{r['was']} → {r['now']}",
            "text": f"编号 {r['id']} 此前记作「{r['was']}」并标为存疑，"
                    f"**现已确认是「{r['now']}」**。{(r.get('note') or '').strip()} "
                    f"回答关于这个编号的问题时用新结论，"
                    f"但要能认出旧说法 —— 用户手上的旧笔记可能还写着旧的那个。",
            "meta": {**base, "audience_level": "L4", "confidence": "已验证",
                     "verified_by": "领域作者判断"},
            "aliases": _dedup([str(r["id"]), r["was"], r["now"], "418", "眉毛基点",
                               "眼睛基点", "基点"]),
            "source_file": rel,
        }

    # 做表情实际要刷哪些 —— 本表最实用的一段。
    #   逐部位建单元的理由：用户问的是「上嘴唇要刷哪几个」这种**具体部位**的问题，
    #   而上面的分区单元回答的是「这个编号叫什么」。两者方向相反。
    ep = data.get("expression_priority") or {}
    for it in ep.get("items") or []:
        ids = it.get("minimal") or []
        ref = it.get("refined") or []
        nums = [f"{i:03d}" for i in ids] + [str(i) for i in ids]
        body = (f"做表情时，**{it['part']}** 最少需要刷的面部骨骼是 "
                + ("、".join(str(i) for i in ids) if ids else "（不需要）") + "。")
        if ref:
            body += f"想要更丰富的表情变化可细分成 {'、'.join(str(i) for i in ref)}。"
        if it.get("strength"):
            body += f"权重强度应给「{it['strength']}」。"
        if it.get("note"):
            body += f"{it['note']}。"
        body += (f"面部共 119 根骨骼，但做表情只用得到十几根"
                 f"（眉毛 {ep.get('total_needed', {}).get('眉毛')} 个、"
                 f"眼睛 {ep.get('total_needed', {}).get('眼睛')} 个、"
                 f"嘴巴 {ep.get('total_needed', {}).get('嘴巴')} 个、"
                 f"下巴 {ep.get('total_needed', {}).get('下巴')} 个）。")
        yield {
            "uid": f"ref:face-bones#expr-{it['part']}",
            "kind": "reference",
            "title": f"做表情：{it['part']} 要刷哪些面部骨骼",
            "text": body,
            "meta": {**base, "audience_level": "L4", "verified_by": "领域作者判断",
                     "confidence": "经验", "stage": "S3_vertexgroup",
                     "problem_type": "效率技巧"},
            "aliases": _dedup([it["part"], f"{it['part']} 骨骼", f"{it['part']} 权重"]
                              + nums + [str(i) for i in ref]),
            "source_file": rel,
        }
    if ep.get("total_note"):
        yield {
            "uid": "ref:face-bones#expr-overview",
            "kind": "reference",
            "title": "做表情只需要十几根面部骨骼，不是一百多根",
            "text": (f"面部骨骼共 119 根（300–418），但**做表情实际用到的只有**："
                     + "、".join(f"{k} {v} 个" for k, v in (ep.get("total_needed") or {}).items())
                     + f"。{ep['total_note']}。"
                     f"这条把 119 行的编号表变成一份十几项的工作清单 —— "
                     f"参考表能告诉你每个编号叫什么，说不出哪些值得刷。"),
            "meta": {**base, "audience_level": "L3", "verified_by": "领域作者判断",
                     "confidence": "经验", "stage": "S3_vertexgroup",
                     "problem_type": "效率技巧"},
            "aliases": ["表情要刷哪些骨骼", "面部骨骼用哪些", "做表情需要几个骨骼",
                        "表情权重", "刷面部权重", "面部权重工作量"],
            "source_file": rel,
        }


def docs_from_mhrise_vfx(data: dict, rel: str):
    """崛起 vfx：三个目录 / 三类前缀 / entry 字段，各自出单元。

    与 efx-attributes-mhws.yaml 刻意分开建：两边是不同作品的不同切法，
    合表会让「荒野的 Transform3D」与「崛起的 translation」互相污染检索（纪律 26）。
    每条 text 里都写死 game/engine 与「崛起」二字，降低跨作品串味。
    """
    base = {
        "engine": [data.get("engine", "RE_Engine")],
        "format": data.get("format") or ["efx"],
        "stage": "S9_advanced", "knowledge_kind": "概念", "audience_level": "L4",
        "confidence": "经验", "verified_by": "领域作者判断", "status": "current",
        "game": [data.get("game", "MHRise")],
    }
    for d in data.get("directories") or []:
        yield {
            "uid": f"ref:mhrise-vfx#dir-{d['path'].strip('/').split('/')[-1]}",
            "kind": "reference",
            "title": f"崛起特效目录 `{d['path']}` 放什么",
            "text": f"崛起（MHRise）的特效资源分三个目录。`{d['path']}` —— {d.get('what', '')}。"
                    + (d.get("detail") or ""),
            "meta": dict(base), "aliases": [d["path"], d.get("what", "")],
            "source_file": rel,
        }
    for c in data.get("categories") or []:
        yield {
            "uid": f"ref:mhrise-vfx#cat-{c['key']}",
            "kind": "reference",
            "title": f"崛起特效文件前缀 `{c['key']}` = {c.get('cn', '')}",
            "text": " ".join(filter(None, [
                f"崛起 vfx/editor 下的特效文件按前缀分三类，`{c['key']}` 是 {c.get('cn', '')}。",
                f"覆盖：{c.get('covers', '')}", c.get("warning"), c.get("note"),
            ])),
            "meta": dict(base), "aliases": [f"{c['key']} 特效", c.get("cn", "")],
            "source_file": rel,
        }
    for f in data.get("entry_fields") or []:
        yield {
            "uid": f"ref:mhrise-vfx#entry-{f['name'].split()[0]}",
            "kind": "reference",
            "title": f"崛起特效 entry 块的 `{f['name']}` —— {f.get('cn', '')}",
            "text": " ".join(filter(None, [
                f"崛起（MHRise）特效 entry 块里，{f['name']} 管 {f.get('cn', '')}。",
                f.get("detail"), data.get("editing_notes") or "",
            ])),
            "meta": dict(base, knowledge_kind="参数", audience_level="L5"),
            "aliases": [f["name"], f.get("cn", "")],
            "source_file": rel,
        }
    yield {
        "uid": "ref:mhrise-vfx#gaps",
        "kind": "reference",
        "title": "崛起特效里目前没搞懂 / 查不到的几处",
        "text": (data.get("gaps") or "") + " 这些是已知空白，问到它们时应当直说没有答案。",
        "meta": dict(base, knowledge_kind="未知", is_gap=True),
        "aliases": ["崛起特效未知", "闪电特效", "特效块对应哪个效果", "random 值"],
        "source_file": rel,
    }


def docs_from_efx_attributes(data: dict, rel: str):
    """efx 属性块与 Velocity3D 的 unk 解码，各自一个单元 + 一个框架总览。

    分成两组出单元的理由：属性块答的是「这个效果归谁管」，
    unk 解码答的是「这个字段是什么」—— 后者是拿着 010 面板反查，检索词完全不同。
    `gaps` 单独出一条：**「这一块没人研究」本身要能被检索到**（纪律 12）。
    """
    base = {
        "engine": [data.get("engine", "RE_Engine")],
        "format": data.get("format") or ["efx"],
        "stage": "S9_advanced", "knowledge_kind": "参数", "audience_level": "L5",
        "confidence": "经验", "verified_by": "领域作者判断", "status": "current",
        "game": [data.get("game", "MHWs")],
    }
    for a in data.get("attributes") or []:
        yield {
            "uid": f"ref:efx-attr#{a['name']}",
            "kind": "reference",
            "title": f"efx 属性 `{a['name']}` —— {a.get('cn', '')}（{a.get('layer', '')}层）",
            "text": " ".join(filter(None, [
                f"{a['name']}（{a.get('cn', '')}）是荒野 efx 特效块的{a.get('layer', '')}属性。",
                a.get("detail", ""),
                "属性分层：" + (data.get("block_layers") or ""),
            ])),
            "meta": dict(base), "aliases": [a["name"], a.get("cn", "")],
            "source_file": rel,
        }
    for v in data.get("velocity3d_unk") or []:
        yield {
            "uid": f"ref:efx-vel#{v['field']}",
            "kind": "reference",
            "title": f"efx Velocity3D 的 `{v['field']}` 是什么 —— {v.get('cn', '')}",
            "text": " ".join(filter(None, [
                f"荒野 efx 的 Velocity3D（粒子运动）属性里，`{v['field']}` = {v.get('cn', '')}。",
                v.get("note", ""), data.get("velocity3d_formula") or "",
                "该解码来自社区反复进游戏实测，没有源码或模板注释支撑。",
            ])),
            "meta": dict(base), "aliases": [v["field"], v.get("cn", "")],
            "source_file": rel,
        }
    yield {
        "uid": "ref:efx-attr#frame",
        "kind": "reference",
        "title": "荒野 efx 文件由哪几段组成、以及一个特效块分几层",
        "text": " ".join(filter(None, [
            data.get("file_frame") or "", data.get("block_layers") or "",
        ])),
        "meta": dict(base, knowledge_kind="概念", audience_level="L4"),
        "aliases": ["efx 文件结构", "特效文件怎么看", "特效块", "mainBody", "特效属性有哪些"],
        "source_file": rel,
    }
    yield {
        "uid": "ref:efx-attr#gaps",
        "kind": "reference",
        "title": "efx 里目前没人搞懂的几处",
        "text": (data.get("gaps") or "") +
                " 这些是已知的空白，不是「查不到」——问到它们时应当直说没有答案。",
        "meta": dict(base, knowledge_kind="未知", is_gap=True),
        "aliases": ["ShaderSettings 参数", "efx 哪些不懂", "特效未知参数", "PtSort"],
        "source_file": rel,
    }


def docs_from_weapon_attach_points(data: dict, rel: str):
    """每个挂点一个单元 + 一个总览单元。

    逐条建单元的理由与 ctc-params 相同：「骑鹭鹰龙的时候武器位置不对」
    与「磨刀时武器穿手」是两个可独立回答的问题，挤在一张表里两边都捞不准。
    `status: 未测出 / 未知` 的条目**照样出单元** —— 「这一项没人知道」本身是知识（纪律 12）。
    """
    base = {
        "engine": [data.get("engine", "RE_Engine")],
        "format": data.get("format") or ["user"],
        "stage": "S9_advanced", "knowledge_kind": "参数", "audience_level": "L4",
        "confidence": "经验", "verified_by": "领域作者判断", "status": "current",
        "game": [data.get("game", "MHWs")],
    }
    for pt in data.get("points") or []:
        st = pt.get("status", "")
        meta = dict(base); meta["is_gap"] = st in ("未测出", "未知")
        yield {
            "uid": f"ref:mhws-attach#{pt['name']}",
            "kind": "reference",
            "title": f"荒野武器挂位 `{pt['name']}` —— {pt.get('cn', '')}",
            "text": " ".join(filter(None, [
                f"{pt['name']}：{pt.get('cn', '')}。", pt.get("substructs"), pt.get("note"),
                f"状态：{st}。" if st else "",
                "它是武器挂位文件 wvp.user 里的一项；改法（99 文件夹的基础参数与 _UseBaseParam）"
                "见 s9-mhws-weapon-attach-point-user-file。",
                data.get("editing_note") or "",
            ])),
            "meta": meta,
            "aliases": [pt["name"], pt.get("cn", "")],
            "source_file": rel,
        }
    yield {
        "uid": "ref:mhws-attach#overview",
        "kind": "reference",
        "title": "荒野武器挂位文件（wvp.user）在哪、以及 99 文件夹是什么",
        "text": " ".join(filter(None, [
            "荒野控制武器挂在猎人身上哪个位置的是 wvp.user 文件。路径形态：",
            data.get("file_path_pattern") or "", data.get("base_param_file") or "",
            data.get("gaps") or "",
        ])),
        "meta": dict(base, knowledge_kind="概念"),
        "aliases": ["武器挂位", "武器挂在哪", "wvp.user", "99 文件夹", "武器位置不对",
                    "武器穿模到背上", "挂坠位置"],
        "source_file": rel,
    }


#: 从中文散文里抠 ASCII 标识符/短语。两处共用，改一处就够。
#:   · 抽的是**短语**不是单词 —— `Reduce Self Rate` 要当一条别名收，
#:     按空格切成 Reduce / Self / Rate 只会往检索文本里灌噪声；
#:   · 反查 `(?<![0-9A-Za-z_])` 不能省 —— 没有它，`0x50 BoneColRadius`
#:     会从 `x50` 起匹，抽出 `x50 BoneColRadius` 这种谁都不会拿来提问的别名。
_ASCII_PHRASE = re.compile(r"(?<![0-9A-Za-z_])[A-Za-z_][A-Za-z0-9_]*(?: [A-Z][A-Za-z0-9_]*)*")


def _cell_names(v):
    """把三方对照表里的一格拆成可检索的名字。

    格子里常写成 `coneLimit（显示 Reduce Self Rate）` / `lod（int 4 字节）` ——
    **整串、去括号的主名、串里的 ASCII 标识符三种形态都要能召回**，
    因为用户手里那个名字可能来自任一处：010 模板的字段名、279 插件的内部名、
    279 插件面板上的显示名。少收一种，拿着那一种来问的人就召不回这一行。
    """
    if not v:
        return []
    s = str(v).strip()
    # 长度门限 4：滤掉 `m00` / `int` / `0x` 这类碎片，留住 `lod`（它由去括号的主名兜住）
    return ([s, s.split("（")[0].strip()]
            + [t for t in _ASCII_PHRASE.findall(s) if len(t) >= 4])


def _backtick_ids(*texts):
    """散文段落里被反引号括起来的标识符 —— 这类段落没有结构化的名字列，
    别名只能从正文里抽。

    抽标识符、不抽坐标：`Ctc.py:93` 这种行号引用不是任何人的提问词，
    进了 aliases 只会稀释检索文本。
    """
    out = []
    for t in texts:
        for m in re.findall(r"`([^`]+)`", str(t or "")):
            m = m.strip()
            if len(m) >= 3 and "/" not in m and ":" not in m:
                out.append(m)
    return out


def _ascii_names(*texts, min_len=5):
    """散文里的 ASCII 标识符/短语。

    为什么不只抽反引号：实测那几条里的字段名**多半没加反引号**
    （`LimitForce 恒 100 · FrictionCoef 恒 0`），只抽反引号会把它们全漏掉，
    而「LimitForce 会不会变」正是那几条要答的问题。
    """
    out = []
    for t in texts:
        out += [m for m in _ASCII_PHRASE.findall(str(t or "")) if len(m) >= min_len]
    return out


def _first_line(s, limit=52):
    """拿散文的开头当标题（去掉粗体星号与反引号）。

    这一段的 `open_items` / `settled` 都把问题写在首行，
    自动标题因此能读得像人写的 —— 而兜底网只会给出 yaml 路径当标题。

    优先取**开头那一段粗体**：这一段的写法是「粗体一句 = 那条未决问题本身」，
    按行截会把问题后面半句解释也拖进标题（`…模板 int（4 字节，:43），`）。
    """
    txt = str(s or "").strip()
    if not txt:
        return ""
    bold = re.match(r"\*\*(.+?)\*\*", txt, re.S)
    head = bold.group(1) if bold else txt.splitlines()[0]
    return re.sub(r"[*`]+", "", head).strip()[:limit].strip()


#: 对照表 `basis` 两档的含义 —— **本段最重要的一列**，两档不可混。
#: 写进叙述而不是只写进 confidence（纪律 42）：作答的 agent 读正文，
#: 「这条还没裁定」这件事必须在正文里说出来，否则它会当成已定案的对应关系给用户。
_XREF_BASIS_NOTE = {
    "源码字面": "判据是**源码字面** —— 上游插件的映射字典里逐字写着这一对名字，可机械复核。",
    "位置对齐": ("判据是**位置对齐** —— 这一对名字是按两份结构定义的字段顺序与字节宽度推出来的，"
                "**本表登记为「待裁定」，不是上游写明的对应关系**（裁定归作者，本表只摆证据）。"
                "同一段里另有「链级位置对齐的算术」与「三方按偏移对齐」两组证据，"
                "答题前一并看 —— 别只拿这一行的「待裁定」当结论。"),
}

#: 作者裁定的措辞 → 置信度。只有裁定「对」才到 `已验证`；
#: 「很可能是」「倾向…」一律只到 `经验`（纪律 62：取最弱的那一层，不为强的那层抬整条）。
_XREF_RULING_CONFIDENCE = {"对": "已验证", "很可能是": "经验"}
#: 置信度由强到弱 —— 用来在一行里有两层断言时取最弱的那层
_CONF_RANK = {"已验证": 0, "经验": 1, "推测": 2, "存疑": 3}


def _xref_row_confidence(basis, ruling_word):
    """一行名字映射的置信度。两档的方向**是反的**，所以不能写成一句：

      · `basis: 源码字面` —— 映射本身已定案，裁定只会**再添一条更弱的子断言**
        （`poseDampening` 那行：①↔③ 是源码字面，而「模板的 poseSnapping 是不是同一个」
        只到「很可能是」）⇒ 取**最弱**的那一层（纪律 62）。
      · `basis: 位置对齐` —— 本表登记为「待裁定」，作者裁定正是这一行**缺的那一层**
        ⇒ 裁定**替换**它，而不是与它取最弱（否则裁定「对」之后仍标 `推测`，
        等于把已经还掉的债继续记在账上）。
    """
    ruled = _XREF_RULING_CONFIDENCE.get(ruling_word)
    if basis == "源码字面":
        return max(["已验证", ruled or "已验证"], key=lambda c: _CONF_RANK[c])
    return ruled or "推测"


def docs_from_ctc_params(data: dict, rel: str):
    """ctc 参数字典：一个字段/一个枚举值/一个位 各一个单元 + 旧名对照。

    从三条原子迁出（F128）。逐条建单元的理由：
    「Damping 是什么」「04 是哪个开关」「Weightiness 现在叫什么」
    每一条都是一个可独立回答的问题，而它们原先挤在三篇原子的表格里。

    `legacy_name_map` 是这里最值钱的一段 —— 它直接服务「只叠加不覆盖」那条铁律：
    用户会拿着旧教程和旧 010 模板来问，必须能从旧名查到现名。
    """
    base = {
        "engine": [data.get("engine", "MT_Framework")],
        "format": data.get("format") or ["ctc"],
        "stage": "S4_physics", "knowledge_kind": "参数",
        "confidence": "已验证", "verified_by": "插件源码",
        "status": "current", "game": data.get("game") or ["MHWI"],
    }

    for m in data.get("legacy_name_map") or []:
        cur = m.get("current")
        if m.get("removed_in_current_tool"):
            head = f"旧名「{m['legacy']}」对应的参数**已被现行工具移除**，不需要再关注"
            tail = ("这类条目的价值是**止损**：用户按旧教程去找这个参数会找不到，"
                    "要告诉他「不是你没找到，是它没了」。")
        elif cur:
            head = f"旧名「{m['legacy']}」现在叫 `{cur}`"
            tail = "做新 mod 应当用现行命名。"
        else:
            head = f"旧名「{m['legacy']}」**在现行命名里还没有确认的对应字段**"
            tail = ("「没有确认的对应」不等于「不存在对应」—— 这是关于**当前查证状态**的断言。"
                    "旧流程说不清作用，多数不是因为字段神秘，而是结构还没被解析清楚；"
                    "标着未知的字段应优先去查现行工具是否已解出。")
        # 旧名里含 `[` `]` 的（unknownByteSet[1]）要能被搜到 —— 一并给出去掉下标的形式
        extra_alias = [re.sub(r"\[\d+\]", "", m["legacy"]).strip()]
        extra_alias += [p.strip() for p in m["legacy"].split("/")]
        yield {
            "uid": f"ref:ctc-params#legacy-{m['legacy']}",
            "kind": "reference",
            "title": f"ctc 旧名对照：{m['legacy']}",
            "text": f"{head}。{m.get('note','')}。{tail}",
            "meta": {**base, "audience_level": "L3", "verified_by": "工具作者"},
            "aliases": _dedup([m["legacy"]] + ([cur] if cur else []) + extra_alias),
            "source_file": rel,
        }

    # 单位换算的自洽陷阱 —— 两处社区权威 wiki 的算术错误（F146）。
    #    单独建单元的理由：用户是拿着**一个错的换算系数**来问的
    #    （「10 = 1m/s²，那半个 g 填 5 对吧」），必须能直接命中纠正。
    for t in data.get("unit_consistency_traps") or []:
        yield {
            "uid": f"ref:ctc-params#unit-trap-{t['field']}",
            "kind": "reference",
            "title": f"ctc {t['field']} 的换算：社区 wiki 写错了",
            "text": f"关于 MHWI ctc 的 `{t['field']}`，社区权威 wiki 写的是"
                    f"「{t['wiki_says']}」—— **这是错的**。{t['why_wrong']}。"
                    f"正确的是：{t['correct']}。{t.get('axis_note','')}"
                    f"判据：**换算系数与示例值必须能互相导出**，导不出就是有一处错 —— "
                    f"这种检查不需要任何外部来源，也不看出处的权威等级。",
            "meta": {**base, "audience_level": "L3", "verified_by": "领域作者判断",
                     "problem_type": "参数配置"},
            "aliases": _dedup([t["field"], f"{t['field']} 单位", f"{t['field']} 换算"]
                              + [p.strip() for p in t["field"].split("/")]),
            "source_file": rel,
        }

    for pm in data.get("params") or []:
        extra = []
        if pm.get("legacy"):
            extra.append(f"旧流程里叫「{pm['legacy']}」")
        if pm.get("enum"):
            extra.append(f"取值是枚举 {pm['enum']}")
        if pm.get("note"):
            extra.append(pm["note"])
        scope_cn = {"global": "全局/链级", "node": "节点级"}.get(pm.get("scope"), pm.get("scope"))
        yield {
            "uid": f"ref:ctc-params#{pm['name']}",
            "kind": "reference",
            "title": f"ctc 参数 {pm['name']}（{pm['cn']}）",
            "text": f"`{pm['name']}` 是 MHWI ctc 的{scope_cn}参数，含义是{pm['cn']}。"
                    + ("".join(f"{e}。" for e in extra))
                    + "这些是真正的物理量命名（阻尼/弹性/摩擦/质量），可按物理直觉调。",
            "meta": {**base, "audience_level": "L3", "scope": pm.get("scope")},
            "aliases": [pm["name"], pm["cn"]] + ([pm["legacy"]] if pm.get("legacy") else []),
            "source_file": rel,
        }

    for ekey, e in (data.get("enums") or {}).items():
        for v in e.get("values") or []:
            yield {
                "uid": f"ref:ctc-params#{ekey}-{v['value']}",
                "kind": "reference",
                "title": f"ctc {e['cn']} {v['value']} = {v['name']}",
                "text": f"MHWI ctc 的{e['cn']}（{ekey}）取值 {v['value']} 是 "
                        f"`{v['name']}`：{v['cn']}。该枚举共 {e['count']} 种。"
                        f"{e.get('cross_engine_warning','')}",
                "meta": {**base, "audience_level": "L4"},
                "aliases": [v["name"], f"{ekey} {v['value']}"],
                "source_file": rel,
            }

    for fname, f in (data.get("flags") or {}).items():
        for b in f.get("bits") or []:
            # 源码给的逐位说明（src_desc / caveat）必须进正文 —— 那是「别读错这一位」的部分
            bit_extra = ""
            if b.get("src_desc"):
                bit_extra += f"源码原文：「{b['src_desc']}」。"
            if b.get("caveat"):
                bit_extra += b["caveat"].strip()
            yield {
                "uid": f"ref:ctc-params#{fname}-bit{b['bit']}",
                "kind": "reference",
                "title": f"ctc {fname} bit{b['bit']} ({b['hex']}) = {b['name']}",
                "text": f"MHWI ctc 的 {fname}（{f['cn']}）第 {b['bit']} 位 "
                        f"{b['hex']} 是 `{b['name']}`，含义{b['cn']}。"
                        f"该字段默认值 {f.get('default')} —— {f.get('default_note','')}。"
                        f"{bit_extra}"
                        f"旧文里的十六进制魔数就是这些位的取值，按位展开即可逐位对名字。",
                "meta": {**base, "audience_level": "L4"},
                "aliases": [b["name"], b["hex"], f"{fname} {b['hex']}"],
                "source_file": rel,
            }
        if f.get("bit_hints_from_source"):
            yield {
                "uid": f"ref:ctc-params#{fname}-bit-hints",
                "kind": "reference",
                "title": f"ctc {fname}：源码给的逐位提示",
                "text": f"关于 MHWI ctc 的 {fname}（{f['cn']}）："
                        + f["bit_hints_from_source"].strip(),
                "meta": {**base, "audience_level": "L4"},
                "aliases": [fname, f"{fname} 提示", f"{fname} 不生效"],
                "source_file": rel,
            }
        # F163：有些位标志**没有逐位定义、只有观测到的整值**（AttributeFlags 就是）。
        #    此前只有 `for b in f["bits"]` 一条路径 —— 这类条目会**静默不进索引**。
        #    这正是 F151 那个洞的同型：守卫只查顶层 key，查不到 flags 内部。
        if f.get("observed_values"):
            rows = "；".join(
                f"{v['value']}（{v.get('binary','')}）常见于{v.get('seen_on','?')}"
                + (f"，{v['effect']}" if v.get("effect") else "")
                for v in f["observed_values"])
            yield {
                "uid": f"ref:ctc-params#{fname}-observed",
                "kind": "reference",
                "title": f"ctc {fname}（{f['cn']}）实际见过哪些取值",
                "text": f"MHWI ctc 的 {fname} 是{f['cn']}，默认 {f.get('default')}。"
                        f"观测到的取值：{rows}。"
                        + (f"{f.get('usage','').strip()}")
                        + (f"语义状态：{f.get('status')}。" if f.get("status") else "")
                        + (f"自洽性核对：{f.get('arithmetic_check','').strip()}"
                           if f.get("arithmetic_check") else ""),
                "meta": {**base, "audience_level": "L4",
                         "confidence": "经验" if f.get("status") == "语义未知" else "已验证",
                         "verified_by": "工具作者",
                         "knowledge_kind": "未知" if f.get("status") == "语义未知" else "参数"},
                "aliases": _dedup([fname, f["cn"]]
                                  + [str(v["value"]) for v in f["observed_values"]]
                                  + [f"{fname} {v['value']}" for v in f["observed_values"]]),
                "source_file": rel,
            }

    # ── 矛盾队列：同一参数上两个来源给出不相容取值（schema：矛盾保留而非裁决）──
    # 单独建单元的理由：用户是拿着**其中一个数字**来问的（「阻尼填 0.5 对吗」），
    #    必须命中这条并**同时**给出两种主张，而不是随机挑一个当权威答案。
    for ckey, c in (data.get("conflicts") or {}).items():
        a, b2 = c.get("claim_a") or {}, c.get("claim_b") or {}
        yield {
            "uid": f"ref:ctc-params#conflict-{ckey}",
            "kind": "reference",
            "title": f"ctc {c['field']} 的推荐取值存在两种不相容的主张",
            "text": f"关于 MHWI ctc 的 `{c['field']}`，**目前有两个互相冲突的说法，本项目未裁决**："
                    f"① {a.get('value')}（来源：{a.get('source')}）；"
                    f"② {b2.get('value')}（来源：{b2.get('source')}）。"
                    f"{c.get('note','').strip()}"
                    f"被问到这个参数填多少时，**两个都要说**，并说明这是已知分歧 —— "
                    f"不要随机挑一个当权威答案。",
            "meta": {**base, "audience_level": "L3", "problem_type": "参数配置",
                     "confidence": "存疑", "verified_by": "无",
                     "knowledge_kind": "参数", "is_gap": True},
            "aliases": _dedup([c["field"], f"{c['field']} 填多少", f"{c['field']} 推荐值",
                               f"{c['field']} 冲突", ckey]
                              + [p.strip() for p in str(c["field"]).split("（")[0].split("/")]),
            "source_file": rel,
        }

    unk = data.get("unknown") or {}
    if unk:
        yield {
            "uid": "ref:ctc-params#unknown",
            "kind": "reference",
            "title": f"ctc 仍未知的 {unk['count']} 个字段",
            "text": f"MHWI ctc 里作用仍未知的字段只剩 {unk['count']} 个："
                    f"{'、'.join(unk['fields'])}。{unk.get('note','').strip()}",
            "meta": {**base, "knowledge_kind": "未知", "confidence": "存疑",
                     "audience_level": "L5", "is_gap": True},
            "aliases": list(unk["fields"]),
            "source_file": rel,
        }

    # DTI 交叉对照（M3 / A-Gentle-Introduction-to-Hex-Editing）
    dti = data.get("dti_cross_reference") or {}
    if dti:
        yield {
            "uid": "ref:ctc-params#dti-class",
            "kind": "reference",
            "title": f"ctc 在游戏里的类是 {dti['class']}（DTI）",
            "text": f"MHWI 的 ctc 链节点在游戏代码里的类是 `{dti['class']}`，"
                    f"继承 {dti.get('inherits','')}，类大小 {dti.get('class_size')}，"
                    f"类名 JAMCRC {dti.get('class_jamcrc')}，vftable {dti.get('vftable')}。"
                    f"{(dti.get('note') or '').strip()} "
                    f"DTI 是**内存**布局，不是文件布局 —— 字段名可用，偏移/顺序/数量不可用。",
            "meta": {**base, "audience_level": "L5", "verified_by": "游戏内实测"},
            "aliases": [dti["class"], "uCnsTinyChain", "cChainNode", "DTI", "ctc 的类名"],
            "source_file": rel,
        }
        for f in dti.get("fields") or []:
            kind_txt = ("**伪属性**（getter/setter 访问，内存里没有固定位置）"
                        if f.get("pseudo") else f"内存偏移 {f.get('offset')}")
            pg = f.get("plugin_guess")
            yield {
                "uid": f"ref:ctc-params#dti-{f['name']}",
                "kind": "reference",
                "title": f"DTI 字段 {f['name']}（{f['type']}）—— ctc 节点的真名",
                "text": f"`{f['name']}` 是游戏类 {dti['class']} 的字段，类型 {f['type']}，"
                        f"{kind_txt}。"
                        + (f"插件侧对应（推测）`{pg}`。" if pg else
                           "**插件未暴露这个字段。**")
                        + f"{f.get('comment','')}。"
                        f"字段名来自游戏自己的类型信息（权威高于插件命名），"
                        f"但**内存布局不等于文件布局**，偏移不可直接当文件偏移用。",
                "meta": {**base, "audience_level": "L5", "verified_by": "游戏内实测",
                         "confidence": "已验证" if pg else "存疑"},
                "aliases": [f["name"]] + ([pg] if pg else []),
                "source_file": rel,
            }
        uc = dti.get("unknown_candidates") or {}
        if uc:
            yield {
                "uid": "ref:ctc-params#dti-unknown-candidates",
                "kind": "reference",
                "title": "ctc 那 5 个未知字段的候选（来自 DTI）",
                "text": uc["text"].strip(),
                "meta": {**base, "audience_level": "L5", "knowledge_kind": "未知",
                         "confidence": "存疑", "is_gap": True},
                "aliases": ["unknAttrFlag1", "unknByte1", "unknEnum",
                            "mRotMode", "mAttach", "mRefJntNo", "ShapeScroll", "ShapeObject"],
                "source_file": rel,
            }

    for c in data.get("derived_constraints") or []:
        yield {
            "uid": f"ref:ctc-params#constraint-{c['key']}",
            "kind": "reference",
            "title": f"ctc 参数判据：{c['key']}",
            "text": c["text"].strip(),
            "meta": {**base, "audience_level": "L4"},
            "aliases": [c["key"]],
            "source_file": rel,
        }

    # ── 三方旧名对照：010 模板 × 279 世代插件 × 现代 MHWME ──────────────
    #
    # 这一整段此前**没有任何专用单元** —— 顶层 key 没被消费，只靠兜底网捞回
    # 六十多段「标题是 yaml 路径」的散文。数据没丢，但检索定位不到具体那一行，
    # 而用户来问的形态恰恰是逐行的：「旧模板里的 `yInertia` 现在叫什么」
    # 「`fixedEnd` 是不是就是 IsParent」——**一行就是一个可独立回答的问题**（纪律 39）。
    #
    # 四条不可省的处理：
    #   ① 每行的**全部名字变体**都进 aliases。用户手里那个名字可能来自四处
    #      （模板字段名 / 模板显示名 / 279 内部名 / 279 面板显示名），少收一种就召不回。
    #   ② `caveat`（「旧 010 模板不止一份」）跟着**每一行**走，不只挂在段首 ——
    #      它否掉的正是「模板列可以当成唯一的旧名系统」这个默认假设，
    #      而检索命中的是行、不是段（纪律 42：对冲要进叙述，不能只躺在元数据里）。
    #   ③ `basis` 两档写进正文，见 `_XREF_BASIS_NOTE`。
    #   ④ 作者裁定按名字**挂回它裁的那一行** —— 否则 `fixedEnd` 那行的「待裁定」
    #      与同一份文件里作者的「对」各进一个单元、谁也不认识谁，
    #      检索到行的人会拿着**已经过期的「待裁定」**去答题。
    xref = data.get("legacy_naming_cross_reference") or {}
    if xref:
        x_vb = xref.get("verified_by") or "插件源码"
        caveat = (xref.get("caveat") or "").strip()
        rulings = (xref.get("author_rulings") or {}).get("items") or []

        def _ruling_for(names):
            """作者裁定按名字挂回行上。匹配**只认 claim 里反引号括起来的名字**：
            放松到连 note 一起匹配会踩上 `zInertia` ⊂ `xyzInertia` 这类假命中，
            而假命中的代价是把别人的裁定安到这一行头上 —— 比漏挂更坏。
            """
            for r in rulings:
                if set(_backtick_ids(r.get("claim"))) & set(names):
                    return r
            return None

        # 段首一条：这份对照是拿什么核的、`basis` 两档分别意味着什么。
        #    逐行单元里只写「判据是哪一档」，元规则放这一条 —— 否则 20 行重复同一段话。
        yield {
            "uid": "ref:ctc-params#xref-overview",
            "kind": "reference",
            "title": "ctc 旧名对照的三方来源与 `basis` 两档的含义",
            "text": ("MHWI ctc 的旧名对照一共牵涉四套名字："
                     "① 010 模板（`MHW_CTC_Template`）的字段名 · ② 模板给的显示名 · "
                     "③ 279 世代插件（`CTC-MHW-Editor`）的内部名 · ④ 279 插件面板上的标签。"
                     "①↔③ 与 ③↔④ 的映射是上游源码里现成的三张字典，不是推断。"
                     "来源：" + "；".join(str(s) for s in (xref.get("sources") or [])) + "。"
                     "**`basis` 是这份对照最重要的一列，两个取值不可混**："
                     "`源码字面` = 上游字典里逐字写着的，可机械复核；"
                     "`位置对齐` = 按两份结构定义的字段顺序与字节宽度推出来的，**尚未经作者裁定**。"
                     "现代插件（MHWME）的名字属于第五套，与 ①–④ 的对应大部分要靠位置对齐。"
                     + caveat),
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念",
                     "verified_by": x_vb},
            "aliases": ["旧名对照", "010 模板", "MHW_CTC_Template", "CTC-MHW-Editor",
                        "279 插件", "旧插件的名字", "basis", "源码字面", "位置对齐",
                        "旧模板对照表", "模板显示名"],
            "source_file": rel,
        }

        # ── 逐行的名字映射（header / arecord / brecord）──
        for key, scope_cn, scope_alias in (
                ("header", "头部（HEADER，整条 ctc 共用）", "ctc 头部参数"),
                ("arecord", "链级（ARECORD / Chain）", "ctc 链级参数"),
                ("brecord", "节点级（BRECORD / Node，逐骨骼）", "ctc 节点参数"),
        ):
            for row in xref.get(key) or []:
                t010, e279 = row.get("template_010"), row.get("editor_279")
                disp, tdisp = row.get("editor_279_display"), row.get("template_display")
                names = _dedup(_cell_names(t010) + _cell_names(e279)
                               + _cell_names(disp) + _cell_names(tdisp))
                basis = row.get("basis") or ""
                ruling = _ruling_for(names)
                slug = str(t010 or e279 or "unnamed").split("（")[0].strip()
                head = (f"旧 010 模板把它叫 `{t010}`" if t010
                        else "旧 010 模板**没给它单独的名字**（整块标成未知）")
                yield {
                    "uid": f"ref:ctc-params#xref-{key}-{slug}",
                    "kind": "reference",
                    "title": f"ctc {scope_cn}旧名对照：{t010 or e279}",
                    "text": (f"MHWI ctc {scope_cn}的同一个字段，在两套旧命名里的对照："
                             f"{head}；"
                             f"279 世代插件（CTC-MHW-Editor）的内部名是 `{e279}`"
                             + (f"、面板上显示「{disp}」" if disp else "")
                             + (f"；模板给的显示名是「{tdisp}」" if tdisp else "")
                             + "。"
                             + _XREF_BASIS_NOTE.get(basis, f"判据：{basis}。")
                             + (f" {row['comment']}。" if row.get("comment") else "")
                             + (f" **作者已就这一行裁定：{ruling.get('ruling')}** —— "
                                f"「{(ruling.get('claim') or '').strip()}」"
                                f"（详见同段的作者裁定条目）。" if ruling else "")
                             + " " + caveat),
                    "meta": {**base, "audience_level": "L3", "problem_type": "参数配置",
                             "confidence": _xref_row_confidence(
                                 basis, (ruling or {}).get("ruling")),
                             "verified_by": (x_vb if basis == "源码字面" else "领域作者判断"),
                             "scope": key},
                    "aliases": _dedup(names + [scope_alias,
                                               f"{t010 or e279} 现在叫什么",
                                               f"{t010 or e279} 对应哪个参数"]),
                    "source_file": rel,
                }

        # 链级三个 float 的位置对齐**是怎么算出来的**。单独成条的理由：
        #    「凭什么说模板的 xInertia 就是 279 的 Dampening」是一个独立的问题，
        #    而它的答案（填充字节总宽相等、收尾常数三方吻合）不属于任何单独一行。
        if xref.get("arecord_alignment_evidence"):
            yield {
                "uid": "ref:ctc-params#xref-arecord-alignment",
                "kind": "reference",
                "title": "凭什么说旧模板的 X/Y/Z Inertia 就是 279 插件的 Dampening/coneLimit/tension",
                "text": ("这是 MHWI ctc 链级三个 float 位置对齐的**算术过程**"
                         "（只是算术，不是裁定）："
                         + xref["arecord_alignment_evidence"].strip()),
                "meta": {**base, "audience_level": "L5", "knowledge_kind": "概念",
                         "confidence": "经验", "verified_by": "领域作者判断"},
                "aliases": _dedup(["位置对齐", "填充字节", "unknownByteSet", "xGravity",
                                   "xInertia", "yInertia", "zInertia", "Dampening",
                                   "coneLimit", "tension", "字段顺序怎么对上的",
                                   "拓扑证据", "Always 100"]
                                  + _backtick_ids(xref["arecord_alignment_evidence"])),
                "source_file": rel,
            }

        # 节点开头那 16 个 float 的**三种读法**。这一条是「同一块数据两种解释」，
        #    不是「两个来源冲突」—— 合并成一句会丢掉「上游自己改过主意」这个关键。
        if xref.get("brecord_open_conflict"):
            yield {
                "uid": "ref:ctc-params#xref-brecord-matrix-conflict",
                "kind": "reference",
                "title": "ctc 节点那 16 个 float：限位浮点数还是旋转平移矩阵",
                "text": ("MHWI ctc 节点（BRECORD）开头那一块 16 个 float，"
                         "三份实现有三种读法："
                         + xref["brecord_open_conflict"].strip()),
                "meta": {**base, "audience_level": "L5", "knowledge_kind": "概念",
                         "verified_by": x_vb},
                "aliases": _dedup(["limitMatrix", "Limit Floats", "ROTTRANSMATRIX",
                                   "旋转平移矩阵", "限位浮点数", "16 个 float",
                                   "节点矩阵", "Rotation & Translation Matrix"]
                                  + _backtick_ids(xref["brecord_open_conflict"])),
                "source_file": rel,
            }

        # ── 未决问题：每条一个单元。这些是**登记在案的不确定**，不是知识空白，
        #    答题时要能被召回并如实说「这一处没定论」（纪律 10：否证型断言要写明范围）。
        for i, item in enumerate(xref.get("open_items") or []):
            txt = (item.get("text") or "").strip()
            yield {
                "uid": f"ref:ctc-params#xref-open-{i}",
                "kind": "reference",
                "title": f"ctc 旧名对照的未决问题：{_first_line(txt)}",
                "text": f"MHWI ctc 三方旧名对照里**尚未定论**的一处：{txt}"
                        f"这一条登记在案 —— 被问到时要如实说「没有定论」，不要挑一方当答案。",
                "meta": {**base, "audience_level": "L5", "knowledge_kind": "未知",
                         "confidence": "存疑", "verified_by": x_vb, "is_gap": True},
                "aliases": _dedup(_backtick_ids(txt) + ["未决", "没有定论", "宽度不一致"]),
                "source_file": rel,
            }

        # ── 作者裁定：每条一个单元。裁定是**本库唯一有权改既有断言的来源**，
        #    所以它必须能被单独检索到，而不是只作为某一行的附注存在。
        ar = xref.get("author_rulings") or {}
        for i, r in enumerate(ar.get("items") or []):
            claim, note = (r.get("claim") or "").strip(), (r.get("note") or "").strip()
            yield {
                "uid": f"ref:ctc-params#xref-ruling-{i}",
                "kind": "reference",
                "title": f"作者裁定（{r.get('ruling')}）：{_first_line(claim, 80)}",
                "text": f"关于 MHWI ctc 旧名对照的一条主张「{claim}」，"
                        f"**作者裁定：{r.get('ruling')}**。{note}",
                "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念",
                         "confidence": _XREF_RULING_CONFIDENCE.get(r.get("ruling"), "经验"),
                         "verified_by": ar.get("verified_by") or "领域作者判断"},
                "aliases": _dedup(_backtick_ids(claim, note)
                                  + ["作者裁定", str(r.get("ruling") or ""),
                                     _first_line(claim, 200)]),
                "source_file": rel,
            }

        # ── 三方按偏移对齐（010 模板 · 279 插件 · 现代 MHWME）──
        tw = xref.get("three_way_offsets") or {}
        if tw:
            yield {
                "uid": "ref:ctc-params#xref-3way-overview",
                "kind": "reference",
                "title": "ctc 三方按偏移对齐（010 模板 · 279 插件 · 现代 MHWME）是怎么定下来的",
                "text": ("MHWI ctc 的三个结构（头 / 链 / 节点）可以按**文件内偏移**"
                         "把三份实现的字段名并排对上。"
                         f"判据：{tw.get('basis','')} —— 三方的结构大小与逐字段宽度"
                         "彼此没有余量，对齐是被结构大小逼死的，不是挑出来的顺序。"
                         "来源：" + "；".join(str(s) for s in (tw.get("sources") or [])) + "。"
                         "**这里的偏移是文件内偏移**，与 DTI 给的**内存**偏移不是一回事，"
                         "两者不可互相代入。"),
                "meta": {**base, "audience_level": "L5", "knowledge_kind": "概念",
                         "verified_by": x_vb},
                "aliases": ["三方对齐", "按偏移对齐", "文件偏移", "结构大小",
                            "HEADER CHAIN NODE", "ctc 偏移表", "字段偏移"],
                "source_file": rel,
            }
        for key, scope_cn, extra_alias in (
                ("chain", "链级（ARECORD / Chain）", "ctc 链级偏移"),
                ("node", "节点级（BRECORD / Node）", "ctc 节点偏移"),
                ("header_resolved", "头部（HEADER，已被现代插件解开的槽位）", "ctc 头部偏移"),
        ):
            for row in tw.get(key) or []:
                off = str(row.get("offset") or "")
                names = _dedup(_cell_names(row.get("template_010"))
                               + _cell_names(row.get("editor_279"))
                               + _cell_names(row.get("modern_mhwme")))
                yield {
                    "uid": f"ref:ctc-params#xref-offset-{key}-{off}",
                    "kind": "reference",
                    "title": f"ctc {scope_cn}偏移 {off}：三方各叫什么",
                    "text": (f"MHWI ctc {scope_cn}结构偏移 {off} 上的同一个字段："
                             f"旧 010 模板叫 `{row.get('template_010')}`，"
                             f"279 世代插件叫 `{row.get('editor_279')}`，"
                             f"现代 MHWME 叫 `{row.get('modern_mhwme')}`。"
                             f"裁定：{row.get('verdict')}。"
                             f"偏移取自三方结构大小与读取顺序（可机械复核），"
                             f"是**文件内**偏移 —— 不是 DTI 的内存偏移。"),
                    "meta": {**base, "audience_level": "L5", "verified_by": x_vb,
                             "scope": key},
                    "aliases": _dedup(names + [off, f"偏移 {off}", f"{off} 是什么",
                                               extra_alias]),
                    "source_file": rel,
                }
        # 头部那处**真冲突**。单独成条且必须标 is_gap ——
        #    它长得像「已经对齐好了」的一部分，而实际上是「两个槽位在新旧实现之间对调了」，
        #    谁对源码判不了。混进上面的偏移表会让人当成已定案。
        if tw.get("header_conflict"):
            yield {
                "uid": "ref:ctc-params#xref-header-conflict",
                "kind": "reference",
                "title": "ctc 头部 0x20 与 0x2C：重力缩放与弹簧缩放的槽位归属未定案",
                "text": ("MHWI ctc 头部有一处**真冲突，不要当成已解决**："
                         + tw["header_conflict"].strip()),
                "meta": {**base, "audience_level": "L5", "problem_type": "参数配置",
                         "knowledge_kind": "未知", "confidence": "存疑",
                         "verified_by": x_vb, "is_gap": True},
                "aliases": _dedup(_backtick_ids(tw["header_conflict"])
                                  + ["poseSnapping", "springScaling", "GravityScaling",
                                     "gravityMult", "gravityScaling", "SpringScaling",
                                     "0x20", "0x2C", "重力缩放", "弹簧缩放",
                                     "头部两个槽位对调", "重力倍率填哪个"]),
                "source_file": rel,
            }

        # ── 与本文件既有行相冲突的登记。**一律未改既有行**（改既有裁定属作者权限），
        #    但登记必须可检索 —— 否则作答的 agent 只会捡到那条既有的错行（纪律 15）。
        for i, c in enumerate(xref.get("corrections_to_existing_rows") or []):
            row_txt = (c.get("row") or "").strip()
            # 标题取 `row` 里**第一段反引号**：那正是被指认的那一行的名字。
            #    按字数截会切在半个词上（`…（cur`），按 `（` 切会切进反引号里面。
            m_row = re.search(r"`([^`]+)`", row_txt)
            yield {
                "uid": f"ref:ctc-params#xref-correction-{i}",
                "kind": "reference",
                "title": (f"本文件既有行有误（登记未改）："
                          f"{m_row.group(1) if m_row else _first_line(row_txt, 40)}"),
                "text": (f"本文件自己的既有行 {row_txt} **与三方对照的新证据冲突**。"
                         f"发现：{(c.get('finding') or '').strip()}"
                         f"为什么要紧：{(c.get('why_it_matters') or '').strip()}"
                         f"处置：{(c.get('suggested_action') or '').strip()}。"
                         f"**既有行一律未改** —— 改既有裁定属作者权限，本条只登记。"
                         f"被问到这个参数时两说都要给出，并说明本库已发现既有行有误。"),
                "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念",
                         # 发现本身有源码支撑，但**裁定没落** ⇒ 整条不进 `已验证`（纪律 62）
                         "confidence": "经验", "verified_by": x_vb, "is_gap": True},
                # 被指认那一行的名字在 `row` 里写成 `isParent / FixedEnd` ——
                #    带斜杠，_backtick_ids 会把它当坐标滤掉。斜杠两侧都要能召回。
                "aliases": _dedup(([m_row.group(1)] + m_row.group(1).split("/")
                                   if m_row else [])
                                  + _backtick_ids(row_txt, c.get("finding"))
                                  + ["既有行有误", "待作者裁定", "本库更正登记"]),
                "source_file": rel,
            }

        # ── 拿真实 ctc 文件核出来的部分。字节 = 观察，不是源码推断 ⇒ 单独一档来源。
        emp = xref.get("empirical_from_real_files") or {}
        if emp:
            e_vb = emp.get("verified_by") or "游戏内实测"
            yield {
                "uid": "ref:ctc-params#xref-empirical-method",
                "kind": "reference",
                "title": "ctc 字节实测的语料与方法：MHWME 导出的文件不能用来回答「会不会变」",
                "text": ("MHWI ctc 的一批字节结论是拿**真实 ctc 文件**核出来的，不是从源码推的。"
                         f"取数方式：{emp.get('dumped_by','')}。"
                         "**两类语料不可混用**：MHWME 导出的文件里，每一个「未知」字段都"
                         "恰好等于 MHWME 自己的默认值 —— 拿它去问「这个字段会不会变」"
                         "**必然**得到「不变」，而那只是工具的默认值，不是游戏数据的性质。"
                         "「变不变」这一类问题**只能用原版（从 chunk 解出）的文件回答**；"
                         "工具导出的文件只能回答「工具会写出什么」。"),
                "meta": {**base, "audience_level": "L5", "knowledge_kind": "概念",
                         "confidence": "已验证", "verified_by": e_vb},
                "aliases": ["原版 ctc 文件", "实测语料", "MHWME 导出的文件", "默认值",
                            "会不会变", "chunk 解出", "只读脚本", "字节实测"],
                "source_file": rel,
            }
            for i, s in enumerate(emp.get("settled") or []):
                q, a = (s.get("question") or "").strip(), (s.get("answer") or "").strip()
                yield {
                    "uid": f"ref:ctc-params#xref-empirical-settled-{i}",
                    "kind": "reference",
                    "title": f"原版 ctc 文件已定案：{_first_line(q)}",
                    "text": f"问题：{q} 原版 ctc 文件给出的答案：{a} "
                            f"这一条是**字节观察**，不是源码推断 —— "
                            f"语料是从 chunk 解出的原版文件，不是工具导出的文件。",
                    "meta": {**base, "audience_level": "L4", "verified_by": e_vb,
                             "confidence": "已验证"},
                    "aliases": _dedup(_backtick_ids(q, a) + _ascii_names(q, a)
                                      + [_first_line(q, 200), "原版文件", "实测"]),
                    "source_file": rel,
                }
            for i, s in enumerate(emp.get("still_open") or []):
                q = (s.get("question") or "").strip()
                yield {
                    "uid": f"ref:ctc-params#xref-empirical-open-{i}",
                    "kind": "reference",
                    "title": f"原版文件也判不了（{s.get('status')}）：{_first_line(q)}",
                    "text": (f"问题：{q} 状态：**{s.get('status')}**。"
                             + ((s.get("priority_ruling") or "").strip()
                                if s.get("priority_ruling") else "")
                             + (s.get("detail") or "").strip()
                             + "被问到这一处时要如实说「判不了」，"
                               "并说清它为什么判不了 —— 不要用另一处的结论去顶。"),
                    "meta": {**base, "audience_level": "L5", "knowledge_kind": "未知",
                             "confidence": "存疑", "verified_by": e_vb, "is_gap": True},
                    "aliases": _dedup(_backtick_ids(q, s.get("detail"))
                                      + _ascii_names(q, s.get("detail"))
                                      + [_first_line(q, 200), str(s.get("status") or ""),
                                         "只能实测", "文件判不了"]),
                    "source_file": rel,
                }
            for i, f2 in enumerate(emp.get("falsifies") or []):
                claim = (f2.get("claim") or "").strip()
                yield {
                    "uid": f"ref:ctc-params#xref-empirical-falsified-{i}",
                    "kind": "reference",
                    "title": f"被原版数据否证的读法：{_first_line(claim)}",
                    "text": (f"有一种旧读法：{claim} **裁定：{f2.get('verdict')}**。"
                             f"证据：{(f2.get('evidence') or '').strip()}"
                             f"被问到这个旧名时要直接说它不成立，并给出否证的理由。"),
                    "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念",
                             "confidence": "已验证", "verified_by": e_vb,
                             # 这一条讲的是**已被否证的旧读法** ⇒ 世代标 legacy_279
                             "toolchain_era": "legacy_279"},
                    "aliases": _dedup(_backtick_ids(claim, f2.get("evidence"))
                                      + _ascii_names(claim, f2.get("evidence"))
                                      + ["X Inertia", "Y Inertia", "Z Inertia",
                                         "xyzInertia", "惯性", "旧模板读法不成立"]),
                    "source_file": rel,
                }
            ext = emp.get("external_source") or {}
            if ext:
                yield {
                    "uid": "ref:ctc-params#xref-empirical-external-issue",
                    "kind": "reference",
                    "title": "外部来源：有人主张 ctc 那个字节该叫 IsFixed、且可以有多个固定节点",
                    "text": (f"一条**外部来源**（{ext.get('ref','')}）："
                             f"{(ext.get('claim') or '').strip()}"
                             f"权威度：{(ext.get('authority_note') or '').strip()}"
                             f"与本库既有证据怎么对得上：{(ext.get('how_it_fits') or '').strip()}"
                             f"仍未证的部分：{(ext.get('unverified') or '').strip()}"),
                    "meta": {**base, "audience_level": "L5", "knowledge_kind": "概念",
                             # 提出者不是工具作者，抓取时也没有仓库所有者的回复
                             #    ⇒ **不因为它发在工具仓库里就升档**（纪律 43）
                             "confidence": "存疑",
                             "verified_by": ext.get("verified_by") or "道听途说",
                             "is_gap": True},
                    "aliases": _dedup(_backtick_ids(ext.get("claim"), ext.get("how_it_fits"))
                                      + ["IsFixed", "IsParent", "FixedEnd", "issue #5",
                                         "多个固定节点", "两端固定", "悬链效果",
                                         "链节固定端"]),
                    "source_file": rel,
                }


def docs_from_texture_slots(data: dict, rel: str):
    """每个贴图槽位一个单元。

    这张表是从 `s5-mrl3-texture-slot-albedo` **迁出来的**（F124 / F128）：
    它原本住在原子层，8 行槽位挤在一篇里，**每一行都不可独立检索** ——
    `q038`（发光强度）的答案埋在表底下的一条 bullet 里，四个检索臂全都吃力。

    逐槽位建单元是对的：用户真的会问「XM 是干什么的」「NM 用不到设成什么」，
    每个槽位就是一个可独立回答的问题。
    但**通道级**事实不在这里 —— 它们各有专门原子，本表只给指针，不重复。
    """
    scope = "、".join(data.get("applies_to_master_materials") or [])
    base = {
        "engine": [data.get("engine", "MT_Framework")],
        "format": data.get("format") or ["mrl3"],
        "stage": "S5_material", "knowledge_kind": "参数",
        "confidence": "经验", "verified_by": "游戏内实测",
        "status": "current", "game": data.get("game") or ["MHWI"],
    }
    for s in data.get("slots") or []:
        abbr = s.get("abbr") or []
        bits = [f"{s['name']} 是 MHWI mrl3 的贴图槽位"]
        if abbr:
            bits.append(f"简称 {' / '.join(abbr)}")
        bits.append(f"作用：{s['purpose']}")
        if s.get("recommended_export"):
            bits.append(f"推荐导出格式 {s['recommended_export']}")
        if s.get("null_default"):
            bits.append(f"用不到时设为缺省空贴图 {s['null_default']}"
                        f"（默认前缀 Assets\\default_tex\\）")
        bits.append("在插件 usedTextureSet 里（Blender 能预览）"
                    if s.get("in_used_texture_set")
                    else "不在插件 usedTextureSet 里（Blender 预览不到），"
                         "但确实存在于 mrl3 中")
        if s.get("channels_atom"):
            bits.append(f"逐通道含义见 {s['channels_atom']}")
        if s.get("note"):
            bits.append(s["note"])
        bits.append(f"本条适用于 {scope} 这类常用材质；"
                    f"槽位数量与种类**因主材质而异**（武器 Uber_Mt 有 13 个）")
        yield {
            "uid": f"ref:texture-slots#{s['name']}",
            "kind": "reference",
            "title": f"mrl3 贴图槽位 {s['name']}"
                     + (f"（{'/'.join(abbr)}）" if abbr else ""),
            "text": "。".join(bits) + "。",
            "meta": {**base, "audience_level": "L3",
                     "in_used_texture_set": bool(s.get("in_used_texture_set"))},
            "aliases": [s["name"], *abbr] + ([s["null_default"]] if s.get("null_default") else []),
            "source_file": rel,
        }
    for c in data.get("derived_constraints") or []:
        yield {
            "uid": f"ref:texture-slots#constraint-{c['key']}",
            "kind": "reference",
            "title": f"贴图槽位约束：{c['key']}",
            "text": c["text"].strip(),
            "meta": {**base, "audience_level": "L4", "confidence": "已验证",
                     "verified_by": "插件源码"},
            "aliases": [c["key"]],
            "source_file": rel,
        }

    # F180 起这里多了一条**通则**（作者答复 D1.2），M6-C 又在同一处发现了冲突。
    #   此前它整段没被消费，只靠兜底补漏进索引 —— 标题是自动生成的，
    #   而「法线到底存什么格式」是个高频问法，必须有个像样的标题命中。
    efr = data.get("export_format_rule") or {}
    if efr:
        yield {
            "uid": "ref:texture-slots#export-format-rule",
            "kind": "reference",
            "title": "MHWI 贴图导出格式的通则：色彩用 BC7S，非色彩用 BC7L",
            "text": " ".join(filter(None, [efr.get("rule"), efr.get("why_it_matters"),
                                           efr.get("cross_check")])),
            "meta": {**base, "audience_level": "L2", "confidence": "已验证",
                     "verified_by": "本项目作者", "format": ["mrl3", "tex", "dds"]},
            "aliases": ["导出格式", "BC7S", "BC7L", "贴图存什么格式",
                        "压缩格式选哪个", "DXT1L", "推荐导出格式"],
            "source_file": rel,
        }
        conflict = efr.get("conflict_normalmap_bc5_vs_bc7l")
        if conflict:
            # 冲突单独成条：它必须能被「法线用 BC5 还是 BC7」这种问法直接命中，
            #    而不是埋在通则那一条的正文里 —— 埋进去就等于没登记。
            yield {
                "uid": "ref:texture-slots#conflict-normalmap-format",
                "kind": "reference",
                "title": "未裁决：MHWI 法线贴图到底存 BC5 还是 BC7L（两种说法都要给）",
                "text": conflict,
                "meta": {**base, "audience_level": "L3", "confidence": "存疑",
                         "verified_by": "插件源码", "is_gap": True,
                         "problem_type": "兼容性", "severity": "显示异常",
                         "format": ["mrl3", "tex", "dds"]},
                "aliases": ["法线用 BC5 还是 BC7", "BC5 Linear", "法线存什么格式",
                            "法线格式冲突", "蓝通道", "蓄力发光", "NM 格式"],
                "source_file": rel,
            }


def docs_from_master_materials(data: dict, rel: str):
    """每个主材质一个单元 + 全库统计推出的判据。

    这里逐条建单元是**对的**（与骨骼表相反）：用户真的会问
    「PL_Hair_Mt 支不支持 CMM」「哪个材质能发光」，
    每个主材质就是一个可独立回答的问题。
    """
    base = {
        "engine": ["MT_Framework"], "format": ["mrl3"], "stage": "S5_material",
        "knowledge_kind": "参数", "confidence": "已验证",
        "verified_by": "插件源码", "status": "current", "game": ["MHWI"],
    }
    for m in data.get("materials") or []:
        cap = []
        cap.append(f"CMM 颜色遮罩{'支持' if m['has_cmm'] else '**不支持**'}")
        cap.append(f"毛发贴图 FM{'支持' if m['has_fur'] else '不支持'}")
        cap.append(f"自发光 Emissive{'支持' if m['has_emissive'] else '不支持'}")
        cap.append(f"环境球 CubeMap{'支持' if m['has_cubemap'] else '不支持'}")
        yield {
            "uid": f"ref:master-materials#{m['name']}",
            "kind": "reference",
            "title": f"主材质 {m['name']}（{m['cn']}）的能力",
            "text": f"{m['name']} 是 MHWI 的主材质类型（Master Material Type），"
                    f"中文可理解为{m['cn']}，hash {m['hash']}。"
                    f"贴图槽：{'、'.join(m['textures'])}。"
                    f"参数在 {m['cbuffer']} 里，共 {m['field_count']} 个字段。"
                    f"能力：{'；'.join(cap)}。"
                    f"值得注意的参数：{'、'.join(m.get('notable_params') or []) or '（无）'}。"
                    f"查这张表要用主材质类型，不是 mrl3 里写的材质实例名"
                    f"（如 Ch_Pl_Standard_Mt__12）——后者由 mmtrHash 指向前者，"
                    f"MHWME 材质面板的 Master Material Type 一行直接显示。",
            "meta": {**base, "audience_level": "L4",
                     "has_cmm": m["has_cmm"], "has_fur": m["has_fur"]},
            "aliases": [m["name"], m["cn"], m["cbuffer"], m["hash"]],
            "source_file": rel,
        }
    for c in data.get("derived_constraints") or []:
        yield {
            "uid": f"ref:master-materials#constraint-{c['key']}",
            "kind": "reference",
            "title": f"主材质判据：{c['key']}",
            "text": c["text"],
            "meta": {**base, "audience_level": "L5", "knowledge_kind": "概念"},
            "aliases": [c["key"], "bUseCMM", "fShininess", "主材质能力"],
            "source_file": rel,
        }


def docs_from_ctc_ccl_layout(data: dict, rel: str):
    """ctc/ccl 字节布局。

    粒度取舍：逐字段建单元会产出约 50 个「off:44 填充」这样的噪声。
    按「可独立回答的问题」切：
      · 每个结构一个单元（用户问「chain 结构是什么」）
      · 每个**带 old_note 的字段**一个单元 —— 这些正是「旧笔记第 N 字节是什么」
        这类查询的落点，是本表存在的主要理由
      · 旧笔记的错误各一个单元（用户会拿旧 010 模板来问）
    """
    base = {
        "engine": ["MT_Framework"], "stage": "S4_physics", "knowledge_kind": "概念",
        "confidence": "已验证", "verified_by": "插件源码", "status": "current",
        "game": ["MHWI"],
    }
    for fmt in ("ctc", "ccl"):
        spec = data.get(fmt) or {}
        sizes = spec.get("sizes") or {}
        yield {
            "uid": f"ref:ctc-layout#{fmt}-overview",
            "kind": "reference",
            "title": f"{fmt} 文件的整体字节布局",
            "text": f"{fmt} 文件 magic {spec.get('magic')}，版本 {spec.get('version')}。"
                    f"各段长度：{'、'.join(f'{k} {v} 字节' for k, v in sizes.items())}。"
                    f"{spec.get('layout_note', '') or ''} "
                    f"日常做 mod 不需要这些偏移——MHWME 里全是具名字段；"
                    f"它们用于读懂旧 010 模板与旧教程里的十六进制描述。",
            "meta": {**base, "format": [fmt], "audience_level": "L5"},
            "aliases": [fmt, f"{fmt} 结构", f"{fmt} 字节", "010 模板", "十六进制"],
            "source_file": rel,
        }
        for struct_name, fields in spec.items():
            if not isinstance(fields, list):
                continue
            named = [f for f in fields if f.get("type") != "skip"]
            yield {
                "uid": f"ref:ctc-layout#{fmt}-{struct_name}",
                "kind": "reference",
                "title": f"{fmt} 的 {struct_name} 结构字段表",
                "text": f"{fmt} 的 {struct_name} 段共 {len(named)} 个具名字段："
                        + "；".join(
                            f"偏移 {f['offset']} 是 {f['name']}（{f['type']}）"
                            + (f"，默认 {f['default']}" if f.get("default") is not None else "")
                            + ("，语义未知" if f.get("unknown") else "")
                            for f in named) + "。",
                "meta": {**base, "format": [fmt], "audience_level": "L5"},
                "aliases": [f"{fmt} {struct_name}"] + [f["name"] for f in named][:8],
                "source_file": rel,
            }
            for f in named:
                if not f.get("old_note"):
                    continue
                bits = f.get("bits")
                bit_text = ("该字节按位定义：" + "；".join(
                    f"bit{i}（0x{1 << i:02X}）= {b}" for i, b in enumerate(bits)) + "。") if bits else ""
                yield {
                    "uid": f"ref:ctc-layout#{fmt}-{struct_name}-{f['name']}",
                    "kind": "reference",
                    "title": f"{fmt} {struct_name} 偏移 {f['offset']}：{f['name']}",
                    "text": f"{fmt} 的 {struct_name} 段里，偏移 {f['offset']}（{f['size']} 字节，"
                            f"{f['type']}）是 {f['name']}"
                            + (f"，默认值 {f['default']}" if f.get("default") is not None else "")
                            + f"。{bit_text}与旧十六进制笔记的对应：{f['old_note']}。",
                    "meta": {**base, "format": [fmt], "audience_level": "L5"},
                    "aliases": [f["name"], f"第 {f['offset']} 字节", f"偏移 {f['offset']}"]
                               + (bits or []),
                    "source_file": rel,
                }
    for c in data.get("old_note_corrections") or []:
        yield {
            "uid": f"ref:ctc-layout#correction-{c['item'][:12]}",
            "kind": "reference",
            "title": f"旧十六进制笔记的错误：{c['item']}",
            "text": f"关于「{c['item']}」，旧笔记说是 {c['old']}，"
                    f"**实际是 {c['actual']}**。{c['note']}",
            "meta": {**base, "format": ["ctc"], "audience_level": "L5"},
            "aliases": [c["item"], str(c["old"]), str(c["actual"]), "旧模板", "读错位"],
            "source_file": rel,
        }

    # M3：与其它独立来源的交叉确认（cross_confirmations）
    for cc in data.get("cross_confirmations") or []:
        yield {
            "uid": f"ref:ctc-layout#confirm-{cc['key']}",
            "kind": "reference",
            "title": f"ctc 布局的交叉确认：{cc['key']}",
            "text": cc["text"].strip(),
            "meta": {"engine": ["MT_Framework"], "format": ["ctc", "ccl"],
                     "stage": "S4_physics", "knowledge_kind": "概念",
                     "audience_level": "L5", "confidence": "已验证",
                     "verified_by": "插件源码", "status": "current", "game": ["MHWI"]},
            "aliases": [cc["key"], "112 字节", "80 字节", "constInt", "28,0,1000"],
            "source_file": rel,
        }
    unk = data.get("unknown_fields") or []
    yield {
        "uid": "ref:ctc-layout#unknown",
        "kind": "reference",
        "title": "ctc / ccl 里仍然未知的字段",
        "text": "；".join(f"{u['where']} 段的 " + "、".join(u["names"]) for u in unk)
                + "。" + (data.get("unknown_note") or ""),
        "meta": {**base, "format": ["ctc", "ccl"], "audience_level": "L5", "is_gap": True},
        "aliases": [n for u in unk for n in u["names"]],
        "source_file": rel,
    }


def docs_from_weapon_types(data: dict, rel: str):
    """每个武器类型一个单元 + 推论。

    逐条建单元是对的：用户会问「太刀的目录是哪个」「盾斧要改几个文件」。
    """
    base = {
        "engine": ["MT_Framework"], "format": ["mod3"], "stage": "S7_package",
        "knowledge_kind": "参数", "confidence": "已验证",
        # F155：本项目作者**不是** MHWME 作者（那是诸葛不太亮），
        #    所以他的校对答复是「领域作者判断」，不是设计意图级的「工具作者」。
        "verified_by": "领域作者判断", "status": "current", "game": ["MHWI"],
    }
    for t in data.get("types") or []:
        dirs = t["dirs"]
        multi = (f"由 {len(dirs)} 个模型组合：{t['parts']}。**替换时要一并处理，"
                 f"漏换会表现为「换了 mod 但另一部分还是原来的」**。") if len(dirs) > 1 else ""
        yield {
            "uid": f"ref:weapon-types#{dirs[0]}",
            "kind": "reference",
            "title": f"{t['cn']}（武器编号 {t['num']}）的目录缩写：{' + '.join(dirs)}",
            "text": f"{t['cn']}"
                    + (f"（也叫{'、'.join(t['alias'])}）" if t.get("alias") else "")
                    + f"，游戏内武器种类编号 {t['num']}，"
                    f"nativePC/wp 下的目录缩写是 {'、'.join(dirs)}。{multi}",
            "meta": {**base, "audience_level": "L2"},
            "aliases": dirs + [t["cn"]] + (t.get("alias") or []) + [t["num"]],
            "source_file": rel,
        }
    for c in data.get("derived_constraints") or []:
        yield {
            "uid": f"ref:weapon-types#constraint-{c['key']}",
            "kind": "reference",
            "title": f"武器目录推论：{c['key']}",
            "text": c["text"],
            "meta": {**base, "audience_level": "L2", "knowledge_kind": "概念"},
            "aliases": [c["key"], "多模型武器", "漏换文件", "sld", "盾"],
            "source_file": rel,
        }
    for c in data.get("corrections") or []:
        yield {
            "uid": f"ref:weapon-types#correction-{str(c['was'])[:14]}",
            "kind": "reference",
            "title": "武器目录：本项目此前记录的更正",
            "text": f"此前记的是「{c['was']}」，**实际是「{c['now']}」**。{c.get('note', '')}",
            "meta": {**base, "audience_level": "L3", "knowledge_kind": "概念"},
            "aliases": ["swo", "ham", "太刀", "刀鞘", "猜错"],
            "source_file": rel,
        }


def docs_from_mesh_properties(data: dict, rel: str):
    """mod3 网格属性：旧插件属性名 → MHWME 字段名 + 两个枚举 + weightDynamics 取值对照。

    最值钱的是 `legacy_property_map` 的 `still_a_custom_property: false` 那些 ——
    用户按旧教程去自定义属性面板里找 `lod` / `visibleCondition`，**找不到**，
    而这不是他操作错了。必须能答「它已经不是属性了，现在在这里」。
    """
    base = {
        "engine": [data.get("engine", "MT_Framework")],
        "format": data.get("format") or ["mod3"],
        "stage": "S6_export", "knowledge_kind": "参数",
        "confidence": "已验证", "verified_by": "插件源码",
        "status": "current", "game": data.get("game") or ["MHWI"],
    }

    for m in data.get("legacy_property_map") or []:
        gone = m.get("still_a_custom_property") is False
        head = (f"旧插件的网格自定义属性「{m['legacy']}」，现在对应 `{m['current']}`。"
                + ("**它在 MHW Model Editor 里已经不是自定义属性了** —— "
                   "按旧教程去自定义属性面板里找是找不到的，这不是你操作错了。"
                   if gone else
                   f"现行自定义属性名是 `{m.get('custom_property_name')}`，"
                   f"默认值 {m.get('default')}。"))
        yield {
            "uid": f"ref:mesh-props#legacy-{m['legacy']}",
            "kind": "reference",
            "title": f"mod3 网格属性：{m['legacy']} → {m['current']}",
            "text": f"{head}{m.get('note', '')}",
            "meta": {**base, "audience_level": "L3", "verified_by": "领域作者判断"},
            "aliases": _dedup([m["legacy"], m["current"], m.get("custom_property_name")]
                              + [p.strip() for p in str(m["current"]).split("/")]),
            "source_file": rel,
        }

    for p in data.get("current_custom_properties") or []:
        yield {
            "uid": f"ref:mesh-props#{p['name']}",
            "kind": "reference",
            "title": f"mod3 网格自定义属性 {p['name']}（默认 {p['default']}）",
            "text": f"MHW Model Editor 导入 mod3 时会给每个网格写入自定义属性 "
                    f"`{p['name']}`，类型 {p['type']}，默认值 {p['default']}。"
                    f"{p.get('note', '')}"
                    f"MHWME **只暴露四个**网格自定义属性 —— 旧教程列的其余项都不在其中。"
                    f"要保留原网格行为，最省事的做法是从原模型的对应网格继承这四个属性。",
            "meta": {**base, "audience_level": "L4"},
            "aliases": _dedup([p["name"], p["name"].replace("Mod3_Mesh_", ""), str(p["default"])]),
            "source_file": rel,
        }

    for ekey, e in (data.get("enums") or {}).items():
        for v in e.get("values") or []:
            yield {
                "uid": f"ref:mesh-props#{ekey}-{v['value']}",
                "kind": "reference",
                "title": f"mod3 {e['cn']} {v['value']} = {v['name']}",
                "text": f"MHWI mod3 的{e['cn']}（{ekey}）取值 {v['value']} 是 "
                        f"`{v['name']}`：{v['cn']}。该枚举共 {e['count']} 项。"
                        + (f"位定义：{e['bit_decoding']}。" if e.get("bit_decoding") else "")
                        + f"{e.get('caveat', '')}{e.get('conflict', '')}",
                "meta": {**base, "audience_level": "L4",
                         "verified_by": "领域作者判断"},
                "aliases": _dedup([v["name"], v["cn"], f"{ekey} {v['value']}", str(v["value"])]),
                "source_file": rel,
            }

    # weightDynamics 逐值：用户是拿着一个**具体数字**来问的（「unkn2 填 41 还是 65」）
    wd = data.get("weight_dynamics_values") or {}
    for r in wd.get("rows") or []:
        yield {
            "uid": f"ref:mesh-props#weightdynamics-{r['value']}",
            "kind": "reference",
            "title": f"mod3 weightDynamics = {r['value']}（意味着每顶点 {r['implies_max_weights']} 个权重）",
            "text": f"MHWI mod3 的 `weightDynamics`（旧名 `unkn2`）取值 {r['value']}："
                    f"按公式 `{wd.get('formula')}` 反推是 **{r['implies_max_weights']} 个权重**"
                    f"（{r['from_formula']}），而读取端会把它读成 **{r['reads_back_as']}** "
                    f"（`{wd.get('reader')}`）。出处：{r['cited_by']}。结论：{r['verdict']}。"
                    f"现行流程不需要手填 —— MHWME 导出时按网格实际权重数自动算。",
            "meta": {**base, "audience_level": "L4", "stage": "S3_vertexgroup"},
            "aliases": _dedup([f"weightDynamics {r['value']}", f"unkn2 {r['value']}",
                               str(r["value"]), "模型炸开", "模型炸裂"]),
            "source_file": rel,
        }
    if wd.get("conclusion"):
        yield {
            "uid": "ref:mesh-props#weightdynamics-conclusion",
            "kind": "reference",
            "title": "mod3 weightDynamics：两篇教程给的 8wt 取值不同，公式解释了原因",
            "text": wd["conclusion"] + f" 公式：{wd.get('formula')}；读取：{wd.get('reader')}。",
            "meta": {**base, "audience_level": "L4", "stage": "S3_vertexgroup",
                     "knowledge_kind": "概念"},
            "aliases": ["unkn2 填多少", "8wt unkn2", "41 还是 65", "65 还是 129",
                        "weightDynamics 冲突", "模型炸开 权重"],
            "source_file": rel,
        }

    for c in data.get("derived_constraints") or []:
        yield {
            "uid": f"ref:mesh-props#constraint-{c['key']}",
            "kind": "reference",
            "title": f"mod3 网格属性推论：{c['key']}",
            "text": c["text"],
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念"},
            "aliases": [c["key"], "找不到这个属性", "属性面板里没有"],
            "source_file": rel,
        }


def _prose_note_keys(data: dict):
    """把参考表里所有「散文式说明」摘出来：(路径, key, 正文)。

    覆盖顶层与向下一层。这是 F151 的根治手段 ——
    原先散文能不能进索引，取决于**每个构建器有没有单独想起它**，
    于是 5 张表里共 ~800 字散文一直没进过索引，而守卫全绿。
    """
    if not isinstance(data, dict):
        return
    for k, v in data.items():
        if k in _META_KEYS:
            continue
        if isinstance(v, str) and len(v.strip()) >= 15:
            yield (k, k, v)
        elif isinstance(v, dict):
            for k2, v2 in v.items():
                if k2 in _META_KEYS:
                    continue
                if isinstance(v2, str) and len(v2.strip()) >= 15:
                    yield (f"{k}.{k2}", k2, v2)


def docs_from_prose_notes(data: dict, rel: str):
    """通用兜底：任何参考表里的散文说明都进索引，不依赖各构建器记得处理。

    F151：**把「散文能否进索引」从"构建器的自觉"改成"结构上的必然"。**
    比逐个修 8 处漏洞更值 —— 以后新写的 `*_note` 自动被收进来。

    与专用构建器可能产生轻微重复（某些构建器确实拼了 note 进正文）。
    重复的代价是同一事实占两个单元；漏掉的代价是完全不可检索。
    **这个取舍是明确的：宁重复不遗漏。**
    """
    stem = rel.rsplit("/", 1)[-1].replace(".yaml", "")
    for path, key, text in _prose_note_keys(data):
        yield {
            "uid": f"ref:{stem}#note-{path}",
            "kind": "reference",
            "title": f"{stem} 说明：{path}",
            "text": text.strip(),
            "meta": {
                "engine": [data["engine"]] if isinstance(data.get("engine"), str) else (data.get("engine") or []),
                "format": data.get("format") or [],
                "game": data.get("game") or [],
                "knowledge_kind": "概念",
                "confidence": "已验证",
                "verified_by": data.get("verified_by") or "插件源码",
                "status": "current",
                "audience_level": "L4",
            },
            "aliases": [key, path],
            "source_file": rel,
        }


def docs_from_material_effects(data: dict, rel: str):
    """mrl3 特殊材质效果配方：一个效果一个单元 + 透明系数逐位 + 推论。

    逐效果建单元的理由：用户是拿着**想要的效果**来问的
    （「怎么做描边」「黑丝怎么做」「怎么让它发光流动」），
    而 mrl3-texture-slots 回答的是「这个槽位干什么用」—— 方向相反，两张表都要。
    """
    base = {
        "engine": [data.get("engine", "MT_Framework")],
        "format": data.get("format") or ["mrl3"],
        "stage": "S5_material", "knowledge_kind": "参数",
        "confidence": "经验", "verified_by": "领域作者判断",
        "status": "current", "game": data.get("game") or ["MHWI"],
    }

    for e in data.get("effects") or []:
        parts = [f"**{e['cn']}**（`{e['key']}`）的做法：{e.get('how', '')}。"]
        for k, label in (("master_material", "主材质"), ("material_setup", "材质设置"),
                         ("mesh_steps", "网格步骤"), ("params_text", ""),
                         ("channel_semantics", "通道语义"), ("quick_recipe", "简易配方"),
                         ("shortcut", "捷径"), ("mechanism", "机制"),
                         ("better_way", "更省事的做法"), ("troubleshoot", "排错"),
                         ("recommended_recipe", "推荐配方"), ("why_imperfect", "为什么不完美"),
                         ("also_needs", "还需要"), ("example", "游戏内例子"),
                         ("note", ""), ("cost", "代价"), ("caveat", "注意"),
                         ("caveats", "注意"), ("known_defects", "已知缺陷"),
                         ("furmap_warning", "槽位歧义")):
            v = e.get(k)
            if v:
                parts.append((f"{label}：" if label else "") + str(v).strip())
        for r in e.get("recipes") or []:
            parts.append(f"配方「{r['name']}」：表面系数 {r.get('surface_coef')}、"
                         f"透明系数 {r.get('transparency_coef')}。{r.get('note', '')}")
        for pm in e.get("params") or []:
            parts.append(f"参数 `{pm['name']}` = {pm['cn']}。")
        yield {
            "uid": f"ref:material-effects#{e['key']}",
            "kind": "reference",
            "title": f"mrl3 特殊材质效果：{e['cn']}",
            "text": " ".join(parts),
            "meta": {**base, "audience_level": "L4", "problem_type": "参数配置"},
            "aliases": _dedup([e["cn"], e["key"], f"怎么做{e['cn']}", f"{e['cn']}怎么做",
                               e.get("master_material")]
                              + [pm["name"] for pm in (e.get("params") or [])]),
            "source_file": rel,
        }

    tc = data.get("transparency_coef_fields") or {}
    for fld in tc.get("fields") or []:
        yield {
            "uid": f"ref:material-effects#transparency-coef-{fld['index']}",
            "kind": "reference",
            "title": f"mrl3 透明系数第 {fld['index']} 个数值 = {fld['cn']}",
            "text": f"MHWI mrl3 的**透明系数**（transparency coef）第 {fld['index']} 个数值："
                    f"{fld['cn']}。{str(fld.get('detail', '')).strip()} "
                    f"{str(tc.get('note', '')).strip()}",
            "meta": {**base, "audience_level": "L5", "problem_type": "参数配置",
                     "knowledge_kind": "参数"},
            "aliases": _dedup(["透明系数", f"透明系数第{fld['index']}个", fld["cn"],
                               "半透明参数", "112", "128", "192", "64"]),
            "source_file": rel,
        }

    # 手搓 RMT/EM/NM：逐材料建单元 —— 用户问的是「金属的 RMT 怎么画」
    ht = data.get("handmade_textures") or {}
    for r in ht.get("material_recipes") or []:
        yield {
            "uid": f"ref:material-effects#rmt-{r['material']}",
            "kind": "reference",
            "title": f"手搓 RMT：{r['material']} 怎么画（特征色 {r.get('signature_color', '')}）",
            "text": f"手工制作 RMT 贴图时，**{r['material']}** 的做法：{str(r['how']).strip()} "
                    f"**做完的目视自检：这部分在色彩通道上应该看起来是"
                    f"{r.get('signature_color', '（未记录）')}。**"
                    + (f" {r['tweak']}。" if r.get("tweak") else "")
                    + (f" {r['levels_tip']}。" if r.get("levels_tip") else "")
                    + f" 手搓贴图只是从 BML 提取特征，"
                      f"「只能在很有限的程度上改善表现」—— 原模型自带 RMT 时不要手搓。",
            "meta": {**base, "audience_level": "L3", "format": ["tex", "mrl3"],
                     "problem_type": "操作步骤", "knowledge_kind": "操作"},
            "aliases": _dedup([r["material"], f"{r['material']} RMT", f"{r['material']}怎么画",
                               "RMT 怎么做", "手搓RMT", "特征色", "粗糙度", "金属度"]),
            "source_file": rel,
        }
    for key, title in (("worth_it", "哪些贴图值得手搓"), ("priority", "手搓的优先级"),
                       ("nm_note", "用 PS 生成法线贴图的两个警告"),
                       ("rmt_channel_usage", "手搓 RMT 时 B 通道与 Alpha 通道怎么处理"),
                       ("em_already_taken", "EM 已被三渲二占用时，怎么再做局部自发光")):
        v = ht.get(key)
        if not v:
            continue
        if isinstance(v, list):
            body = "；".join(f"{x['tex']}：{x['verdict']}" for x in v)
        elif isinstance(v, dict):
            body = " ".join(f"{kk}：{str(vv).strip()}" for kk, vv in v.items())
        else:
            body = str(v).strip()
        yield {
            "uid": f"ref:material-effects#handmade-{key}",
            "kind": "reference",
            "title": f"手搓贴图：{title}",
            "text": body,
            "meta": {**base, "audience_level": "L3", "format": ["tex", "mrl3"],
                     "knowledge_kind": "概念"},
            "aliases": _dedup([title, key, "手搓贴图", "自己做贴图", "NM", "EM", "RMT",
                               "要不要自己做贴图"]),
            "source_file": rel,
        }
    for ef in ht.get("export_formats") or []:
        yield {
            "uid": f"ref:material-effects#export-{ef['format']}-{ef['tex'][:6]}",
            "kind": "reference",
            "title": f"手搓贴图的导出格式：{ef['tex']} → {ef['format']}",
            "text": f"手工制作的 **{ef['tex']}** 贴图，用插件导出时格式选 **{ef['format']}**。",
            "meta": {**base, "audience_level": "L3", "format": ["tex"],
                     "knowledge_kind": "参数"},
            "aliases": _dedup([ef["format"], f"{ef['tex']} 导出格式", "BC7L", "BC7S",
                               "导出格式选哪个", "dds 格式"]),
            "source_file": rel,
        }

    for c in data.get("derived_constraints") or []:
        yield {
            "uid": f"ref:material-effects#constraint-{c['key']}",
            "kind": "reference",
            "title": f"mrl3 材质效果推论：{c['key']}",
            "text": c["text"],
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念"},
            "aliases": [c["key"], "效果互斥", "能不能同时用", "自发光", "pbr", "npr"],
            "source_file": rel,
        }


def docs_from_file_types(data: dict, rel: str):
    """MHWI 文件后缀 → 作用。一个后缀一个单元。

    建这张表的直接动因：`evhl` / `evbd` / `evam` / `epv3` 此前**完全没进过库**，
    用户拿一个不认识的后缀来问时只能答不知道。
    """
    base = {
        "engine": [data.get("engine", "MT_Framework")],
        "stage": "S_extract", "knowledge_kind": "概念",
        "confidence": "经验", "verified_by": "领域作者判断",
        "status": "current", "game": data.get("game") or ["MHWI"],
    }
    tier_cn = {t["key"]: t["cn"] for t in (data.get("tiers") or [])}

    for ft in data.get("file_types") or []:
        bits = [f"`.{ft['ext']}` 是 MHWI 人物外观里的**{ft['cn']}**"
                f"（{tier_cn.get(ft.get('tier'), '')}）。"]
        for k, label in (("part", "所属部位"), ("desc", ""), ("why_it_matters", "为什么要紧"),
                         ("shortcut", "省事做法"), ("scope_rule", "作用范围"),
                         ("advice", "建议"), ("legacy_advice", "已过时的旧建议"),
                         ("editor_note", "编辑器选择")):
            v = ft.get(k)
            if v:
                bits.append((f"{label}：" if label else "") + str(v).strip())
        if ft.get("editors"):
            bits.append(f"可用编辑器：{'、'.join(ft['editors'])}。")
        yield {
            "uid": f"ref:file-types#{ft['ext']}",
            "kind": "reference",
            "title": f"MHWI 文件类型 .{ft['ext']}（{ft['cn']}）",
            "text": " ".join(bits),
            "meta": {**base, "format": [ft["ext"]], "audience_level": "L2",
                     "problem_type": "原理概念"},
            "aliases": _dedup([ft["ext"], f".{ft['ext']}", ft["cn"],
                               f"{ft['ext']} 是什么", f"{ft['ext']}文件"]),
            "source_file": rel,
        }

    if data.get("known_gaps"):
        yield {
            "uid": "ref:file-types#known-gaps",
            "kind": "reference",
            "title": "MHWI 文件类型里三处明确的空白",
            "text": data["known_gaps"],
            "meta": {**base, "format": ["evbd", "evam", "epv3"],
                     "audience_level": "L3", "knowledge_kind": "未知",
                     "confidence": "存疑", "is_gap": True},
            "aliases": ["evbd", "evam", "epv3", "这个文件怎么改", "特效文件怎么改"],
            "source_file": rel,
        }

    for c in data.get("derived_constraints") or []:
        yield {
            "uid": f"ref:file-types#constraint-{c['key']}",
            "kind": "reference",
            "title": f"MHWI 文件类型推论：{c['key']}",
            "text": c["text"],
            "meta": {**base, "format": ["mod3"], "audience_level": "L3"},
            "aliases": [c["key"], "头部是独立模型", "头模", "为什么不在这个文件里"],
            "source_file": rel,
        }


def docs_from_mdf2_slots(data: dict, rel: str):
    """MHWs mdf2 槽位 → 贴图类型 + Null 默认路径 + 路径规则 + 自发光参数。

    这一侧的槽位名与 MT 侧 mrl3 **只有两个重合**（EmissiveMap / FxMap）——
    而正是那两个最容易让人以为可以类推。所以每个单元都带上引擎标签。
    """
    base = {
        "engine": [data.get("engine", "RE_Engine")],
        "format": data.get("format") or ["mdf2"],
        "stage": "S5_material", "knowledge_kind": "参数",
        "confidence": "经验", "verified_by": "领域作者判断",
        "status": "current", "game": data.get("game") or ["MHWs"],
    }

    for s in data.get("slots") or []:
        nd = s.get("null_default")
        yield {
            "uid": f"ref:mdf2-slots#{s['name']}",
            "kind": "reference",
            "title": f"MHWs mdf2 槽位 {s['name']}（{s['cn']} / {s['tex_type']}）",
            "text": f"MHWs（荒野）mdf2 的材质槽位 `{s['name']}` 对应 **{s['tex_type']}** 贴图，"
                    f"作用是{s['cn']}。"
                    + (f"**没有这张贴图时填 `{nd}`。**" if nd else "**这张贴图是必须的，没有 Null 默认值。**")
                    + f"{str(s.get('note', '')).strip()}{str(s.get('channels', '')).strip()}"
                    f"**不要与 MHWI 的 mrl3 槽位互相套用** —— 两侧槽位名、"
                    f"贴图后缀体系、Null 默认值全都不同。",
            "meta": {**base, "audience_level": "L3"},
            "aliases": _dedup([s["name"], s["tex_type"], s["cn"], nd,
                               f"{s['tex_type']} 填什么", f"没有{s['tex_type']}怎么办"]),
            "source_file": rel,
        }

    for n in data.get("null_texture_constants") or []:
        yield {
            "uid": f"ref:mdf2-slots#null-{n['path'].rsplit('/', 1)[-1]}",
            "kind": "reference",
            "title": f"MHWs 缺贴图时填的 Null 常量：{n['path']}",
            "text": f"MHWs mdf2 里**没有对应贴图**时，{n['for']} 这一类槽位填 "
                    f"**`{n['path']}`**。{str(data.get('usage_shortcut', '')).strip()}",
            "meta": {**base, "audience_level": "L2", "problem_type": "参数配置"},
            "aliases": _dedup([n["path"], n["path"].rsplit("/", 1)[-1], n["for"],
                               "Null 贴图", "没有贴图填什么", "默认贴图路径"]),
            "source_file": rel,
        }

    tp = data.get("texture_path_rule") or {}
    if tp:
        yield {
            "uid": "ref:mdf2-slots#texture-path-rule",
            "kind": "reference",
            "title": "MHWs mdf2 里贴图路径怎么写（并且可以自由安排目录）",
            "text": " ".join(str(tp.get(k, "")).strip()
                             for k in ("rule", "free_placement", "streaming_warning")),
            "meta": {**base, "audience_level": "L2", "stage": "S7_package",
                     "problem_type": "操作步骤", "knowledge_kind": "操作"},
            "aliases": ["贴图路径", "路径怎么写", "natives/STM", "去掉前缀", "反斜杠",
                        "必须按原路径吗", "可以自己建文件夹吗", "streaming", "黑屏卡死",
                        "放哪里", "Art/Model"],
            "source_file": rel,
        }

    if data.get("hollow_out_recipe"):
        yield {
            "uid": "ref:mdf2-slots#hollow-out",
            "kind": "reference",
            "title": "MHWs 镂空（AlphaTest）效果的完整配方",
            "text": data["hollow_out_recipe"],
            "meta": {**base, "audience_level": "L3", "problem_type": "操作步骤",
                     "knowledge_kind": "操作"},
            "aliases": ["镂空", "透明", "AlphaTest", "BaseAlphaTestEnable",
                        "AlphaTestEnable", "ATOS", "镂空没生效", "透明没生效"],
            "source_file": rel,
        }

    for pm in data.get("emissive_params") or []:
        yield {
            "uid": f"ref:mdf2-slots#emissive-{pm['name']}",
            "kind": "reference",
            "title": f"MHWs mdf2 自发光参数 {pm['name']}（{pm['cn']}）",
            "text": f"MHWs（荒野）mdf2 的 `{pm['name']}`：{pm['cn']}。{pm['detail']}。"
                    + str(data.get("cross_engine_naming_trap", "")).strip(),
            "meta": {**base, "audience_level": "L3", "problem_type": "参数配置"},
            "aliases": _dedup([pm["name"], pm["cn"], pm["name"].replace("_", ""),
                               "呼吸灯", "流光", "自发光参数"]),
            "source_file": rel,
        }

    se = data.get("sec_emit") or {}
    if se:
        yield {
            "uid": "ref:mdf2-slots#sec-emit",
            "kind": "reference",
            "title": "MHWs 次级自发光 SecEmit：默认黑色所以默认看不见",
            "text": " ".join(f"{k}：{str(v).strip()}" for k, v in se.items()),
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念"},
            "aliases": ["SecEmit", "secemit", "次级自发光", "secemit color",
                        "第二个自发光", "两个自发光", "fSecondaryEmitColor",
                        "SecEmit 不发光", "看不到效果"],
            "source_file": rel,
        }


def _collision_verdict(a: dict, b: dict) -> str:
    """按两侧的实际比值分三支下结论，**不要用一句话套所有字段**。

    原来这里是一句无条件的「富集说明原作者只在有碰撞体时才填它」，于是
    `friction`（2%→2% 与 4%→4%，无富集）和 `coefOfElasticity`
    （MHWilds 侧 3%→1%，方向是**反的**）在索引里各躺着一个自我矛盾的单元，
    还挂着 `confidence: 已验证`。用户问「friction 需不需要碰撞体」命中的正是它。
    ⇒ 判据：模板句必须看数字，否则它就是一句和数据无关的断言。
    """
    def cls(d):
        if not isinstance(d, dict):
            return None
        lo, hi = d.get("without_collider_pct"), d.get("with_collider_pct")
        if lo is None or hi is None:
            return None
        if lo < 0.5 and hi >= 0.5:
            return "absolute"           # 无碰撞体侧几乎为零
        if hi >= max(1.5 * lo, lo + 3):
            return "enriched"
        if lo >= max(1.5 * hi, hi + 3):
            return "reversed"
        return "flat"

    ca, cb = cls(a), cls(b)
    both = {ca, cb} - {None}
    if both == {"absolute"}:
        return ("两侧都是「无碰撞体时几乎不出现」⇒ **绝对依赖**：这个字段"
                "在没有碰撞体的链上原作者根本不填。")
    if both <= {"absolute", "enriched"} and both:
        return "两侧都富集 ⇒ 原作者只在有碰撞体时才填它，这个依赖是结构事实。"
    if both == {"flat"}:
        return ("两侧都**没有**富集 ⇒ 这个字段的使用与链上有没有碰撞体**无关**，"
                "「它需要碰撞体」是从命名猜的、语料不支持。")
    if "reversed" in both:
        return ("有一侧的方向是**反的**（有碰撞体时反而更少用）⇒ 不能说它依赖碰撞体，"
                "这一格需要单独解释。")
    return "两侧结论不一致 ⇒ 这个依赖关系不是结构事实，至少有一侧是该游戏的习惯。"


def docs_from_chain_corpus_crossgame(data: dict, rel: str):
    """两份 chain 语料并排。每个字段一个单元，回答的是**唯一一个**问题：
    「这个字段的取值区间能不能从一个游戏搬到另一个游戏」。

    粒度同 `docs_from_re4_chain_vanilla`：提问者拿着一个字段名来。
    但这里**不重复**单游戏的分布（那在 re4-chain-vanilla-values.yaml 里），
    只记两侧之差与「能不能搬」——否则两张表会各自漂移出一份取值（纪律 40）。

    `dead_in_both` 与 `one_side_all_zero` 是本表最值钱的两个标记，必须进正文：
    前者是「引擎级死字段」，后者是「阴性只在那一个游戏成立」——
    把后者读成前者，就会拿 RE4 的阴性去指导 MHWilds 的 mod。
    """
    c = data.get("corpus") or {}
    r4, wl = c.get("re4") or {}, c.get("wilds") or {}
    scope = (f"两份原版语料：RE4 {r4.get('files')} 份 .chain.53（{r4.get('settings')} 套）"
             f"与 MHWilds {wl.get('files')} 份 .chain2.14（{wl.get('settings')} 套）。"
             f"两侧分布**不合并**——不同游戏不同美术方向，合起来会造出一个假的"
             f"「RE Engine 常态」。use_pct 为 0 只说明本语料里没出现，不等于引擎不支持。")
    base = {
        "engine": ["RE_Engine"], "format": ["chain"], "stage": "S4_physics",
        "knowledge_kind": "参数", "audience_level": "L5", "confidence": "已验证",
        "verified_by": "原版文件解析", "status": "current", "game": ["RE4", "MHWilds"],
    }

    def side(tag, d):
        if not isinstance(d, dict):
            return f"{tag} 侧无此字段"
        return (f"{tag} 用率 {d.get('use_pct')}%（{d.get('n')} 套），"
                f"非零值 p5/中位/p95 = {d.get('p5')} / {d.get('median')} / {d.get('p95')}")

    for field, info in (data.get("settings") or {}).items():
        if not isinstance(info, dict):
            continue
        bits = [f"`{field}` 在两份原版语料里的用法对照："
                f"{side('RE4', info.get('re4'))}；{side('MHWilds', info.get('wilds'))}。"]
        if info.get("dead_in_both"):
            bits.append("**两份语料合计都没出现过非零值** ⇒ 这是引擎级的死字段，"
                        "不是某一个游戏不用它。")
        if info.get("one_side_all_zero"):
            bits.append("**一侧全零、另一侧在用** ⇒ 「这个字段没用」这个结论"
                        "**只在那一个游戏里成立**，不能外推。")
        ratio = info.get("decade_ratio")
        if ratio is not None:
            if info.get("dimensioned"):
                bits.append(f"两侧中位数差 {ratio}×，而它是**带物理量纲**的字段"
                            f"（值是 m/s 或力，取决于角色跑多快）⇒ "
                            f"**扫描区间不能跨游戏复用**。")
            elif ratio >= 3:
                bits.append(f"两侧中位数差 {ratio}× —— 它是无量纲系数，本该两侧一致，"
                            f"所以这是「无量纲 ⇒ 可搬」的**已知例外**。")
            else:
                bits.append(f"两侧中位数只差 {ratio}× ⇒ 区间是引擎级的，可以跨游戏参照。")
        if info.get("bitfield"):
            bits.append("这是**位域**，不要读它的中位数或比值——"
                        "两侧之差反映的是默认置了哪些位，不是量级差。")
        bits.append(scope)
        yield {
            "uid": f"ref:chain-corpus-crossgame#{field}",
            "kind": "reference",
            "title": f"`{field}` 的取值区间能不能跨游戏搬（RE4 对 MHWilds）",
            "text": " ".join(bits),
            "meta": dict(base),
            "aliases": [f"{field} 跨游戏", f"{field} MHWilds", f"{field} 荒野",
                        f"{field} 区间能不能照搬"],
            "source_file": rel,
        }

    dep = data.get("collision_dependence") or {}
    for field, info in dep.items():
        if not isinstance(info, dict):
            continue
        a, b = info.get("re4") or {}, info.get("wilds") or {}
        yield {
            "uid": f"ref:chain-corpus-crossgame#collision-{field}",
            "kind": "reference",
            "title": f"`{field}` 需不需要链上有碰撞体才起作用",
            "text": (f"把同一文件里有没有**内联碰撞体**当分组，看 `{field}` 的非零率："
                     f"RE4 无碰撞体 {a.get('without_collider_pct')}% → 有碰撞体 "
                     f"{a.get('with_collider_pct')}%（{a.get('n')} 套）；"
                     f"MHWilds {b.get('without_collider_pct')}% → "
                     f"{b.get('with_collider_pct')}%（{b.get('n')} 套）。"
                     f"{_collision_verdict(a, b)}"
                     f"注意这是**用法上的依赖**，不是「引擎会忽略它」的证明。 {scope}"),
            "meta": dict(base),
            "aliases": [f"{field} 需要碰撞体吗", f"{field} 前置条件",
                        f"{field} 没有碰撞体有用吗"],
            "source_file": rel,
        }

    # 已知冲突。**这一段必须进索引**：它是「语料说 A、实测说 B」这一类,
    # 而那正是 Agent 最容易只答一半的地方（纪律 42：对冲要进叙述）。
    for field, info in (data.get("conflicts") or {}).items():
        if not isinstance(info, dict):
            continue
        cands = info.get("candidate_resolutions") or []
        yield {
            "uid": f"ref:chain-corpus-crossgame#conflict-{field}",
            "kind": "reference",
            "title": f"`{field}`：原版语料与运行时实测互相矛盾，而这条矛盾还没化解",
            "text": (f"**语料侧**：{info.get('corpus_says')}。"
                     f"**运行时侧**：{info.get('runtime_says')}。"
                     f"状态 = {info.get('status')}。"
                     f"两侧都可靠 ⇒ **不要拿一边去解释另一边**，也不要挑一边当答案。"
                     f"可能的化解（本库都未验证）："
                     + "；".join(str(x) for x in cands) + "。"
                     f"要定案得：{info.get('how_to_close')}。"
                     f"对应原子 {info.get('atom')}。 {scope}"),
            "meta": dict(base),
            "aliases": [f"{field} 填多少", f"{field} 原版填的和实测不一样",
                        f"{field} 到底该信哪个", f"{field} 矛盾"],
            "source_file": rel,
        }

    t = data.get("decade_transfer_test") or {}
    if t:
        dim, free = t.get("dimensioned") or {}, t.get("dimensionless") or {}
        yield {
            "uid": "ref:chain-corpus-crossgame#decade-transfer",
            "kind": "reference",
            "title": "chain 参数的取值区间什么时候能跨游戏搬：量纲判据",
            "text": (f"把共有字段按「值带不带物理量纲」分两组，比两个游戏的非零中位数之比："
                     f"**带量纲** {dim.get('fields')} 个字段，中位比值 "
                     f"{dim.get('median_decade_ratio')}×（最大的几个：{dim.get('largest')}）；"
                     f"**无量纲** {free.get('fields')} 个字段，中位比值 "
                     f"{free.get('median_decade_ratio')}×（{free.get('largest')}）。"
                     f"⇒ 判据：0–1 的比率、指数、枚举这类无量纲量，区间是引擎级的，"
                     f"可以照搬；速度上限、力这类带单位的量，区间取决于角色跑多快，"
                     f"是游戏级的，**照搬会把扫描区间选错十进位**，"
                     f"而扫错十进位会把有效字段读成阴性。 {scope}"),
            "meta": dict(base),
            "aliases": ["取值区间能不能照搬", "RE4 的参数能用在荒野吗",
                        "跨游戏参数", "扫描区间怎么选", "参数区间十进位"],
            "source_file": rel,
        }

    # 按资产类别。**这一段不是"又一份分布"**，它是对 reduceSelfDistanceRate 语义的
    # 独立佐证：场景物件不会自己移动，所以几乎不需要抑制自身运动引起的摆动。
    # 所以按类别建单元，而不是塞进上面的字段单元里 —— 提问者问的是
    #「做头发/做挂件/做场景物件该怎么填」。
    for cat, info in (data.get("wilds_by_category") or {}).items():
        if not isinstance(info, dict):
            continue
        fields = info.get("fields") or {}
        if not fields:
            continue
        rows = "；".join(f"`{k}` 用率 {v.get('use_pct')}%、中位 {v.get('median')}"
                        for k, v in fields.items() if isinstance(v, dict))
        yield {
            "uid": f"ref:chain-corpus-crossgame#wilds-cat-{cat.lower()}",
            "kind": "reference",
            "title": f"MHWilds 原版 {cat} 类资产的 chain 参数怎么填",
            "text": (f"MHWilds 解包里 `{cat}` 这一类的 {info.get('settings')} 套 "
                     f"Chain Settings 的实际用法：{rows}。"
                     f"分类取自解包路径（Art/Model/<类别>），不是从文件内容推的。"
                     f"这份分类的用处是**按用途取参照值**——同一个字段在角色和场景"
                     f"物件上的用法差一个数量级，混在一起求分布会把两套习惯抹平。 {scope}"),
            "meta": dict(base),
            "aliases": [f"MHWilds {cat} 参数", f"荒野 {cat} chain",
                        f"{cat} 该填多少", "按用途取参数", "场景物件的链参数"],
            "source_file": rel,
        }

    ce = data.get("clsp_entry") or {}
    if ce:
        shape = (ce.get("chainCollisionShape") or {}).get("values")
        rad = ce.get("collisionSphereRadius") or {}
        jn = ce.get("jointNameHash") or {}
        # **别拿 `{"0": n}` 去比**：yaml 里 `unkn10: {values: {0: 7236}}` 的 key 载入后是
        # int `0`，而字符串 `"0"` 永远不等于它 ⇒ 这个列表恒为空，「哪三个字段原厂
        # 从不使用」这条信息数据有、句子写了、一次都没进过索引。
        # 而且**没有守卫会响**：uid 在、行数对，只是正文少一句（纪律 40 的原型形态）。
        # 反向测试见 `pipeline/test_clsp_dead_field.py`。
        # 判定必须**与 key 的类型无关**：只把 key 规范成字符串再比。
        # 第一版修复只是把 `"0"` 换成了 int `0` —— 那是把同一个坑挪了个位置，
        # 反向测试当场咬住（`pipeline/test_clsp_dead_field.py` 的「反向一」）。
        dead = [k for k, v in ce.items()
                if isinstance(v, dict) and v.get("values")
                and {str(x) for x in v["values"]} == {"0"}]
        bits = [f"MHWilds 的 `.clsp.3`（chain2 才从 chain 里分出来的碰撞体文件）"
                f"共 {ce.get('entries')} 条 entry。"]
        if shape:
            bits.append(f"形状枚举分布 {shape}。**不要拿它对照 chain v1 的内联碰撞体**"
                        f"——v1 里主流是另一个值，而「枚举语义变了」和「美术偏好变了」"
                        f"这两种解释分不开（纪律 21）。")
        if rad:
            # 原来这里还有一句「与 RE4 内联碰撞体的半径同量级 ⇒ 尺寸是引擎级稳定的」。
            # **删掉了**：对照的另一半在两张表里都不存在（vanilla 表没有任何碰撞体
            # 半径字段），所以那是一句硬写在展开器里、改数据也不会变、谁也证伪不了的散文。
            # 要恢复这个对照，得先让 vanilla 生成器把内联碰撞体半径算进表里。
            bits.append(f"球半径 p5/中位/p95 = {rad.get('p5')} / {rad.get('median')} "
                        f"/ {rad.get('p95')}。")
        if jn.get("distinct"):
            # 降成**观察**，去掉原来的「⇒ 只挂在一套标准骨点上」——
            # 46 个 distinct 覆盖 1484 份 clsp，也可能只是语料被某一族资产主导，
            # 这个可能性没被排除。
            bits.append(f"`jointNameHash` 只有 {jn['distinct']} 个不同值"
                        f"（{ce.get('entries')} 条 entry）。这只是观察，"
                        f"**不足以推出「碰撞体只挂在一套标准骨点上」**——"
                        f"也可能是语料被某一族资产主导，该可能性未排除。")
        if dead:
            bits.append(f"全零字段：{'、'.join(dead)} —— 在本语料里从未被使用。")
        # 这个单元原来是全表**唯一没有边界声明**的一个。
        bits.append(scope)
        yield {
            "uid": "ref:chain-corpus-crossgame#clsp-entry",
            "kind": "reference",
            "title": "MHWilds `.clsp.3` 碰撞体文件里每条 entry 有什么、原厂怎么填",
            "text": " ".join(bits),
            "meta": dict(base),
            "aliases": ["clsp 是什么", "clsp 结构", "碰撞体半径填多少",
                        "chain2 的碰撞体在哪", "clsp 和 chain 的关系"],
            "source_file": rel,
        }

    fs = data.get("field_set_change") or {}
    if fs:
        yield {
            "uid": "ref:chain-corpus-crossgame#field-set",
            "kind": "reference",
            "title": "chain(v53) 到 chain2(v14) 的 Chain Settings 字段增删",
            "text": (f"两个格式的 settings 层共有 {fs.get('shared')} 个字段。"
                     f"chain2 里**删掉**的：{fs.get('removed_in_chain2')}；"
                     f"**新增**的：{fs.get('added_in_chain2')}。"
                     f"字段集取自钉版 RE-Chain-Editor 的类定义，不是从文件推的。"
                     f"删除与「原版从不使用」有相关性但不是同一件事："
                     f"`shootingElasticLimitRate` 在 RE4 语料里全零、在 chain2 里被删，"
                     f"而 `coefOfExternalForces` 两边全零却仍然保留着。"),
            "meta": dict(base),
            "aliases": ["chain 和 chain2 的字段差别", "chain2 多了什么字段",
                        "chain2 删了什么", "格式版本字段变动"],
            "source_file": rel,
        }


def docs_from_game_file_matrix(data: dict, rel: str):
    """游戏 × 部位 × 文件类型 × 扩展名版本。

    粒度判据（纪律 39 / 69）：提问者拿着**一个游戏**来（「RE4 的 mdf2 后缀是什么」
    「做荒野装备要导哪几个文件」「MHRise 的文件名怎么拼」），不是来读一张五列大表。
    所以按游戏切，另外单独给「跨游戏别搞混」和「一个 mesh 挂几个 mdf2」各一条 ——
    那两条正是**只看单个游戏时看不见**的知识。

    `reference/re-file-types.yaml` 记的是规则（后缀带游戏版本号），本表记的是值。
    两边都进索引，各答一半，别在这里重复那张表的内容（纪律 40）。
    """
    prov = data.get("provenance") or {}
    scope = (f"值取自钉版 `arbiters/Modding-Toolkit`（HEAD {prov.get('head', '?')}）——"
             f"那是本项目作者自己的插件，批量导出必须写出能被游戏加载的文件名，"
             f"所以这些常量是**操作性真相**。边界：只覆盖该插件做过的五个游戏与部位，"
             f"不是游戏的完整枚举（纪律 18）。")
    base = {
        "engine": ["RE_Engine"], "stage": "S7_package",
        "knowledge_kind": "参数", "audience_level": "L2", "confidence": "已验证",
        "verified_by": "插件源码", "status": "current",
    }
    GAME_TAG = {"re4": "RE4", "re9": "RE9", "mhws": "MHWilds",
                "mhrs": "MHRise", "mhwi": "MHWI"}

    exts = data.get("extensions_as_written") or {}
    for g, row in exts.items():
        if not isinstance(row, dict):
            continue
        pairs = {k: v for k, v in row.items() if k != "source"}
        tag = GAME_TAG.get(g, g)
        meta = {**base, "game": [tag]}
        if g == "mhwi":
            meta["engine"] = ["MT_Framework"]
        yield {
            "uid": f"ref:game-file-matrix#ext-{g}",
            "kind": "reference",
            "title": f"{tag} 的模型/材质/物理文件后缀分别是哪个版本",
            "text": (f"{tag} 各文件类型的后缀："
                     + "、".join(f"{k} = `{v}`" for k, v in sorted(pairs.items()))
                     + f"。来源：{row.get('source')}。"
                     + ("**MT Framework 侧的后缀是固定的、不带版本号**，"
                        "这是它与 RE Engine 各作最大的形态差异。"
                        if g == "mhwi" else
                        "RE Engine 的后缀都带游戏版本号 ⇒ 拿一个游戏的版本号去命名"
                        "另一个游戏的文件，文件加载不了。")
                     + f" {scope}"),
            "meta": meta,
            "aliases": [f"{tag} 后缀", f"{tag} 文件版本号", f"{tag} mesh 后缀",
                        f"{tag} mdf2 版本", f"{tag} 导出文件名后缀"],
            "source_file": rel,
        }

    # 与库里已有三张版本表的复核结果。**这一条比上面每一条都重要**：
    # 它说的是「这批值有没有第二来源背书」，而那三张表的来源是 NSACloud 的编辑器插件、
    # 本表的来源是作者自己的 toolkit，两者独立。
    cc = data.get("extension_crosscheck") or {}
    if cc:
        bits = [f"库里已有三张版本表（`re-mesh-versions.yaml` / "
                f"`re-mdf2-versions-and-flags.yaml` / `chain-versions.yaml`），来源是"
                f"**NSACloud 的编辑器插件**；作者自己的 toolkit 是**独立的第二来源**。"
                f"逐格复核的结果：**{cc.get('agreed')} 个版本号两边一致**"
                f"（{', '.join(cc.get('agreed_detail') or [])}）。"]
        for key, lead in (("fills_gap", "已有表该行的 games 是空的、而 toolkit 用了它"),
                          ("adds_game", "已有表列了别的游戏、toolkit 又多指一个（**同号**）"),
                          ("only_in_toolkit", "已有版本表里**完全查不到**这一格")):
            rows = cc.get(key) or []
            if not rows:
                continue
            desc = "；".join(
                f"{r.get('game')} 的 {r.get('ext')}" for r in rows if isinstance(r, dict))
            bits.append(f"{lead}：{desc}。")
        bits.append("**这三档都不是矛盾。** 版本号没有互斥性 —— 那三张表自己就写着"
                    "「与 RE2 同号」「与 PRAG 同号」，一个版本号可以多个游戏共用。"
                    "真冲突要满足「同一个游戏被两个来源指了两个不同版本号」，本次复核没有这种。")
        bits.append(scope)
        yield {
            "uid": "ref:game-file-matrix#crosscheck",
            "kind": "reference",
            "title": "版本号表有没有第二来源背书：编辑器插件 对 作者 toolkit 的逐格复核",
            "text": " ".join(bits),
            "meta": {**base, "game": ["ALL"], "audience_level": "L4"},
            "aliases": ["版本号可信吗", "版本号有没有互证", "chain2.15 是哪个游戏",
                        "sfur.5", "gpuc 后缀", "一个版本号能不能多个游戏共用"],
            "source_file": rel,
        }

    # 跨游戏对照：**只看单个游戏时看不见的那条**。
    chain2 = {g: r.get("chain2") for g, r in exts.items()
              if isinstance(r, dict) and r.get("chain2")}
    if len(chain2) > 1:
        yield {
            "uid": "ref:game-file-matrix#ext-collision",
            "kind": "reference",
            "title": "同一族格式在不同游戏里是不同版本号：chain2 就有两个",
            "text": (f"`chain2` 在本表覆盖的游戏里出现了不止一个版本："
                     + "、".join(f"{GAME_TAG.get(g, g)} 用 `{v}`" for g, v in sorted(chain2.items()))
                     + "。⇒ 「chain2」不是一个东西，跨游戏搬文件或搬结论之前要先对版本号。"
                       "同理 `chain`（RE4 与 MHRise 也是两个版本）。"
                       "这条只有把多个游戏并排才看得见，看单个游戏的表永远发现不了。"
                     + f" {scope}"),
            "meta": {**base, "game": ["ALL"], "audience_level": "L3"},
            "aliases": ["chain2 版本", "chain2.14 和 chain2.15 的区别",
                        "后缀版本号跨游戏一样吗", "文件能不能跨游戏用"],
            "source_file": rel,
        }

    games = data.get("games") or {}
    for g, info in games.items():
        if not isinstance(info, dict):
            continue
        tag = GAME_TAG.get(g, g)
        meta = {**base, "game": [tag]}
        if g == "mhwi":
            meta["engine"] = ["MT_Framework"]

        # ① 部位与每个部位有哪些文件类型
        parts = info.get("parts")
        if parts:
            ids = "、".join(f"`{p.get('id')}`" for p in parts if isinstance(p, dict))
            bits = [f"{tag} 的装备部位：{ids}（共 {len(parts)} 个）。"]
            for key, label in (("default_file_types", "每个部位默认导出的文件类型"),
                               ("regular_part_file_types", "常规部位的文件类型"),
                               ("helm_file_types", "**头盔**的文件类型"),
                               ("sp_face_file_types", "独立头部的文件类型"),
                               ("sp_hair_file_types", "独立头发的文件类型"),
                               ("canonical_export_order", "规范导出顺序")):
                if info.get(key):
                    bits.append(f"{label}：{'、'.join(str(x) for x in info[key])}。")
            if info.get("helm_file_types") and info.get("regular_part_file_types"):
                miss = [x for x in info["regular_part_file_types"]
                        if x not in info["helm_file_types"]]
                if miss:
                    bits.append(f"⇒ **头盔没有 {'、'.join(miss)}**，"
                                f"给头盔配这些文件是白做。")
            if info.get("no_blank_file_types"):
                bits.append(f"「未选部位用空模型占位」时**跳过**这些类型："
                            f"{'、'.join(info['no_blank_file_types'])}"
                            f"（空的物理文件没有意义）。")
            for k in ("variants", "genders"):
                if info.get(k):
                    bits.append(f"{k}：{'、'.join(str(x) for x in info[k])}。")
            bits.append(scope)
            yield {
                "uid": f"ref:game-file-matrix#parts-{g}",
                "kind": "reference",
                "title": f"{tag} 换装要导出哪些部位、每个部位要哪几个文件",
                "text": " ".join(bits),
                "meta": meta,
                "aliases": [f"{tag} 装备部位", f"{tag} 要导出哪些文件",
                            f"{tag} 头盔", f"{tag} 部位代码", "换一套装备要几个文件"],
                "source_file": rel,
            }

        # ② 文件名与路径怎么拼
        rec = info.get("filepath_recipes")
        if rec:
            lines = []
            for fn, r in rec.items():
                if not isinstance(r, dict):
                    continue
                seg = [f"`{fn}`"]
                if r.get("doc"):
                    seg.append(f"（作者注：{r['doc']}）")
                if r.get("filename"):
                    seg.append(f"文件名 = `{r['filename']}`")
                if r.get("path"):
                    seg.append(f"路径 = `{r['path']}`")
                lines.append("：".join(seg[:1]) + " " + "；".join(seg[1:]))
            yield {
                "uid": f"ref:game-file-matrix#path-{g}",
                "kind": "reference",
                "title": f"{tag} 的 mod 文件该放在哪个路径、文件名怎么拼",
                "text": (f"{tag} 的路径与文件名构造（**源码原文**，"
                         f"由 `ast.unparse` 取回，不是转述）：" + " ".join(lines)
                         + f" {scope}"),
                "meta": meta,
                "aliases": [f"{tag} 路径", f"{tag} 文件名规则", f"{tag} 放哪个目录",
                            f"{tag} natives 路径", "mod 文件名怎么起"],
                "source_file": rel,
            }

        # ③ 导出参数
        for key in ("mesh_settings", "mod3_export_settings"):
            if info.get(key):
                on = [k for k, v in info[key].items() if v is True]
                off = [k for k, v in info[key].items() if v is False]
                yield {
                    "uid": f"ref:game-file-matrix#export-{g}-{key}",
                    "kind": "reference",
                    "title": f"{tag} 导出模型时该勾哪些选项",
                    "text": (f"{tag} 批量导出实际使用的参数 —— **开**："
                             f"{'、'.join(on) or '（无）'}；**关**："
                             f"{'、'.join(off) or '（无）'}。"
                             f"这是作者插件里写死的那一组，等于「他自己每次都这么导」。"
                             f" {scope}"),
                    "meta": meta,
                    "aliases": [f"{tag} 导出设置", f"{tag} 导出选项",
                                f"{tag} rotate90", "导出要勾什么"],
                    "source_file": rel,
                }

        # ④ 角色方案（RE4 / RE9 走「角色 + 条目」而非固定部位）
        sch = info.get("export_schemes")
        if isinstance(sch, dict) and sch.get("count"):
            yield {
                "uid": f"ref:game-file-matrix#schemes-{g}",
                "kind": "reference",
                "title": f"{tag} 换人物模型时，各文件在游戏目录里的位置与骨架来源",
                "text": (f"{tag} 不按装备部位组织，而是「角色 + 条目」。"
                         f"作者插件里已备好 {sch['count']} 个角色方案，"
                         f"每个方案记着 `base_path`（该角色在 natives 下的根）、"
                         f"`fbxskel` 与 `native_skeleton`（骨架从哪来）、"
                         f"以及 `body_groups_for_fbxskel`（fbxskel 该从哪个组导出）。"
                         f"具体逐条见 `{rel}` 的 `games.{g}.export_schemes`。"
                         f"**方案文件是作者自己攒的**，所以路径可信（否则导出的文件加载不了），"
                         f"但「覆盖了哪些角色」只反映他的进度，不是游戏的角色全集。 {scope}"),
                "meta": meta,
                "aliases": [f"{tag} 角色路径", f"{tag} base_path",
                            f"{tag} 骨架文件", f"{tag} fbxskel 从哪来",
                            "换人物模型放哪"],
                "source_file": rel,
            }

        # ⑤ 一个 mesh 挂几个 mdf2 —— 库里有这个「事实」，缺的是**量级**
        mult = info.get("mdf2_per_mesh")
        if mult:
            mx = info.get("mdf2_per_mesh_max")
            yield {
                "uid": f"ref:game-file-matrix#mdf2-mult-{g}",
                "kind": "reference",
                "title": f"{tag} 里一个 mesh 会挂多少个 mdf2（换材质时会漏掉几个）",
                "text": (f"{tag} 的角色方案里，「一个 mesh 对应几个 mdf2」的分布："
                         + "、".join(f"{k} 个的有 {v} 条" for k, v in mult.items())
                         + f"。最多 **{mx} 个**。"
                           f"⇒ 换了 mesh 只改一个 mdf2 的话，其余那些还指着旧材质。"
                           f"这个尾巴比直觉长得多 —— 多数条目只有 1 个，"
                           f"所以按「常见情况」办事的人会正好踩在长尾上。 {scope}"),
                "meta": meta,
                "aliases": [f"{tag} 一个 mesh 几个 mdf2", "mdf2 变体", "材质变体",
                            "换了模型材质不对", "mdf2 漏改"],
                "source_file": rel,
            }


def docs_from_toolchain_genealogy(data: dict, rel: str):
    """工具链谱系（2026-08-18）—— 谁开辟了哪个时代、每代之前是什么样。

    逐人建单元的理由：用户的问法是**拿着一个人名或一个旧工具名**来的
    （「kagenocookie 是谁」「为什么老教程都在用 3dsmax」「RE Mesh Editor 谁写的」），
    而不是来读一部社区史。

    此前这份表**没有展开器**，只靠兜底网进索引 ⇒ 19 段自动标题、结构信息全丢。
      （那件事本身还暴露了兜底网的一个洞，见 `_unindexed_long_strings` 的注释。）
    全表按 `领域作者判断` 记：这是**社区史**，无法由源码定案，也不需要。
    """
    base = {
        "engine": [], "game": ["ALL"], "stage": "S0_env",
        "confidence": "经验", "verified_by": "领域作者判断", "status": "current",
        "knowledge_kind": "概念", "audience_level": "L2",
    }

    for pi, person in enumerate(data.get("people") or []):
        h = str(person.get("handle") or "").strip()
        if not h:
            continue
        parts = []
        for k, label in (("opened", "开辟了什么"), ("before_him", "在他之前"),
                         ("before_that", "在他之前"), ("works", "作品"),
                         ("scope", "范围"), ("self_assessment", "他自己的定位"),
                         ("correction", "一处更正"), ("era_note", "时效"),
                         ("ladder_note", "权威范围"), ("note", "备注")):
            v = person.get(k)
            if v:
                parts.append(f"【{label}】{str(v).strip()}")
        # handle 可能是**纯中文**（诸葛不太亮）⇒ ASCII slug 会被清空。
        #   早先的 fallback 是常量 `"unknown"` —— 那不只是丑：
        #   **两个中文 handle 会撞成同一个 uid**（索引里静默少一条）。
        #   ⇒ 用序号兜底，保证唯一。
        slug = re.sub(r"[^a-z0-9]+", "-", h.lower()).strip("-") or f"p{pi}"
        yield {
            "uid": f"ref:toolchain-genealogy#person-{slug}",
            "kind": "reference",
            "title": f"工具链谱系：{h} 开辟/改进了什么，以及在他之前是什么样",
            "text": chr(10).join(parts),
            "meta": {**base, **({"audience_level": "L3"} if person.get("is_project_author") else {})},
            "aliases": _dedup([h, f"{h} 是谁", f"{h} 做了什么", f"{h} 的插件",
                               "谁开发的", "谁写的", "作者是谁",
                               "为什么老教程", "以前是怎么做的", "工具链历史"]),
            "source_file": rel,
        }

    src = (data.get("source") or {}).get("ref")
    if src:
        yield {
            "uid": "ref:toolchain-genealogy#provenance",
            "kind": "reference",
            "title": "这份工具链谱系是谁口述的、以及作者给它定的用途",
            "text": str(src).strip(),
            "meta": {**base, "audience_level": "L4"},
            "aliases": _dedup(["谱系是谁说的", "这份材料哪来的", "社区史来源",
                               "toolkit 的用途", "流程精炼"]),
            "source_file": rel,
        }

    if data.get("how_to_use_toolkit_as_source"):
        yield {
            "uid": "ref:toolchain-genealogy#toolkit-as-source",
            "kind": "reference",
            "title": "Modding-Toolkit 能定案什么：它是「把经验提取为程序化语言」的产物，所以是流程的硬来源",
            "text": str(data["how_to_use_toolkit_as_source"]).strip(),
            "meta": {**base, "audience_level": "L4"},
            "aliases": _dedup(["toolkit 能证明什么", "Modding-Toolkit 算不算来源",
                               "流程精炼", "流程的来源", "谁能定案流程",
                               "能不能拿 toolkit 定格式"]),
            "source_file": rel,
        }

    cmf = data.get("current_main_force") or {}
    if cmf:
        ent = cmf.get("entries") or []
        tiers = "；".join(f"{e.get('handle')}：{str(e.get('tier','')).strip()}" for e in ent)
        # 把每个人的 note 也折进来 —— 否则它们会掉进兜底网（自动标题、结构丢失）
        notes = chr(10).join(f"【{e.get('handle')}】{str(e.get('note','')).strip()}"
                             for e in ent if e.get("note"))
        yield {
            "uid": "ref:toolchain-genealogy#current-main-force",
            "kind": "reference",
            "title": "现在 RE 侧的主力是谁（NSA Cloud 退役之后）与各自的权威档位",
            "text": (str(cmf.get("ruling") or "").strip() + chr(10)
                     + str(cmf.get("resolved") or "").strip()
                     + chr(10) + "【档位】" + tiers
                     + (chr(10) + notes if notes else "")),
            "meta": {**base, "audience_level": "L4"},
            "aliases": _dedup(["现在谁在维护", "谁是主力", "NSA Cloud 退役",
                               "kagenocookie 什么档位", "地基级工具作者有谁",
                               "SilverEzredes", "battlezone", "引用谁的话最硬"]),
            "source_file": rel,
        }

    for i, j in enumerate(data.get("derived_judgments") or []):
        yield {
            "uid": f"ref:toolchain-genealogy#judgment-{i}",
            "kind": "reference",
            "title": f"工具链谱系推出的判据 {i + 1}",
            "text": str(j).strip(),
            "meta": {**base, "audience_level": "L4"},
            "aliases": _dedup(["开辟者和维护者", "旧教程为什么还在", "操作像不代表机制像",
                               "fork 会不会污染仲裁者", "引用行号要注意什么"]),
            "source_file": rel,
        }


def docs_from_planned_atoms(data: dict, rel: str):
    """待写原子登记表（F166）—— 把悬挂边指向的缺口变成**可检索单元**。

    为什么不删边、也不硬写原子：
      删边会丢掉「知识结构自己指出来的洞」这个信号；
      硬写原子是编（多数目标本项目手上没有素材）。
      登记之后，Agent 被问到时能答「这块我们知道缺，目前只知道 X」——
      **「我不知道」和「这里应该有东西但还没写」是两种不同的回答。**

    这些单元必须带 `is_gap: True` 且 `confidence: 存疑`，
    否则它们会被当成正常知识参与作答。
    """
    # 2026-08-11 修一个让**整套缺口登记对 RE 侧完全不可见**的缺陷：
    #   `engine` 原来只取文件头的 `engine: MT_Framework`，于是**每一条**缺口单元
    #   都是 MT 的 ⇒ 任何带 `engine=RE_Engine` 过滤的提问都把它们全滤掉了。
    #   而 RE 是本项目声明的**主干**。
    #   实测：评测集 6 道缺口型真实题里 5 道是 RE 侧 —— 全部看不到缺口登记，
    #   只有 MHWI 那道（q036）能召回。⇒ 1/6 的真因就是这个。
    #   判据：**文件级默认值会静默地套到每一条上** —— 这类默认值要么按条覆盖，
    #     要么就不该存在。（与 F151 那一族同源：一个字段两处含义。）
    file_engine = data.get("engine", "MT_Framework")
    base = {
        "format": data.get("format") or [],
        "game": data.get("game") or ["ALL"],
        "status": "current", "knowledge_kind": "未知",
        "confidence": "存疑", "verified_by": "无", "is_gap": True,
    }

    def _engine_of(it):
        """按条取 engine；没写就退回文件级默认。

        不确定时给**两个引擎都挂上** —— 缺口单元的作用是"别让 Agent 硬答"，
          少召回一次的代价（Agent 凭记忆编）远大于多召回一次（多一条"这块缺"）。
        """
        e = it.get("engine")
        if not e:
            return [file_engine]
        return e if isinstance(e, list) else [e]
    for it in data.get("planned") or []:
        pointers = "、".join(f"`{p['from']}` 的 {p['edge']} 边"
                            for p in it.get("pointed_by") or [])
        txt = (f"**`{it['id']}` 是一条已登记但**尚未写出**的原子** —— "
               f"库里有边指向它（{pointers}），但它不存在。\n\n")
        if it.get("why_it_hurts"):
            txt += "为什么这条缺口有害：" + it["why_it_hurts"].strip() + "\n\n"
        txt += ("**目前已经知道的（这些是周边知识，不是这条缺口本身的内容）**："
                + (it.get("what_we_already_know") or "—").strip() + "\n\n")
        txt += "**缺的是**：" + (it.get("what_is_missing") or "—").strip() + "\n\n"
        if it.get("how_to_close"):
            txt += "怎么补上：" + it["how_to_close"].strip()
        # 2026-08-11 修一个让整套缺口登记**基本召不回来**的缺陷：
        #   别名原来是**从 id 自动生成**的 ——
        #     ['s5-mhws-timl-file', 's5 mhws timl file', 's5-mhws-timl-file 缺', '待写原子']
        #   **没有用户会这么打字。** 实测：评测集里 6 道缺口型真实题，
        #   检索能捞到「已登记缺口」的是 **0/6**。
        #   ⇒ 于是 Agent 只能答「库里没有」，而答不出
        #     「我们知道这块缺，目前只知道 X」—— 那正是 F166 建这张表的**全部理由**。
        #   判据：**缺口单元和原子一样要用「提问者会说的话」当别名**，
        #     不是用 id。id 是给维护者看的，别名是给检索用的。
        #   所以登记项现在支持显式 `aliases:` 字段（必填程度等同 grep_evidence）。
        title = it.get("ask") or it["id"]
        yield {
            "uid": f"ref:planned-atoms#{it['id']}",
            "kind": "reference",
            "title": f"已知缺口（还没写成原子）：{title}",
            "text": txt,
            "meta": {**base, "engine": _engine_of(it),
                     "audience_level": "L3", "problem_type": "原理概念",
                     "stage": it["id"].split("-")[0].upper().replace("S", "S")
                              if it["id"][:2].lower().startswith("s") else None,
                     "gap_priority": it.get("priority")},
            "aliases": _dedup([*(it.get("aliases") or []),
                               it["id"], it["id"].replace("-", " "),
                               "待写原子", "已知缺口"]),
            "source_file": rel,
        }
    for key, txt in (data.get("usage") or {}).items():
        yield {
            "uid": f"ref:planned-atoms#usage-{key}",
            "kind": "reference",
            "title": f"待写原子登记表的用法：{key}",
            "text": txt.strip(),
            # 用法说明是跨引擎的 —— 两个都挂，别被 engine 过滤吃掉
            "meta": {**base, "engine": ["MT_Framework", "RE_Engine"],
                     "audience_level": "L5"},
            "aliases": _dedup([key, "待写原子怎么用", "缺口登记"]),
            "source_file": rel,
        }


def planned_atom_ids():
    """登记在册的待写原子 id —— 供悬挂边守卫区分「已登记缺口」与「笔误」。"""
    p = ROOT / "reference" / "planned-atoms.yaml"
    if not p.exists():
        return set()
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:
        return set()
    return {it["id"] for it in (data.get("planned") or []) if it.get("id")}


# F19x：格式简称推导 —— 修一个**实测到的召回缺陷**
#
# 2026-08-18 复现并定位：`reference/mhwi-tex-formats.yaml` 里 22=BC1 / 30=BC7
#   在 08-18 那次交付层实测中**三次检索零召回**，而库里明明有。
#   根因不在切分粒度，在**分词 × 别名**：
#     · 查询 `BC7`            → token `bc7`
#     · 文档 `BC7UNORM`       → token `bc7unorm`
#     · 别名 `BC7L`（来自 tag）→ token `bc7l`
#     ⇒ **`bc7` 与三者都不相等** ⇒ BM25 零匹配。
#   （ASCII 走词边界是本项目**刻意**的选择 —— 纪律 74：早先靠子串匹配时
#     `LL` 命中了 1319 条 I'**ll**/a**ll**。⇒ 不能为这个缺陷回退到子串匹配。）
#   所以正确的修法是**把用户实际会打的简称补进别名**，而不是改分词器。
#
# 实测佐证这个诊断：同一次探针里，问 MHWI 的格式代码时**RE 侧的单元排第一** ——
#   因为 `re-tex-formats` 的别名里**有** `BC7`/`BC5`，而 MHWI 这张表没有。
#   ⇒ 别名的不对称会直接造成**跨引擎误召回**，而这正是本库最贵的一类错误。
#
# 克制：只加**基名 + 公认旧称**，不加裸数字（`22` 会命中一切），
#   也不堆同义词 —— 别名过多会稀释检索（库里已有这条判据）。
_FMT_SUFFIXES = ("UNORMSRGB", "UNORM", "FLOAT", "UF16", "SF16", "TYPELESS",
                 "UINT", "SINT", "SNORM")
_FMT_LEGACY = {"BC1": ["DXT1"], "BC2": ["DXT3"], "BC3": ["DXT5"]}


def _fmt_short_names(name: str) -> list[str]:
    """`BC7UNORMSRGB` → ['BC7']；`R32G32B32A32FLOAT` → ['R32G32B32A32']。

    返回的是**用户会打的写法**，不是内部标识符。
    推不出简称时返回空 —— 宁可不加，也不要造一个没人会打的词。
    """
    n = (name or "").strip().upper()
    if not n or n == "UNKNOWN":
        return []
    base = n
    for suf in _FMT_SUFFIXES:
        if base.endswith(suf) and len(base) > len(suf):
            base = base[: -len(suf)]
            break
    out = [] if base == n else [base]
    out += _FMT_LEGACY.get(base, [])
    return out


def docs_from_tex_formats(data: dict, rel: str):
    """MHWI 的 .tex 像素格式表（F165）。

    逐格式建单元的理由：用户的问法是**拿着一个格式名**来的
    （「BC5 是干什么的」「DXT5 能用吗」「为什么我的贴图偏灰」），
    每一行都是可独立回答的问题。

    这张表存在的前提是一处更正：库里原先写「MHWME 不解析 tex」——
    错的，`modules/tex/` 是完整的。**「核不了」这个判断本身也要核。**
    """
    base = {
        "engine": [data.get("engine", "MT_Framework")],
        "format": data.get("format") or ["tex", "dds"],
        "stage": "S5_material", "game": data.get("game") or ["MHWI"],
        "confidence": "已验证", "verified_by": "插件源码", "status": "current",
    }

    ident = data.get("file_identity") or {}
    if ident:
        yield {
            "uid": "ref:mhwi-tex-formats#identity",
            "kind": "reference",
            "title": "MHWI 的 .tex 怎么认（magic / 版本号）与「maybe from other games」这个报错",
            "text": f"MHWI 的 `.tex` 文件头 magic 是 {ident.get('magic')}"
                    f"（0x584554 = \"TEX\\0\"），**版本号必须正好是 {ident.get('version')}**。"
                    + (ident.get("version_note") or "").strip(),
            "meta": {**base, "audience_level": "L3", "problem_type": "报错排查",
                     "knowledge_kind": "症状"},
            "aliases": ["tex magic", "tex 版本号", "maybe from other games",
                        "File is not a MHW Tex file", "tex 打不开", "不是 MHW 的 tex",
                        "别的游戏的 tex", "tex 报错"],
            "source_file": rel,
        }

    lay = data.get("layout") or {}
    if lay:
        offs = "；".join(f"{f['offset']} = {f['name']}"
                        + (f"（{f['note']}）" if f.get("note") else "")
                        for f in lay.get("fields_at") or [])
        yield {
            "uid": "ref:mhwi-tex-formats#layout",
            "kind": "reference",
            "title": "MHWI 的 .tex 和 dds 到底差在哪——换了个头，像素数据一模一样",
            "text": f"MHWI `.tex` 的头部长 {lay.get('header_size')}，字段位置：{offs}。"
                    + (lay.get("payload") or "").strip()
                    + (lay.get("special_case_float_formats") or "").strip(),
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念"},
            "aliases": ["tex 结构", "tex 头部", "tex 和 dds 的区别", "tex 是不是 dds",
                        "tex 转 dds 原理", "mipOffsetList", "mip 偏移表", "0xB8",
                        "tex 为什么打不开", "数据被挪了位置"],
            "source_file": rel,
        }

    for fm in data.get("formats") or []:
        usable = fm.get("usable", True)
        comp = fm.get("compressed")
        comp_cn = "块压缩" if comp else ("未压缩" if comp is False else "")
        yield {
            "uid": f"ref:mhwi-tex-formats#fmt-{fm['value']}",
            "kind": "reference",
            "title": f"MHWI tex 格式 {fm['value']} = {fm['name']}"
                     + (f"（{fm['bpp']} bpp）" if fm.get("bpp") else ""),
            "text": f"MHWI 的 `.tex` 里 `format` 取 {fm['value']} 表示 `{fm['name']}`，"
                    f"对应标准 DXGI_FORMAT 值 {fm.get('dxgi')}，"
                    f"每像素 {fm.get('bpp')} 位（bpp），{comp_cn}，"
                    f"转 dds 时用的 tag 是 `{fm.get('tag')}`。"
                    + (f"{fm['note']}。" if fm.get("note") else "")
                    + ("" if usable else "这个值不可用。"),
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "参数",
                     **({"is_gap": True, "confidence": "存疑"} if not usable else {})},
            # `_fmt_short_names` 是 2026-08-18 为修召回缺陷加的 —— 见该函数上方注释。
            #   没有它时 `BC7`/`BC1` 这种**所有人都在用的简称**在整个索引里都不存在。
            "aliases": _dedup([fm["name"], str(fm.get("tag", "")).rstrip("_"),
                               *_fmt_short_names(fm.get("name")),
                               f"format {fm['value']}", f"tex {fm['value']}",
                               f"{fm.get('bpp')} bpp"]),
            "source_file": rel,
        }

    for key, txt in (data.get("usage_notes") or {}).items():
        yield {
            "uid": f"ref:mhwi-tex-formats#usage-{key}",
            "kind": "reference",
            "title": f"MHWI tex 格式怎么选：{key}",
            "text": txt.strip(),
            "meta": {**base, "audience_level": "L3", "knowledge_kind": "概念",
                     "problem_type": "参数配置"},
            "aliases": _dedup([key, "tex 用什么格式", "贴图存什么格式", "压缩格式怎么选",
                               "BC1 还是 BC7", "DXT5", "颜色偏灰", "sRGB 还是线性",
                               "贴图体积太大"]),
            "source_file": rel,
        }


def docs_from_re_tex_formats(data: dict, rel: str):
    """RE 侧 .tex 的结构 / 版本号 / 格式编号（M6-A）。

    与 `docs_from_tex_formats`（MHWI 侧）刻意分开建单元，理由不是代码复用，
    是**检索隔离**：两侧 magic 相同、字段同名、编号体系不同，
    合成一份会让「format 30 是什么」这种问题拿到另一个引擎的答案。

    版本号那批**逐游戏建单元** —— 用户是拿着一个数字（「.35 是哪个游戏」）
    或一个游戏名（「Wilds 要转成多少」）来的，两个方向都要能命中。
    """
    base = {
        "engine": [data.get("engine", "RE_Engine")],
        "format": data.get("format") or ["tex", "dds"],
        "stage": "S5_material",
        "confidence": "已验证", "verified_by": "插件源码", "status": "current",
    }

    ident = data.get("file_identity") or {}
    if ident:
        yield {
            "uid": "ref:re-tex-formats#identity",
            "kind": "reference",
            "title": "RE 侧和 MHWI 侧的 tex magic 是同一个数——只有版本号能分辨",
            "text": f"RE Engine 的 `.tex` 头部 magic 是 {ident.get('magic')}。"
                    + (ident.get("magic_note") or "").strip()
                    + (ident.get("version_field") or ""),
            "meta": {**base, "audience_level": "L4", "problem_type": "报错排查",
                     "knowledge_kind": "症状"},
            "aliases": ["tex magic", "TEX\\0", "5784916", "这是哪个引擎的 tex",
                        "tex 解析出来是乱的", "tex 打开全是花的", "认不出 tex"],
            "source_file": rel,
        }

    for v in data.get("versions") or []:
        yield {
            # uid 必须带上 game key：版本号**不是**游戏的唯一标识
            #   （28 = MHR 与 MHRSB；34 = RE2RT 与 RE3RT；250813143 = PRAG 与 RE9）。
            #   只拿版本号做 uid 时，这三对各自撞成一个 uid —— 文件里两行都在，
            #   但任何按 uid 建字典的消费者（检索器的 id store）只留下后一条，
            #   于是「MHRise 的 tex 版本号是多少」这类问题只有一半的游戏能命中。
            "uid": f"ref:re-tex-formats#ver-{v['version']}-{v['key'].lower()}",
            "kind": "reference",
            "title": f"{v['game']} 的 tex 版本号是 .{v['version']}",
            "text": f"{v['game']}（RE Mesh Editor 的 Active Game 里写作 `{v['key']}`）"
                    f"对应的 tex 格式版本号是 **{v['version']}**，"
                    f"即文件名写作 `xxx.tex.{v['version']}`。"
                    + ("这个版本的 mip 数据是 GDeflate 压缩的。" if v.get("gdeflate") else "")
                    + (v.get("note") or ""),
            "meta": {**base, "audience_level": "L2", "knowledge_kind": "参数",
                     "game": [v["game"]], "problem_type": "参数配置"},
            "aliases": _dedup([v["game"], v["key"], str(v["version"]),
                               f".{v['version']}", f"tex.{v['version']}",
                               f"{v['game']} 贴图版本"]),
            "source_file": rel,
        }

    for key, txt in (data.get("version_traps") or {}).items():
        yield {
            "uid": f"ref:re-tex-formats#trap-{key}",
            "kind": "reference",
            "title": f"tex 版本号的坑：{key}",
            "text": txt,
            "meta": {**base, "audience_level": "L3", "knowledge_kind": "症状",
                     "problem_type": "报错排查", "severity": "效果缺失"},
            "aliases": _dedup([key, "Active Game 没设", "转出来是 tex.28",
                               "版本号不对", "贴图不显示", "同一个版本号"]),
            "source_file": rel,
        }

    gd = data.get("gdeflate_versions") or {}
    if gd:
        yield {
            "uid": "ref:re-tex-formats#gdeflate",
            "kind": "reference",
            "title": "哪些游戏的 tex 是 GDeflate 压缩的（以及压缩标志位在哪没人知道）",
            "text": f"这些 tex 版本的 mip 数据经过 GDeflate 压缩：{gd.get('values')}。"
                    + (gd.get("note") or "") + (gd.get("写入侧") or ""),
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念"},
            "aliases": ["GDeflate", "tex 压缩", "0x04 0xFB", "Wilds 贴图压缩",
                        "RE9 贴图压缩", "贴图解不出来"],
            "source_file": rel,
        }

    lay = data.get("layout") or {}
    if lay:
        offs = "；".join(f"{f['offset']} {f['type']} = {f['name']}"
                        + (f"（{f['note']}）" if f.get("note") else "")
                        for f in lay.get("fields") or [])
        hs = lay.get("header_size") or {}
        yield {
            "uid": "ref:re-tex-formats#layout",
            "kind": "reference",
            "title": "RE 侧 .tex 的头部结构（头长随版本变，0x20 还是 0x28）",
            "text": f"RE 的 tex 头部长 {hs.get('base')}，{hs.get('with_swizzle')}。"
                    f"{hs.get('formula', '')} 字段位置：{offs}。"
                    + (lay.get("after_header") or ""),
            "meta": {**base, "audience_level": "L5", "knowledge_kind": "概念"},
            "aliases": ["tex 头部", "tex 结构", "tex 二进制", "mip 头表",
                        "imageMipHeaderSize", "swizzleControl", "cubemapMarker",
                        "自己写 tex 解析"],
            "source_file": rel,
        }
        sp = lay.get("scanline_padding") or {}
        if sp:
            yield {
                "uid": "ref:re-tex-formats#scanline",
                "kind": "reference",
                "title": "RE 的 tex 不是「换了头的 dds」——小 mip 的每行被补过零",
                "text": " ".join(filter(None, [
                    sp.get("rule"),
                    "最小 scanline：" + "；".join(f"{k} = {v}" for k, v in
                                                (sp.get("minima") or {}).items()),
                    sp.get("when_it_actually_bites"), sp.get("implication"),
                ])),
                "meta": {**base, "audience_level": "L5", "knowledge_kind": "概念"},
                "aliases": ["scanline", "行补齐", "tex 和 dds 一样吗", "像素数据",
                            "贴图错位", "贴图斜了", "贴图撕裂", "scanlineLength"],
                "source_file": rel,
            }

    fmts = data.get("formats") or {}
    for key, txt in fmts.items():
        yield {
            "uid": f"ref:re-tex-formats#fmt-{key}",
            "kind": "reference",
            "title": f"RE tex 的格式编号：{key}",
            "text": txt if isinstance(txt, str) else
                    "；".join(f"{k} = {v}" for k, v in txt.items()),
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "参数"},
            "aliases": _dedup([key, "tex format 字段", "DXGI", "BC7", "BC5",
                               "格式编号", "贴图格式对不上"]),
            "source_file": rel,
        }

    lfc = data.get("legacy_fourcc_mapping") or {}
    if lfc:
        yield {
            "uid": "ref:re-tex-formats#legacy-fourcc",
            "kind": "reference",
            "title": "没有 DX10 头的旧 dds 会走 FourCC 反查——而这条路有可疑映射",
            "text": (lfc.get("note") or "")
                    + "；".join(f"{k} → {v}" for k, v in (lfc.get("table") or {}).items())
                    + "。" + (lfc.get("caveat") or ""),
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "症状",
                     "problem_type": "报错排查"},
            "aliases": ["DXT5", "DXT3", "FourCC", "DX10 header is missing",
                        "没有 DX10 头", "Nvidia 插件存的 dds", "旧 dds",
                        "dds 转 tex 颜色不对"],
            "source_file": rel,
        }

    vs = data.get("vs_mhwi") or {}
    if vs:
        diff = "；".join(f"{k}：{v}" for k, v in (vs.get("different") or {}).items())
        yield {
            "uid": "ref:re-tex-formats#vs-mhwi",
            "kind": "reference",
            "title": "RE 的 tex 与 MHWI 的 tex：同名同 magic，其余全不同",
            "text": f"相同点：{'；'.join(vs.get('same') or [])}。不同点：{diff}。"
                    + (vs.get("practical") or ""),
            "meta": {**base, "audience_level": "L3", "knowledge_kind": "概念",
                     "problem_type": "兼容性", "severity": "崩溃/黑屏"},
            "aliases": ["MHWI 的 tex", "两个引擎的 tex", "tex 能不能通用",
                        "怪猎世界 tex", "跨引擎贴图", "tex 拿错了"],
            "source_file": rel,
        }


def docs_from_re_mdf2(data: dict, rel: str):
    """RE 侧 .mdf2 的版本号 / 结构变迁 / 材质 flag 位（M6-B）。

    flag 逐位建单元的理由与 MHWI 格式表同：用户是**拿着一个 flag 名**来的
    （「BaseAlphaTestEnable 在哪」「AlphaUsed 怎么找不到」），
    而「找不到」这个问法恰恰要靠 `available_in` 才答得了。
    """
    base = {
        "engine": [data.get("engine", "RE_Engine")],
        "format": data.get("format") or ["mdf2"],
        "stage": "S5_material",
        "confidence": "已验证", "verified_by": "插件源码", "status": "current",
    }

    ident = data.get("file_identity") or {}
    if ident:
        yield {
            "uid": "ref:re-mdf2#identity",
            "kind": "reference",
            "title": "mdf2 的 magic 与头部（以及「File is not an MDF file」）",
            "text": f"RE 的 `.mdf2` magic 是 {ident.get('magic')}（小端即 \"MDF\\0\"），"
                    f"头部 {ident.get('header_size')} 字节。{ident.get('error_message', '')}",
            "meta": {**base, "audience_level": "L5", "knowledge_kind": "概念"},
            "aliases": ["mdf magic", "4605005", "File is not an MDF file",
                        "mdf2 打不开", "mdf 头部"],
            "source_file": rel,
        }

    for v in data.get("versions") or []:
        yield {
            "uid": f"ref:re-mdf2#ver-{v['key']}-{v['version']}",
            "kind": "reference",
            "title": f"{v['game']} 的 mdf2 版本号是 {v['version']}",
            "text": f"{v['game']}（插件里写作 `{v['key']}`）的 mdf2 格式版本号是 "
                    f"**{v['version']}**，文件名写作 `xxx.mdf2.{v['version']}`。"
                    f"与该游戏的 tex 版本号毫无关系。" + (v.get("note") or ""),
            "meta": {**base, "audience_level": "L3", "knowledge_kind": "参数",
                     "game": [v["game"]]},
            "aliases": _dedup([v["game"], v["key"], f"mdf2.{v['version']}",
                               f"{v['game']} 材质版本", f"mdf2 {v['version']}"]),
            "source_file": rel,
        }

    gaps = data.get("version_coverage_gaps")
    if gaps:
        yield {
            "uid": "ref:re-mdf2#coverage-gaps",
            "kind": "reference",
            "title": "有几个游戏能用插件转贴图，却不能用它编辑材质",
            "text": gaps,
            "meta": {**base, "audience_level": "L2", "knowledge_kind": "概念",
                     "problem_type": "兼容性", "is_gap": True},
            "aliases": ["插件支持哪些游戏", "MHRise 材质", "RE7 材质", "MHS3 材质",
                        "找不到我的游戏", "Active Game 里没有"],
            "source_file": rel,
        }

    wnc = data.get("why_not_convertible") or {}
    if wnc:
        sizes = "；".join(f"{k} → {v} 字节"
                         for k, v in (wnc.get("material_entry_size") or {}).items())
        adds = " ".join(f"{k} 起多出：{v}"
                        for k, v in (wnc.get("fields_added_by_version") or {}).items())
        yield {
            "uid": "ref:re-mdf2#why-not-convertible",
            "kind": "reference",
            "title": "mdf2 为什么不能跨游戏转——材质条目本身有四种大小",
            "text": f"材质条目大小随版本变：{sizes}。{adds} {wnc.get('conclusion', '')}",
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念",
                     "problem_type": "兼容性", "severity": "崩溃/黑屏"},
            "aliases": ["mdf 能不能转", "材质跨游戏", "材质条目大小",
                        "shader 名字一样", "为什么 mesh 能转 mdf 不能"],
            "source_file": rel,
        }

    for grp, uid, title_sfx in (("material_flags", "flags", "材质 flag"),
                                ("material_flags_b", "flagsb", "第二组材质 flag")):
        g = data.get(grp) or {}
        if not g:
            continue
        avail = g.get("available_in", "")
        for b in g.get("bits") or []:
            pos = b.get("bit", b.get("bits"))
            nm = b["name"]
            yield {
                "uid": f"ref:re-mdf2#{uid}-{str(pos).replace('-', '_')}",
                "kind": "reference",
                "title": f"{title_sfx} `{nm}`（第 {pos} 位）",
                "text": f"`{nm}` 是 mdf2 材质 {title_sfx} int32 的第 {pos} 位。"
                        f"可用范围：{avail}。" + (b.get("note") or "")
                        + (f"它占 {b['width']} 位，是整数不是开关。"
                           if b.get("width") else ""),
                "meta": {**base, "audience_level": "L4", "knowledge_kind": "参数"},
                "aliases": _dedup([nm, f"{nm} 在哪", f"第 {pos} 位",
                                   "材质 flag", "找不到这个 flag"]),
                "source_file": rel,
            }
        warn = g.get("packed_int_warning") or g.get("implication")
        if warn:
            yield {
                "uid": f"ref:re-mdf2#{uid}-warning",
                "kind": "reference",
                "title": f"关于 {title_sfx} 的一条必读警告",
                "text": warn,
                "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念",
                         "problem_type": "报错排查"},
                "aliases": ["TessFactor", "PhongFactor", "flag 位掩码",
                            "手算 flag", "flag 改坏了", "AlphaUsed 找不到"],
                "source_file": rel,
            }

    nb = data.get("null_bindings") or {}
    if nb:
        sc = "；".join(f"{k} = {v}" for k, v in (nb.get("scale") or {}).items())
        top = "；".join(f"{p['path']}（{p['count']} 次）"
                       for p in nb.get("most_common_paths") or [])
        yield {
            "uid": "ref:re-mdf2#null-bindings",
            "kind": "reference",
            "title": "null 贴图到底有哪些、放在哪（最常用的是黑不是白）",
            "text": f"规模：{sc}。最常用的路径：{top}。{nb.get('corrections', '')}",
            "meta": {**base, "audience_level": "L2", "knowledge_kind": "参数",
                     "format": ["mdf2", "tex"]},
            "aliases": ["null 贴图", "NullBlack", "NullWhite", "systems/rendering",
                        "没有这张贴图怎么办", "空槽位填什么", "null 路径"],
            "source_file": rel,
        }

    for i, d in enumerate(data.get("tool_defects") or []):
        yield {
            "uid": f"ref:re-mdf2#defect-{i}",
            "kind": "reference",
            "title": f"插件疑似缺陷：{d.get('where', '')}",
            "text": " ".join(filter(None, [
                d.get("observed"), d.get("why_it_looks_like_a_bug"),
                f"状态：{d.get('status', '')}", d.get("practical"),
            ])),
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "排错",
                     "confidence": "经验", "problem_type": "工具报错"},
            "aliases": ["Nullify 没生效", "只改了一个材质", "RE2 mdf 导出",
                        "DMC5 mdf 导出", "导出的 mdf 坏了", "插件 bug"],
            "source_file": rel,
        }


def docs_from_re_mesh_errors(data: dict, rel: str):
    """RE Mesh Editor 的导出错误表（M6-B/M6-C）。

    逐条建单元的理由很直接：**用户手里就是那串英文 key**。
    把 key 放进 aliases，粘报错即命中；`cn` 让中文问法也能进来。

    别把 `fix` 合并成一条大文档 —— 这批条目的价值在于
    **一个错误对一个修法**，合并会让检索退化成"读一整篇"。
    """
    base = {
        "engine": [data.get("engine", "RE_Engine")],
        "format": data.get("format") or ["mesh"],
        "stage": data.get("stage", "S6_export"),
        "problem_type": "工具报错", "knowledge_kind": "排错",
        "confidence": "已验证", "verified_by": "插件源码", "status": "current",
        "severity": "效果缺失",
    }

    of = data.get("output_format")
    if of:
        yield {
            "uid": "ref:re-mesh-export-errors#output",
            "kind": "reference",
            "title": "导出 mesh 报错时，错误信息在哪看、怎么读",
            "text": of,
            "meta": {**base, "audience_level": "L2"},
            "aliases": ["Unable to export mesh", "导出失败", "导出报错在哪看",
                        "Toggle System Console", "导出没反应"],
            "source_file": rel,
        }

    for e in data.get("errors") or []:
        lim = ""
        if e.get("limit") is not None:
            lim = f"上限是 {e['limit']}。"
        yield {
            "uid": f"ref:re-mesh-export-errors#{e['key']}",
            "kind": "reference",
            "title": f"导出报错 `{e['key']}`（{e['cn']}）怎么修",
            "text": f"`{e['key']}` —— {e['cn']}。{e.get('cause', '')}。{lim}"
                    f"{e.get('exception', '')} 修法：{e.get('fix', '')} {e.get('note', '')}",
            "meta": {**base, "audience_level": "L2" if e.get("fix") else "L3"},
            "aliases": _dedup([e["key"], e["cn"], f"{e['key']} 怎么办",
                               "导出报错", "mesh 导不出去"]),
            "source_file": rel,
        }


def docs_from_re_mesh_versions(data: dict, rel: str):
    """RE 侧 .mesh 的版本号体系（M6-C）。

    与 tex / mdf2 两张版本表刻意分开建单元 —— **三种格式的版本号毫无关系**
    （RE4：tex 143221013 · mdf2 32 · mesh 221108797），
    合并检索会让「RE4 的版本号是多少」拿到另外两个格式的答案。
    """
    base = {
        "engine": [data.get("engine", "RE_Engine")],
        "format": data.get("format") or ["mesh"],
        "stage": "S6_export",
        "confidence": "已验证", "verified_by": "插件源码", "status": "current",
    }

    tn = data.get("three_numbers") or {}
    if tn:
        yield {
            "uid": "ref:re-mesh-versions#three-numbers",
            "kind": "reference",
            "title": "一个 mesh 身上有三个版本号（文件版本 / 内部版本 / 解析序数）",
            "text": " ".join(f"{k}：{v}" for k, v in tn.items()),
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "概念"},
            "aliases": ["mesh 版本号", "内部版本", "文件头版本", "版本号对不上",
                        "从文件头看是哪个游戏"],
            "source_file": rel,
        }

    for v in data.get("versions") or []:
        yield {
            "uid": f"ref:re-mesh-versions#{v['file']}",
            "kind": "reference",
            "title": f"{v['game']} 的 mesh 文件版本号是 {v['file']}",
            "text": f"{v['game']} 的 `.mesh` 文件版本号（次级扩展名 / Mesh Version 下拉里选的）"
                    f"是 **{v['file']}**，写进文件头的内部版本是 "
                    f"{v.get('internal') if v.get('internal') else '表里没有'}，"
                    f"插件内部解析序数是 {v.get('ordinal')}。"
                    f"与该游戏的 tex / mdf2 版本号毫无关系。"
                    + (v.get("note") or "")
                    + ("这个游戏的单顶点权重上限是 **6**（不是 8）。"
                       if v.get("six_weight") else ""),
            "meta": {**base, "audience_level": "L3", "knowledge_kind": "参数",
                     "game": [v["game"]]},
            "aliases": _dedup([v["game"], str(v["file"]), f"mesh.{v['file']}",
                               f"{v['game']} mesh 版本"]),
            "source_file": rel,
        }

    fb = data.get("unknown_version_fallback") or {}
    if fb:
        yield {
            "uid": "ref:re-mesh-versions#unknown-fallback",
            "kind": "reference",
            "title": "mesh 版本不认识时插件不会拒绝——会按数值最近的版本硬解",
            "text": f"{fb.get('behavior', '')} 警告文字：{fb.get('warning_text', '')}。"
                    f"{fb.get('implication', '')} {fb.get('no_fallback_on_export_path', '')}",
            "meta": {**base, "audience_level": "L3", "knowledge_kind": "症状",
                     "problem_type": "报错排查", "severity": "崩溃/黑屏"},
            "aliases": ["not supported", "Attempting import", "新版本 mesh",
                        "游戏更新后导不了", "mesh 版本不支持", "导进来正常导出去坏了"],
            "source_file": rel,
        }

    ed = data.get("export_defect") or {}
    if ed:
        yield {
            "uid": "ref:re-mesh-versions#export-defect",
            "kind": "reference",
            "title": f"疑似缺陷：转 RE7RT / RE Verse 时文件头版本写错（{ed.get('where', '')}）",
            "text": " ".join(filter(None, [
                ed.get("observed"), ed.get("affected"),
                f"状态：{ed.get('status', '')}", ed.get("practical"),
            ])),
            "meta": {**base, "audience_level": "L4", "knowledge_kind": "排错",
                     "confidence": "经验", "problem_type": "工具报错"},
            "aliases": ["RE7RT", "Resident Evil 7 Ray Tracing", "RE Verse",
                        "转 RE7 RT", "导出的 mesh 游戏不认", "插件 bug"],
            "source_file": rel,
        }

    # 这一条的结构被作者 2026-08-08 的校对改过：**主结论是作者的说法**
    #   （新游戏上限更高，wilds/re9/pragmata = 12），插件那套"普通/扩展两档"
    #   降为实现细节。别再让"6"当标题 —— 我上一版正是把它读成了"上限更低"。
    # 顶点分量的存储形态：**每个分量一个单元**。「UV 是什么精度」与「法线往返会不会变」
    #    是两个独立问题，挤一条里两边都捞不准（同 struct_sizes 的理由）。
    vcs = data.get("vertex_component_storage") or {}
    for comp in vcs.get("components") or []:
        yield {
            "uid": f"ref:re-mesh#vcomp-{comp['name'].split('（')[0].strip()}",
            "kind": "reference",
            "title": f"RE 侧 mesh 的{comp['name']}怎么存的",
            "text": " ".join(filter(None, [
                f"RE Engine 的 .mesh 里，{comp['name']}的存储形态是：{comp.get('storage', '')}。",
                comp.get("consequence"), comp.get("not_a_gap"),
                f"源码位置：{comp.get('src', '')}。", vcs.get("scope_caveat") or "",
            ])),
            "meta": dict(base, knowledge_kind="参数", audience_level="L5",
                         confidence="已验证", verified_by="插件源码"),
            "aliases": [comp["name"], f"RE mesh {comp['name']}", f"{comp['name']}精度"],
            "source_file": rel,
        }

    wl = data.get("weight_limits") or {}
    if wl:
        tier = wl.get("plugin_two_tier_model") or {}
        yield {
            "uid": "ref:re-mesh-versions#weight-limits",
            "kind": "reference",
            "title": "单顶点权重上限随游戏而变——新游戏更高（Wilds/RE9/Pragmata 是 12）",
            "text": " ".join(filter(None, [
                wl.get("author_ruling"),
                f"插件内部拆成两档：默认 普通 {tier.get('default', {}).get('normal')} / "
                f"扩展 {tier.get('default', {}).get('extended')}；"
                f"six-weight 档 普通 {tier.get('six_weight_tier', {}).get('normal')} / "
                f"扩展 {tier.get('six_weight_tier', {}).get('extended')}。"
                if tier else None,
                tier.get("explanation"),
                wl.get("plugin_inconsistencies"),
                wl.get("error_text_is_stale"),
            ])),
            "meta": {**base, "audience_level": "L2", "knowledge_kind": "参数",
                     "stage": "S3_vertexgroup", "verified_by": "本项目作者"},
            "aliases": ["权重上限", "8 权重", "6 权重", "12 权重", "Limit Total",
                        "Wilds 权重上限", "RE9 权重上限", "SF6 权重",
                        "MaxWeightsPerVertexExceeded", "最多几个权重"],
            "source_file": rel,
        }


def docs_from_re_file_types(data: dict, rel: str):
    """RE Engine 文件后缀 → 作用。镶 docs_from_file_types 的镜像表，一个后缀一个单元。

    2026-08-12 对话补充：MT Framework 侧早有 mhwi-file-types.yaml，
    RE Engine 侧此前没有对应总览——各格式知识散在 50 多条窄原子里。
    """
    base = {
        "engine": [data.get("engine", "RE_Engine")],
        "stage": "S_extract", "knowledge_kind": "概念",
        "confidence": "经验", "verified_by": "领域作者判断",
        "status": "current", "game": data.get("game") or ["ALL"],
    }
    tier_cn = {t["key"]: t["cn"] for t in (data.get("tiers") or [])}

    for ft in data.get("file_types") or []:
        ext = ft["ext"]
        also = ft.get("also")
        container = ft.get("container_ext")
        ext_display = f"{ext}.{container}" if container else (f"{ext}/{also}" if also else ext)
        formats = [ext] + ([also] if also else [])
        bits = [f"`.{ext_display}` 是 RE Engine 人物外观里的**{ft['cn']}**"
                f"（{tier_cn.get(ft.get('tier'), '')}）。"]
        for k, label in (("desc", ""), ("note", "补充"), ("known_gaps", "已知空白")):
            v = ft.get(k)
            if v:
                bits.append((f"{label}：" if label else "") + str(v).strip())
        if ft.get("editors"):
            bits.append(f"可用编辑器：{'、'.join(ft['editors'])}。" if ft["editors"]
                        else "目前没有普通用户可用的编辑器。")
        yield {
            "uid": f"ref:re-file-types#{ext}",
            "kind": "reference",
            "title": f"RE Engine 文件类型 .{ext_display}（{ft['cn']}）",
            "text": " ".join(bits),
            "meta": {**base, "format": formats, "audience_level": "L2",
                     "problem_type": "原理概念"},
            "aliases": _dedup([ext, f".{ext}", ft["cn"], f"{ext} 是什么", f"{ext}文件"]
                              + ([also, f".{also}"] if also else [])
                              + ([f"{ext}.{container}"] if container else [])),
            "source_file": rel,
        }

    if data.get("known_gaps"):
        yield {
            "uid": "ref:re-file-types#known-gaps",
            "kind": "reference",
            "title": "RE Engine 文件类型表里明确的空白",
            "text": data["known_gaps"],
            "meta": {**base, "format": ["avp", "efx", "uvs"],
                     "audience_level": "L3", "knowledge_kind": "未知",
                     "confidence": "存疑", "is_gap": True},
            "aliases": ["avp", "efx", "uvs", "avp.user 怎么改", "efx 调用机制"],
            "source_file": rel,
        }

    analogous = data.get("analogous_to_mhwi") or {}
    if analogous:
        pairs = "；".join(f"{k} ↔ {v}" for k, v in analogous.items() if k != "note")
        text = f"RE Engine ↔ MT Framework 文件类型类比：{pairs}。"
        if analogous.get("note"):
            text += f" {analogous['note']}"
        yield {
            "uid": "ref:re-file-types#analogous-to-mhwi",
            "kind": "reference",
            "title": "RE Engine 文件类型与 MHWI（MT Framework）的类比对照",
            "text": text,
            "meta": {**base, "format": [], "audience_level": "L3"},
            "aliases": ["RE 和 MHWI 文件对应关系", "mesh 相当于什么", "chain 相当于什么"],
            "source_file": rel,
        }


def docs_from_chain_scene_layers(data: dict, rel: str):
    """chain 在 Blender 场景里的层结构。**一层一个单元**，不是一字段一个单元。

    粒度判据（纪律 39）：提问者拿着「settings 在哪读 / 节点数怎么数 /
    link 的两端怎么找」这种**层级**问题来，不是拿着单个字段名来。
    字段名只作为该层单元正文里的一串，让「hardness 在哪一层」也能命中。

    另外单独出两类单元，因为它们**不属于任何一层**、却是最容易踩的两处：
      · how_to_identify —— 层身份只能看 TYPE，读错层不报错（唯一的无信号坑）
      · derived_at_export —— 文件里有、场景里却不是字段的量（按字段名永远找不到）
    """
    arb = data.get("arbiter") or {}
    pin = (f"依据 {arb.get('repo')} @ {arb.get('head')}，字段清单由 "
           f"probes/build_chain_layer_map.py 从 {arb.get('property_groups')} 机械抽出；"
           f"拓扑转录自 {arb.get('topology')}，两者可信度不同。")
    base = {
        "engine": ["RE_Engine"], "format": ["chain", "chain2"], "stage": "S4_physics",
        "knowledge_kind": "操作", "audience_level": "L4", "confidence": "已验证",
        "verified_by": "插件源码", "status": "current", "game": ["ALL"],
    }

    ident = data.get("how_to_identify") or {}
    if ident:
        yield {
            "uid": "ref:chain-scene-layers#identify",
            "kind": "reference",
            "title": "在 Blender 里判定一个物体属于 chain 的哪一层——只能看 TYPE 自定义属性",
            "text": (f"{(ident.get('rule') or '').strip()} "
                     f"为什么不能靠属性组读得通：{(ident.get('why_not_property_group') or '').strip()} "
                     f"为什么不能靠名字前缀：{(ident.get('why_not_name') or '').strip()} {pin}"),
            "meta": dict(base),
            "aliases": ["chain 物体是哪一层", "读到的 chain 参数全是默认值",
                        "RE_CHAIN TYPE", "chain 层怎么判断",
                        "属性组读得通但值不对", "链组是曲线还是空物体"],
            "source_file": rel,
        }

    for lname, ld in (data.get("layers") or {}).items():
        if not isinstance(ld, dict):
            continue
        fields = [f.get("name") for f in (ld.get("fields") or []) if isinstance(f, dict)]
        bits = [f"`{lname}`（{ld.get('label')}）是 chain 在 Blender 场景里的第 "
                f"{ld.get('order')} 层，数据块类型 **{ld.get('datablock')}**，"
                f"{ld.get('cardinality')}。"]
        if ld.get("property_group"):
            bits.append(f"参数读在 `obj.{ld.get('property_group')}` 上"
                        f"（{ld.get('field_count')} 个字段）。")
        else:
            bits.append("这一层没有独立属性组 —— 它的形态本身就是信息。")
        par = ld.get("parents") or []
        bits.append("父物体只能是 " + ("、".join(f"`{p}`" for p in par) if par
                                      else "**无**（不得有父物体）") + "。")
        if ld.get("required_children"):
            bits.append("必须有的子物体：" + "；".join(ld["required_children"]) + "。")
        if ld.get("bone_binding"):
            bits.append(f"骨骼绑定方式：{ld['bone_binding']} —— "
                        f"**不是字段**，按字段名找不到它。")
        if ld.get("note"):
            bits.append(str(ld["note"]).strip())
        if fields:
            bits.append("本层字段：" + " ".join(f"`{x}`" for x in fields) + "。")
        bits.append(pin)
        label = ld.get("label") or lname
        yield {
            "uid": f"ref:chain-scene-layers#{lname}",
            "kind": "reference",
            "title": f"chain 的 {label} 层（{lname}）怎么读：父子约束、骨骼绑定与字段清单",
            "text": " ".join(bits),
            "meta": dict(base),
            "aliases": [f"{label} 怎么读", f"{label} 有哪些字段", f"{lname}",
                        f"{label} 挂在哪", f"{label} 父物体"],
            "source_file": rel,
        }

    marks = data.get("collection_markers") or []
    if marks:
        yield {
            "uid": "ref:chain-scene-layers#collection-markers",
            "kind": "reference",
            "title": "怎么认出一个 collection 是 chain 文件，以及它属于哪个游戏和角色",
            "text": ("chain 的层身份在物体上看 TYPE，在 collection 上看这两个自定义属性："
                     + "；".join(f"`{m.get('key')}` = {m.get('value')}（{m.get('note')}，"
                                 f"依据 {m.get('ref')}）" for m in marks
                                 if isinstance(m, dict))
                     + "。`~ASSETPATH` 尤其要紧：**它是判断这份 chain 属于哪个游戏、"
                       "哪个角色槽位的唯一线索** —— 场景里没有别的地方记这件事，"
                       "而搞错游戏会让所有取值对照失效（chain 与 chain2 的字段集不同、"
                       "带量纲的字段区间也不能跨游戏搬）。"
                     + pin),
            "meta": dict(base),
            "aliases": ["怎么知道这是哪个游戏的 chain", "~ASSETPATH",
                        "chain collection 自定义属性", "这份 chain 是哪个角色",
                        "怎么认出 chain collection"],
            "source_file": rel,
        }

    for d in (data.get("derived_at_export") or []):
        if not isinstance(d, dict):
            continue
        ff = d.get("file_field")
        yield {
            "uid": f"ref:chain-scene-layers#derived-{ff}-{d.get('on_layer')}",
            "kind": "reference",
            "title": f"`{ff}` 在 Blender 场景里不是字段——它由拓扑推出来（{d.get('on_layer')}）",
            "text": (f"文件里的 `{ff}`（在 {d.get('on_layer')} 上）**在场景里没有对应的字段**，"
                     f"导出时才算出来：{d.get('how')}。⇒ 想改它，动的是父子关系或命名，"
                     f"不是填一个数；按字段名去场景里搜永远搜不到。"
                     f"依据 {d.get('ref')}。{pin}"),
            "meta": dict(base),
            "aliases": [f"{ff} 在哪", f"{ff} 找不到", f"{ff} 怎么改",
                        f"{ff} 不是字段"],
            "source_file": rel,
        }


def docs_from_chain_addon_presets(data: dict, rel: str):
    """插件自带的 chain 预设。**一份预设一个单元** —— 提问者拿着角色来
    （「长外套 / 厚毛皮 / 缎带结该填什么」），不是拿着字段名来。

    每条都必须带上两句话，否则这张表会被当成原厂值引用：
      ① 权威度是**工具作者**，不是原版文件解析；
      ② 落在语料区间外的那些取值要点出来（outside_wilds_p5_p95）。
    另外**世代**必须进正文：旧世代（chain_v48）拿 Wilds 语料对照是双重错。
    """
    prov = data.get("provenance") or {}
    caveat = (f"权威度 = {prov.get('authority')}：文件名里的 MHWilds 是插件作者的标注，"
              f"不等于原厂就是这么填的。取值分布不在本表，见 "
              f"reference/chain-corpus-cross-game.yaml 与 "
              f"reference/re4-chain-vanilla-values.yaml。"
              f"来源 {prov.get('source')} @ {prov.get('head')}。")
    base = {
        "engine": ["RE_Engine"], "format": ["chain", "chain2"], "stage": "S4_physics",
        "knowledge_kind": "参数", "audience_level": "L3", "confidence": "经验",
        "verified_by": "工具作者", "status": "current", "game": ["MHWilds", "ALL"],
    }

    yield {
        "uid": "ref:chain-addon-presets#provenance",
        "kind": "reference",
        "title": "插件自带的 chain 参数预设是什么、能不能当原厂值用",
        "text": (f"{caveat} 两代预设不能混：带 chainVersion 48 的是旧世代（RE 系），"
                 f"无 chainVersion 而 presetVersion 6 的是 chain2/MHWilds 侧 —— "
                 f"只有后者才该拿 MHWilds 语料对照。"
                 f"{(prov.get('derived_downstream') or '').strip()} "
                 f"「非默认值」的判定基准：{(prov.get('non_default_basis') or '').strip()}"),
        "meta": dict(base),
        "aliases": ["chain 预设可靠吗", "自带预设能直接用吗", "官方预设是原厂值吗",
                    "预设权威度", "chain 预设在哪"],
        "source_file": rel,
    }

    for ptype, td in (data.get("by_type") or {}).items():
        if not isinstance(td, dict):
            continue
        for p in (td.get("presets") or []):
            if not isinstance(p, dict):
                continue
            name = p.get("name")
            gen = p.get("generation")
            nd = p.get("non_default") or {}
            vals = ("、".join(f"`{k}` = {v}" for k, v in nd.items())
                    if nd else "全部等于插件默认值（这份预设本身不改任何参数）")
            bits = [f"预设「{name}」（{ptype} 层，{gen} 世代）相对插件默认值改动了 "
                    f"{p.get('non_default_count')} 项：{vals}。"]
            if gen and gen.startswith("chain_v"):
                bits.append("**这是旧世代预设**，不要拿 MHWilds 语料区间去对照它 —— "
                            "那是跨世代加跨游戏两层错。")
            vem = p.get("vanilla_exact_match")
            if isinstance(vem, dict):
                if vem.get("rows"):
                    bits.append(f"**来源判别**：原版语料（{vem.get('corpus_n')} 套）里有 "
                                f"{vem.get('rows')} 行与它**逐字段全等** —— 其中最罕见的字段 "
                                f"`{vem.get('rarest_field')}` 只命中 "
                                f"{vem.get('rarest_field_hits')} 行 ⇒ 这不是巧合，"
                                f"这份预设是原版某一套的原样拷贝。")
                else:
                    bits.append(f"**来源判别**：原版语料（{vem.get('corpus_n')} 套）里"
                                f"**没有任何一行**与它逐字段全等 ⇒ "
                                f"这份预设**不是**原版某一套的原样拷贝，至少被改过。")
            if p.get("never_in_vanilla"):
                bits.append("而且这几个字段的取值原厂**一次都没用过**："
                            + "、".join(f"`{x}`" for x in p["never_in_vanilla"])
                            + " ⇒ 这几格一定是人填的。")
            out = p.get("outside_wilds_p5_p95")
            if out:
                bits.append("其中落在 MHWilds 原版语料 p5–p95 **之外**的有："
                            + "；".join(out) + " ⇒ 这几格是作者调过的，"
                            "别当原厂值引用。")
            elif gen == "presetVersion6":
                bits.append("全部取值都落在 MHWilds 原版语料的 p5–p95 之内。")
            if p.get("not_a_ui_field"):
                bits.append("预设里还有属性组上不存在的键（"
                            + "、".join(f"`{x}`" for x in p["not_a_ui_field"])
                            + "）⇒ 导入时落不到 UI 上。")
            bits.append(caveat)
            yield {
                "uid": f"ref:chain-addon-presets#{ptype}-{name}",
                "kind": "reference",
                "title": f"chain 预设「{name}」的取值（{ptype}）",
                "text": " ".join(bits),
                "meta": dict(base),
                "aliases": [name, f"{name} 参数", f"{name} 预设", f"{name} 填什么"],
                "source_file": rel,
            }

    for ptype, fu in (data.get("field_usage_in_presets") or {}).items():
        if not isinstance(fu, dict):
            continue
        rows = "；".join(
            f"`{k}` {v.get('touched')}" + (f"（中位 {v.get('median')}）"
                                           if v.get("median") is not None else "")
            for k, v in fu.items() if isinstance(v, dict))
        yield {
            "uid": f"ref:chain-addon-presets#usage-{ptype}",
            "kind": "reference",
            "title": f"这批 {ptype} 预设里，各字段有多少份动过它",
            "text": (f"逐字段统计（分子 = 取值与插件默认值不同的份数）：{rows}。"
                     f"**这是这批预设的用法，不是原厂常用度** —— "
                     f"两者同不同向要拿语料表去比，别把它读成原版分布。{caveat}"),
            "meta": dict(base),
            "aliases": [f"{ptype} 预设常动哪些参数", "预设里哪些字段常用",
                        "预设都改了什么"],
            "source_file": rel,
        }


def docs_from_symptom_to_check(data: dict, rel: str):
    """症状 → 查什么。**一个症状一个单元**，因为提问者是带着症状来的
    （「头发不动」「碰撞不生效」「改了没反应」），不是带着字段名来的。

    另出一批 field_reads 单元 —— 那是**读入面**：拿着一个已经存在的取值来问
    「这意味着什么」。这两种提问形态不同，粒度也不能合（纪律 39）。

    每个症状单元必须带上 completeness：库里两条最重要的排查清单
    （物理不动、clsp 不生效）作者都说过「原因非常多」「有时连他也解决不了」，
    把它们当穷举清单报出去，就是拿 candidate 冒充 cause。
    """
    base = {
        "engine": ["RE_Engine"], "format": ["chain", "chain2", "clsp"],
        "stage": "S4_physics", "knowledge_kind": "排错", "audience_level": "L2",
        "confidence": "经验", "verified_by": "领域作者判断", "status": "current",
        "game": ["ALL"],
    }
    scope_note = ("本表只覆盖 RE Engine 侧（chain / chain2 / clsp）。"
                  "MT Framework / ctc 侧的同类症状**故意不收** —— "
                  "两侧参数名相近而语义未对齐，混用会拿 ctc 的解法去治 chain 的症状。")

    for sym in (data.get("symptoms") or []):
        if not isinstance(sym, dict):
            continue
        bits = ["症状：" + str(sym.get("cn")) + "。"]
        if sym.get("not_this"):
            bits.append("**先区分**：" + str(sym["not_this"]) + "。")
        if sym.get("first_suspicion"):
            bits.append(str(sym["first_suspicion"]).strip())
        if sym.get("discriminator"):
            bits.append("判别办法：" + str(sym["discriminator"]).strip())
        rows = []
        for c in (sym.get("checks") or []):
            if not isinstance(c, dict):
                continue
            who = {"machine": "读场景就能判", "human": "要人看"}.get(c.get("who"), c.get("who"))
            vd = {"cause": "查出来就是它", "candidate": "只是候选"}.get(
                c.get("verdict"), c.get("verdict"))
            piece = "%s. %s（%s / %s）" % (c.get("order"), c.get("what"), who, vd)
            if c.get("hint"):
                piece += "——" + str(c["hint"]).strip()
            if c.get("why_here"):
                piece += "；排这个位置是因为：" + str(c["why_here"]).strip()
            rows.append(piece)
        if rows:
            bits.append("排查顺序：" + " ".join(rows))
        if sym.get("do_not"):
            bits.append(str(sym["do_not"]).strip())
        if sym.get("completeness"):
            bits.append("**完备性**：" + str(sym["completeness"]).strip())
        bits.append(scope_note)
        yield {
            "uid": "ref:symptom-to-check#%s" % sym.get("key"),
            "kind": "reference",
            "title": "症状排查：%s" % sym.get("cn"),
            "text": " ".join(bits),
            "meta": dict(base),
            "aliases": [str(sym.get("cn")), "%s 怎么查" % sym.get("cn"),
                        "%s 原因" % sym.get("cn"), str(sym.get("key"))],
            "source_file": rel,
        }

    for fr in (data.get("field_reads") or []):
        if not isinstance(fr, dict):
            continue
        field, when = fr.get("field"), fr.get("when")
        bits = ["读到 `%s`（%s 层）%s 时，意味着：%s。"
                % (field, fr.get("layer"), when, str(fr.get("means")).strip())]
        if fr.get("provenance"):
            bits.append("**这个值是原厂带来的还是人写的**：" + str(fr["provenance"]).strip())
        bits.append("这是**读入面**的知识 —— 答的是「它现在这样意味着什么」，"
                    "不是「我该填多少」。" + scope_note)
        yield {
            "uid": "ref:symptom-to-check#read-%s-%s" % (fr.get("layer"), field),
            "kind": "reference",
            "title": "`%s` %s 意味着什么（%s 层）" % (field, when, fr.get("layer")),
            "text": " ".join(bits),
            "meta": dict(base),
            "aliases": ["%s %s" % (field, when), "%s 意味着什么" % field,
                        "%s 是不是有问题" % field, "别人文件里 %s 非零" % field],
            "source_file": rel,
        }

    # 暂缓的实测：一条一个单元。**这不是「没人想到」，是「想过、判过、先放着」** ——
    # 两者对提问者的意义完全不同，而 blocking_constraint 那一格往往比结论本身值钱
    # （它记的是「为什么这次实测的形态必须换」）。
    for dp in (data.get("deferred_probes") or []):
        if not isinstance(dp, dict):
            continue
        bits = ["这一轮实测**尚未做**：%s。" % dp.get("cn")]
        if dp.get("status"):
            bits.append("状态：%s" % dp["status"]
                        + ("（%s，%s 判定）" % (dp.get("reason"), dp.get("decided"))
                           if dp.get("reason") else ""))
        if dp.get("why_needed"):
            bits.append("为什么需要它：" + str(dp["why_needed"]).strip())
        if dp.get("unlocks"):
            bits.append("做了能带出：" + "、".join(f"`{x}`" for x in dp["unlocks"]) + "。")
        if dp.get("probe"):
            bits.append("探针已写在 `%s`。" % dp["probe"])
        if dp.get("blocking_constraint"):
            bits.append("**会决定实验形态的约束**：" + str(dp["blocking_constraint"]).strip())
        bits.append("⇒ 被问到这一族参数「做什么」时，正确回答是**不知道**，"
                    "并说明是哪个工况把它的作用对象排除了。" + scope_note)
        yield {
            "uid": "ref:symptom-to-check#deferred-%s" % dp.get("key"),
            "kind": "reference",
            "title": "暂缓的实测：%s" % dp.get("cn"),
            "text": " ".join(bits),
            "meta": dict(base),
            "aliases": [str(dp.get("cn")), "为什么没测 %s" % dp.get("key"),
                        "这个参数为什么不知道", "还缺哪些实测"],
            "source_file": rel,
        }

    exc = data.get("excluded_by_scope") or {}
    if exc:
        names = "、".join("%s（%s）" % (a.get("id"), a.get("cn"))
                          for a in (exc.get("atoms") or []) if isinstance(a, dict))
        gaps = "；".join(str(g) for g in (data.get("known_gaps") or []))
        yield {
            "uid": "ref:symptom-to-check#scope",
            "kind": "reference",
            "title": "物理症状排查表的作用域：为什么 ctc 侧的症状不收进来",
            "text": (str(exc.get("reason") or "").strip()
                     + " 故意排除的：" + names + "。"
                     + str(exc.get("if_you_need_them") or "").strip()
                     + " 本表已知的空白：" + gaps + "。"),
            "meta": dict(base),
            "aliases": ["症状表覆盖什么", "ctc 的症状能不能用在 chain 上",
                        "chain 抖动有原子吗", "物理排错表的边界"],
            "source_file": rel,
        }


REF_BUILDERS = {
    "re-file-types.yaml": docs_from_re_file_types,
    "re-mesh-versions.yaml": docs_from_re_mesh_versions,
    "re-mesh-export-errors.yaml": docs_from_re_mesh_errors,
    "re-mdf2-versions-and-flags.yaml": docs_from_re_mdf2,
    "re-tex-formats.yaml": docs_from_re_tex_formats,
    "re-texture-types.yaml": docs_from_texture_types,
    "mrl3-material-effects.yaml": docs_from_material_effects,
    "mhwi-file-types.yaml": docs_from_file_types,
    "mhwi-tex-formats.yaml": docs_from_tex_formats,
    "planned-atoms.yaml": docs_from_planned_atoms,
    "toolchain-genealogy.yaml": docs_from_toolchain_genealogy,
    "mdf2-texture-slots-mhws.yaml": docs_from_mdf2_slots,
    "mhwi-weapon-types.yaml": docs_from_weapon_types,
    "mod3-mesh-properties.yaml": docs_from_mesh_properties,
    "ctc-ccl-binary-layout.yaml": docs_from_ctc_ccl_layout,
    "mrl3-master-materials.yaml": docs_from_master_materials,
    "mrl3-texture-slots.yaml": docs_from_texture_slots,
    "ctc-params.yaml": docs_from_ctc_params,
    "mod3-bone-functions.yaml": docs_from_bone_functions,
    "mod3-face-bone-ids.yaml": docs_from_face_bones,
    "tools.yaml": docs_from_tools,
    "id-lookup-sources.yaml": docs_from_id_lookups,
    "chain-versions.yaml": docs_from_chain_versions,
    "re4-chain-vanilla-values.yaml": docs_from_re4_chain_vanilla,
    "chain-corpus-cross-game.yaml": docs_from_chain_corpus_crossgame,
    "game-file-matrix.yaml": docs_from_game_file_matrix,
    "mhws-weapon-attach-points.yaml": docs_from_weapon_attach_points,
    "efx-attributes-mhws.yaml": docs_from_efx_attributes,
    "mhrise-vfx-layout.yaml": docs_from_mhrise_vfx,
    "mod3-blocktypes.yaml": docs_from_mod3_blocktypes,
    "chain-scene-layers.yaml": docs_from_chain_scene_layers,
    "chain-addon-presets.yaml": docs_from_chain_addon_presets,
    "symptom-to-check.yaml": docs_from_symptom_to_check,
}


def yaml_silent_misparse_scan():
    """YAML 1.1 的**静默**误解析扫描 —— 比解析失败危险得多。

    PyYAML 走 YAML 1.1：`010` 读成八进制 8，`047` 读成 39 —— **不报错，值就是错的**。
    两类已经踩到的：
      ① **前导零 → 八进制**：`030` 静默变成 24
         （mod3-bone-functions.yaml 的 81 个编号里 66 个被读错，preflight 当时全部放行）；
      ② **off / on / yes / no → 布尔**：`off:` 作为**键**会变成 `False`
         （ctc-ccl-binary-layout.yaml 的字节偏移键全军覆没 —— 而且这条是
         ①的守卫上线后才踩到的，说明**只堵一个特例不够，要按"同一段文本两种合法解释"
         这个类别去堵**）。

    检查方式不能用正则扫原文——那会把块标量里的散文（「006」「010 模板」）也算进来。
    这里走 `yaml.compose()` 拿节点树，只看**被解析器判定为 int 的 plain 标量**：
    块标量与带引号的标量 tag 都是 `:str`，天然被排除。
    """
    hits = []
    for p in sorted((ROOT / "reference").glob("*.yaml")) + sorted((ROOT / "schema").glob("*.yaml")):
        try:
            root = yaml.compose(p.read_text(encoding="utf-8"))
        except Exception:
            continue  # 解析失败已由 preflight 主检查报告
        stack = [root]
        while stack:
            node = stack.pop()
            if node is None:
                continue
            if isinstance(node, yaml.ScalarNode) and node.style is None:
                loc = f"{p.relative_to(ROOT)}:{node.start_mark.line + 1}"
                # ① 前导零 → 八进制
                if (node.tag.endswith(":int")
                        and len(node.value) > 1 and node.value[0] == "0"):
                    hits.append(
                        f"{loc}: 前导零裸标量 `{node.value}` 会被 YAML 1.1 当八进制**静默**读错 "
                        f"（→ {int(node.value, 8) if set(node.value) <= set('01234567') else '解析异常'}）"
                        f" —— 请加引号")
                # ② off/on/yes/no → 布尔（**键**也会中招）
                if (node.tag.endswith(":bool")
                        and node.value.lower() not in ("true", "false")):
                    hits.append(
                        f"{loc}: 裸标量 `{node.value}` 会被 YAML 1.1 **静默**读成布尔 "
                        f"{'True' if node.value.lower() in ('yes','on','y') else 'False'}"
                        f" —— 请加引号或改名（`off:` 作为键会变成 False）")
            elif isinstance(node, yaml.SequenceNode):
                stack.extend(node.value)
            elif isinstance(node, yaml.MappingNode):
                for k, v in node.value:
                    stack.extend([k, v])
    return hits


def lexicon_alias_collision_scan():
    """两类别名冲突，都会让检索跨引擎串味。

    被 F95 教出来的：裸「棋盘格」原先只挂在 RE 侧的「材质缺失」条目上，
    但 MHWI 侧同样会出棋盘格 —— MT 侧的提问会被喂 RE 侧的排查步骤。

    检两类：
      ① 同一别名挂在两个 engine 集合不同的条目下；
      ② 别名已被某条目标为 `ambiguous_across_engines`（跨引擎同形词），
         却**同时**绑在某个单引擎条目上 —— 这是 ① 的修复被回退时的形态，
         必须单独检，否则守卫会被 ambiguous 条目"吸收"掉而失效。
    """
    p = ROOT / "schema" / "lexicon.yaml"
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:
        return []
    terms = data.get("terms") or []
    # 2026-08-16：歧义标记现在有**两个轴**，本扫描对两者一视同仁 ——
    #   `ambiguous_across_engines` = 「哪个引擎」未定（F95，如裸「棋盘格」）
    #   `ambiguous_slot_vs_region` = 「装备槽位 还是 模型区域」未定（如「头发/裙子/脸」）
    #   两者的共同点：**这类词本来就该同时挂在多处，不是别名冲突**，
    #   且都**必须触发澄清**而不是被当成可直接判定的信号。
    #   加这一行是 F151 的要求：新标记必须有人消费，否则就是一条静默死路。
    AMBIGUITY_FLAGS = ("ambiguous_across_engines", "ambiguous_slot_vs_region")
    ambiguous = {}          # alias -> canonical（被显式标为歧义词的）
    single = {}             # alias -> [(canonical, engine tuple)]
    for t in terms:
        eng = tuple(sorted(t.get("engine") or []))
        for a in (t.get("aliases") or []):
            if any(t.get(f) for f in AMBIGUITY_FLAGS):
                ambiguous[str(a)] = t.get("canonical")
            else:
                single.setdefault(str(a), []).append((t.get("canonical"), eng))

    hits = []
    for alias, owners in sorted(single.items()):
        if len({e for _, e in owners}) > 1:
            desc = " vs ".join(f"{c}{list(e)}" for c, e in owners)
            hits.append(f"schema/lexicon.yaml: 别名 `{alias}` 同时挂在 engine 不同的条目下"
                        f"（{desc}）—— 检索会跨引擎串味。若该词本来就跨引擎，"
                        f"请单独立一条并标 ambiguous_across_engines: true")
        if alias in ambiguous and len(owners[0][1]) == 1:
            hits.append(f"schema/lexicon.yaml: 别名 `{alias}` 已在「{ambiguous[alias]}」里"
                        f"被标为跨引擎同形词，却又绑在单引擎条目「{owners[0][0]}」"
                        f"{list(owners[0][1])} 上 —— 会绕过澄清规则直接判定引擎。"
                        f"请从单引擎条目里移除它")
    return hits


EDGE_TYPES = {
    "precedes", "root_cause_of", "requires", "references",
    "exception_to", "analogous_to", "superseded_by", "conflicts_with",
    # 症状原子的反向记法，见 schema/atom.schema.md「症状类原子的特殊模板」
    "root_cause_of_reverse",
}


# 原子 frontmatter 里由 taxonomy 定义枚举的字段。
# 每一项：字段名 → taxonomy 里的键名。
# **加字段就要同时加进这张表** —— 否则「加了检查」与「没加」在结果上一样
# （CLAUDE.md 记的那个坑：给 check_probe_lua 加了 sdk 表却忘了改匹配正则，
#  守卫一条都不报，反向测试当场抓到）。
ENUM_FIELDS = {
    "stage": "stages",
    "engine": "engines",
    "game": "games",
    "knowledge_kind": "knowledge_kinds",
    "toolchain_era": "toolchain_eras",
    "audience_level": "audience_levels",
    "problem_type": "problem_types",
    "necessity": "necessities",
    "severity": "severities",
}


def _taxonomy_enum(node):
    """taxonomy 里枚举有两种写法：对象列表（带 key）与裸字符串列表。两种都吃。"""
    if isinstance(node, list):
        return {(x.get("key") if isinstance(x, dict) else x) for x in node}
    if isinstance(node, dict):
        return set(node.keys())
    return set()


def atom_enum_scan():
    """frontmatter 的枚举字段取值是否都在 `schema/taxonomy.yaml` 里声明过。

    **为什么硬拦**：判据是「这个字符串在不在那张表里」，**零判断成分**，
    而且**修得掉** —— 要么改原子、要么把取值补进 taxonomy，两条路都通。
    （对照：`id` 前缀与 `stage` 不符只能只报不拦，因为 `id` 永久不变、修不掉。）

    **它拦的是什么形态**：2026-08-28 体检查出来的四处，全是「同一个东西两个拼法」：
    `MHWilds` 对 `MHWs`（7 条）、`Pragmata` 对 `PRAG`、`概念理解` 对 `原理概念`，
    外加一个 `DMC5` —— 那个不是拼错，是**真游戏但枚举里没声明**。
    四处都通过了全部五个守卫，因为**在此之前没有任何东西检查过这些字段的取值**。

    后果不是「标签难看」：L2 是过滤层，`game: [MHWilds]` 的原子
    在按 `MHWs` 过滤时**一条都不会出现**，而且不报错 —— 典型的静默失效（纪律 40）。
    """
    fatal = []
    tx = yaml.safe_load((ROOT / "schema" / "taxonomy.yaml").read_text(encoding="utf-8"))
    enums = {}
    for field, tkey in ENUM_FIELDS.items():
        vals = _taxonomy_enum(tx.get(tkey))
        # 空枚举 = 这条检查其实没在跑。宁可当场炸，也不要静默地什么都不查。
        if not vals:
            fatal.append(f"schema/taxonomy.yaml: `{tkey}` 取不到任何枚举值 —— "
                         f"字段 `{field}` 的检查等于没跑（改过 taxonomy 结构？）")
            continue
        enums[field] = vals
    if fatal:
        return fatal

    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        parts = p.read_text(encoding="utf-8").split("---", 2)
        if len(parts) < 3:
            continue
        try:
            fm = yaml.safe_load(parts[1]) or {}
        except yaml.YAMLError:
            continue          # frontmatter 坏掉是上面那道守卫的事，别在这里重复报
        if not isinstance(fm, dict):
            continue
        for field, allowed in enums.items():
            v = fm.get(field)
            if v is None:
                continue      # 缺字段不归本守卫管
            for x in (v if isinstance(v, list) else [v]):
                if x in allowed:
                    continue
                near = difflib.get_close_matches(str(x), sorted(allowed), n=1, cutoff=0.5)
                hint = f"，最接近的是 `{near[0]}`" if near else ""
                fatal.append(
                    f"{p.name}: `{field}: {x}` 不在 taxonomy.{ENUM_FIELDS[field]} 里"
                    f"{hint}。要么改这里，要么把它补进 schema/taxonomy.yaml —— "
                    f"L2 是过滤层，没声明的取值会让这条原子在按该轴过滤时静默消失")
    return fatal


def atom_edge_target_scan():
    """frontmatter 里 `edges` 的目标是否都存在 —— **正文的 [[id]] 检查覆盖不到这里**。

    被 pfb 教出来的（F114）：`s8-infinite-loading-symptom` 的
    `root_cause_of_reverse` 指着一个从未写过的 `s6-pfb-user-file-outdated`，
    正文里没有对应的 `[[...]]`，所以「悬挂引用 2」一直显示得干干净净。
    **边悬挂 = 图扩展时的静默空转**，比正文断链危险：正文断链读者看得见，
    边断了只是少召回几条，没人会发现。

    同时检边名白名单 —— 边类型是「封顶的 8 种」，这是架构铁律，
    打错字（如 `reference` 少个 s）同样会静默失效。
    """
    fatal, dangling = [], []
    atoms, tools = {}, set()
    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1])
        except Exception:
            continue                      # 解析失败已由上面那道检查报出
        atoms[fm.get("id", p.stem)] = p.name
    try:
        td = yaml.safe_load((ROOT / "reference" / "tools.yaml").read_text(encoding="utf-8")) or {}
        tools = {t.get("key") for t in (td.get("tools") or [])}
    except Exception:
        pass

    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1])
        except Exception:
            continue
        edges = fm.get("edges") or {}
        if not isinstance(edges, dict):
            fatal.append(f"{p.name}: edges 不是 mapping（{type(edges).__name__}）")
            continue
        for name, targets in edges.items():
            if name not in EDGE_TYPES:
                fatal.append(f"{p.name}: 边类型 `{name}` 不在白名单里 "
                             f"—— 边是封顶的 8 种（+ root_cause_of_reverse）。拼错即静默失效")
                continue
            if isinstance(targets, (str, dict)):
                targets = [targets]
            for t in (targets or []):
                # exception_to 用 {target, dimension} 的展开形式
                tid = t.get("target") if isinstance(t, dict) else t
                # F121：`exception_to` **必须**带 dimension —— taxonomy.clarification_rules
                # 有三条规则是按 dimension 触发的（game / engine_generation / asset_type）。
                # 缺了它规则**静默不触发**：库里有例外知识，Agent 却不会反问。
                # spike-01 量到的后果：11 条该澄清的查询里只有 4 条召回到澄清信号。
                if name == "exception_to" and not (isinstance(t, dict) and t.get("dimension")):
                    fatal.append(
                        f"{p.name}: `exception_to -> {tid}` 缺 dimension —— "
                        f"澄清规则按 dimension 触发，缺了就静默不反问。"
                        f"写成 {{target: …, dimension: game|engine_generation|asset_type}}")
                if not isinstance(tid, str):
                    fatal.append(f"{p.name}: 边 `{name}` 的目标形态不认识 — {t!r}")
                elif tid not in atoms and tid not in tools:
                    dangling.append(f"{fm.get('id', p.stem)} --{name}--> {tid}")
    return fatal, dangling


# 纯元数据键：不承载可检索事实，构建器不引用它们是正常的
_META_KEYS = {
    "version", "updated", "kind", "format", "engine", "game", "source",
    "verified_by", "last_verified", "note", "notes", "scope",
    "applies_to_master_materials",
}


def unconsumed_yaml_key_scan():
    """参考表的顶层 key，构建器有没有真的读它？

    被面部骨骼表教出来的（F129）：yaml 里的键从 `suspected_typos`
    改名成了 `corrected_typos`（作者裁定之后），
    但 `docs_from_face_bones` 还在读旧名 —— 于是那个循环一直遍历空列表，
    **「345 是人中不是虎口」这条更正从来没进过索引，而且毫无报错。**

    检法是静态的、故意粗糙的：把构建器的源码取出来，
    看每个顶层 key 的名字有没有作为字符串出现在里面。
    改名会让旧名留在代码里、新名不出现 —— 正好被这一条抓住。

    这是启发式，不是证明：key 出现在源码里不等于真的被消费。
    但它抓的是**最常见也最隐蔽的那一种**：数据改了名，代码没跟上。

    **两处盲区在 F151 被补上了**（两处都真的漏过东西）：

    1. **只查顶层。** `ctc-ccl-binary-layout.yaml` 的 `ccl.collision_tail_note`
       嵌在 `ccl:` 里面，从来没进过索引 —— 而构建器那句
       `if not isinstance(fields, list): continue` 会把它静默跳过。
       现在**向下多查一层**。
    2. **只查 list/dict 值。** 原先 `isinstance(v, (list, dict))` 把**字符串值**排除了，
       可散文式的 `*_note` 恰恰是**每个 key 承载内容最多**的一类。现在也查字符串。
    """
    import inspect
    hits = []

    def check(where: str, k, v, src: str, builder_name: str, p_name: str):
        if k in _META_KEYS or not v:
            return
        # **只查结构化数据**（list / dict）。散文由 docs_from_prose_notes 通用兜底，
        #    其到位与否改由 prose_notes_reached_index_check 做构建后验证 ——
        #    在这里查散文只会产生误报（它确实没出现在专用构建器的源码里，但已进索引）。
        if not isinstance(v, (list, dict)):
            return
        if f'"{k}"' not in src and f"'{k}'" not in src:
            hits.append(
                f"reference/{p_name}: {where} key `{k}`（{len(v)} 项）"
                f"在 {builder_name} 里找不到引用 —— "
                f"这批数据可能**静默不进索引**。是改过名，还是构建器漏了？")

    for p in sorted((ROOT / "reference").glob("*.yaml")):
        builder = REF_BUILDERS.get(p.name)
        if builder is None:
            continue
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            src = inspect.getsource(builder)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        for k, v in data.items():
            check("顶层", k, v, src, builder.__name__, p.name)
            # ── 向下一层，但**只查一种形态**：散文夹在结构化记录中间（F151）──
            #
            # 第一版在嵌套层查所有 key，得到 30 条里绝大多数是误报 ——
            # 因为构建器是用 `.items()` 遍历嵌套 dict 的，
            # 子 key 的名字**本来就不该**出现在源码里（`enums.angle_mode` 等）。
            #
            # 真正的失效形态很窄：**字符串值的 key，混在 list/dict 值的兄弟里**。
            # 构建器为了遍历那些结构化兄弟，会写
            # `if not isinstance(fields, list): continue` —— 于是散文被静默跳过。
            # 这正是 `ccl.collision_tail_note` 从来没进索引的原因。
            # 散文不再在这里查 —— 它已由 docs_from_prose_notes 通用兜底，
            #    改为**构建后验证实际输出**（见 prose_notes_reached_index_check），
            #    那是真检查，不是文本启发式。
    return hits


def tool_author_attribution_scan():
    """`verified_by: 工具作者` 的原子，其 source 里必须真的出现某个工具作者的名字。

    F155 教出来的：我把 MHW Model Editor 的作者当成了本项目作者，
    于是 12 条原子 + 4 张参考表 + 构建器里三处硬编码，全都把
    **本项目作者的领域判断标成了设计意图级**。

    **所有既有守卫都抓不到这一类** —— 它们验的是结构
    （key 有没有被消费、边有没有悬挂、YAML 有没有静默误解析），
    而这是**内容层的事实错误**，每一条的格式都完美合法。

    **第一版判据太宽**（「source 里没出现任何已登记的工具作者名字」）——
    报出 65/70 条，绝大多数是命名习惯问题（引 wiki 时不写作者名），不可行动。
    **收紧到真正的失效形态**：source 里出现「本项目作者」**且**没有任何已登记的
    工具作者名字 —— 那就是把他的领域判断升成了设计意图级。
    """
    known = set()
    tools_path = ROOT / "reference" / "tools.yaml"
    if tools_path.exists():
        try:
            td = yaml.safe_load(tools_path.read_text(encoding="utf-8")) or {}
            for t in td.get("tools") or []:
                a = (t.get("author") or "").strip()
                if a:
                    # 「AsteriskAmpersand / Statyk / Karbon」这种要拆开
                    for part in re.split(r"[/、,，]", a):
                        part = part.strip()
                        if part and part != "本项目作者":
                            known.add(part)
                # 也收 community_handles 里的社群 handle ——
                #   拿聊天记录当来源时，ref 里点的是 handle 而不是 `author` 字段的名字
                #   （例：`author: NSACloud` 而 Discord 上显示 `NSA Cloud / nsacloud`）
                for ch in t.get("community_handles") or []:
                    h = str(ch.get("handle") or "").strip()
                    for part in re.split(r"[/、,，]", h):
                        part = part.strip()
                        if len(part) >= 3:
                            known.add(part)
        except Exception:
            return []
    if not known:
        return []

    hits = []
    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        except Exception:
            continue
        srcs = fm.get("source") or []
        blob = json.dumps(srcs, ensure_ascii=False)

        # F157：**先查 source.type 层。**
        #   第一版守卫只查顶层 verified_by —— 而我建完守卫二十分钟后就在一条新原子里
        #   写了 `{type: 工具作者, ref: "本项目作者…"}`，守卫没响（那条的 verified_by
        #   是 领域作者判断）。**守卫要覆盖犯错的实际位置，不是概念上最重要的位置。**
        #
        # F185（M2）豁免：**本项目作者谈自己的工具，就是设计意图级。**
        #   阶梯里早就写了这一条，但守卫没实现它 —— 于是「ModPilot 的按钮点了没反应」
        #   这类原子只能挂在 `自有文档` 上，被 F159 当成"单来源无硬来源"报出来。
        #   豁免必须**同时**满足两个条件，缺一不可：
        #     ① ref 里点名了 ModPilot / Modding-Toolkit（他自己的工具）；
        #     ② 断言讲的是**那个工具的行为**（这一条靠人判断，守卫只能验 ①）。
        #   所以豁免关键词故意选得很窄 —— 宁可漏报，不可放过
        #   「本项目作者谈 MHWME」那一类（那正是 F155 的原始错误）。
        OWN_TOOL = ("ModPilot", "Modding-Toolkit", "Modding Toolkit")
        for src in srcs:
            ref_s = str(src.get("ref", ""))
            if src.get("type") == "工具作者" and any(k in ref_s for k in OWN_TOOL):
                continue                  # 谈自己的工具，正当
            # 2026-08-11 收窄一次误报（F194）：**一个 ref 现在会提到两个人** ——
            #   说话的那个（工具作者）和**把语料导出交来的那个**（本项目作者）。
            #   于是「由本项目作者 2026-08-11 导出交来」这句让守卫误判了 5 条
            #   NSA Cloud 的原话，说它们「指向本项目作者」。
            #   ⇒ 判据：**只要 ref 里点到了任何一位已登记的工具作者，就不算误升档** ——
            #     哪怕同一句里也提到本项目作者（那是**提供者**不是**断言者**）。
            #   `known` 现在同时收 tools.yaml 的 `author` 与 `community_handles.handle`，
            #     所以 Discord handle（`NSA Cloud / nsacloud`）也认得。
            #   教训：**守卫的假设（一个 ref 一个人）会被新的用法打破** ——
            #     而它坏的方向是"多报"，比"漏报"好，但仍要修准。
            if src.get("type") == "工具作者" and any(k in ref_s for k in known):
                continue                  # 点到了真的工具作者，正当
            if src.get("type") == "工具作者" and "本项目作者" in ref_s:
                hits.append(
                    f"{fm.get('id', p.stem)}: source 里有 `type: 工具作者` 却指向"
                    f"**本项目作者** —— 他只对 Modding-Toolkit 自身行为有设计意图级权威，"
                    f"其余一律 领域作者判断（F155/F157）")

        if fm.get("verified_by") != "工具作者":
            continue
        if any(k in blob for k in known):
            continue                      # 点到了真的工具作者，正当
        if any(k in blob for k in OWN_TOOL):
            continue                      # F185：谈自己的工具，正当
        if "本项目作者" not in blob:
            continue                      # 引 wiki 不写作者名 —— 命名习惯，不是本类错误
        hits.append(
            f"{fm.get('id', p.stem)}: verified_by=工具作者，而 source 指向**本项目作者** —— "
            f"他不是 MHWME 作者，不属设计意图级，应降为 领域作者判断（F155）")
    return hits


def manual_review_queue():
    """「真正需要外部证据」的队列（F182）—— Phase 2/M6 的工作清单。

    别把它和 `overclaimed_confidence_scan` 混了，两者问的问题不同：

    | | 问什么 |
    |---|---|
    | `overclaimed_confidence_scan` | **标签是不是吹了**（自称已验证但单来源无硬来源） |
    | 本函数 | **这条断言的证据到底是谁给的** |

    分类判据（按顺序，先命中先归类）：
      ① 有硬来源（插件源码 / 游戏内实测 / 工具作者）→ 不需要外部判断
      ② 素材本来就是本项目作者写的 → 让他复核 = 重读自己，价值低
      ③ 已被作者校对过（source 里引用了「答复 X.Y」）
      ④ **其余** —— 真正"别人说的"，这才是要核的

    2026-08-08 首次跑出来的分布是这个计划的全部依据：
    194 条 current 里 ①74 ②51+7 ③0 ④**62**，
    而 ④ 里 **52 条是 RE 侧**（tex 24 · mdf2 17 · mesh 15）——
    而全库引用 MHWME 源码的有 72 条、引用 RE-Mesh/RE-Chain 源码的只有 16 条。
    **MT 侧核过了，RE 侧基本没核** —— 那是覆盖漏洞，不是"没法核"。
    """
    HARD = {"插件源码", "游戏内实测", "工具作者", "原版文件解析"}
    #: 「素材本身就是本项目作者写的」——复核等于重读自己
    OWN = {"本项目作者", "ModPilot"}
    buckets = {"①硬来源": [], "②作者自己的素材": [], "③已校对": [], "④待核": []}
    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        except Exception:
            continue
        if fm.get("status") != "current":
            continue
        srcs = fm.get("source") or []
        types = {s.get("type") for s in srcs}
        refs = " ".join(str(s.get("ref", "")) for s in srcs)
        # 顺序有讲究：③ 必须排在 ② 前面。
        #   「作者校对过」比「素材是作者写的」是更强的状态 ——
        #   前者意味着这条断言被本人判定过对错，后者只意味着出处是他。
        #   2026-08-08 修：此前 ③ 排在 ② 后、且只认 refs 文本里的
        #   `答复 [A-E]x`，于是本轮 33 条 G 类校对**一条都没被认出来**
        #   （字母是 G，而且我把作者写在了 `type` 里而不是 ref 文本里）。
        #   ⇒ F151 那个洞的又一次复现：**加了字段却没同步改消费方**。
        if re.search(r"(校对|答复)\s*[A-Z][0-9.]*", refs) and (types & OWN):
            k = "③已校对"
        elif types & HARD:
            k = "①硬来源"
        elif (types & OWN) or "本项目作者" in refs or "ModPilot" in refs:
            k = "②作者自己的素材"
        else:
            k = "④待核"
        buckets[k].append({
            "id": fm["id"], "engine": fm.get("engine") or [],
            "format": fm.get("format") or [], "necessity": fm.get("necessity"),
        })
    return buckets


VERIFICATION_STATES = {"只能实测", "源码已定案", "不可验证", "待查证"}

#: `verified_by` 的合法取值 —— 见 schema/atom.schema.md 的权威阶梯
#: 工具作者 > 插件源码 > 游戏内实测 > 插件行为 > 道听途说 > 无
#: 外加 `领域作者判断`（工具作者档拆分后的下位档，F155）
#: 外加 `原版文件解析`（2026-08-21）—— 解析游戏本体解包出的原始资产、统计字段实际取值。
#:   它**作用域受限**：对「原厂的文件里写着什么」是最硬的证据（所以在
#:   _RUNG_ORDER 里排在最前，否则 F186 会误报「弱于 source 里的插件源码」）；
#:   对「引擎怎么读这个字段」则一无所知（纪律 4）。用它的原子必须在正文里写清这条边界。
VERIFIED_BY_VALUES = {
    "工具作者", "插件源码", "游戏内实测", "插件行为", "道听途说", "无",
    "领域作者判断", "原版文件解析",
}


def supports_side_evidence_report():
    """列出所有自称「只支撑旁证」的来源（F195）。

    加 `supports: 旁证` 是为了让 F186 不误报，**不是为了让它消音**。
      ⇒ 所以这些声明要**单独列出来**：它是一个**可被复核的主张**
        （"这条来源不支撑标题那句话"），而不是一个免检标记。
      判据：**别把警告消音，要重新归类。**
        消音之后没人再看得见；归类之后它仍然每次构建都出现，只是不再混在错误里。
    """
    out = []
    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        except Exception:
            continue
        for s in fm.get("source") or []:
            if str(s.get("supports", "")) in ("旁证", "子断言", "追加"):
                out.append(f"{fm.get('id', p.stem)}: `{s.get('type')}` 声明只支撑"
                           f"{s.get('supports')} —— verified_by=`{fm.get('verified_by')}` 未升档")
    return out


def stale_gap_registration_scan():
    """登记为「待写」的缺口，**原子其实已经存在了**（F192）。

    这不是新发现的判据 —— `planned-atoms.yaml` 自己的 `usage.for_maintainer`
      早就写着：「一条登记项被写成真原子之后要做三件事：① 建原子
      ② **从本表删掉该项** ③ 确认悬挂边守卫不再报它。
      只做 ① 会留下一条重复内容 —— 本表会继续声称"这块是空的"。」

    而 2026-08-11 一查，`s8-asset-scope-shared-with-npc` 正是这样：
      原子写好了，登记表还在说它缺。⇒ **写下来的规矩没有守卫就会被违反。**
      这是 F151 那一族的又一次复现：**规矩写进文档不等于生效，要有东西去查它。**
    """
    p = ROOT / "reference" / "planned-atoms.yaml"
    if not p.exists():
        return []
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:
        return []
    have = {f.stem for f in (ROOT / "knowledge" / "atoms").glob("*.md")}
    hits = []
    for it in data.get("planned") or []:
        if it.get("id") in have:
            hits.append(f"{it['id']}: 原子已存在（knowledge/atoms/{it['id']}.md）"
                        f"却仍登记为「待写」 —— 按本表 usage.for_maintainer 应删除该登记项")
    return hits


def gap_without_aliases_scan():
    """缺口登记项没写 `aliases` —— 它基本召不回来（F192）。

    实测：别名从 id 自动生成时（`s5-mhws-timl-file`、`待写原子`…），
      评测集里 6 道缺口型真实题**一条都捞不到缺口登记**（0/6）。
      ⇒ Agent 只能答「库里没有」，答不出「我们知道这块缺，目前只知道 X」——
      而后者是 F166 建这张表的**全部理由**。
    判据：**缺口单元与原子一样，别名要用「提问者会说的话」。**
    """
    p = ROOT / "reference" / "planned-atoms.yaml"
    if not p.exists():
        return []
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:
        return []
    return [f"{it['id']}: 没有 `aliases` —— 自然提问召不回它"
            for it in (data.get("planned") or [])
            if it.get("id") and not (it.get("aliases") or [])]


def gap_without_grep_evidence_scan():
    """缺口登记项没写 `grep_evidence` —— 而这个字段本表自己声明是**必填**。

    2026-08-18 落 B 站判定时发现：`usage.entry_requirements` 从 2026-08-10 起
      就写着「登记一条新缺口时**必填** `grep_evidence`」，理由是同一个错犯了两次
      （凭印象写「库里缺 X」，而库里都已经有）。
      **但从来没有任何东西去查它** ⇒ 字段加了、规矩写了、守卫没做。
      又一次 F151 同型（加字段必须同一次把消费方和守卫改完），
        而且是**最讽刺的一次**：这个字段本身就是为了「别凭印象」而设的。

    当天的实测给了它硬理由，不是洁癖：外派 agent 逐条 grep 之后，
      我原判的 **20 条「真缺口」里有 5 条库里其实有**（25%）。
      ⇒ 没有这个字段的登记项，**默认应视为未经检验**。

    报出来的头几条预计是 2026-08-10 之前登记的老条目（那时字段还不存在）——
      别为了让报表干净去给它们编一个 grep_evidence：
      正确做法是**真去 grep 一遍**，或标注它建立于字段之前。
    """
    p = ROOT / "reference" / "planned-atoms.yaml"
    if not p.exists():
        return []
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:
        return []
    return [f"{it['id']}: 没有 `grep_evidence` —— 本表 usage.entry_requirements 声明它必填"
            for it in (data.get("planned") or [])
            if it.get("id") and not str(it.get("grep_evidence") or "").strip()]


def verified_by_value_scan():
    """`verified_by` 只准取阶梯上的值（F184）。

    这个守卫存在的直接原因：2026-08-08 处理作者校对时，我给 **14 条**原子
    写了 `verified_by: 本项目作者` —— **那不是阶梯上的一档**，
    而全流程没有任何东西报错，索引照建、报表照出。

    它和 F151 是同一个洞的第三次复现，但这次方向相反：
    F151 是「加了新字段没人消费」，这次是「**给老字段写了非法值没人校验**」。
    ⇒ 判据：**凡是有枚举的字段，都要有一个只报不拦的取值守卫** ——
    否则拼错、自造、翻译腔都会静默进库，而且**越是有意义的新词越危险**
    （`本项目作者` 读起来完全合理，所以我写了 14 次都没觉得不对）。

    正确写法：`verified_by: 领域作者判断` + `source` 里写
    `{type: 本项目作者, ref: ...}`。**档位在 verified_by，身份在 source。**
    """
    hits = []
    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        except Exception:
            continue
        vb = fm.get("verified_by")
        if vb is not None and vb not in VERIFIED_BY_VALUES:
            hits.append(f"{fm.get('id', p.stem)}: verified_by=`{vb}` 不在权威阶梯里 "
                        f"{sorted(VERIFIED_BY_VALUES)} —— 档位写 verified_by、"
                        f"身份写 source.type（F184）")
    return hits



#: 被禁的彩色象形字符 —— Unicode 象形区（U+1F300–1FAFF）加这几个杂散码位。
#: 判据是 CLAUDE.md「文档写作约定」的**彩色象形 vs 单色记号**，不是「有没有符号」：
#: 箭头 → ⇒ · 数学符号 ≈ ∓ · 制表符 ─ ═ · 校验标记 U+2713 U+2717 · 序号 ① ② 一律**保留**。
_BANNED_PICTOGRAPHS = set("\u26a0\u26d4\u2b50\u2705\u274c\u2b1c\U0001f4cc")
#: 上面刻意写成转义码位，**不写字面字符** —— 否则本文件自己就带着一堆被禁字符，
#: 本守卫会报自己（纪律 79：别消音，但也别造出必然自命中的噪声）。

#: 排除区：不是漏了，是**不能动**（与 095e52d 的声明一致）
#:   · eval/corpus/ —— 真实用户原话，剥离等于篡改证据
#:   · sources/     —— 作者答复原件与素材存证
#:   · arbiters/    —— 上游代码本体（README.md 除外，那是本项目写的出处记录）
#:   · index/ runs/ reports/ —— 生成物
#:   · eval/m5/runs/ —— 作答 agent 的原始输出，与 corpus 同性质（是被测物，不是本项目散文）
_PICT_SKIP_DIRS = ("eval/corpus/", "sources/", "index/", "eval/runs/", "eval/reports/",
                   "eval/m5/runs/", ".git/", ".venv", "docs/archive/",
                   # `.claude/worktrees/` 是 git worktree 的落点 —— 里面是**本仓库的另一份完整检出**。
                   # 不排除它,这两道扫描就把同一批文件数两遍,报数取决于当时开着几个 worktree;
                   # 而那份副本里的 `CLAUDE.md` / `docs/DISCIPLINES.md` 也躲开了
                   # `_PICT_SPEC_FILES`(它按 rel 精确匹配),于是**规则正文自己被报成违规**。
                   # 实测:在主目录跑 `test_convention_scans.py`,26 处「整列全空」**26 处全来自这里**,
                   # 基线不为 0 ⇒ 那条反向测试直接放弃(纪律 80)。开着 worktree 就测不了守卫。
                   ".claude/worktrees/")
#: 规则**自身**所在的文件必须能点名被禁字符，否则写不出这条约定。
#: 只豁免「陈述规则的地方」，不豁免任何使用它们的地方。
_PICT_SPEC_FILES = ("CLAUDE.md", "docs/DISCIPLINES.md")
#: `eval/queries.jsonl` **不整份排除**。095e52d 把它按文件整份排除，理由是"含真实用户原话" ——
#: 可原话只在 `q` 里。象形字符全长在 `note` / `gap_note` 这类**我们自己写的标注**上，
#: 那是本项目的散文，该守同一条约定。所以：豁免 `q`，其余字段照扫。
_PICT_JSONL_EXEMPT_FIELDS = {"q"}

#: **评测集的标注文件：有意豁免，归到「要人看」而不是机械清单**（2026-08-20 裁定）。
#:   这五份是量具与量具的记录，`build_index.py` 不索引它们、也没有任何地方渲染它们
#:   ⇒ 那条约定挂在「**文档**写作约定」下，管的是会被加载/读到的散文。
#:
#:   三条不清的理由（作者裁定）：
#:     ① `eval/queries.jsonl` 是**量具本体** —— 850 行密集标注，记的是「每道题为什么这么算分」。
#:        对它做机械 pass，正是 095e52d 把 14 张表整列删空的那种编辑形状，
#:        而这里的爆炸半径是「什么算答得出」，也就是全仓所有测量。
#:     ② 那批记号里有**两级梯度**：U+26D4 与 U+26D4×2（后者=「这条我自查发现是错的」，更重）。
#:        剥成空丢梯度；映射成 U+2717 是**发明**一个不存在的含义
#:        （U+2717 是「不支持」，不是「这条标注是自我更正」）。
#:        ⇒ 「正确的清理」要先设计一套替代词汇 —— 那不是清理，是重新设计。
#:     ③ **不清也没丢东西**：`<U+26D4×2> 2026-08-11 自查：这道题的…是错的`、
#:        `<U+2705> 已闭合（2026-08-08）` —— 语义都在**文字**里，记号只是前缀。
#:        这与 `s4-chain-collider-seven-shapes-two-drawn` 那两列**不一样**：
#:        那里的记号**就是全部内容**，剥掉列就空了。
#:
#:   **例外已单独处理**：`eval/m5/RECORD.md` 的 `U+2705 / U+26A0部分 / U+274C` 是**表格单元里的三档评分**
#:   （第 59-62、143、171 行），那正是 095e52d 那类陷阱的形状 ——
#:   2026-08-20 已逐格映射成 `✓ / 部分 / ✗`，标题上的纯装饰则删掉。
#:   ⇒ 判据：**同一个文件里，「表格单元里的档位」与「散文前的强调」要分开判。**
#:
#:   **已知边界**：这五份进了豁免之后，**新塞进它们表格单元里的象形字符会被这条豁免吞掉**。
#:   `emptied_table_column_scan` 只管「整列变空」，管不了「整列是象形字符」。
#:   ⇒ 改这五份里的**表格**时要自己按上面那条判据过一遍；扫描帮不上。
#:
#:   为什么归 `judgement` 而不是直接跳过（纪律 79：别消音，**重新归类**）：
#:   跳过就看不见了，下一个人会重新纠结一遍；留在「要人看」里，
#:   它以计数形式在场，而且带着这段理由。
_PICT_ANNOTATION_FILES = ("eval/queries.jsonl", "eval/m5/BRIEFING.md",
                          "eval/m5/RECORD.md", "eval/m5/ANSWER-KEY.md",
                          "eval/m5/questions.md")


def _pictographs_in(s):
    return {c for c in s if 0x1F300 <= ord(c) <= 0x1FAFF or c in _BANNED_PICTOGRAPHS}


def pictograph_convention_scan():
    """**只报不拦**：本项目自己写的文本里还剩多少彩色象形字符（2026-08-20）。

    起因是 095e52d 那次全仓清理**两头都不齐**（本注释一律用码位指称被禁字符）：
      · 清多了 —— 表格里的 U+2705 被替换成**空**，而单色的 U+2713 明明在保留清单上。
        `schema/atom.schema.md` 的「必填」列因此整列变空，必填/选填之分从 schema 里消失。
      · 清少了 —— `eval/queries.jsonl` 按**文件**整份排除，可排除理由（真实用户原话）
        只对 `q` 成立；`note` / `gap_note` 里 301 处象形字符是我们自己的标注。

    两头都没人报，因为 `pipeline/` 里**从来没有这条约定的守卫**。
    这一条只管「还剩多少」，管不了「删过头」—— 那是 `emptied_table_column_scan`。
    """
    hits, judgement = [], []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in (".md", ".yaml", ".yml", ".py", ".jsonl"):
            continue
        rel = p.relative_to(ROOT).as_posix()
        if any(s in "/" + rel for s in _PICT_SKIP_DIRS):
            continue
        if rel in _PICT_SPEC_FILES or rel.startswith("pipeline/disciplines/"):
            continue        # 约定与纪律的正文 —— 它们得点名这些字符
        if rel.startswith("arbiters/") and rel != "arbiters/README.md":
            continue        # 上游代码本体，**以及上游自带的 README**
            # 2026-08-29 收窄：原判据是 `not rel.endswith("README.md")`，本意是
            # 保住我们自己写的 `arbiters/README.md`（.gitignore 里唯一保留的那份），
            # 但它把**上游各仓自带的 README** 也一并捞了进来 ——
            # `UniVRM/**/ClothWarp/README.md`、`vrm-specification/specification/*/README.md`、
            # `REE-ModPilot/README.md`。那些是**上游原件**：剥掉它们的象形字符
            # 等于篡改上游副本，而 `arbiters/` 的全部价值就在于「它就是上游那一份」。
            # ⇒ 这不是纪律 79 说的「消音」，是**修正扫描范围**：
            #   本约定管的是「本项目自己写的、会被加载/渲染的散文」，上游文件不在其列。
            #   判据：**这段文字是不是我们写的** —— 不是的，本约定就不适用。
            # 症状是可增长的：每克隆一个新仲裁者，「残留」列表就长一行 ——
            # 那会稀释这份报告的信号，而它报的每一行都动不得。
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if rel == "eval/queries.jsonl":
            n = 0
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                for k, v in obj.items():
                    if k in _PICT_JSONL_EXEMPT_FIELDS:
                        continue      # 真实用户原话，动不得
                    n += len(_pictographs_in(json.dumps(v, ensure_ascii=False)))
            if n:
                judgement.append(f"{rel}: {n} 处（`q` 已豁免）—— **有意保留的标注记号**，"
                                 f"理由见 `_PICT_ANNOTATION_FILES` 的注释；量具本体，别做机械 pass")
            continue
        found = _pictographs_in(text)
        if found:
            n = sum(text.count(c) for c in found)
            codes = " ".join(f"U+{ord(c):04X}" for c in sorted(found))
            # 纪律 79：别消音，**重新归类**。象形字符若只出现在 `source:` 条目里，
            # 那是被引者的**署名或原话**（例：某论坛作者的昵称自带两个象形字符）——
            # 剥掉等于篡改署名，和 eval/corpus/ 同理。归到「要人看」，不进机械清单。
            bad_lines = [ln for ln in text.splitlines() if _pictographs_in(ln)]
            if bad_lines and all("type:" in ln and "ref:" in ln for ln in bad_lines):
                judgement.append(f"{rel}: {n} 处 {codes} —— 只出现在 `source:` 里"
                                 f"（署名/原话，**别剥**）")
            elif rel in _PICT_ANNOTATION_FILES:
                judgement.append(f"{rel}: {n} 处 {codes} —— **评测集标注，有意保留**"
                                 f"（理由见 `_PICT_ANNOTATION_FILES` 的注释）")
            else:
                hits.append(f"{rel}: {n} 处 {codes}")
    return hits, judgement


def emptied_table_column_scan():
    """**只报不拦**：markdown 表格里有整列在**每一个数据行都是空的**（2026-08-20）。

    这是「剥符号剥过头」留下的形状。095e52d 把 U+2705 换成空串，于是
    `schema/atom.schema.md` 的「必填」列、`eval/README.md` 的同名列、
    `s4-chain-collider-seven-shapes-two-drawn` 的「能建 / 画得准」两列
    **整列变空** —— 表头还在，语义没了。三个守卫一条都没报：
    它们查字段取值、查引用能否定位，**没有一条查表格自身是否还在承载信息**。

    判据取「整列全空」而不是「有空格」：真表格里单元格空着很常见
    （某行没有说明、某项无数据），只有**整列全空**才必然是信息丢失 ——
    没人会专门画一个从头到尾都不填的列。
    """
    sep = re.compile(r"^\s*\|[\s:\-|]+\|\s*$")
    hits = []
    for p in sorted(ROOT.rglob("*.md")):
        rel = p.relative_to(ROOT).as_posix()
        if any(s in "/" + rel for s in _PICT_SKIP_DIRS) or rel.startswith("arbiters/"):
            continue
        # eval/m5/ 是**填表用的工作表**（判定栏留白等人填），整列全空是它的正常态。
        # 拿「信息丢失」的尺子去量待填表格，量出来的全是假阳性。
        if rel.startswith("eval/m5/"):
            continue
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue

        def cells(line):
            return [c.strip() for c in line.strip().strip("|").split("|")]

        i = 0
        while i < len(lines):
            if (lines[i].strip().startswith("|") and i + 1 < len(lines)
                    and sep.match(lines[i + 1])):
                header = cells(lines[i])
                head_ln = i + 1
                rows, j = [], i + 2
                while j < len(lines) and lines[j].strip().startswith("|"):
                    rows.append(cells(lines[j]))
                    j += 1
                # 至少两个数据行才判 —— 一行表格「整列全空」说明不了什么
                if len(rows) >= 2 and len(header) >= 2:
                    for col in range(len(header)):
                        # 表头本身是空的 ⇒ 那是**左右并排两张表之间的隔断列**，
                        # 本来就该整列全空（`s5-tex-extension-is-game-version` 是范例）。
                        # 只报「表头有名字、下面却一个都没填」——那才是语义丢了。
                        if not header[col]:
                            continue
                        vals = [r[col] for r in rows if col < len(r)]
                        if len(vals) == len(rows) and all(v == "" for v in vals):
                            hits.append(f"{rel}:{head_ln} 表头「{header[col]}」下 "
                                        f"{len(rows)} 个数据行**全空**")
                i = j
            else:
                i += 1
    return hits


def python_ternary_marker_collapse_scan():
    """**只报不拦**：`.py` 里的三元表达式链，两个本该不同的分支塌成了同一个值（2026-08-21）。

    `emptied_table_column_scan` 与 `pictograph_convention_scan` 都只扫**已经落盘的
    文本**（markdown 表格、原子正文）。095e52d 那次全仓去彩色象形字符同时扫过
    `pipeline/*.py` 与 `eval/*.py`，但产物是**运行时才生成**的报表——
    `eval/run_spike01.py` 里一条「U+2705 if corr else U+26A0」形态的三元表达式被
    剥成 `'' if corr else ''`，两支从此永远输出同一个空字符串，谁也不会在已落盘
    的文件里看到这处坏掉，因为**坏掉的是生成逻辑本身，不是某一次生成的结果**。
    这道守卫直到 2026-08-21 人工审阅时才发现，两条既有守卫都不覆盖这一层。

    判据：把一条三元表达式链（`A if c1 else (B if c2 else C)`）摊平成互斥的叶子
    分支列表，只在**每个叶子都是字符串常量**时才判——非常量分支（函数调用、
    变量插值等）没法在静态分析阶段比较，强判会全是假阳性。命中两种形状：
      · **两个叶子净空**（`.strip(" ") == ""`）—— 对应两支原本不同的象形字符
        被剥符号脚本两头都剥成了空串
      · **两个叶子的原始值完全相同、且长度 ≤ 8** —— 短标记（校验符/单空格）
        被剥成一样的，长度上限是为了不去动正常业务文案里合理复用的长句

    本注释同 `pictograph_convention_scan`，一律用码位指称被禁字符，
    否则本函数自己的 docstring 会被那道守卫报出来。
    """
    import ast as _ast

    def _leaves(node):
        if isinstance(node, _ast.IfExp):
            return _leaves(node.body) + _leaves(node.orelse)
        return [node]

    hits = []
    for base in ("pipeline", "eval"):
        for p in sorted((ROOT / base).glob("*.py")):
            try:
                tree = _ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
            except (SyntaxError, UnicodeDecodeError, OSError):
                continue
            all_ifexps = [n for n in _ast.walk(tree) if isinstance(n, _ast.IfExp)]
            child_ids = {id(n.orelse) for n in all_ifexps if isinstance(n.orelse, _ast.IfExp)}
            roots = [n for n in all_ifexps if id(n) not in child_ids]
            rel = p.relative_to(ROOT).as_posix()
            for root in roots:
                leaves = _leaves(root)
                if len(leaves) < 2:
                    continue
                if not all(isinstance(lf, _ast.Constant) and isinstance(lf.value, str)
                           for lf in leaves):
                    continue
                vals = [lf.value for lf in leaves]
                # 只认「纯 ASCII 空格或空串」为「净空」——不用 .strip()，
                # 那会把 \r/\n/\t 这类控制字符也算作空，而它们常是有意义的载荷
                # （例如保留 CRLF 的反向测试助手），不是被剥掉的装饰符号。
                blanks = sum(1 for v in vals if v.strip(" ") == "")
                dup_short = (len(set(vals)) < len(vals)
                             and any(vals.count(v) > 1 and len(v) <= 8 for v in set(vals)))
                if blanks >= 2 or dup_short:
                    shown = " / ".join(repr(v) for v in vals)
                    hits.append(f"{rel}:{root.lineno} 三元链 {len(leaves)} 支塌了 —— {shown}")
    return hits


def enum_field_value_scan():
    """把 F184 的守卫**泛化到全部有枚举的 frontmatter 字段**（2026-08-16）。

    F184 的注释里自己写了判据：「**凡是有枚举的字段，都要有一个只报不拦的取值守卫**」——
    但那次只给 `verified_by` 装了一个。2026-08-16 的审阅一次就翻出三类静默越界：

      · `toolchain_era: wilds_plus` ×4 —— `wilds_plus` 是 **`engine_generations` 的 key**，
        被写进了工具世代字段。最要命的一个：toolchain_era 是**过时判定的输入**，
        而这个值既不是「过时」也不是「与世代无关」，落到任何一档都是错的。
      · `severity: 崩溃·黑屏` ×7 —— 与枚举 `崩溃/黑屏` 只差一个分隔符（间隔号 vs 斜杠）
      · `problem_type: 参数配置` ×13 —— 一个**从来不在 taxonomy 里、却被用了 13 次**的类别

    三类的共同点：**读起来都完全合理**，所以人不会怀疑；
    而分类维度一旦有越界值，按该维度做的任何过滤都会**静默漏掉**这些原子。

    取值一律从 `schema/taxonomy.yaml` 现读，不在这里硬编码 ——
    否则改了 taxonomy 而守卫没跟上，就成了同一个洞的第四次复现。
    """
    tax = yaml.safe_load((ROOT / "schema" / "taxonomy.yaml").read_text(encoding="utf-8")) or {}

    def keys(section, field="key"):
        return {(x.get(field) if isinstance(x, dict) else x) for x in (tax.get(section) or [])}

    allowed = {
        "stage": keys("stages"),
        "problem_type": keys("problem_types"),
        "knowledge_kind": keys("knowledge_kinds"),
        "toolchain_era": keys("toolchain_eras"),
        "audience_level": keys("audience_levels"),
        "severity": keys("severities"),
        "necessity": keys("necessities"),
    }
    hits = []
    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        except Exception:
            continue
        for field, ok in allowed.items():
            if not ok:
                continue                    # taxonomy 里没这一节，跳过而不是误报
            v = fm.get(field)
            if v is not None and not isinstance(v, list) and v not in ok:
                hits.append(f"{fm.get('id', p.stem)}: {field}=`{v}` 不在 taxonomy 的取值里")
    return hits


#: id 前缀与 `stage` 不符、且**已裁定为「stage 才是权威」**的原子 → 裁定理由。
#:
#: 这**不是免检开关**，与来源上的 `supports: 旁证` 同型（F195）：登记一条等于宣称
#:   「**`stage` 是权威，id 前缀是废话**」—— 一个可被复核的声明，
#:   而且登记之后**照样打印**，只是换一格计数。被消音的守卫，下一次真错就报不出来了（纪律 79）。
#: 每条理由必须写清**凭什么判定 stage 那一侧是对的**，不能只写「已知」。
#: 五条的共同凭据（2026-08-20 逐条核 git）：`stage` 自建库那一次提交起**从未改过**，
#:   文件也从未改名 —— 所以不是「stage 漂移了」，是**建库时 id 就按另一个阶段写的**。
_ID_STAGE_LEGACY = {
    "s2-mhwi-weapon-single-bone-weights":
        "正文通篇是刷权重与顶点组（Weight Gradient、权重绘制模式看是否全红），S3 才对；"
        "`s2-` 来自「武器骨骼」这个切入角度 —— 讲的是骨骼**的权重**，不是选骨架",
    "s4-mhrise-base-to-sunbreak-file-migration":
        "正文是六种文件各自的版本号迁移与重打包，S7 才对；"
        "`s4-` 来自表里 chain 那一格（改 `ukn[4]` 第三位）—— **一格定不了整条的阶段**",
    "s4-mhwi-bonefunction-id-511":
        "断言是 `boneFunction` 字段的宽度与上限（ushort / 511），落在骨骼编号与权重绑定上；"
        "`s4-` 来自「物理骨默认从 150 起」那一段，那是本条的**推论**，不是主断言",
    "s4-mod3-weight-8wt-current":
        "断言是每顶点权重上限 8（`MAX_WEIGHTS_PER_VERT`），S3 才对；`s4-` 是跟着它推翻的那条"
        "旧断言 [[s4-jigglebone-weight-limit-4]] 起的名 —— **id 跟着被反驳的对象走了**",
    "s8-streaming-folder-not-required":
        "分歧本身是贴图放哪一档目录、要不要做两份 tex，S5 才对；"
        "`s8-` 来自触发条件在游戏内（画质设为「高」）—— **触发条件不是知识的阶段**",
}


def id_prefix_vs_stage_scan():
    """`id` 前缀宣称的阶段与 `stage` 字段不符（纪律 67 · 2026-08-20 体检查出 5 条）。

    **为什么这条只报不拦，而且必须一直报。**
    schema 把 id 定成「`建议 {stage}-{主题}-{细分}`，**永久不变**，改名等于新原子」
    （`schema/atom.schema.md`），全库几百处交叉引用都指着它。
    ⇒ 前缀一旦写错就**修不掉**：改名会把所有引用一起打断，比标错贵得多。
      所以本守卫报出来的东西**天生不可修复**，拿它拦提交等于让每一次提交都失败 ——
      那正是 `check_citations.py` 划「拦下 / 只报不拦」那条线的理由：
      **判断类与不可修复类一律只报**，否则会逼着人去改正确的那一侧来迎合守卫。
      顺带一句判据来源：schema 里前缀写的是**建议**，所以不符**不是 schema 违规**，
      它是个**语义陷阱** —— 该报给人看，不该当成错误拦。

    **那报给谁看？给读者和作答 agent。** 纪律 67 的原话是
    「占位 id 会长出它并不拥有的语义」：`s4-` 在这个库里读作「物理」，于是
    `s4-mhrise-base-to-sunbreak-file-migration`（其实是 S7 打包）会被当成一条物理知识
    去引用、扩展、甚至据以判断时效 —— 而**没有任何一处出处支持那个断言**，
    它整个是从文件名里长出来的。这份清单就是**「id 在说谎的那几条」的登记册**，
    不是待办清单。

    判据：前缀一律从 `schema/taxonomy.yaml` 的 stage key **现算**，不在这里硬编码 ——
    与 `enum_field_value_scan` 同一个理由（改了 taxonomy 而守卫没跟上，就是同一个洞的
    下一次复现）。而这个映射**不是纯机械的**：`S4_physics → s4-` 截到数字段，
    `S_extract → s_extract-` 用整个 key，判据是「`S` 后面是不是数字」。

    分档按纪律 69（分到每一格内部同质）—— 四类要人做的事各不相同：
      · `未登记`     → 要人裁定哪一侧才对，然后登记（或改 stage）
      · `已登记`     → 只是提醒它还在，**不需要动**
      · `前缀不认识` → 前缀映射不到任何 stage。**绝不静默放过** ——
                       否则新造一个 `s10-` / `sx-` 前缀会从判据里整个溜走
      · `stage 判不了` → 缺 `stage` 或取值越界。前一种此前**两个守卫都不报**
                       （`enum_field_value_scan` 只查非空值），而 schema 里 stage 是必填
      · `id 与文件名不一致` → 「这条的 id 是什么」有两个答案，得先定下来再谈前缀
    """
    tax = yaml.safe_load((ROOT / "schema" / "taxonomy.yaml").read_text(encoding="utf-8")) or {}
    stage_keys = [s.get("key") if isinstance(s, dict) else s for s in (tax.get("stages") or [])]
    stage_keys = [str(k) for k in stage_keys if k]
    out = {"未登记": [], "已登记": [], "前缀不认识": [], "stage 判不了": [],
           "id 与文件名不一致": []}
    if not stage_keys:
        return out                       # taxonomy 里没这一节：跳过，而不是把全库报成错

    def prefix_of(key):
        low = key.lower()
        head = low.split("_", 1)[0]
        return (head if re.fullmatch(r"s\d+", head) else low) + "-"

    expect = {k: prefix_of(k) for k in stage_keys}
    # 反查表故意做成「一个前缀 → 多个 stage」：真撞了要看得见，不能靠取第一个蒙过去
    owner = {}
    for k, v in expect.items():
        owner.setdefault(v, []).append(k)
    known = sorted(owner, key=len, reverse=True)      # 长前缀优先，`s_use-` 不会被短的抢走

    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        except Exception:
            continue                     # frontmatter 坏了由 preflight / validate.py 报
        # 判**文件名**的前缀，不判 frontmatter 里的 `id:` —— 纪律 30/55：
        #   「守卫要覆盖犯错的实际位置」。`parse_atom` 的 uid 是 `atom:{path.stem}`，
        #   `[[...]]` 交叉引用、索引单元、审计报告里出现的路径，**一律是文件名**；
        #   `id:` 字段在检索侧根本没人读。前缀骗到的是看文件名的那个人。
        aid = p.stem
        declared = str(fm.get("id") or "")
        if declared and declared != aid:
            # 此前**没有任何守卫**查这一对（grep 过全仓）。两者不一致时，
            # 「这条原子的 id 是什么」就有两个答案，前缀检查等于替人挑了一个 —— 得先说出来。
            out["id 与文件名不一致"].append(
                f"{aid}: frontmatter `id: {declared}` 与文件名不同 —— 索引与 `[[...]]` "
                f"只认文件名，所以下面按文件名判前缀")
        pre = next((x for x in known if aid.startswith(x)), None)
        if pre is None:
            out["前缀不认识"].append(
                f"{aid}: 前缀 `{aid.split('-', 1)[0]}-` 不对应 taxonomy 里任何 stage "
                f"（现有 {' '.join(known)}）")
            continue
        st = fm.get("stage")
        if st is None:
            out["stage 判不了"].append(f"{aid}: 没有 `stage` —— schema 里它是必填，"
                                      f"缺了就无从判断前缀 `{pre}` 对不对")
            continue
        if str(st) not in expect:
            out["stage 判不了"].append(
                f"{aid}: stage=`{st}` 不在 taxonomy 的 stage key 里 "
                f"（取值本身由 enum_field_value_scan 报，这里只说明前缀判不了）")
            continue
        if pre == expect[str(st)]:
            continue
        line = (f"{aid}: 前缀 `{pre}` 读作 {'/'.join(owner[pre])}，"
                f"而 stage 声明的是 `{st}`（若按 stage 起名该是 `{expect[str(st)]}`）")
        if aid in _ID_STAGE_LEGACY:
            out["已登记"].append(f"{line} —— {_ID_STAGE_LEGACY[aid]}")
        else:
            out["未登记"].append(line)
    return out


#: source.type → 它蕴含的 verified_by 档位（只列能推断的；wiki/论坛帖推不出档位）
_TYPE_TO_RUNG = {
    "原版文件解析": "原版文件解析",
    "工具作者": "工具作者", "插件源码": "插件源码", "游戏内实测": "游戏内实测",
    "插件行为": "插件行为", "领域作者判断": "领域作者判断",
    "本项目作者": "领域作者判断", "道听途说": "道听途说",
}
_RUNG_ORDER = ["原版文件解析", "工具作者", "插件源码", "游戏内实测", "插件行为",
               "领域作者判断", "道听途说", "无"]


#: 「软」档 —— 意思是「某人的判断/传闻/观察」，没有可独立复核的凭据
_SOFT_RUNGS = {"领域作者判断", "道听途说", "插件行为"}
#: 「硬」来源类型 —— 有可独立复核的凭据
_HARD_TYPES = {"插件源码", "游戏内实测", "工具作者", "原版文件解析"}


def verified_by_vs_sources_scan():
    """**有硬来源在场，`verified_by` 不该只写一个软档**（F186）。

    起因是一个真实的丢档：`s5-mrl3-rmt-channels` 原本 `游戏内实测`
    （wiki 那批取值来自作者们的游戏内观察），我加作者确认时把它覆盖成了
    `领域作者判断` —— **多一个人确认，不该让证据退化成「某人说的」。**
    判据：`verified_by` 记的是「最强证据来自哪一档」，不是「最近一次谁说的」。

    **但第一版守卫写错了，值得记下来：**
    我写成「verified_by 必须等于 source 类型能推出的**阶梯最高档**」，
    结果报出 24 条，其中一大半是**正确的标注**：

    | 报出的 | 为什么其实是对的 |
    |---|---|
    | `游戏内实测` 压着 `插件源码` | **纪律 0**：源码只说明插件怎么做，说明不了游戏运行时。对运行时断言，**实测比源码更合适**，尽管阶梯上源码更高 |
    | `无` 压着 `领域作者判断` | 那是**显式的未知原子**，`无` 就是正确答案 |
    | `道听途说` 压着 `领域作者判断` | 底层断言本来就是传闻，作者来源只是**记录了这件事**，不是背书 |

    **阶梯排的是「权威的种类」，不是「证据的强弱」** ——
    哪一种更合适取决于**断言在讲什么**。把阶梯当成大小关系就会推着人乱升档。

    ⇒ 收窄到唯一无歧义的形态：**软档压着硬来源**。
      有 `插件源码 / 游戏内实测 / 工具作者` 在 source 里，
      `verified_by` 却只写 `领域作者判断 / 道听途说 / 插件行为` —— 那是漏了。
    """
    hits = []
    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        except Exception:
            continue
        if fm.get("status") != "current":
            continue
        vb = fm.get("verified_by")
        if vb not in _SOFT_RUNGS:
            continue
        # 2026-08-11（F195）：允许来源自己声明「我只支撑旁证/子断言」。
        #   起因是**我已经写了三处「刻意保留 F186 报警」的说明** ——
        #   而按项目自己的规矩，重复出现的手工例外该上机制，不该靠注释。
        #   判据（也是这三处共同的理由）：
        #     **`verified_by` 记的是「主断言」的档位，不是「文件里最强那条来源」的档位。**
        #   ⇒ 在 source 条目上写 `supports: 旁证`（或 子断言/追加），
        #     该条来源就不参与"最强档"的计算。
        #   它**不是**免检开关：写了就等于宣称"这条来源不支撑标题那句话"，
        #     是一个**可被复核的声明**，而不是把警告消音。
        hard = {s.get("type") for s in (fm.get("source") or [])
                if str(s.get("supports", "")) not in ("旁证", "子断言", "追加")} & _HARD_TYPES
        if hard:
            hits.append(f"{fm.get('id', p.stem)}: verified_by=`{vb}`（软档）"
                        f"却有硬来源 {sorted(hard)} —— 该字段取**最强**档（F186）")
    return hits


def atom_fan_in_report(hub_threshold: int = 4):
    """反向依赖（扇入）—— **撤回一条原子时的爆炸半径**。

    2026-08-16 加。动机是一个即将发生的转变：**沉淀要提速，门槛要降**。
    在慢车道上这张表不痛（错得少）；一旦放量，它是安全带。

    它回答两个问题，且都是**写之前**就该问的：

    ① **这条错了要连坐几处？** 铁律 3 是「只叠加不覆盖」——撤回不删文件，
       但指着它的边会变成悬挂边、正文的 [[id]] 会变成断链。
       现成教训：F155 那**一个**错「渗透了 16 个文件和 build_index.py 三处硬编码」。
    ② **哪些是叶子？** 扇入 0 = 改错了只动一个文件 ⇒ **快车道只该开在叶子上**，
       高扇入的断言宁可慢。

    真正的信号是**交叉项**：`高扇入 × 弱来源`。
    一条被七条原子依赖、自己却只有单来源无硬来源的断言，
    是这个库里**期望损失最大**的一格 —— 它不是"可能错"，是"错了会塌一片"。
    ⇒ 补来源的优先级应该按这一格排，而不是按 stage 顺序排。

    扇入分**硬软两档**，因为它们坏起来不一样（这个区分是本仓已有的判据，
    见 `atom_edge_target_scan` 的注释：**边悬挂 = 图扩展时静默空转，比正文断链危险**）：

      · **硬**：别的原子 frontmatter `edges` 指过来 —— 断了**没人看得见**，只是少召回
      · 软：别的原子正文 `[[id]]` 引过来 —— 断了**读者直接看得见**，改起来便宜
      · 软：`reference/*.yaml` 里提到这个 id

    ⇒ 叶子与枢纽**只按硬扇入判定**；软的两档一并报出来当撤回时的改动清单。
    校准过：按"三档相加"算的话叶子只有 23/230，快车道等于开不了 ——
    那不是库真的这么密，是把每篇末尾「## 相关」那几行也算成了依赖（软扇入 895 条）。

    **不统计 `eval/` 的引用** —— 纪律 77：从评测题派生的任何东西都会漏进检索。
       这里只报不建索引，但口子不开，避免下一个人顺手把它接进构建。
    """
    import re as _re
    from collections import Counter, defaultdict
    HARD = {"插件源码", "游戏内实测", "工具作者", "原版文件解析"}
    fm_of, body_of = {}, {}
    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        raw = p.read_text(encoding="utf-8")
        try:
            fm = yaml.safe_load(raw.split("---", 2)[1]) or {}
        except Exception:
            continue
        aid = fm.get("id", p.stem)
        fm_of[aid] = fm
        body_of[aid] = raw.split("---", 2)[2] if raw.count("---") >= 2 else ""

    hard, soft = Counter(), Counter()
    who = defaultdict(set)

    def _bump(counter, target, src):
        if target in fm_of and target != src:
            counter[target] += 1
            who[target].add(src)

    for aid, fm in fm_of.items():
        for name, targets in (fm.get("edges") or {}).items():
            if isinstance(targets, (str, dict)):
                targets = [targets]
            for t in (targets or []):
                tid = t.get("target") if isinstance(t, dict) else t
                if isinstance(tid, str):
                    _bump(hard, tid, aid)
        for tid in set(_re.findall(r"\[\[([a-z0-9_\-]+)\]\]", body_of.get(aid, ""))):
            _bump(soft, tid, aid)

    for yp in sorted((ROOT / "reference").glob("*.yaml")):
        txt = yp.read_text(encoding="utf-8")
        for aid in fm_of:
            if aid in txt:
                soft[aid] += 1
                who[aid].add(f"reference/{yp.name}")

    current = [a for a, fm in fm_of.items() if fm.get("status") == "current"]
    leaves = [a for a in current if hard[a] == 0]
    hubs = sorted((a for a in current if hard[a] >= hub_threshold),
                  key=lambda a: -hard[a])
    fan = hard

    def _weak(aid):
        """单来源 或 无硬来源 —— 与 F186/F159 同一套判据，`supports: 旁证` 不算硬。"""
        src = fm_of[aid].get("source") or []
        types = {s.get("type") for s in src
                 if isinstance(s, dict)
                 and str(s.get("supports", "")) not in ("旁证", "子断言", "追加")}
        return len(src) <= 1 or not (types & HARD)

    risky = [(a, hard[a], soft[a]) for a in hubs if _weak(a)]
    return {"leaves": leaves, "hubs": [(a, hard[a], soft[a]) for a in hubs],
            "risky": risky, "who": who, "current": len(current),
            "soft_total": sum(soft.values()), "hard_total": sum(hard.values())}


def verification_queue_report():
    """待查证队列的**落点**统计 —— 让 Phase 2/M1 的进度可测量。

    队列定义（与 schema 一致）：`confidence != 已验证` 且
    `knowledge_kind ∈ {概念, 参数}` 且 `status == current`。

    M1 的规矩是「不允许看过了但没结论」——
    每条出队时必须记 `verification_status`（只能实测 / 源码已定案 / 待查证）。
    没有这个字段，「跑完队列」就无法被检验，只能靠记忆。

    这个函数存在的直接原因是 F151 那个洞的又一次复现：
    我先把 `verification_status` 写进了一条原子的 frontmatter，
    而构建器**根本不认识这个 key，也不报错** —— 等于写了不算。
    判据：**加字段和消费字段必须同一次改完**，否则新字段就是一条静默死路。

    返回 (统计, 异常值列表)。只报不拦。
    """
    from collections import Counter
    counts, bad = Counter(), []
    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        except Exception:
            continue
        vs = fm.get("verification_status")
        if vs is not None and vs not in VERIFICATION_STATES:
            bad.append(f"{fm.get('id', p.stem)}: verification_status=`{vs}` "
                       f"不在允许值内 {sorted(VERIFICATION_STATES)}")
        if fm.get("status") != "current":
            continue
        if fm.get("knowledge_kind") not in {"概念", "参数"}:
            # 队列外的原子也可以标 verification_status（不算错），但不计入进度
            continue
        if fm.get("confidence") == "已验证":
            counts["已升级为已验证"] += 1
            continue
        counts[vs or "待查证"] += 1
    return counts, bad


def overclaimed_confidence_scan():
    """`confidence: 已验证` 但**单来源且无硬来源** —— 这是在高估自己的把握。

    F159：2026-08-08 量化了一次可靠性缺口，结果比预期严重 ——
    `current` 的 192 条里 **105 条单来源、130 条既无插件源码也无游戏内实测**。
    而 `confidence: 已验证 138` 这个数字会让人以为库很扎实。

    判据：**「已验证」应当意味着"有独立于叙述者的证据"**。
    只有一条来源、且那条来源不是源码/实测时，它实际是"某人说的"——
    该标 `经验`，或者去补第二来源。

    这道守卫**只报不拦**（不进 fatal）：它指的是一批待处理的债，
    不是构建错误。Phase 2/M2 的任务就是把它清掉。
    """
    # 第一版把「硬来源」定为 {插件源码, 游戏内实测}，结果把
    #    s0-mhwme-auto-handled-baseline 也报了 —— 那条的来源是**插件作者自己的发布页**，
    #    是库里证据最硬的原子之一。
    #    `工具作者` 谈**自己工具的行为**属设计意图级，比源码还硬（纪律 43）。
    #    而「是不是在谈自己的工具」已由 tool_author_attribution_scan 在标注期把住，
    #    所以这里可以直接采信。
    HARD = {"插件源码", "游戏内实测", "工具作者", "原版文件解析"}
    hits = []
    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        except Exception:
            continue
        if fm.get("status") != "current" or fm.get("confidence") != "已验证":
            continue
        srcs = fm.get("source") or []
        # 2026-08-08 补：**「答了但没答案」的来源不能算一条来源。**
        #   本轮把作者的 33 条判定写进 source: 之后，有两条原子的第二来源
        #   其实是「没人知道」和「我不知道，就当是对的吧」——
        #   它们让原子**掉出了这张债务表，却一点没变强**。
        #   ⇒ 判据：来源的价值看它**排除了什么**，不看它存不存在。
        # 判据只认**明确的裁定标记**，不认正文里偶然出现的"不清楚"。
        #   第一版把「暂不清楚」也算进来，于是 s8-asset-scope-shared-with-npc 被误杀 ——
        #   那条作者**确认了主断言**，只是对"具体哪些装备"说暂不清楚。
        #   判据：**一条来源的价值看它对主断言表了什么态**，
        #   不看它有没有提到自己不知道的边角。
        # 2026-08-19 全仓去彩色象形字符时，这里原是 U+1F937（耸肩表情），被当成
        #   装饰字符一起剥掉，剥完变成 ""——空字符串是任何字符串的子串，导致每条
        #   来源都被判定为非答案，251 条 current 原子的有效来源全部归零、误报成
        #   M2 债务。改成精确匹配 `**没人知道**`（语料里 U+1F937 原本紧邻的加粗
        #   短语，剥符号时短语本身没动），既恢复功能，又不重新触发 F159 最初那版
        #   「宽松匹配『没人知道』子串」的误杀
        #   （例如"这些字段**不是完全没人知道**"会被误判为非答案）。
        NON_ANSWER = ("**没人知道**", "不构成确认")
        effective = [s for s in srcs
                     if not any(k in str(s.get("ref", "")) for k in NON_ANSWER)]
        types = {s.get("type") for s in effective}
        if len(effective) <= 1 and not (types & HARD):
            extra = ("（另有 "
                     f"{len(srcs) - len(effective)} 条来源是「没人知道」类的非答案，不计）"
                     if len(effective) < len(srcs) else "")
            hits.append(f"{fm.get('id', p.stem)}: confidence=已验证，但只有 "
                        f"{len(effective)} 条有效来源且无源码/实测 —— 实际是「某人说的」，"
                        f"应降为 经验 或补第二来源（F159）{extra}")
    return hits


def prose_notes_reached_index_check(docs):
    """构建后反向验证：每一段散文说明真的出现在某个索引单元里了吗？

    纪律 30 —— 写完守卫必须做反向测试。这条比 unconsumed_yaml_key_scan 强，
    因为它查的是**实际产物**，不是「key 名有没有出现在源码里」这种启发式。

    它能抓住 docs_from_prose_notes 自己坏掉、或被将来的重构绕过的情况。
    """
    missing = []
    corpus = "\n".join(d["text"] for d in docs)
    for p in sorted((ROOT / "reference").glob("*.yaml")):
        if p.name not in REF_BUILDERS:
            continue
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except Exception:
            continue
        for path, _key, text in _prose_note_keys(data):
            probe = text.strip()[:30]
            if probe and probe not in corpus:
                missing.append(f"reference/{p.name}: 散文 `{path}` 没进索引")
    return missing


def all_long_strings_reached_index_check(docs, min_len=40):
    """全量反向校验：**任意深度**的每一段长字符串，都必须出现在某个索引单元里。

    F168 —— 这道守卫是被同一个错误**三次**复发逼出来的：
      ① F151：reference 表里的散文说明从未进索引（5 张表约 800 字）；
      ② 本会话：`flags.AttributeFlags` 只有 `observed_values` 没有 `bits`，
         整条被 flags 循环静默跳过；
      ③ 本会话：`tools.yaml` 新增的 `critical_boundary` / `symptom_when_missing`
         / `unknowns` 三段全被丢掉 —— 而那张「哪些值需要变身插件」的分界表
         正是那条记录里最有价值的部分。

    前两次都是**打补丁**：给某个构建器补一个分支、给某一层补一次扫描。
    判据：**同一个错型复发第三次，就不该再补分支了，要换成无条件的全量校验。**
    补分支只能覆盖"我这次想到的形态"，而这个错型的本质是
    **「我想不到的形态」** —— 只有全量遍历能覆盖它。

    与 prose_notes_reached_index_check 的分工：
      那条只查「结构化兄弟之间的散文」（一种启发式形态）；
      这条**不做任何形态判断**，凡是够长的字符串都要求可检索。
    """
    return [f"reference/{f}: `{path}` 没进索引（{s[:34]}…）"
            for f, path, s in _unindexed_long_strings(docs, min_len)]


def _is_prose(s: str) -> bool:
    """区分「散文」与「标识符」。

    阈值是**先跑一遍看噪声再定的**（纪律：不要凭想象定阈值）。
    第一版无过滤时 49 处命中，其中 12 处是 URL 与文件路径
    （`ID_LookupTables/MHWS/ITEM_NAME_LOOKUP.json` · `https://cursey.github.io/...`）——
    那些**本来就不该单独进索引**，它们已经被所属单元以「名字」的形式概括了。

    判据：**既没有空白也没有中日韩字符的长串，是标识符不是散文。**
    """
    if "://" in s:
        return False
    has_space = any(c.isspace() for c in s)
    has_cjk = any("一" <= c <= "鿿" for c in s)
    return has_space or has_cjk


def _unindexed_long_strings(docs, min_len=40):
    """遍历所有 reference yaml 的**任意深度**，找出没进索引的长散文。

    返回 [(文件名, yaml 路径, 字符串)]。同时供守卫与兜底补漏使用 ——
    二者共用一次遍历，**守卫不可能在兜底没机会处理的情况下报警**。
    """
    corpus = "\n".join(d["text"] for d in docs) + "\n".join(d["title"] for d in docs)
    out = []

    def walk(node, path):
        if isinstance(node, str):
            s = node.strip()
            if len(s) >= min_len and _is_prose(s):
                # 取中段做探针 —— 开头常被构建器加前缀或改写，中段更可靠
                probe = s[len(s) // 4:][:30]
                if probe and probe not in corpus:
                    yield path, s
        elif isinstance(node, dict):
            for k, v in node.items():
                yield from walk(v, f"{path}.{k}" if path else str(k))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                yield from walk(v, f"{path}[{i}]")

    # 2026-08-18：这里原来有一行 `if p.name not in REF_BUILDERS: continue`
    #   —— 那让**这张"无条件兜底网"变成了有条件的**：
    #   一个**全新的 reference 文件**（还没写专用构建器）既不被分发表命中、
    #   也不被兜底网捞到 ⇒ **整份文件静默地一个单元都不进索引**。
    #   实际踩到：`toolchain-genealogy.yaml` 落盘后 reference 单元数一动不动。
    #   ⇒ 而这正是 F168 自己写下的判据在打自己：
    #     「只有**无条件**的兜底能覆盖我想不到的形态」——
    #     而"文件还没注册"恰好就是那种形态。
    #   判据（比这个 bug 更值得留）：
    #     **一张安全网如果只覆盖已登记的对象，它就不是安全网，是第二份登记表。**
    for p in sorted((ROOT / "reference").glob("*.yaml")):
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except Exception:
            continue
        for path, s in walk(data, ""):
            out.append((p.name, path, s))
    return out


def docs_from_index_gap_backfill(docs):
    """兜底补漏（F168）：把**任何**没进索引的长散文补成单元。

    为什么要这个、而不是继续给各个构建器补分支：
    同一个错型在本会话内复发了**三次**（F151 的散文说明 · flags 里只有
    observed_values 的条目 · tools.yaml 新增的三个字段）。
    判据：**同一错型复发第三次，就说明问题不是"漏了某个分支"，
    而是"我想不到的形态"** —— 只有无条件的兜底能覆盖它。

    这些单元的标题是从 yaml 路径生成的，**不如专用构建器好**。
    所以它是**安全网，不是设计目标**：守卫仍然会把它们列出来，
    提示"这里该写个专用构建器了"。
    """
    base_meta = {
        "knowledge_kind": "概念", "confidence": "已验证", "verified_by": "插件源码",
        "status": "current", "audience_level": "L4", "engine": [], "game": ["ALL"],
        "backfilled": True,
    }
    for fname, path, s in _unindexed_long_strings(docs):
        stem = fname.replace(".yaml", "")
        leaf = path.split(".")[-1].split("[")[0]
        yield {
            "uid": f"ref:{stem}#backfill-{path}",
            "kind": "reference",
            "title": f"{stem} · {path}",
            "text": s,
            "meta": dict(base_meta),
            "aliases": _dedup([leaf, leaf.replace("_", " "), path]),
            "source_file": f"reference/{fname}",
        }


def duplicate_uid_scan(docs):
    """uid 撞车扫描 —— 这是**纯机械**失败，所以拦提交。

    为什么必须是硬拦：jsonl 是行式的，重复 uid **写得进去也读得出来**，
    构建器不会报错、行数照样对得上。真正的损失发生在下游 ——
    任何按 uid 建字典的消费者（检索器的 id store、`export_kb.py`、
    评测台的 qrels 对表）只留下**最后**那一条，前面的静默消失。
    也就是说：库里明明有这条知识，检索永远拿不到，而所有计数都显示正常。

    2026-08-20 实际撞到的四处，恰好覆盖两种病因，修法不同:
      ① **构建器把非唯一的东西当了主键** —— `re-tex-formats.yaml` 的版本号
         uid 只取版本数字，而「一号多游戏」是这张表**记录在案的事实**
         （version_traps.same_number_different_game）。修法是 uid 带上 game key。
      ② **数据本身重了** —— tools.yaml 里 `mhr-tex-chopper` 写了两遍。
         修法是合并两行（合并前先逐字段比对：那两行携带的事实并不相同）。
    判据：uid 撞车**先怀疑 ①**，因为 ① 会一次撞出一批同构的，② 通常是孤例。

    只报 uid 与来源文件，不猜该怎么修 —— 判断类的东西留给人。
    """
    from collections import defaultdict
    seen = defaultdict(list)
    for d in docs:
        seen[d["uid"]].append(d)
    hits = []
    for uid, group in seen.items():
        if len(group) < 2:
            continue
        srcs = ", ".join(_dedup([g.get("source_file") or "?" for g in group]))
        titles = " | ".join(g.get("title", "") for g in group)
        hits.append(f"{uid} 出现 {len(group)} 次（来源 {srcs}）→ {titles}")
    return sorted(hits)


def preflight():
    """所有 YAML 必须可被机器解析。

    这道检查是被现实教出来的：tools.yaml / taxonomy.yaml / chain-versions.yaml
    都犯过同一类错误——顶层或列表里混入了同级的 mapping key，
    人读起来毫无问题，yaml.safe_load 直接报错。
    schema 文件必须同时是「给人看的文档」和「可解析的数据」。
    """
    bad = []
    for p in sorted((ROOT / "reference").glob("*.yaml")) + sorted((ROOT / "schema").glob("*.yaml")):
        try:
            yaml.safe_load(p.read_text(encoding="utf-8"))
        except Exception as e:
            bad.append(f"{p.relative_to(ROOT)}: {type(e).__name__} — {str(e).splitlines()[0]}")

    bad.extend(yaml_silent_misparse_scan())
    bad.extend(lexicon_alias_collision_scan())
    unconsumed = unconsumed_yaml_key_scan()
    edge_fatal, edge_dangling = atom_edge_target_scan()
    bad.extend(edge_fatal)
    bad.extend(atom_enum_scan())

    if bad:
        print("YAML preflight 失败，索引未构建：")
        for b in bad:
            print("   ✗", b)
        sys.exit(1)
    return edge_dangling, unconsumed


def main():
    edge_dangling, unconsumed = preflight()
    docs = []

    for p in sorted((ROOT / "knowledge" / "atoms").glob("*.md")):
        docs.append(parse_atom(p))
    n_atom = len(docs)

    for p in sorted((ROOT / "reference").glob("*.yaml")):
        builder = REF_BUILDERS.get(p.name)
        if builder is None:
            # 2026-08-18 改了措辞：原文写「**该表不会进索引**」——
            #   那句话在 2026-08-18 之前是对的，现在**不对了**：
            #   同日修掉了兜底网上的一个条件（它此前只捞已注册的文件），
            #   所以现在没有展开器的文件**会被兜底网捞进索引**，只是标题是自动生成的。
            #   ⇒ 一条守卫的**措辞**也会过期：它描述的后果被别处的修复改掉了。
            print(f" {p.name} 没有对应的展开器 —— 已由兜底网捞进索引，"
                  f"但**标题是自动生成的、结构信息丢失** ⇒ 该给它写一个展开器（F28 / F168）")
            continue
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        rel = str(p.relative_to(ROOT)).replace("\\", "/")
        docs.extend(builder(data, rel))
        # F151：散文说明走通用兜底，不依赖专用构建器记得处理
        docs.extend(docs_from_prose_notes(data, rel))

    # F168：先补漏、再检查。顺序很要紧 ——
    #    补漏后再跑守卫，剩下的报数就等于「该写专用构建器的地方」，而不是「丢数据的地方」。
    backfilled = list(docs_from_index_gap_backfill(docs))
    docs.extend(backfilled)

    prose_missing = prose_notes_reached_index_check(docs)
    attrib_hits = tool_author_attribution_scan()
    overclaim_hits = overclaimed_confidence_scan()
    vq_counts, vq_bad = verification_queue_report()

    # 悬挂引用检查：正文里的 [[id]] 是否都有对应单元
    uids = {d["uid"] for d in docs}
    atom_ids = {u.split(":", 1)[1] for u in uids if u.startswith("atom:")}
    dangling = set()
    for d in docs:
        for m in re.finditer(r"\[\[([a-z0-9_\-]+)\]\]", d["text"]):
            if m.group(1) not in atom_ids:
                dangling.add(m.group(1))
        # 2026-08-22 补第二种形态：正文里的 `→ some-atom-id`。
        #   起因是真踩了一次 —— `→ s4-chain-tuning-spring-and-shape-family`（真名 `...-feel`）
        #   躲过了全部四个守卫，因为上面那条正则只认双方括号。
        #   这一类**只报不拦**，与 [[ ]] 同档：判据里有「这串东西到底是不是想指一条原子」
        #   这一层判断（散文里会出现 `→ 0.5` 这种箭头），拿它拦提交会逼人改措辞迎合守卫。
        #   收窄面：必须以 s + 数字/下划线 开头（原子 id 的前缀约定），且长度 ≥ 8。
        for m in re.finditer(r"[→>]\s*(s[0-9_][a-z0-9_\-]{7,})", d["text"]):
            tid = m.group(1).rstrip("-")
            if tid not in atom_ids:
                dangling.add(tid)

    # uid 撞车必须在**写出之前**拦下：写出去的 jsonl 看不出病，
    #   行数、按类型计数、平均长度全部正常，只有下游按 uid 建字典时才悄悄丢条目。
    dup_uids = duplicate_uid_scan(docs)
    if dup_uids:
        print(f"uid 撞车 {len(dup_uids)} 处，索引未写出（纯机械失败，硬拦）：")
        for h in dup_uids:
            print("   ✗", h)
        print("  修法二选一：给 uid 补上区分符（构建器把非唯一字段当了主键），"
              "或合并重复的数据行（先逐字段比对，两行的事实可能不同）。")
        sys.exit(1)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")

    from collections import Counter
    kinds = Counter(d["kind"] for d in docs)
    print(f"索引单元 {len(docs)} 个 → {OUT.relative_to(ROOT)}")
    print(f"  按类型: {dict(kinds)}")
    print(f"  原子 {n_atom} / 非原子 {len(docs) - n_atom}"
          f"（这 {len(docs) - n_atom} 个此前完全不可检索 —— F28）")
    gaps = [d["uid"] for d in docs if d["meta"].get("is_gap")]
    if gaps:
        print(f"  其中 {len(gaps)} 个条目自身即「已知的未知」: {', '.join(g.split('#')[-1] for g in gaps)}")
    if dangling:
        # F166：与悬挂边同样分两类 —— 已登记的是缺口，未登记的才要查
        _planned = planned_atom_ids()
        reg = sorted(d for d in dangling if d in _planned)
        unreg = sorted(d for d in dangling if d not in _planned)
        if unreg:
            print(f"   悬挂正文引用 {len(unreg)} 条**未登记**"
                  f"（是笔误，或忘了登记进 planned-atoms.yaml）: {', '.join(unreg)}")
        if reg:
            print(f"  悬挂正文引用 {len(reg)} 条指向已登记的待写原子: {', '.join(reg)}")
    if unconsumed:
        # F129：数据写进了 yaml、构建器没读 —— 这是 F28 的细粒度复发
        print(f"   未被消费的 yaml 顶层 key {len(unconsumed)} 处（数据静默不进索引）:")
        for u in unconsumed:
            print(f"       {u}")
    # Phase 2/M1：待查证队列的落点 —— 「跑完队列」必须可检验，不能靠记忆
    pending = vq_counts.get("待查证", 0)
    settled = vq_counts.get("源码已定案", 0)
    testonly = vq_counts.get("只能实测", 0)
    unverifiable = vq_counts.get("不可验证", 0)
    total_q = pending + settled + testonly + unverifiable
    if total_q:
        # 2026-08-16：这一行**不再是绩效指标**，改读作流量计。
        #   旧读法「已出队 N/N，待查证 0」把「队列干净」当战果 —— 而沉淀提速的
        #   定义就是**往这个队列里放东西**。两者直接冲突，且冲突会以最坏的方式解决：
        #   接手的人为了守住「待查证 0」而**选择不写不确定的断言**，
        #   于是提速被一个指标无声地废掉，没人察觉。
        #   ⇒ 同纪律 79：不消音，重新归类。现在要看的是**两条腿**：
        #      ① 入队速度（沉淀产能）② 出队速度（裁定产能）—— 哪条慢哪条是瓶颈。
        print(f"  待查证队列 {total_q} 条（**流量计，不是战果**）: "
              f"待查证 {pending} · 源码已定案 {settled} · 只能实测 {testonly}"
              f" · 不可验证 {unverifiable}")
        print(f"       只能实测 {testonly} 条 = **只有作者能还的债**，"
              f"这一档才是当前瓶颈；别把「待查证 {pending}」读成成绩")
    if vq_bad:
        print(f"   verification_status 取值非法 {len(vq_bad)} 处:")
        for b in vq_bad:
            print(f"       {b}")

    # 反向依赖：撤回时的爆炸半径 + 快车道的准入量具（2026-08-16）
    fi = atom_fan_in_report()
    print(f"  扇入（撤回爆炸半径）| 硬扇入 = 入边 {fi['hard_total']} 条"
          f" · 软扇入 = 正文/yaml 引用 {fi['soft_total']} 条")
    print(f"       **叶子（入边 0）{len(fi['leaves'])} / current {fi['current']}**"
          f" —— 撤回只动一个文件 ⇒ **提速放量只该放在这一档**")
    if fi["hubs"]:
        print(f"       枢纽（入边 ≥4）{len(fi['hubs'])} 条 —— 撤回会让别处的图扩展静默空转:")
        for aid, h, s in fi["hubs"][:8]:
            print(f"         入边 {h:>3} · 软引 {s:>3} ← {aid}")
        if len(fi["hubs"]) > 8:
            print(f"         …… 其余 {len(fi['hubs']) - 8} 条")
    if fi["risky"]:
        print(f"  **高扇入 × 弱来源** {len(fi['risky'])} 条 —— **期望损失最大的一格**"
              f"（不是「可能错」，是「错了会塌一片」）。补来源按这张表排，别按 stage 顺序:")
        for aid, h, s in fi["risky"][:10]:
            print(f"         入边 {h:>3} · 软引 {s:>3} · {aid}")
        if len(fi["risky"]) > 10:
            print(f"         …… 其余 {len(fi['risky']) - 10} 条")
    # F184：verified_by 的取值也要守 —— 我写了 14 次 `本项目作者` 没人报错
    vb_bad = verified_by_value_scan()
    if vb_bad:
        print(f"   verified_by 取值非法 {len(vb_bad)} 处:")
        for b in vb_bad:
            pass
    # 2026-08-20：文档约定与表格完整性两条 —— 都只报不拦
    pict, pict_keep = pictograph_convention_scan()
    if pict_keep:
        print(f"  彩色象形字符 {len(pict_keep)} 个文件**有意保留** —— 两类："
              f"被引者的署名/原话（剥了等于篡改署名）· 评测集的标注字段"
              f"（量具本体，别做机械 pass）。归类，不消音:")
        for h in pict_keep:
            print(f"       {h}")
    if pict:
        print(f"  **彩色象形字符残留 {len(pict)} 个文件**"
              f"（CLAUDE.md 文档写作约定；判据是彩色象形 vs 单色记号）:")
        for h in pict[:12]:
            print(f"       {h}")
        if len(pict) > 12:
            print(f"       …… 其余 {len(pict) - 12} 个文件")
    empt = emptied_table_column_scan()
    if empt:
        print(f"  **表格整列全空 {len(empt)} 处**（表头还在、语义没了 —— 剥符号剥过头的形状）:")
        for h in empt[:12]:
            print(f"       {h}")
        if len(empt) > 12:
            print(f"       …… 其余 {len(empt) - 12} 处")
    ternary_collapse = python_ternary_marker_collapse_scan()
    if ternary_collapse:
        print(f"  **`.py` 三元表达式塌成同值 {len(ternary_collapse)} 处**"
              f"（同一类剥符号事故，只是发生在运行时才生成的报表里）:")
        for h in ternary_collapse[:12]:
            print(f"       {h}")
        if len(ternary_collapse) > 12:
            print(f"       …… 其余 {len(ternary_collapse) - 12} 处")
    enum_bad = enum_field_value_scan()
    if enum_bad:
        print(f"  **枚举字段取值越界 {len(enum_bad)} 处**（分类维度越界 ⇒ 按该维度过滤会静默漏掉）:")
        for b in enum_bad[:12]:
            print(f"       {b}")
        if len(enum_bad) > 12:
            print(f"       …… 其余 {len(enum_bad) - 12} 条")
    if vb_bad:
        for b in vb_bad:
            print(f"       {b}")
    # 纪律 67：**id 前缀在说谎** —— 报出来不是为了让人去修（id 永久不可改），
    #   是为了让读者与作答 agent 别把 `s4-` 读成「这条讲物理」。只报不拦，见函数注释。
    idst = id_prefix_vs_stage_scan()
    if idst["未登记"]:
        # 表头里的「未登记」是**测试的锚点**（`test_id_stage_scan.py` 按它断言），
        #   与桶名一字不差。此前表头写「未裁定」而桶名是「未登记」，反向测试当场抓到 ——
        #   两个词指同一件事，但**没有任何东西把它们绑在一起**。
        print(f"  **id 前缀与 stage 不符 {len(idst['未登记'])} 处未登记**（即尚未裁定；"
              f"`s4-` 在库里读作「物理」—— 前缀会被当成内容用，纪律 67）:")
        for s in idst["未登记"]:
            print(f"       {s}")
        print(f"       ⇒ id **永久不可改**（改名等于新原子，几百处交叉引用）。"
              f"裁定后登记进 `_ID_STAGE_LEGACY` 并写明理由，或改 stage —— 别删守卫（纪律 79）")
    if idst["已登记"]:
        print(f"  id 前缀与 stage 不符 {len(idst['已登记'])} 处**已裁定：stage 才是权威**"
              f"（登记 ≠ 免检，是**可复核的声明**，所以照样列出来）:")
        for s in idst["已登记"]:
            print(f"       {s}")
    if idst["前缀不认识"]:
        print(f"   id 前缀映射不到任何 stage {len(idst['前缀不认识'])} 处"
              f"（taxonomy 加了阶段而 id 没跟上，或前缀是笔误 —— 不静默放过）:")
        for s in idst["前缀不认识"]:
            print(f"       {s}")
    if idst["stage 判不了"]:
        print(f"   `stage` 缺失或越界，前缀无从判断 {len(idst['stage 判不了'])} 处:")
        for s in idst["stage 判不了"]:
            print(f"       {s}")
    if idst["id 与文件名不一致"]:
        print(f"   frontmatter `id:` 与文件名不一致 {len(idst['id 与文件名不一致'])} 处"
              f"（索引与 `[[...]]` 只认文件名 ⇒ `id:` 那一侧是死字段，改了没人知道）:")
        for s in idst["id 与文件名不一致"]:
            print(f"       {s}")
    # F186：加来源时别把档位覆盖掉 —— verified_by 取最强，不取最近
    vb_weak = verified_by_vs_sources_scan()
    if vb_weak:
        print(f"   verified_by 弱于 source 能推出的最强档 {len(vb_weak)} 处:")
        for b in vb_weak[:8]:
            print(f"       {b}")
        if len(vb_weak) > 8:
            print(f"       …… 其余 {len(vb_weak) - 8} 条")
    side = supports_side_evidence_report()
    if side:
        print(f"  来源自称只支撑旁证 {len(side)} 处（**可复核的主张**，不是免检）:")
        for s in side:
            print(f"       {s}")
    # F192：缺口登记表自己的两个病 —— 过期登记 · 别名召不回
    stale_gaps = stale_gap_registration_scan()
    if stale_gaps:
        print(f"  缺口登记已过期（原子其实已存在）{len(stale_gaps)} 处:")
        for s in stale_gaps:
            print(f"       {s}")
    gap_noalias = gap_without_aliases_scan()
    if gap_noalias:
        print(f"   缺口登记缺 `aliases`（自然提问召不回）{len(gap_noalias)} 处:")
        for s in gap_noalias[:8]:
            print(f"       {s}")
        if len(gap_noalias) > 8:
            print(f"       …… 其余 {len(gap_noalias) - 8} 条")
    # 2026-08-18：第三个病 —— 必填的 grep_evidence 从来没人查
    gap_nogrep = gap_without_grep_evidence_scan()
    if gap_nogrep:
        print(f"   缺口登记缺 `grep_evidence`（本表声明必填，此前无守卫）{len(gap_nogrep)} 处:")
        for s in gap_nogrep[:8]:
            print(f"       {s}")
        if len(gap_nogrep) > 8:
            print(f"       …… 其余 {len(gap_nogrep) - 8} 条")
        print("       这一档默认视为**未经检验** —— 08-18 实测：凭印象判「库里缺」的错误率 5/20")
    # Phase 2/M6：真正需要外部证据的队列（F182）
    mrq = manual_review_queue()
    todo = mrq["④待核"]
    if todo:
        from collections import Counter as _C2
        eng = _C2("RE" if "RE_Engine" in a["engine"] else "MT" for a in todo)
        fmts = _C2(f for a in todo for f in (a["format"] or ["(无)"]))
        must = sum(1 for a in todo if a["necessity"] == "必须")
        print(f"  需外部证据 {len(todo)} 条（Phase 2/M6）: "
              f"RE 侧 {eng.get('RE', 0)} · MT 侧 {eng.get('MT', 0)} · 其中 necessity=必须 {must}")
        print(f"       主要格式: " + " · ".join(f"{f} {n}" for f, n in fmts.most_common(4)))
        print(f"       其余分类: " + " · ".join(f"{k} {len(v)}" for k, v in mrq.items() if k != "④待核"))
    if overclaim_hits:
        # F159：可靠性债 —— 只报不拦，Phase 2/M2 的清单
        print(f"  `已验证` 但单来源且无硬来源 {len(overclaim_hits)} 条"
              f"（可靠性债，Phase 2/M2 待清）:")
        for o in overclaim_hits[:8]:
            print(f"       {o}")
        if len(overclaim_hits) > 8:
            print(f"       …… 其余 {len(overclaim_hits) - 8} 条")
    if attrib_hits:
        # F155：内容层的权威误标 —— 结构类守卫全都抓不到
        print(f"   `工具作者` 档归属可疑 {len(attrib_hits)} 处（可能把领域判断升了档）:")
        for a in attrib_hits:
            print(f"       {a}")
    if backfilled:
        # F168：这些是被兜底救回来的 —— 数据没丢，但标题是从 yaml 路径生成的，
        #    检索质量不如专用构建器。数字持续偏大就说明该给那张表写专用构建器了。
        print(f"  兜底补漏 {len(backfilled)} 段长散文（数据已进索引，但标题是自动生成的）:")
        from collections import Counter as _C
        for f, n in _C(d["source_file"] for d in backfilled).most_common():
            print(f"       {n:3d}  {f}")
    if prose_missing:
        # F151：这条是构建后的**反向验证**，比静态 key 扫描强
        print(f"   散文说明没进索引 {len(prose_missing)} 处（通用兜底失效了）:")
        for m in prose_missing:
            print(f"       {m}")
    if edge_dangling:
        # F114：边悬挂比正文断链危险 —— 正文断链读者看得见，边断了只是少召回几条。
        # F166：分成两类。**已登记在 reference/planned-atoms.yaml 的是缺口，不是错**
        #    —— 那些目标已经作为「已知的未知」单元进了索引，边不再静默空转。
        #    没登记的才是笔误或漏登记，那一类要修。
        planned = planned_atom_ids()
        registered = sorted(e for e in edge_dangling
                            if e.rsplit("--> ", 1)[-1].strip() in planned)
        unknown = sorted(e for e in edge_dangling if e not in set(registered))
        if unknown:
            print(f"   悬挂**边** {len(unknown)} 条**未登记**"
                  f"（图扩展时静默空转 —— 是笔误，或忘了登记进 planned-atoms.yaml）:")
            for e in unknown:
                print(f"       {e}")
        if registered:
            print(f"  悬挂边 {len(registered)} 条指向**已登记的待写原子**"
                  f"（缺口已可检索，非错误 —— Phase 2/M4）:")
            for e in registered:
                print(f"       {e}")

    avg = sum(len(d["text"]) for d in docs) // max(len(docs), 1)
    print(f"  平均文本长度 {avg} 字符")
    return 0


if __name__ == "__main__":
    sys.exit(main())
