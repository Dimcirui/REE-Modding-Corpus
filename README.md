# Retrieval Evaluation Harness

A benchmark rig for a hand-authored knowledge base: nine retrieval arms, three metadata
ablations, a parameter sweep, and a stratified report that separates organic queries from
synthetic ones.

It exists because the hard part of building a RAG system is not building it — it is
knowing whether a change made retrieval better. Most of the conclusions in
[`FINDINGS.md`](FINDINGS.md) contradicted what I expected before measuring.

Extracted from a larger private project. See [Scope](#scope) for what is and is not here.

---

## What it measures

**Nine arms.** Five lexical (`bm25`, `bm25-nosplit`, `bm25-ident`, `bm25-uni`, `rrf-lex`),
two neural (`dense`, `colbert`), one hybrid (`rrf-hybrid`), one cascade (`bm25→colbert`).

BM25 is implemented directly rather than pulled from a library — `k1` and `b` are tuned
away from the textbook defaults, because with document lengths this uneven (50-character
reference rows against 2,000-character atoms) `b=0.75` systematically buries the long
documents where the buried conclusions live.

**Tokenization** is CJK bigrams plus ASCII identifiers split into subwords, with no
external segmenter. The corpus is Chinese technical prose interleaved with English
field names and constants; off-the-shelf tokenizers handle one or the other, not both.

**Three ablations**, run on the strongest lexical arm: lexicon expansion, engine-dimension
filtering, and staleness reranking. The ablations turned out to matter more than the
choice of retriever.

**Stratified reporting.** Every headline number is broken down by query origin (organic
vs synthetic) crossed with annotation completeness (does the query have a `must_hit` set).
This stratification is the single most important thing in the harness — see below.

## The finding that justifies the whole thing

An earlier version of this report showed `Recall@10 98.3%`, `nDCG 77.2%` and looked
healthy. Splitting the same numbers by query origin showed that 86% of the "answerable"
queries were ones I had written myself, working backwards from the atoms — so they reused
the atoms' own vocabulary and inflated every lexical arm.

On organic queries only, recall was **higher** (100%) and ranking was **substantially
worse** (nDCG 69.7% against 77.2%). The optimization target I had been about to pick was
the wrong one.

Synthetic evaluation data does not just add noise. It biases in a specific direction, and
it looks like a healthy result while doing it.

Full write-up, including eight other conclusions and three that I got wrong first, is in
[`FINDINGS.md`](FINDINGS.md).

## Running it

```bash
python pipeline/build_index.py
```

```bash
python eval/run_spike01.py --no-neural
```

The report lands in `eval/reports/spike-01.md`. Dropping `--no-neural` adds the dense and
ColBERT arms, which need `sentence-transformers` and roughly ten minutes on first encode.

```bash
python eval/validate.py
```

`validate.py` **exits non-zero on this sample, by design.** It reports that the organic
query set is empty and that some `helpful` targets point outside the 48-atom slice — both
true, both consequences of shipping a sample rather than the corpus. The validator is not
patched to stay quiet about it; a checker that passes on knowingly incomplete data is
worth nothing.

## Scope

This repository ships the **instrument**, not the corpus it was built to measure.

| Included | |
|---|---|
| `eval/run_spike01.py` | the harness: arms, ablations, sweep, stratified report |
| `pipeline/build_index.py` | index builder with build-time consistency guards |
| `schema/` | atom schema, taxonomy, lexicon |
| `knowledge/atoms/` | **48 sample atoms** so the harness runs on a clean clone |
| `eval/queries.jsonl` | **54 synthetic queries** covering those atoms |

| Withheld | why |
|---|---|
| The organic query set | derived from private user conversations |
| The full corpus | contains unpublished personal notes and third-party correspondence |
| Pinned upstream sources | other people's code, several hundred MB |

The 48 sample atoms were selected on one rule: their cited sources are public
documentation or plugin source code only. Nothing quoting a private conversation is here.

Because the sample is a slice, some typed edges point at atoms outside it. The index
builder reports these rather than failing — a dangling edge in the full corpus is a
signal (the knowledge structure pointing at its own gap), not an error.

## Knowledge model

One atom is one assertion, stored as a flat Markdown file with YAML front matter. Atoms
carry provenance (`source`, `verified_by`), calibrated confidence, a staleness signal, and
typed relation edges to other atoms.

Two decisions worth stating, because both are deliberate reversals of the obvious:

**Staleness is not recency.** The reference implementations decay a document's score by
how long since it was last accessed. Here, knowledge decays by **toolchain generation** —
a five-year-old fact about a file format is fine, while an eighteen-month-old fact about
a tool's behaviour may be actively harmful. The slot is the same; the signal is not.

**Edges are hand-written.** No LLM triple extraction. The corpus is small and a wrong
edge is expensive — it routes someone confidently to the wrong answer, and in this domain
that costs them hours of work.

## Notes

Reports and code comments are in Chinese; the corpus is Chinese technical prose. This
README and `FINDINGS.md` are in English.

No license file yet — I have not decided on one. Ask before reusing.
