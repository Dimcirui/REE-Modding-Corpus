# Retrospective

**Status: archived (December 2026).** The private corpus this repository was sliced from
stopped taking new work in September 2026. This repository stays up as a record of the
design and of what the evaluation harness found.

---

## What this was

A retrieval corpus for a question-answering agent in one narrow domain: replacing
character models in RE Engine and MT Framework games. Knowledge was stored as
hand-written entries (one assertion per file) with metadata built to drive agent behaviour:
confidence, provenance, toolchain era, `superseded` status and typed edges. A harness comparing nine
retrieval configurations measured whether retrieval over it worked.

## Why it stopped

**The immediate reason.** Once the reliability phase was finished, every remaining direction
needed the author personally: re-extracting real user questions from chat logs, or going into
the game to test claims that no source code can settle. Most of the unverified assertions
were of that second kind. Nothing was left that could move forward without the author's own
time, and in September that time ran out.

**The underlying reason.** Most of the retrieval layer was compensating for model limits:

| Mechanism | What it assumed |
|---|---|
| Top-k hybrid retrieval over finely split units | The model cannot read the whole corpus or search it on its own |
| One-hop expansion along typed edges | The model will not follow relations on its own |
| Progressive disclosure (summary → entry → source) | Context is expensive and has to be rationed for the model |

Around mid-2026 frontier models stopped needing all three. They could navigate a body of
files directly: search it, open what looked relevant and decide what to read next. At that
point the retrieval layer became a ceiling instead of a support: the model could only see
what the retriever chose to show it, and the retriever was the weaker of the two.

The successor work moved to an architecture built around agent skills, in which the model
navigates the knowledge itself. It handles a wider range of tasks, faster and with better
answers. That comparison is the author's working judgement. It has **not** been run against
this harness.

## What held up

These do not depend on how the knowledge is retrieved.

- **The knowledge that cannot be searched for.** A spot check asked whether a strong model
  with web search could answer the questions behind a sample of heavily referenced entries without
  the corpus. Generic material was answerable, sometimes more completely than here. What was
  not answerable was the in-game test results, tool authors' own statements and assertions
  checked line by line against plugin source. Model capability does not substitute for
  someone running the test.
- **Obsolete is a status, not an error.** Users arrive holding old tutorials. Keeping
  superseded assertions and marking them is what lets an agent say "that is the old way".
  Knowledge decays by toolchain generation, not by time since last access.
- **Evaluation on real user queries, split by query type.** Synthetic queries written from the
  entries reused the entries' own vocabulary. They made ranking look better than it was and
  flipped the ranking of retrievers (see [FINDINGS.md](FINDINGS.md), conclusion 7). Queries
  whose correct behaviour is "I don't know" or "which game?" need separate scoring from
  answerable ones.
- **Granularity and metadata before algorithms.** Moving lookup tables out of the entries
  improved ranking with no retriever change. Engine filtering and staleness reranking did
  more than any change of retrieval algorithm (FINDINGS, conclusion 2).
- **Build checks that block only what is mechanical and fixable.** Everything that takes judgement
  is reported, not blocked, and every check is tested against the exact form of the mistake
  it exists to catch.

## What was overturned or never built

| Design | Outcome |
|---|---|
| Hybrid retrieval + edge expansion + progressive disclosure, with Personalized PageRank as the planned upgrade | Superseded by letting the model navigate directly |
| A public static site with three HTTP endpoints as the delivery surface | Not built. This repository is the public face instead |
| An answering agent with an asymmetric verifier and a usage feedback loop | Not built |

## If this is picked up again

The cheapest high-value step is to run the successor approach through the same harness,
using the real user query set, which stays private. "It is better" would then be a number
instead of an impression.
