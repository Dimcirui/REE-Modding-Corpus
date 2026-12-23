#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""spike-01 —— 检索评测台。

消费 `index/documents.jsonl`（检索器无关），跑多方案对比 + 消融，
按 origin / alias_covered / level / stage 分层报告。

## 为什么是这个形状

- **绝对值只看 20 条真实查询**（eval/README 陷阱一：合成查询会系统性高估 BM25，
  因为它们是从条目倒推的，借用了条目的词汇）。合成查询只用于方案间**相对**比较。
- **两个消融比四种方案对比更有信息量**：词表查询扩展开/关 · engine 标签过滤开/关。
  「元数据过滤常比检索算法更重要」这个判断必须被量出来，不能靠感觉。
- **must_hit 为空的查询不进 Recall/nDCG/MRR**，单独报。混进去会把无答案题洗成"高分"。

## 中文分词的处置（无 jieba）

采用 **CJK 字符二元组 + ASCII 标识符整词**：
CJK 连续段切 bigram（`物理骨骼` → `物理` `理骨` `骨骼`），
ASCII/数字/十六进制**整词保留**（`alphaCoef` `0x110` `bUseCMM` `MhBone_150`）。

这不是权宜之计 —— 本语料恰好是「中文叙述 + 英文字段名」的混合体，
**字段名整词保留比任何分词器都准**，而中文侧 bigram 在检索上与词级分词相当。
但它确实与生产环境的分词器不同，**方案间比较有效，绝对值需在换分词器后复核**。

用法：
    python eval/run_spike01.py                # 跑全部，写 eval/reports/
    python eval/run_spike01.py --retriever bm25     # 只跑一个方案
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "index" / "documents.jsonl"
QUERIES = ROOT / "eval" / "queries.jsonl"
LEXICON = ROOT / "schema" / "lexicon.yaml"
REPORTS = ROOT / "eval" / "reports"

K = 10                      # 截断深度。Recall@10 是主指标（下游有 LLM + 渐进式披露）
RRF_K = 60                  # RRF 的平滑常数，Cormack et al. 2009 的默认值

# ══════════════════════════════════════════════════════════════
# 分词
# ══════════════════════════════════════════════════════════════
CJK = r"㐀-䶿一-鿿豈-﫿"
_TOKEN_RE = re.compile(rf"[{CJK}]+|[0-9a-zA-Z_][0-9a-zA-Z_.\-]*")


def tokenize(text: str, *, cjk_bigram: bool = True, ascii_only: bool = False,
             split_ident: bool = True) -> list[str]:
    """CJK 段切 bigram（单字段保留原字），ASCII 标识符整词 + 子词。

    `split_ident` 是被 `q071` 教出来的（F118）：
    `Ch_Pl_Standard_Mt_12` 与库里的 `Ch_Pl_Standard_Mt` 在**字符串**上前 17 字符
    完全重叠，但整词化后是 `ch_pl_standard_mt_12` ≠ `ch_pl_standard_mt`
    —— **两个不同的 term id，BM25 匹配得 0 分**。
    BM25 只认 token 相等、不认字符串相似，所以重叠 17 字符与重叠 0 字符对它是同一件事。
    修法因此不是模糊匹配，而是**把字符串层面的重叠显式变成词项层面的重叠**：
    整词、`_ . -` 切出的子词、以及相邻子词的前缀，全部发出。
    """
    out: list[str] = []
    for m in _TOKEN_RE.finditer(text):
        s = m.group(0)
        if re.match(rf"[{CJK}]", s):
            if ascii_only:
                continue
            if not cjk_bigram or len(s) == 1:
                out.append(s)
            else:
                out.extend(s[i:i + 2] for i in range(len(s) - 1))
        else:
            t = s.lower().strip("._-")
            if not t:
                continue
            out.append(t)
            if split_ident:
                parts = [p for p in re.split(r"[._\-]+", t) if p]
                if len(parts) > 1:
                    out.extend(parts)
                    # 相邻子词连成的前缀：Ch_Pl_Standard_Mt_12 → ch_pl_standard_mt
                    for n in range(2, len(parts)):
                        out.append("_".join(parts[:n]))
    return out


def tok_mixed(t: str) -> list[str]:
    return tokenize(t)


def tok_mixed_nosplit(t: str) -> list[str]:
    """消融用：标识符不切子词（F118 之前的行为）。"""
    return tokenize(t, split_ident=False)


def tok_ident(t: str) -> list[str]:
    """只看 ASCII 标识符 —— 字段名/常数/文件名视角。"""
    return tokenize(t, ascii_only=True)


def tok_unigram(t: str) -> list[str]:
    """CJK 单字视角 —— 与 bigram 互补（召回宽、精度低）。"""
    return tokenize(t, cjk_bigram=False)


# ══════════════════════════════════════════════════════════════
# BM25
# ══════════════════════════════════════════════════════════════
# 不用 BM25 的教科书默认值 (k1=1.2, b=0.75)。见 F120 与报告「六、参数敏感性」。
# 本语料的文档长度极不均匀（参考表行 ~50 字符 vs 条目 ~2000+，均值 560），
# b=0.75 的长度归一化会系统性把**长条目**压到**短参考行**之下 ——
# 而"埋在正文表格里的结论"恰恰都在长条目里。
K1_DEFAULT, B_DEFAULT = 0.9, 0.3


class BM25:
    def __init__(self, corpus_tokens: list[list[str]], k1: float = K1_DEFAULT, b: float = B_DEFAULT):
        self.k1, self.b = k1, b
        self.N = len(corpus_tokens)
        self.dl = [len(t) for t in corpus_tokens]
        self.avgdl = sum(self.dl) / max(self.N, 1)
        self.tf: list[Counter] = [Counter(t) for t in corpus_tokens]
        df: Counter = Counter()
        for t in corpus_tokens:
            df.update(set(t))
        # Robertson/Sparck-Jones IDF，加 0.5 平滑；下限截到 0 避免高频词负分
        self.idf = {
            w: max(math.log((self.N - n + 0.5) / (n + 0.5) + 1.0), 0.0)
            for w, n in df.items()
        }
        self.postings: dict[str, list[int]] = defaultdict(list)
        for i, t in enumerate(self.tf):
            for w in t:
                self.postings[w].append(i)

    def score(self, q_tokens: list[str]) -> dict[int, float]:
        scores: dict[int, float] = defaultdict(float)
        for w in q_tokens:
            idf = self.idf.get(w)
            if not idf:
                continue
            for i in self.postings[w]:
                f = self.tf[i][w]
                denom = f + self.k1 * (1 - self.b + self.b * self.dl[i] / self.avgdl)
                scores[i] += idf * f * (self.k1 + 1) / denom
        return scores


# ══════════════════════════════════════════════════════════════
# 语料
# ══════════════════════════════════════════════════════════════
class Corpus:
    def __init__(self):
        self.docs = [json.loads(l) for l in DOCS.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.uids = [d["uid"] for d in self.docs]
        self.pos = {u: i for i, u in enumerate(self.uids)}
        # 检索文本 = title + aliases + text。aliases 是我们手填的，
        # 所以 alias_covered 的分层读数才是必须的（陷阱二）。
        self.raw = [
            "\n".join([d.get("title") or "", " ".join(d.get("aliases") or []), d.get("text") or ""])
            for d in self.docs
        ]
        self.engines = [set(d["meta"].get("engine") or []) for d in self.docs]
        self.status = [d["meta"].get("status") for d in self.docs]
        self.kind = [d["kind"] for d in self.docs]
        self._bm25: dict[str, BM25] = {}

    def bm25(self, name: str, tok) -> BM25:
        if name not in self._bm25:
            self._bm25[name] = BM25([tok(t) for t in self.raw])
        return self._bm25[name]


# ══════════════════════════════════════════════════════════════
# 词表（查询扩展 + engine 推断 + 同形词标记）
# ══════════════════════════════════════════════════════════════
class Lexicon:
    def __init__(self):
        d = yaml.safe_load(LEXICON.read_text(encoding="utf-8")) or {}
        self.terms = d.get("terms") or []
        self.engine_markers = d.get("engine_markers") or {}
        self.era_markers = d.get("era_markers") or {}
        self.ambiguous = {
            str(a)
            for t in self.terms if t.get("ambiguous_across_engines")
            for a in (t.get("aliases") or []) + [t.get("canonical")]
        }

    def expand(self, q: str) -> str:
        """命中任一 alias/canonical → 把该条目的 canonical + 全部 aliases 拼进查询。

        这是「词表查询扩展」消融的实现。注意它是**双向**的：
        用户说黑话补上正名，说正名补上黑话。
        """
        add: list[str] = []
        low = q.lower()
        for t in self.terms:
            surface = [t.get("canonical")] + list(t.get("aliases") or [])
            surface = [str(s) for s in surface if s]
            if any(s.lower() in low for s in surface):
                add.extend(surface)
        return q + (" " + " ".join(add) if add else "")

    def infer_engine(self, q: str) -> set[str]:
        low = q.lower()
        hit = set()
        for eng, marks in self.engine_markers.items():
            for m in marks:
                if str(m).lower() in low:
                    hit.add(eng)
        return hit

    def hits_ambiguous(self, q: str) -> bool:
        low = q.lower()
        return any(str(a).lower() in low for a in self.ambiguous)

    def asks_about_legacy(self, q: str) -> bool:
        """提问是否在**主动询问旧做法** —— 决定 superseded 该不该被压低。

        这是 spike-01 计划里那句「用 `toolchain_era` + `status` 的过时度项
        替换 Ebbinghaus 遗忘衰减」的落地判据。

        **措辞纠正（2026-08-18）**：计划里写的是 `toolchain_era` + `status`，
        而**本函数与下游打分实际读的是**：
          · 条目的 `status`（current / superseded / retracted）—— 见 `run()` 里的 `bucket()`
          · **查询侧**的 `era_markers`（lexicon 里的词面标记，见下方 `self.era_markers`）
        **条目上那个 `toolchain_era` 字段，检索代码一行都没读。**
        ⇒ 它不是没用，是**消费方在别处**：`eval/ask.py` 把它连同其他元数据一起
          递给作答的 agent，由 agent 判断过时 —— 即「机制」在提示层，不在检索层。
        别再把这两处混着写：**说「检索用了 toolchain_era」是错的。**

        关键在于它**必须是查询条件的**：
        `q090`（「旧教程说加贴图要把偏移加 0x110」）里 superseded 排第一是**对的**，
        `q091`（「我想给材质多加一张发光贴图」）里排第一就是**错的**。
        同一个条目、同一个名次，对与错取决于提问者在问什么。
        """
        low = q.lower()
        if any(str(m).lower() in low for m in (self.era_markers.get("legacy_279") or [])):
            return True
        return any(w in q for w in ("旧教程", "老教程", "旧文", "以前的教程", "过时",
                                    "旧版", "老版本", "旧插件", "旧方法", "旧做法"))


# ══════════════════════════════════════════════════════════════
# 检索方案
# ══════════════════════════════════════════════════════════════
def rrf_fuse(rankings: list[list[int]], k: int = RRF_K) -> list[int]:
    """Reciprocal Rank Fusion —— 按**名次**融合，不看分数。

    选它而不是加权分数相加的理由：不同方案的分数不同量纲，
    归一化本身就要引入一个没有依据的超参。RRF 只需要名次。
    """
    s: dict[int, float] = defaultdict(float)
    for r in rankings:
        for rank, i in enumerate(r, 1):
            s[i] += 1.0 / (k + rank)
    return [i for i, _ in sorted(s.items(), key=lambda kv: (-kv[1], kv[0]))]


class Retriever:
    def __init__(self, name: str, desc: str, fn):
        self.name, self.desc, self.fn = name, desc, fn

    def run(self, q: str, depth: int) -> list[int]:
        return self.fn(q, depth)


def build_neural_retrievers(c: Corpus, lexical: dict[str, Retriever], verbose: bool = True
                      ) -> tuple[dict[str, Retriever], list[str]]:
    """dense / ColBERT / RRF 混合。装不上就返回空 dict + 原因，词法方案照跑。"""
    notes: list[str] = []
    out: dict[str, Retriever] = {}
    try:
        import retrievers_neural as N
    except Exception as e:
        return {}, [f"retrievers_neural 导入失败：{type(e).__name__}: {e}"]

    ok, why = N.available()
    if not ok:
        return {}, [f"dense / ColBERT 均跳过 —— torch/sentence-transformers 不可用（{why}）"]

    dense = N.DenseIndex(c.raw, verbose=verbose)
    out["dense"] = Retriever("dense", f"双编码器 `{N.MODEL_NAME}` · cosine（不切块）",
                       lambda q, d: dense.rank(q, d))

    bm = lexical["bm25"]

    def rrf_hybrid(q, d):
        deep = max(d * 5, 50)
        return rrf_fuse([bm.run(q, deep), dense.rank(q, deep)])[:d]

    out["rrf-hybrid"] = Retriever("rrf-hybrid", "**RRF 混合**：BM25 + dense（计划里的第三个方案）",
                            rrf_hybrid)

    cok, cwhy = N.colbert_available()
    if cok:
        cb = N.ColbertIndex(c.raw, verbose=verbose)
        out["colbert"] = Retriever(
            "colbert",
            f"后期交互 MaxSim（`{N.MODEL_NAME}` colbert 向量，文档截断 "
            f"{N.COLBERT_DOC_MAXLEN} token）",
            lambda q, d: cb.rank(q, d))

        # 级联：BM25 出候选、ColBERT 重排。
        # 这是**无标签**的架构 —— 与"按 gap 标签路由"不同，后者是在偷看答案。
        # 召回上界由 BM25 决定（候选池 = BM25 top-N），所以它天然保住 BM25 的召回。
        CAND = 50

        def cascade(q, d):
            cand = bm.run(q, CAND)
            if not cand:
                return []
            local = cb.rerank_subset(q, cand)      # 传下标，直接切缓存
            return [cand[j] for j in local][:d]

        out["bm25→colbert"] = Retriever(
            "bm25→colbert",
            f"**级联**：BM25 出 top-{CAND} 候选 → ColBERT 重排"
            f"（只有 **@{CAND} 的召回**继承 BM25，@10 不继承 —— 见结论 8）",
            cascade)
    else:
        notes.append(f"ColBERT 跳过 —— 需要 FlagEmbedding（{cwhy}）。"
                     f"注意：拿双编码器的 token 向量硬凑 MaxSim **算不上 ColBERT**，"
                     f"所以此处不做替代实现")
    return out, notes


def build_retrievers(c: Corpus) -> dict[str, Retriever]:
    bm_mixed = c.bm25("mixed", tok_mixed)
    bm_nosplit = c.bm25("nosplit", tok_mixed_nosplit)
    bm_ident = c.bm25("ident", tok_ident)
    bm_uni = c.bm25("unigram", tok_unigram)

    def rank(bm: BM25, tok, q: str, depth: int) -> list[int]:
        sc = bm.score(tok(q))
        return [i for i, _ in sorted(sc.items(), key=lambda kv: (-kv[1], kv[0]))][:depth]

    def bm25_mixed(q, d):
        return rank(bm_mixed, tok_mixed, q, d)

    def bm25_ident(q, d):
        return rank(bm_ident, tok_ident, q, d)

    def bm25_uni(q, d):
        return rank(bm_uni, tok_unigram, q, d)

    def rrf_lex(q, d):
        deep = max(d * 5, 50)
        return rrf_fuse([bm25_mixed(q, deep), bm25_ident(q, deep), bm25_uni(q, deep)])[:d]

    def bm25_nosplit(q, d):
        return rank(bm_nosplit, tok_mixed_nosplit, q, d)

    return {
        "bm25": Retriever("bm25", "BM25 · CJK bigram + 标识符整词**及子词**（基线方案）", bm25_mixed),
        "bm25-nosplit": Retriever("bm25-nosplit", "同上但**标识符不切子词** —— F118 的对照", bm25_nosplit),
        "bm25-ident": Retriever("bm25-ident", "BM25 · 只看 ASCII 标识符（字段名/常数视角）", bm25_ident),
        "bm25-uni": Retriever("bm25-uni", "BM25 · CJK 单字（召回宽、精度低）", bm25_uni),
        "rrf-lex": Retriever("rrf-lex", "RRF 融合三个词形视角（bigram + 标识符 + 单字）", rrf_lex),
    }


# ══════════════════════════════════════════════════════════════
# 度量
# ══════════════════════════════════════════════════════════════
GAIN_MUST, GAIN_HELP = 3.0, 1.0


def dcg(gains: list[float]) -> float:
    return sum(g / math.log2(r + 1) for r, g in enumerate(gains, 1))


def evaluate_one(q: dict, ranked_uids: list[str]) -> dict | None:
    """None = 本条不参与主指标（must_hit 与 helpful 都空）。"""
    must = set(q.get("must_hit") or [])
    help_ = set(q.get("helpful") or [])
    if not must and not help_:
        return None
    top = ranked_uids[:K]
    top_ids = [u.split(":", 1)[1] for u in top]

    hit_must = must & set(top_ids)
    recall = len(hit_must) / len(must) if must else None

    gains = [GAIN_MUST if i in must else (GAIN_HELP if i in help_ else 0.0) for i in top_ids]
    ideal = sorted([GAIN_MUST] * len(must) + [GAIN_HELP] * len(help_), reverse=True)[:K]
    ndcg = dcg(gains) / dcg(ideal) if ideal else None

    rr = 0.0
    for r, i in enumerate(top_ids, 1):
        if i in must:
            rr = 1.0 / r
            break

    return {"recall": recall, "ndcg": ndcg, "mrr": rr if must else None,
            "hit_must": sorted(hit_must), "missed": sorted(must - hit_must)}


def false_positive(q: dict, ranked_uids: list[str]) -> tuple[int, int] | None:
    """must_not_hit 被命中数 / must_not_hit 总数。"""
    bad = set(q.get("must_not_hit") or [])
    if not bad:
        return None
    top_ids = {u.split(":", 1)[1] for u in ranked_uids[:K]}
    return len(bad & top_ids), len(bad)


# ══════════════════════════════════════════════════════════════
# 一次运行
# ══════════════════════════════════════════════════════════════
def run(c: Corpus, lex: Lexicon, retriever: Retriever, queries: list[dict], *,
        expand: bool, engine_filter: bool, staleness: bool = False) -> dict:
    per_query = {}
    for q in queries:
        text = lex.expand(q["q"]) if expand else q["q"]
        depth = K * 8 if (engine_filter or staleness) else K
        idxs = retriever.run(text, depth)

        if engine_filter:
            eng = q.get("engine")
            want = {eng} if eng else set()
            if want:
                # 保留：引擎相符的，或**未标引擎的**（跨引擎/通用条目不该被过滤掉）
                idxs = [i for i in idxs if not c.engines[i] or (c.engines[i] & want)]

        if staleness:
            # 过时度重排：**只在提问没有主动问旧做法时**才把 superseded 压到后面；
            # retracted（从未正确）**任何情况下都压到最后** —— 它不是"旧的对答案"。
            legacy = lex.asks_about_legacy(q["q"])

            def bucket(i: int) -> int:
                st = c.status[i]
                if st == "retracted":
                    return 2
                if st == "superseded" and not legacy:
                    return 1
                return 0

            # 稳定排序：桶内保持原名次
            idxs = [i for _, _, i in sorted(
                ((bucket(i), r, i) for r, i in enumerate(idxs)),
                key=lambda t: (t[0], t[1]))]

        idxs = idxs[:K]

        uids = [c.uids[i] for i in idxs]
        per_query[q["id"]] = {
            "uids": uids,
            "kinds": [c.kind[i] for i in idxs],
            "status": [c.status[i] for i in idxs],
            "metrics": evaluate_one(q, uids),
            "fp": false_positive(q, uids),
        }
    return per_query


def _alias_overlap_buckets(queries: list[dict]) -> dict:
    """量「提问用词与其标准答案条目的 alias/title」的最长重合片段占比（F181）。

    这是个**粗糙的代理指标**，不要当成污染的判定 ——
    它只回答「哪些题值得人去看一眼」。
    真正的判据是：**技术串（字段名/报错/黑话）在别名里是正确设计；
    整句口语提问被做成 alias 才是污染。**
    """
    import re as _re
    from collections import Counter as _C
    meta = {}
    for p in sorted((ROOT / "knowledge" / "entries").glob("*.md")):
        try:
            fm = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        except Exception:
            continue
        meta[fm.get("id")] = [str(a) for a in (fm.get("aliases") or [])] + [str(fm.get("title", ""))]

    def norm(s):
        return _re.sub(r"[\s，。？！、,.\?!]+", "", str(s)).lower()

    out = {og: _C() for og in ("real", "synthetic")}
    for q in queries:
        if not q.get("must_hit"):
            continue
        qn, best = norm(q["q"]), 0
        for aid in q["must_hit"]:
            for a in meta.get(aid, []):
                an = norm(a)
                if len(an) >= 4 and an in qn:
                    best = max(best, len(an))
        r = best / max(len(qn), 1)
        lbl = "高" if r >= 0.5 else ("中" if r >= 0.25 else ("低" if best else "零"))
        out.setdefault(q.get("origin"), _C())[lbl] += 1
    return {og: {k: out.get(og, _C()).get(k, 0) for k in ("零", "低", "中", "高")}
            for og in ("real", "synthetic")}


def aggregate(queries: list[dict], per_query: dict, subset=None) -> dict:
    rows = [q for q in queries if subset is None or subset(q)]
    rec, nd, mrr, n = [], [], [], 0
    fp_hit = fp_tot = 0
    # 状态泄漏：top-10 里出现 superseded / retracted 的查询数与出现次数。
    #    F119 —— 这个指标此前不存在，所以「retracted 排第 2」这种事完全看不见。
    leak_q = leak_sup = leak_ret = leak_top3 = 0
    for q in rows:
        r = per_query[q["id"]]
        m = r["metrics"]
        if m:
            n += 1
            if m["recall"] is not None:
                rec.append(m["recall"])
            if m["ndcg"] is not None:
                nd.append(m["ndcg"])
            if m["mrr"] is not None:
                mrr.append(m["mrr"])
        if r["fp"]:
            fp_hit += r["fp"][0]
            fp_tot += r["fp"][1]

        declared = set(q.get("must_hit") or []) | set(q.get("must_not_hit") or [])
        hit_here = False
        for rank, (u, st) in enumerate(zip(r["uids"], r.get("status") or []), 1):
            if st not in ("superseded", "retracted"):
                continue
            if u.split(":", 1)[1] in declared:
                continue          # 标注里明写要它的，不算泄漏（如 q033 就是要认旧做法）
            hit_here = True
            leak_sup += st == "superseded"
            leak_ret += st == "retracted"
            leak_top3 += rank <= 3
        leak_q += hit_here

    def avg(xs):
        return sum(xs) / len(xs) if xs else None

    return {"n_total": len(rows), "n_scored": n,
            "recall": avg(rec), "ndcg": avg(nd), "mrr": avg(mrr),
            "fp_rate": (fp_hit / fp_tot) if fp_tot else None,
            "fp_hit": fp_hit, "fp_tot": fp_tot,
            "leak_q": leak_q, "leak_rate": leak_q / len(rows) if rows else None,
            "leak_sup": leak_sup, "leak_ret": leak_ret, "leak_top3": leak_top3}


def fmt(v, pct=True):
    if v is None:
        return "  —  "
    return f"{v * 100:5.1f}%" if pct else f"{v:5.3f}"


# ══════════════════════════════════════════════════════════════
# 主流程
# ══════════════════════════════════════════════════════════════
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--retriever", default=None, help="只跑指定方案")
    ap.add_argument("--no-neural", action="store_true", help="跳过 dense/ColBERT（快速迭代用）")
    args = ap.parse_args()

    c, lex = Corpus(), Lexicon()
    retrievers = build_retrievers(c)
    neural_notes: list[str] = []
    if args.no_neural:
        neural_notes = ["本次运行加了 `--no-neural`，两种方案**主动跳过**"]
    else:
        neural, neural_notes = build_neural_retrievers(c, retrievers)
        retrievers.update(neural)
    if args.retriever:
        retrievers = {args.retriever: retrievers[args.retriever]}
    queries = [json.loads(l) for l in QUERIES.read_text(encoding="utf-8").splitlines() if l.strip()]
    real = [q for q in queries if q["origin"] == "real"]
    synth = [q for q in queries if q["origin"] == "synthetic"]

    out: list[str] = []

    def p(s=""):
        print(s)
        out.append(s)

    p("# spike-01 检索评测报告")
    p()
    p(f"语料 {len(c.docs)} 单元（"
      + " · ".join(f"{k} {v}" for k, v in Counter(c.kind).items()) + "）")
    p(f"查询 {len(queries)} 条（真实 {len(real)} / 合成 {len(synth)}）    截断 @{K}")
    p()
    p("> **绝对值只看「真实」那一列。** 合成查询是从条目倒推的，借用了条目的词汇，")
    p("> 会系统性高估词法检索（eval/README 陷阱一）。合成列只用于方案间**相对**比较。")
    p()
    p("> 词法方案的分词器是 **CJK bigram + ASCII 标识符整词及子词**（本机没有 jieba）。")
    p("> 方案间比较有效；换生产分词器后绝对值需复核。")
    p()

    # ── 轴一：方案对比（基线配置：不扩展、不过滤）──
    p("## 一、词法方案对比（基线配置：三个开关全关）")
    p()
    p("| 方案 | 真实 R@10 | 真实 nDCG | 真实 MRR | 合成 R@10 | 合成 nDCG | 说明 |")
    p("|---|---|---|---|---|---|---|")
    base_runs = {}
    for name, retriever in retrievers.items():
        # 进度打到 stderr —— 不进报告，但让长跑可观测。
        # （上一版我把整个运行 `| tail -4` 了，等于自己把进度藏起来，跑一小时看不到任何东西。）
        print(f"  … 跑方案 {name}", file=sys.stderr, flush=True)
        pq = run(c, lex, retriever, queries, expand=False, engine_filter=False)
        base_runs[name] = pq
        ar = aggregate(queries, pq, lambda q: q["origin"] == "real")
        as_ = aggregate(queries, pq, lambda q: q["origin"] == "synthetic")
        p(f"| `{name}` | {fmt(ar['recall'])} | {fmt(ar['ndcg'])} | {fmt(ar['mrr'], False)} "
          f"| {fmt(as_['recall'])} | {fmt(as_['ndcg'])} | {retriever.desc} |")
    p()
    if neural_notes:
        for n in neural_notes:
            p(f"{n}")
        p()
    if any(k in retrievers for k in ("dense", "colbert")):
        p("> **ColBERT 方案的已知偏置**：文档侧截断到 512 token（多向量放不下内存）。")
        p("> 对**长条目它只看前半截**。这个偏置在 `q038` 上直接生效了，见结论 6。")
        p("> 这个方案的读数因此是**偏低的下界**，不是它的上限。")
        p()

        # 平均值把两类查询混在一起了 —— 分开看结论完全不同（结论 5）
        p("### 必须按「有没有正确答案」再切一刀")
        p()
        p("上表的 nDCG 平均把两类查询混在一起了，而它们**方向相反**：")
        p()
        names = [k for k in ("bm25", "dense", "colbert", "rrf-hybrid", "bm25→colbert") if k in retrievers]
        p("| 分组 | " + " | ".join(f"`{n}`" for n in names) + " |")
        p("|---" * (len(names) + 1) + "|")
        for label, pred in [
            ("**真实·有答案**（库里有正确答案）", lambda q: q["origin"] == "real" and not q.get("gap")),
            ("**真实·缺口**（库里没有答案，只能给邻近材料）", lambda q: q["origin"] == "real" and q.get("gap")),
            ("合成·全部", lambda q: q["origin"] == "synthetic"),
        ]:
            cells = []
            for n in names:
                a = aggregate(queries, base_runs[n], pred)
                cells.append(f"{fmt(a['ndcg'])} (n={a['n_scored']})" if a["ndcg"] is not None else "—")
            p(f"| {label} | " + " | ".join(cells) + " |")
        p()

    # ── 轴二：两个消融（在基线方案上做）──
    main_retriever = retrievers.get("bm25") or next(iter(retrievers.values()))
    p("## 二、三个消融（在 `bm25` 方案上）")
    p()
    p("> 计划里写明：**消融比方案对比更有信息量** ——")
    p("> 「元数据过滤常比检索算法更重要」这个判断必须被量出来。")
    p("> 第三个消融（过时度重排）是**本轮新加的**：它替换掉计划里那个被判为反模式的")
    p("> Ebbinghaus 遗忘衰减项，改用 **条目的 `status`** + **查询侧的 `era_markers`**，"
      "且**按查询条件生效**。计划原文写的是 `toolchain_era`，"
      "但检索代码实际没读那个字段 —— 它的消费方在提示层（`eval/ask.py`）。")
    p()
    combos = [(False, False, False, "都关（基线）"),
              (True, False, False, "只开词表扩展"),
              (False, True, False, "只开 engine 过滤"),
              (False, False, True, "只开过时度重排"),
              (True, True, False, "扩展 + 过滤"),
              (True, True, True, "三者全开")]
    p("| 配置 | 真实 R@10 | 真实 nDCG | 真实 MRR | 合成 R@10 | 合成 nDCG | 假阳率 | 状态泄漏 |")
    p("|---|---|---|---|---|---|---|---|")
    ablation = {}
    for ex, ef, st, label in combos:
        pq = run(c, lex, main_retriever, queries, expand=ex, engine_filter=ef, staleness=st)
        ablation[(ex, ef, st)] = pq
        ar = aggregate(queries, pq, lambda q: q["origin"] == "real")
        as_ = aggregate(queries, pq, lambda q: q["origin"] == "synthetic")
        al = aggregate(queries, pq)
        p(f"| {label} | {fmt(ar['recall'])} | {fmt(ar['ndcg'])} | {fmt(ar['mrr'], False)} "
          f"| {fmt(as_['recall'])} | {fmt(as_['ndcg'])} "
          f"| {fmt(al['fp_rate'])} ({al['fp_hit']}/{al['fp_tot']}) "
          f"| {fmt(al['leak_rate'])} ({al['leak_q']}/{al['n_total']}，"
          f"其中 top3 {al['leak_top3']}) |")
    p()
    p("**「状态泄漏」= top-10 里出现了 `superseded`/`retracted` 条目、且标注里没要它**")
    p("（`q033` 这种任务本身就是「认出旧做法」的不算）。")
    p("这个指标此前**不存在** —— 所以「一条 `retracted` 条目在它当年答错的那道题上排第 2」")
    p("这种事一直是看不见的。见 F119。")
    p()

    # ── 轴三：分层（必须分层，不许只报总平均）──
    best_pq = ablation[(True, True, True)]
    p("## 三、分层报告（配置：三者全开）")
    p()
    p("> eval/README：**必须分层报告，不许只报总平均。**")
    p()
    # F156：必须先按「有没有 must_hit」分层，否则头条数字会因**标注变全**而下降。
    #    机制：ndcg 的 ideal 是 [3.0]*len(must) + [1.0]*len(helpful) ——
    #    **IDCG 随 helpful 数量增长**。给一条无答案查询补几个 helpful，
    #    分母变大而分子未必跟上 ⇒ nDCG 掉，而那恰恰代表库里相关内容变多了。
    #    实例：q036 的 helpful 从 3 条扩到 5 条后，它的 nDCG 反而下降。
    p("### 按「有没有 must_hit」（读头条数字前必须先看这一层）")
    p()
    p("| 值 | 条数 | 计分条数 | R@10 | nDCG@10 | MRR |")
    p("|---|---|---|---|---|---|")
    for lbl, pred in [("有 must_hit（可答型）", lambda q: bool(q.get("must_hit"))),
                      ("只有 helpful（无答案型）", lambda q: not q.get("must_hit") and bool(q.get("helpful")))]:
        a = aggregate(queries, best_pq, pred)
        p(f"| {lbl} | {a['n_total']} | {a['n_scored']} | {fmt(a['recall'])} "
          f"| {fmt(a['ndcg'])} | {fmt(a['mrr'], False)} |")
    p()
    p("> **无答案型那一行的 nDCG 不可与上一行比，也不该看它的趋势** ——")
    p("> 它的 IDCG 由 `helpful` 的条数决定，所以**把标注补全会让它下降**。")
    p("> 头条的「真实 nDCG」混了这两类，于是**改标注就会让它动** —— 见 F156。")
    p()

    # ══════════════════════════════════════════════════════════════
    # F181：真正该当趋势指标的是 **origin × 有没有 must_hit** 的交叉格。
    #
    #    此前的「可答型」那一行看着干净，实际 **99 条里 85 条是自己写的合成题**
    #    —— 真实题只占 14%，完全被淹没。于是那个数字主要在衡量
    #    「我出的题我答得怎么样」。
    #
    #    判据：**分层不是分一次就够，要分到"每一格内部同质"为止。**
    #    这里有两个正交的污染源（合成 / 无答案型），只分一个 ⇒ 另一个继续混着。
    # ══════════════════════════════════════════════════════════════
    p("### 头条指标：`origin` × 「有没有 must_hit」交叉表")
    p()
    p("| | 可答型（有 must_hit） | 无答案型（只有 helpful） |")
    p("|---|---|---|")
    cells = {}
    for og in ("real", "synthetic"):
        row = []
        for lbl, pred in [("ans", lambda q: bool(q.get("must_hit"))),
                          ("gap", lambda q: not q.get("must_hit") and bool(q.get("helpful")))]:
            a = aggregate(queries, best_pq,
                          lambda q, og=og, pred=pred: q.get("origin") == og and pred(q))
            cells[(og, lbl)] = a
            row.append(f"n={a['n_total']} · R@10 {fmt(a['recall'])} · nDCG {fmt(a['ndcg'])} "
                       f"· MRR {fmt(a['mrr'], False)}" if a["n_total"] else "—")
        p(f"| **{og}** | {row[0]} | {row[1]} |")
    p()
    ra = cells[("real", "ans")]
    p(f"> **唯一该当趋势看的是左上角那一格：`real` × 可答型，n = {ra['n_total']}。**")
    p("> 其余三格各有各的问题 —— 合成题是自己出的；无答案型的 nDCG 分母随标注增长（F156）。")
    p(">")
    p(f"> **n = {ra['n_total']} 太小，单次波动不可当信号。**")
    p("> 这正是 Phase 2 / M3 要扩容真实查询的**具体理由** ——")
    p("> 「87/107 是合成的」这个说法还不够刺眼，**「干净样本只有十几条」才是**。")
    p()

    # 合成题的自送分程度：提问用词与其标准答案条目的 alias/title 的重合
    p("### 合成题里有多少是「自己送分」的")
    p()
    over = _alias_overlap_buckets(queries)
    p("| origin | 零重合 | 低 | 中(0.25~0.5) | 高(≥0.5) |")
    p("|---|---|---|---|---|")
    for og in ("real", "synthetic"):
        b = over[og]
        p(f"| {og} | {b['零']} | {b['低']} | {b['中']} | {b['高']} |")
    p()
    p("> **重合本身不等于污染** —— 别名里有 `Dampening` / `UnknGroupStuff` /")
    p("> `橙白格子` 这类**字段名与社区黑话**是正确设计：用户就是这么搜的。")
    p("> 真污染是**整句口语提问被做成了 alias**（如 `贴图路径怎么写`）——")
    p("> 那等于把题目抄进了答案。")
    p()
    for label, key in [("origin", "origin"), ("alias_covered", "alias_covered"),
                       ("level", "level"), ("stage", "stage")]:
        p(f"### 按 `{label}`")
        p()
        p("| 值 | 条数 | 计分条数 | R@10 | nDCG@10 | MRR |")
        p("|---|---|---|---|---|---|")
        vals = sorted({str(q.get(key)) for q in queries})
        for v in vals:
            a = aggregate(queries, best_pq, lambda q, v=v: str(q.get(key)) == v)
            p(f"| {v} | {a['n_total']} | {a['n_scored']} | {fmt(a['recall'])} "
              f"| {fmt(a['ndcg'])} | {fmt(a['mrr'], False)} |")
        p()
    p("> `计分条数 < 条数` 的差额 = **must_hit 与 helpful 都为空的无答案型查询**。")
    p("> 它们不进主指标 —— 混进去会把「库里没答案」洗成高分。")
    p()

    # ── 轴四：两类新增必测题 ──
    p("## 四、M2 期间产生的两类新增必测题")
    p()
    p("### ① 参考表型缺口（F28 的直接检验）")
    p()
    p("答案只在 `reference/*.yaml` 里、没有条目承载。**检索能不能召回参考单元？**")
    p()
    p("> 计划里把 `q098` 也列为参考表型必测题，**那已经过时了** ——")
    p("> 作者答复 A1.6 之后它有了条目（`s5-mrl3-weapon-uses-uber-mt`），")
    p("> 不再是「答案只在表里」。按参考表标准去判它会得到一个**假失败**。见 F117。")
    p()
    p("| 查询 | 判据 | top-10 命中 | 判定 |")
    p("|---|---|---|---|")
    q085 = next((x for x in queries if x["id"] == "q085"), None)
    if q085:
        r = best_pq["q085"]
        refs = [u for u, k in zip(r["uids"], r["kinds"]) if k in ("reference", "reference_pointer")]
        corr = [u for u in refs if "correction" in u]
        p(f"| `q085` {q085['q'][:24]} | top-10 里有 `ref:ctc-layout#correction-*` "
          f"| {', '.join(corr[:3]) or ('有 ref 但非 correction：' + (refs[0] if refs else '无'))} "
          f"| {'✓' if corr else '✗'} |")
    q098 = next((x for x in queries if x["id"] == "q098"), None)
    if q098:
        m = best_pq["q098"]["metrics"]
        p(f"| `q098` {q098['q'][:24]} | **改判**：按条目 must_hit 评（不再是表型） "
          f"| R@10 = {fmt(m['recall']) if m else '—'} | {'✓' if m and m['recall'] == 1.0 else '✗'} |")
    p()
    p("### ② 纯澄清型（`must_hit` 为空，正确输出是反问）")
    p()
    clar = [q for q in queries if q.get("expect_clarification")]
    p(f"共 {len(clar)} 条需要澄清的查询。**检索层测不了「有没有反问」** ——")
    p("能测的是**澄清信号有没有被召回**。三种信号，各对应 taxonomy 里一条真实规则：")
    p()
    p("| 信号 | 对应的 `clarification_rules` 条目 |")
    p("|---|---|")
    p("| ① top-10 里有条目带对应 `dimension` 的 `exception_to` | 前三条（game / engine_generation / asset_type） |")
    p("| ② 查询命中词表里 `ambiguous_across_engines` 的同形词 | 最后一条（F95 的同形症状词） |")
    p("| ③ top-10 的结果**横跨两个 engine** 且查询未指明 | 「检索结果横跨两个 engine」那条 |")
    p()
    p("| 查询 | 期望维度 | ① dimension | ② 同形词 | ③ 跨引擎 | 信号 |")
    p("|---|---|---|---|---|---|")
    sig_ok = firable = 0
    for q in clar:
        dim = q["expect_clarification"]["dimension"]
        r = best_pq[q["id"]]
        amb = lex.hits_ambiguous(q["q"])
        carriers = []
        for u in r["uids"]:
            i = c.pos[u]
            for e in (c.docs[i]["meta"].get("edges") or {}).get("exception_to") or []:
                if isinstance(e, dict) and e.get("dimension") == dim:
                    carriers.append(u.split(":", 1)[1])
        engs = set()
        for u in r["uids"]:
            engs |= c.engines[c.pos[u]]
        spans = len(engs) > 1 and not q.get("engine")
        got = bool(carriers or amb or spans)
        # dimension == other 的题**在设计上就无法触发** —— taxonomy 里没有对应规则
        can_fire = dim != "other"
        firable += can_fire
        sig_ok += got and can_fire
        mark = "✓" if got else ("无规则" if not can_fire else "✗")
        p(f"| `{q['id']}` {q['q'][:20]} | {dim} | {', '.join(carriers[:1]) or '—'} "
          f"| {'✓' if amb else '—'} | {'✓' if spans else '—'} | {mark} |")
    p()
    p(f"**澄清信号召回 {sig_ok}/{firable}**（可触发的题）。")
    p(f"另有 {len(clar) - firable} 条标了 `dimension: other` —— **taxonomy 里没有对应规则，**")
    p("**它们在设计上永远不会触发**。`validate.py` 早就在警告这四条了；")
    p("spike-01 的贡献是让「警告」变成了**一个具体的失效计数**。")
    p()
    p("这不是「澄清判准率」—— 那要等有了生成层才能测。**别把这个数当成澄清做对了。**")
    p()

    # ── 轴五：逐条失败清单（最有用的一节）──
    p("## 五、真实查询逐条（配置同上）")
    p()
    p("| 查询 | R@10 | 漏掉的 must_hit | 无答案 |")
    p("|---|---|---|---|")
    for q in real:
        r = best_pq[q["id"]]
        m = r["metrics"]
        gap = "✓" if q.get("gap") else ""
        if m is None:
            p(f"| `{q['id']}` {q['q'][:24]} | （不计分） | — | {gap} |")
        else:
            p(f"| `{q['id']}` {q['q'][:24]} | {fmt(m['recall'])} "
              f"| {', '.join(m['missed']) or '—'} | {gap} |")
    p()

    # ── 轴六：参数敏感性（这一节的结论比四种方案对比更值钱）──
    p("## 六、参数敏感性 —— 合成集会把你调向错误的方向")
    p()
    p("BM25 的 `b`（长度归一化强度）扫描，其余全关：")
    p()
    p("| k1 | b | 真实 R@10 | 真实 nDCG | 合成 R@10 | `q038` 的槽位条目排名 |")
    p("|---|---|---|---|---|---|")
    p("> 最后一列是**诊断用**，不是评分：`q038` 的 must_hit 已在 2026-08-03 清空")
    p("> （原答案被领域作者判定为错、已 retracted）。这里跟踪的是当年那条**长条目**")
    p("> `s5-mrl3-texture-slot-albedo` 的名次 —— 它仍然是「长文档被 b 压下去」这个")
    p("> 机制的**最干净观测点**，与它是否是正确答案无关。见 F131。")
    p()
    toks = [tok_mixed(t) for t in c.raw]
    i038 = c.pos.get("entry:s5-mrl3-texture-slot-albedo")
    q038 = next((q for q in queries if q["id"] == "q038"), None)
    for k1 in (0.9, 1.2):
        for b in (0.0, 0.3, 0.5, 0.75, 1.0):
            bm = BM25(toks, k1=k1, b=b)

            def one(qq, d, bm=bm):
                sc = bm.score(tok_mixed(qq))
                return [i for i, _ in sorted(sc.items(), key=lambda kv: (-kv[1], kv[0]))][:d]

            pq = run(c, lex, Retriever("sweep", "", one), queries, expand=False, engine_filter=False)
            ar = aggregate(queries, pq, lambda q: q["origin"] == "real")
            as_ = aggregate(queries, pq, lambda q: q["origin"] == "synthetic")
            rk = "—"
            if q038 is not None and i038 is not None:
                sc = bm.score(tok_mixed(q038["q"]))
                order = [j for j, _ in sorted(sc.items(), key=lambda kv: (-kv[1], kv[0]))]
                rk = str(order.index(i038) + 1) if i038 in order else "未召回"
            star = "*" if (k1, b) == (K1_DEFAULT, B_DEFAULT) else ""
            p(f"| {k1} | {b}{star} | {fmt(ar['recall'])} | {fmt(ar['ndcg'])} "
              f"| {fmt(as_['recall'])} | {rk} |")
    p()
    p("`b` 控制长度归一化的强度。本语料文档长度极不均匀"
      "（参考表行约 50 字符 vs 条目 2000+），`b` 越大长文档被压得越狠，")
    p("而**「埋在正文表格里的结论」全都在长条目里** —— 所以默认值未必是最优值。")
    p()
    if q038 is not None:
        p("**本轮最重要的一条读数：真实集与合成集给出相反的建议。**")
        p("`b` 从 0.75 降到 0.3，**真实 R@10 上升、合成 R@10 下降**；")
        p("若只看合成集，会把 `b` 调到 0.75–1.0 —— **正好是真实查询表现最差的一档**。")
        p("完整论证见 `FINDINGS.md`。")
    else:
        p("> 本仓样例**不含真实查询**（它们来自私有语料），因此这里只有合成列。")
        p("> 「合成集会把参数调向错误方向」这条结论需要真实集才能复现，见 `FINDINGS.md`。")
    p()

    # ── 轴 6.5：方案间逐题对照（只在神经方案在场时有意义）──
    if any(k in retrievers for k in ("dense", "colbert", "rrf-hybrid")):
        p("## 六之二、词法 vs 语义：逐题看 must_hit 的排名")
        p()
        p("平均值会把差异抹平。**真正想知道的是「哪一类题换了方案就赢/输」。**")
        p("下表是各方案在**基线配置**（三开关全关）下、must_hit 落在第几名（`>50` = 深度外）。")
        p()
        interesting = [q for q in queries
                       if q["origin"] == "real" and (q.get("must_hit") or [])]
        names = [k for k in ("bm25", "dense", "colbert", "rrf-hybrid", "bm25→colbert") if k in retrievers]
        p("| 查询 | " + " | ".join(f"`{n}`" for n in names) + " |")
        p("|---" * (len(names) + 1) + "|")
        deep = 50
        ranks_by_retriever = {n: [] for n in names}
        for q in interesting:
            cells = []
            for n in names:
                idxs = retrievers[n].run(q["q"], deep)
                uids = [c.uids[i] for i in idxs]
                ids = [u.split(":", 1)[1] for u in uids]
                best = min((ids.index(m) + 1 for m in q["must_hit"] if m in ids),
                           default=None)
                ranks_by_retriever[n].append(best if best else deep + 1)
                cells.append(str(best) if best else f">{deep}")
            p(f"| `{q['id']}` {q['q'][:22]} | " + " | ".join(cells) + " |")
        p("| **中位名次** | " + " | ".join(
            f"**{sorted(v)[len(v) // 2]}**" for v in ranks_by_retriever.values()) + " |")
        p()

    # ── 结论 ──
    final = aggregate(queries, best_pq, lambda q: q["origin"] == "real")
    p("## 七、结论")
    p()
    p("本轮的定性结论不随样例数据变化，已移出脚本：见仓库根目录的 `FINDINGS.md`。")
    p("上面各表由当前 `index/documents.jsonl` 与 `eval/queries.jsonl` 实时算出。")
    p()

    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "spike-01.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    (REPORTS / "spike-01-runs.json").write_text(
        json.dumps({"base": {k: {qid: v["uids"] for qid, v in pq.items()}
                            for k, pq in base_runs.items()},
                    "best": {qid: v["uids"] for qid, v in best_pq.items()}},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n→ eval/reports/spike-01.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
