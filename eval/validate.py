#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""评测集一致性校验。

检查：
  1. JSON 合法、id 唯一且格式为 q###
  2. must_hit / helpful / must_not_hit 引用的条目 ID 都存在
  3. 字段取值合法（对齐 schema/taxonomy.yaml）
  4. must_hit 与 must_not_hit 无交集（must_hit 可为空的两种情形：gap / 纯澄清型）
  5. must_hit 里不含 retracted 条目（superseded 允许，但会提示）
  6. 分层是否均衡（origin / alias_covered / level / stage）

用法：python eval/validate.py
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent

def warn_if_hooks_missing():
    """提交钩子装没装。

    `.githooks/` 进版本库，但把它接上去的 `core.hooksPath` 是**本地配置**——
    新克隆下来是没有钩子的，而且不会有任何提示。
    这个函数就是那个洞的兜底：谁手跑检查，谁就会被告知。
    反向测试要构造「修复被回退」的形态。
    """
    import subprocess
    if not (ROOT / ".githooks").is_dir():
        return
    try:
        cur = subprocess.run(["git", "config", "--get", "core.hooksPath"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except Exception:
        return
    if cur != ".githooks":
        print("提交钩子未装 —— 提交时不会自动跑检查，全靠你记得手跑。")
        print("  装：python pipeline/install_hooks.py")
        print()

ENTRIES = ROOT / "knowledge" / "entries"
QUERIES = ROOT / "eval" / "queries.jsonl"

STAGES = {
    "S0_env", "S_extract", "S1_pose", "S2_skeleton", "S3_vertexgroup", "S4_physics",
    "S5_material", "S6_export", "S7_package", "S_use", "S8_ingame", "S9_advanced",
}
ENGINES = {"RE_Engine", "MT_Framework"}
LEVELS = {"L1", "L2", "L3", "L4", "L5"}
ORIGINS = {"synthetic", "real"}
# dimension: 对齐 taxonomy.clarification_rules；"other" 表示尚未纳入枚举的维度
# symptom（2026-08-18 落 B 站判定时补）：**现象本身没说清**，该问的是
#   「报错原文 / 卡在哪一步」，而不是消歧某个元数据轴。
#   这条规则 taxonomy.clarification_rules 里**早就有**（"检索置信度低且提问未含任何
#   lexicon 术语"），只是从来没有查询用到它，所以一直没获得名字。
#   不加它的后果是 6 条真实的「信息不足」题全落到 `other` 并各报一条
#   "待补的 schema 缺口" 提示 —— 那会把提示训练成噪音（不消音，但也别乱报）。
#   而它同时是个真发现：**澄清维度原本是为"消歧元数据"设计的
#   （哪个游戏/哪个时代/哪个部位），而真实的含糊提问缺的是"到底发生了什么"。**
DIMENSIONS = {"game", "engine_generation", "asset_type", "engine", "era", "route",
              "symptom", "other"}
REQUIRED = {"id", "q", "origin", "level", "must_hit", "alias_covered"}


def load_entries():
    """返回 ({entry_id: (status, confidence, verified_by)}, frontmatter 错误列表)。

    同一个道理：这里原先是 `split("---")[1]` + 正则抠字段，
    **从不调用 yaml.safe_load**。于是一篇 frontmatter 语法坏掉的条目
    （典型：双引号标量里又写了裸的 ASCII 双引号）在这里照样能被正则读出
    status/confidence，validate.py 打印「校验全部通过」，
    而 pipeline/build_index.py 在同一篇上直接 ParserError 崩掉。
    **一个在坏输入上「通过」的检查，比没有检查更糟** —— 它把故障消音了。

    现在改成真解析：任何一篇 frontmatter 解析不了，就是一条**硬错误**，
    并带上文件名与解析器原文。
    """
    out, errs = {}, []
    for p in sorted(ENTRIES.glob("*.md")):
        rel = p.relative_to(ROOT).as_posix()
        raw = p.read_text(encoding="utf-8")
        parts = raw.split("---", 2)
        if len(parts) < 3 or parts[0].strip():
            errs.append(f"{rel}: 缺少 YAML frontmatter（文件应以 `---` 开头并以 `---` 闭合）")
            continue
        try:
            fm = yaml.safe_load(parts[1])
        except yaml.YAMLError as e:
            errs.append(f"{rel}: frontmatter YAML 解析失败 — "
                        f"{type(e).__name__}: {str(e).strip()}")
            continue
        if fm is None:
            fm = {}
        if not isinstance(fm, dict):
            errs.append(f"{rel}: frontmatter 解析出来不是映射（得到 {type(fm).__name__}）")
            continue

        def field(name):
            v = fm.get(name)
            return "?" if v is None else str(v).strip()

        out[p.stem] = (field("status"), field("confidence"), field("verified_by"))
    return out, errs


def main():
    warn_if_hooks_missing()
    entries, fm_errors = load_entries()
    errors, warnings = list(fm_errors), []
    rows, seen = [], set()

    for lineno, line in enumerate(QUERIES.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            q = json.loads(line)
        except json.JSONDecodeError as e:
            errors.append(f"L{lineno}: JSON 解析失败 — {e}")
            continue
        rows.append(q)

        qid = q.get("id", f"<L{lineno}>")
        for f in REQUIRED - q.keys():
            errors.append(f"{qid}: 缺必填字段 {f}")
        if not re.fullmatch(r"q\d{3}", str(qid)):
            errors.append(f"{qid}: id 格式应为 q###")
        if qid in seen:
            errors.append(f"{qid}: id 重复")
        seen.add(qid)

        if q.get("origin") not in ORIGINS:
            errors.append(f"{qid}: origin='{q.get('origin')}' 非法")
        if q.get("level") not in LEVELS:
            errors.append(f"{qid}: level='{q.get('level')}' 非法")
        if q.get("stage") is not None and q["stage"] not in STAGES:
            errors.append(f"{qid}: stage='{q['stage']}' 非法")
        if q.get("engine") is not None and q["engine"] not in ENGINES:
            errors.append(f"{qid}: engine='{q['engine']}' 非法")
        if not isinstance(q.get("alias_covered"), bool):
            errors.append(f"{qid}: alias_covered 必须是布尔值")

        # must_hit 允许为空的**两种**正当情形：
        #   ① 无答案型（gap=true）——库里没有答案，但必须说明缺什么；
        #   ② **纯澄清型**（expect_clarification 且 must_hit 为空）——
        #      正确输出只有一个反问，没有任何该命中的条目。
        #      F96：此前所有 expect_clarification 的题都同时带 must_hit，
        #      所以「must_hit 必填」这个假设一直没被暴露。q086（裸「棋盘格」）是第一条纯澄清题。
        is_gap = bool(q.get("gap"))
        is_pure_clarify = bool(q.get("expect_clarification")) and not q.get("must_hit")
        # 第三种正当情形：**通识可答**（2026-08-18 落 B 站判定时补）。
        #   作者对 q0071 的批注定了这一档：「通用类知识也是 agent 负责的一部分，
        #   只不过**不会记录在知识库内作为条目**而已。」
        #   ⇒ **不入库 ≠ 不评测**：agent 会被问到，就该测；但正确行为是
        #     用模型自身的通用知识答对，不是去库里检索。
        #   与 gap 的区别是**方向相反**，别混：
        #     · gap  = 库里没有，正确行为是**承认不知道**
        #     · 通识 = 库里没有**且不该有**，正确行为是**正常答出来**
        is_general = bool(q.get("general_knowledge"))
        if not q.get("must_hit") and not is_gap and not is_pure_clarify and not is_general:
            errors.append(f"{qid}: must_hit 为空且未标 gap=true / general_knowledge=true，"
                          f"也没有 expect_clarification")
        # 检查：这两档在语义上互斥 —— 「不该有条目」和「该命中条目」不能同时成立。
        # 这条是**可判定**的，所以做成硬错误而不是提示。
        if is_general and q.get("must_hit"):
            errors.append(f"{qid}: general_knowledge=true 却有 must_hit "
                          f"{q['must_hit']} —— 这两档互斥：通识题的正确行为是模型自己答，"
                          f"若确实该命中某个条目，那它就不是通识题")
        if is_general and is_gap:
            errors.append(f"{qid}: general_knowledge 与 gap 同时为真 —— 前者是"
                          f"「不该有条目、正常答」，后者是「该有但没有、要承认不知道」，方向相反")
        if is_general and not q.get("note"):
            errors.append(f"{qid}: general_knowledge=true 必须在 note 里写明"
                          f"**为什么这条不该入库**（否则将来会有人把它写成条目）")
        if is_gap and not q.get("gap_note"):
            errors.append(f"{qid}: gap=true 必须填 gap_note（说明缺哪一条）")
        if is_pure_clarify and not q.get("helpful"):
            warnings.append(f"{qid}: 纯澄清型查询 —— 建议在 helpful 里列出"
                         f"「澄清之后可能命中的条目」，否则无法评估澄清是否问对了方向")

        # 条目引用存在性
        for field in ("must_hit", "helpful", "must_not_hit"):
            for aid in q.get(field) or []:
                if aid not in entries:
                    errors.append(f"{qid}.{field}: 条目 '{aid}' 不存在")

        # must_hit 与 must_not_hit 不能交叠
        overlap = set(q.get("must_hit") or []) & set(q.get("must_not_hit") or [])
        if overlap:
            errors.append(f"{qid}: must_hit 与 must_not_hit 交叠 — {sorted(overlap)}")

        # 生命周期状态
        for aid in q.get("must_hit") or []:
            st, conf, vby = entries.get(aid, ("?", "?", "?"))
            if st == "retracted":
                errors.append(f"{qid}: must_hit 含 retracted 条目 '{aid}'（撤回=从未正确，不可作为答案）")
            elif st == "superseded":
                warnings.append(
                    f"{qid}: must_hit 含 superseded 条目 '{aid}' — "
                    "仅当任务本身是「识别旧做法」时才正当，请确认 note 已说明"
                )
            # F130：**用未证实的断言当标准答案**，是最贵的一类标注错误。
            #    错条目可以撤回；错的 must_hit 会**静默污染此后每一次检索测量** ——
            #    `q038` 就是这样：它的 must_hit 是一条领域作者后来判定为错的断言，
            #    而我拿它的名次提升当成了「迁移有效」的证据。
            #    有些情形是正当的（症状条目「这是疑难杂症」本身就是正确答案；
            #    「会不会封号」本来就没有已验证答案），所以这里是**提示 + 要求写明豁免理由**，
            #    不是硬失败。
            elif conf != "已验证" and not q.get("must_hit_unverified_ok"):
                warnings.append(
                    f"{qid}: must_hit 的 '{aid}' 是 confidence={conf} / verified_by={vby} "
                    f"—— 拿未证实的断言当标准答案。若正当（如症状条目本身就该答"
                    f"「这是疑难杂症」），请加 must_hit_unverified_ok 说明理由"
                )

        ec = q.get("expect_clarification")
        if ec is not None:
            if not isinstance(ec, dict) or "dimension" not in ec or "why" not in ec:
                errors.append(f"{qid}: expect_clarification 需含 dimension 与 why")
            elif ec["dimension"] not in DIMENSIONS:
                errors.append(f"{qid}: clarification dimension='{ec['dimension']}' 非法")
            elif ec["dimension"] == "other":
                warnings.append(
                    f"{qid}: clarification dimension='other' — "
                    "该维度尚未进 taxonomy.dimension_enum，是待补的 schema 缺口"
                )

    # ── 报告 ──
    print(f"条目库: {len(entries)} 条    评测集: {len(rows)} 条查询\n")

    if errors:
        print(f"{len(errors)} 处错误")
        for e in errors:
            print("   ✗", e)
    else:
        print("校验全部通过")

    if warnings:
        print(f"\n {len(warnings)} 处提示")
        for w in warnings:
            print("   ·", w)

    # ── 分层统计（评测必须分层报告，此处先看分布是否均衡）──
    def dist(key, getter=None):
        g = getter or (lambda r: r.get(key))
        return dict(sorted(Counter(g(r) for r in rows).items(), key=lambda kv: str(kv[0])))

    print("\n── 分层分布 ──")
    print("origin       ", dist("origin"))
    print("alias_covered", dist("alias_covered"))
    print("level        ", dist("level"))
    print("stage        ", dist("stage"))
    print("engine       ", dist("engine"))
    print("需要澄清     ", dist(None, lambda r: bool(r.get("expect_clarification"))))
    print("含 must_not_hit", dist(None, lambda r: bool(r.get("must_not_hit"))))
    print("无答案型       ", dist(None, lambda r: bool(r.get("gap"))))
    print("通识可答     ", dist(None, lambda r: bool(r.get("general_knowledge"))))
    # 三档「must_hit 为空」的题必须分开算分（它们的正确行为互不相同，
    #   混在一起算 R@10 会把「该承认不知道」和「该自己答」当成同一种失败）
    _empty = [r for r in rows if not r.get("must_hit")]
    print(f"  ⤷ must_hit 为空共 {len(_empty)} 条 = 缺口 "
          f"{sum(1 for r in _empty if r.get('gap'))} · 通识 "
          f"{sum(1 for r in _empty if r.get('general_knowledge'))} · 纯澄清 "
          f"{sum(1 for r in _empty if r.get('expect_clarification') and not r.get('gap') and not r.get('general_knowledge'))}"
          f"  这三档的正确行为不同，别合并算分")

    # ── 缺口分析：真实查询暴露的知识空白，即「待写条目清单」──
    gaps = [r for r in rows if r.get("gap")]
    if gaps:
        real_gaps = [r for r in gaps if r["origin"] == "real"]
        real_all = [r for r in rows if r["origin"] == "real"]
        print(f"\n── 知识缺口 {len(gaps)} 条 ──")
        if real_all:
            pct = len(real_gaps) * 100 // len(real_all)
            print(f" 真实查询里 {len(real_gaps)}/{len(real_all)} ({pct}%) 命中知识缺口")
        for r in gaps:
            partial = "部分可答" if r.get("must_hit") else "完全无法回答"
            print(f"   [{r['id']}] {partial} — {r['gap_note']}")

    n_real = sum(1 for r in rows if r["origin"] == "real")
    n_uncov = sum(1 for r in rows if r.get("alias_covered") is False)
    print("\n── 覆盖度提醒 ──")
    print(f"真实查询: {n_real} 条", "" if n_real >= 15 else "← 建议补到 15+，绝对值指标必须以真实查询为准")
    print(f"alias 未覆盖: {n_uncov} 条", "" if n_uncov >= 5 else "← 建议补到 5+，这批才是检索泛化能力的真实读数")

    # 条目覆盖率：多少条目被至少一条查询指向
    touched = set()
    for r in rows:
        touched |= set(r.get("must_hit") or []) | set(r.get("helpful") or [])
    print(f"条目覆盖: {len(touched)}/{len(entries)} ({len(touched) * 100 // max(len(entries), 1)}%)")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
