# REE-Modding-Corpus

> **Archived (December 2026).** Work on the full corpus stopped in September 2026.
> Why it stopped, what held up and what was overturned are in
> **[RETROSPECTIVE.md](RETROSPECTIVE.md)**. In short, the retrieval layer was compensating
> for model limits that frontier models no longer have, and the successor work moved to an
> architecture built around agent skills. The harness and findings below are kept as a record.

An **agent-facing retrieval corpus** for RE Engine / MT Framework character modding —
plus the harness that measures whether retrieval over it actually works.

This is not a wiki. Each unit is written to be retrieved and cited by a question-answering
agent, and every metadata field on it exists to drive a specific downstream behaviour
rather than to be read by a person.

---

## What "agent-facing" changes

A wiki optimises for a human who is already reading the right page. A retrieval corpus has
to survive a user who does not know what they are looking for, is following instructions
from two years ago, and will not notice if the answer is confidently wrong.

That pushes the metadata to carry things a wiki never needs:

| Field | Consumed by | So that |
|---|---|---|
| `confidence`, `verified_by` | generation layer | the agent hedges in proportion to how well the claim is actually supported |
| `status` (`current` / `superseded` / `retracted`) | retrieval + generation | **the agent can recognise that a user is following an outdated tutorial** and say so, instead of silently answering from a stale document |
| `toolchain_era` | staleness reranking | knowledge decays by tool generation, not by how long since it was read |
| `engine`, `game` | hard filters | an MT Framework answer never surfaces for an RE Engine question |
| `audience_level` | progressive disclosure | how deep to unfold before the answer stops helping |
| `necessity` | routing | separates "you must understand this" from "you can skip this" |
| `severity` | phrasing | how hard to warn — cosmetic issue or the game crashes |
| `edges` (8 typed relations) | context expansion | one-hop traversal, and clarification questions derived from the disagreement points on the edges |
| `aliases` | recall | community slang and field names both route to the same unit |
| `source` | citation | every assertion traces to a locatable sentence |

The one worth singling out is `status`. Ordinary RAG has no notion of a document being
*obsolete rather than wrong* — it retrieves the old tutorial and answers from it. Here,
superseded assertions are kept deliberately and marked, because **users arrive holding
them**, and "what you are reading is the old way" is the answer they need.

## The unit

One entry = one assertion, a flat Markdown file with YAML front matter. Flat on purpose:
classification and relations are metadata, not paths, so re-classifying or re-wiring never
moves the file. Correcting a fact means editing one small file.

Two design decisions that are deliberate reversals of the obvious:

**No chunking.** Entries are hand-written semantic units and go into the index whole.
Splitting them would cut one complete answer in half.

**Edges are hand-written.** No LLM triple extraction. The corpus is small and a wrong edge
is expensive — it routes someone confidently into the wrong procedure, which in this domain
costs them hours of work and sometimes a broken asset.

## Retrieval evaluation

The harness in `eval/` compares nine retrieval configurations — five lexical (`bm25`, `bm25-nosplit`, `bm25-ident`,
`bm25-uni`, `rrf-lex`), two neural (`dense`, `colbert`), one hybrid (`rrf-hybrid`), one
cascade (`bm25→colbert`) — plus three metadata ablations and a `k1`/`b` sweep.

BM25 is implemented directly rather than pulled from a library, with `k1` and `b` tuned away
from the textbook defaults: with document lengths this uneven (50-character reference rows
against 2,000-character entries) `b=0.75` systematically buries the long documents where the
buried conclusions live. Tokenization is CJK bigrams plus ASCII identifiers split into
subwords — the corpus is Chinese technical prose interleaved with English field names, and
off-the-shelf tokenizers handle one or the other.

**The finding that justifies having a harness at all.** An earlier report showed
`Recall@10 98.3%`, `nDCG 77.2%`, and looked healthy. Splitting the same numbers by query
origin showed 86% of the "answerable" queries were ones I had written myself working
backwards from the entries — so they reused the entries' own vocabulary and inflated every
lexical retriever. On real user queries only, recall was *higher* (100%) and ranking *substantially
worse* (nDCG 69.7%). The optimization target I was about to pick was the wrong one.

Nine more conclusions, including three I got backwards first, are in [`FINDINGS.md`](FINDINGS.md).

## Scope

This repository is the **public slice**. The full corpus is larger; what is here has
passed one rule: every cited source is public documentation or plugin source code.

| Included | |
|---|---|
| `knowledge/entries/` | **48 entries** — the first published batch |
| `schema/` | entry specification, taxonomy, lexicon |
| `pipeline/build_index.py` | index builder with build-time checks |
| `eval/` | the harness, plus **54 synthetic queries** covering those entries |

| Withheld | why |
|---|---|
| The real user query set | derived from private user conversations |
| The rest of the corpus | contains unpublished notes and third-party correspondence |
| Pinned upstream sources | other people's code, several hundred MB |

Because this is a slice, some typed edges point at entries outside it. The builder reports
them rather than failing: in the full corpus an edge to a missing entry is a **signal** — the knowledge
structure pointing at its own gap — not an error.

## Running it

```bash
python pipeline/build_index.py
```

```bash
python eval/run_spike01.py --no-neural
```

The report lands in `eval/reports/spike-01.md`. Dropping `--no-neural` adds the dense and
ColBERT retrievers, which need `sentence-transformers` and about ten minutes on first encode.

```bash
python eval/validate.py
```

`validate.py` **exits non-zero on this slice, by design.** It reports that the real user query
set is empty and that some `helpful` targets fall outside the 48 entries — both true, both
consequences of publishing a slice. It is not patched to stay quiet: a checker that passes
on knowingly incomplete data is worth nothing.

Build-time checks follow the same split. Duplicate uids and undeclared enum values **fail
the build** — both are mechanical and both are fixable. Edges to missing entries and missing aliases
are **reported only**, because blocking on them would push people to delete correct edges to
satisfy the checker.

## Notes

The corpus is Chinese technical prose; reports and code comments are in Chinese. This README
and `RETROSPECTIVE.md` are in English. `FINDINGS.md` has an English summary at the top; the
conclusions themselves stay in the original Chinese.

No license file yet — I have not decided on one. Ask before reusing.
