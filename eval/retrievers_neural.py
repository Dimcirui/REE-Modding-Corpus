#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""spike-01 的 dense 与 ColBERT 两种方案。

单独一个模块，因为它们**有重依赖**（torch / sentence-transformers / FlagEmbedding），
而词法方案只需要标准库 + numpy。`run_spike01.py` 用 try-import 接它 ——
装不上时词法方案照样能跑，只是报告里标明两种方案缺失。

## 模型选择：`BAAI/bge-m3`

一个模型同时给出 dense 与 **ColBERT（多向量后期交互）** 两种表示 ——
所以是**一次下载覆盖两种方案**，而不是两个模型。

选它的三个具体理由（不是"它榜分高"）：

1. **多语言**：本语料是中文叙述 + 英文字段名混排（`alphaCoef` / `MhBone_150` /
   `Ch_Pl_Standard_Mt`）。单语中文模型会把标识符切碎成噪音；
2. **8192 上下文**：**我们不切块**（计划明写「entries 是手写语义单元，跳过自动 chunker」）。
   最长的条目约 3000 字符，整条进得去 —— 这一点是硬要求，
   因为 `q038` 的答案就埋在长条目的表格备注里，切块会把它和上下文切开；
3. **ColBERT 向量是训练出来的**，不是我拿双编码器的 token 向量硬凑 MaxSim。
   后者算不上 ColBERT —— 后期交互需要为此训练过的表示。

ColBERT 侧的文档截断到 512 token（`COLBERT_DOC_MAXLEN`）：
389 篇 × 8192 × 1024 维的多向量放不下内存。**这是本方案的已知偏置** ——
对长条目它只看前半截，而那恰好是长条目最吃亏的方向。报告里必须写明。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

MODEL_NAME = "BAAI/bge-m3"
DENSE_MAXLEN = 8192          # 必须显式设 —— sentence-transformers 会按 config 截到 512
COLBERT_DOC_MAXLEN = 512
COLBERT_QUERY_MAXLEN = 128

CACHE = Path(__file__).resolve().parent.parent / ".cache-eval"


def _cache_key(texts: list[str], tag: str, extra: str = "") -> Path:
    h = hashlib.sha256()
    h.update(f"{MODEL_NAME}|{tag}|{extra}|{len(texts)}".encode())
    for t in texts:
        h.update(t.encode("utf-8"))
        h.update(b"\x00")
    CACHE.mkdir(exist_ok=True)
    return CACHE / f"{tag}-{h.hexdigest()[:16]}.npz"


def available() -> tuple[bool, str]:
    try:
        import torch  # noqa: F401
        import sentence_transformers  # noqa: F401
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    return True, ""


def colbert_available() -> tuple[bool, str]:
    try:
        import FlagEmbedding  # noqa: F401
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    return True, ""


# ══════════════════════════════════════════════════════════════
# dense（双编码器）
# ══════════════════════════════════════════════════════════════
class DenseIndex:
    def __init__(self, texts: list[str], model_name: str = MODEL_NAME, verbose: bool = True):
        from sentence_transformers import SentenceTransformer
        if verbose:
            print(f"  [dense] 载入 {model_name} …")
        self.model = SentenceTransformer(model_name)
        # 不设这一行，ST 会按 config 截到 512 —— 而"不切块"这个设计前提就没了。
        self.model.max_seq_length = DENSE_MAXLEN
        if verbose:
            print(f"  [dense] max_seq_length = {self.model.max_seq_length}")

        cache = _cache_key(texts, "dense", str(DENSE_MAXLEN))
        if cache.exists():
            self.emb = np.load(cache)["emb"]
            if verbose:
                print(f"  [dense] 命中缓存 {cache.name}")
            return
        if verbose:
            print(f"  [dense] 编码 {len(texts)} 篇（CPU，首次会慢）…")
        self.emb = self.model.encode(
            texts, batch_size=4, normalize_embeddings=True,
            show_progress_bar=verbose, convert_to_numpy=True)
        np.savez_compressed(cache, emb=self.emb)

    def rank(self, query: str, depth: int) -> list[int]:
        q = self.model.encode([query], normalize_embeddings=True, convert_to_numpy=True)[0]
        sims = self.emb @ q                     # 已归一化 → 点积即 cosine
        # -sims 升序 = sims 降序；同分时按下标稳定
        order = np.lexsort((np.arange(len(sims)), -sims))
        return [int(i) for i in order[:depth]]


# ══════════════════════════════════════════════════════════════
# ColBERT（后期交互 MaxSim）
# ══════════════════════════════════════════════════════════════
class ColbertIndex:
    """score(q, d) = Σ_{t∈q} max_{s∈d} ⟨q_t, d_s⟩

    与 dense 的区别就在这个 max：dense 把整篇压成一个向量，
    ColBERT 保留每个 token，让**查询里的每个词各自去找文档里最匹配的那个词**。
    对「答案是长文档里的一句话」这种情形，理论上正是它的强项 ——
    本轮 `q038` 就是这个形状，所以这个方案不是走过场。
    """

    def __init__(self, texts: list[str], model_name: str = MODEL_NAME, verbose: bool = True):
        from FlagEmbedding import BGEM3FlagModel
        if verbose:
            print(f"  [colbert] 载入 {model_name} …")
        self.model = BGEM3FlagModel(model_name, use_fp16=True)

        cache = _cache_key(texts, "colbert", str(COLBERT_DOC_MAXLEN))
        if cache.exists():
            z = np.load(cache)
            flat, lens = z["flat"], z["lens"]
            self.vecs, off = [], 0
            for n in lens:
                self.vecs.append(flat[off:off + n])
                off += n
            if verbose:
                print(f"  [colbert] 命中缓存 {cache.name}")
            return

        if verbose:
            print(f"  [colbert] 编码 {len(texts)} 篇（截断 {COLBERT_DOC_MAXLEN} token）…")
        out = self.model.encode(
            texts, batch_size=4, max_length=COLBERT_DOC_MAXLEN,
            return_dense=False, return_sparse=False, return_colbert_vecs=True)
        # 每篇一个 (n_tokens, dim) 数组，长度不一 —— 存成 fp16 列表，不 pad
        self.vecs = [np.asarray(v, dtype=np.float16) for v in out["colbert_vecs"]]
        np.savez_compressed(cache,
                            flat=np.concatenate(self.vecs, axis=0),
                            lens=np.array([len(v) for v in self.vecs]))

    def _encode_query(self, query: str) -> np.ndarray:
        out = self.model.encode(
            [query], max_length=COLBERT_QUERY_MAXLEN,
            return_dense=False, return_sparse=False, return_colbert_vecs=True)
        return np.asarray(out["colbert_vecs"][0], dtype=np.float32)   # (nq, dim)

    @staticmethod
    def _maxsim(q: np.ndarray, docs: list[np.ndarray]) -> np.ndarray:
        scores = np.empty(len(docs), dtype=np.float32)
        for i, d in enumerate(docs):
            if d.size == 0:
                scores[i] = -np.inf
                continue
            scores[i] = float((q @ d.astype(np.float32).T).max(axis=1).sum())
        return scores

    def rank(self, query: str, depth: int) -> list[int]:
        scores = self._maxsim(self._encode_query(query), self.vecs)
        order = np.lexsort((np.arange(len(scores)), -scores))
        return [int(i) for i in order[:depth]]

    def rerank_subset(self, query: str, doc_ids: list[int]) -> list[int]:
        """给一批**语料下标**重排，返回它们在 `doc_ids` 里的位置顺序。

        供级联方案用（BM25 出候选 → 这里重排）。

        第一版我让它接收**文本**并现场编码，理由写的是「候选只有几十篇」——
        那是错的：候选是**每条查询**几十篇，113 条查询 × 50 篇 ≈ 5650 次
        文档编码，而全语料才 389 篇且**向量早就在 `self.vecs` 里了**。
        一次跑了一小时还没出结果。
        **候选是下标，不是文本 —— 直接切缓存，零编码。**
        """
        docs = [self.vecs[i] for i in doc_ids]
        scores = self._maxsim(self._encode_query(query), docs)
        order = np.lexsort((np.arange(len(scores)), -scores))
        return [int(i) for i in order]
