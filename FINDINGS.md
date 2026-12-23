# Findings

These conclusions come from a run over the **full private corpus** (389 retrievable
units, 20 real user queries), not from the 48-entry sample shipped in this repository.
They are kept in the original Chinese (with terminology updated) because the reasoning is the point; the numbers below will
not match what `run_spike01.py` prints on the sample.

The sample exists so the harness runs end-to-end on a clean clone. The corpus it was
originally measured on is withheld: it derives from private user conversations.

## At a glance

1. **Recall@10 is saturated, but only for the lexical retrievers.** The two semantic retrievers miss
   questions BM25 finds, so the discriminating metrics are ranking, false positives and
   stale-answer leakage.
2. **The two largest gains came from metadata, not algorithms.** Engine filtering cut
   cross-engine false positives from 47.1% to 11.8%. Staleness reranking cut superseded or
   retracted answers reaching the top from 41.4% to 5.1%, at no cost to recall or ranking.
3. **Alias expansion cuts both ways.** It gave the largest single nDCG gain (+5pt), but it
   also raised the false-positive rate by 11pt. It is only safe paired with the engine filter.
4. **RRF needs retrievers of comparable strength.** Fusing weak lexical variants lowered nDCG;
   fusing BM25 with a dense retriever of similar strength raised it and gave the best MRR.
5. **Semantic retrievers win on unanswerable questions, lexical ones on answerable questions.** Unanswerable questions
   want the nearest related material; answerable ones want an exact term match.
6. **"The answer is buried in a long document" is a granularity problem, not a retriever
   problem.** A fact inside a large table entry was averaged away by dense pooling and cut
   off by ColBERT truncation. Splitting the entry fixes it for every retriever.
7. **Synthetic queries flip the ranking of retrievers.** BM25 led ColBERT by 5.8pt on
   synthetic queries; ColBERT led BM25 by 7.5pt on real user queries.
8. **A rerank cascade inherits recall at the candidate depth, not at k.** A reranker can
   push an already-retrieved answer back out of the top 10.
9. **A label-free router does not work.** BM25's top score cannot tell whether the corpus
   holds a complete answer: it measures lexical match, not coverage. The recommendation is
   two lists, answer candidates and related material, and to let the generation layer
   decide which one it can answer from.

---

## 七、结论

### 1. Recall@10 已经饱和 —— 主指标该换了


一个饱和的指标不再有区分度。**从现在起有区分度的是这四个**：

| 指标 | 现在的值 | 谁能改善它 |
|---|---|---|


| **假阳率**（跨引擎串味） | 17.6% | **engine 元数据过滤（47%→12%）** |
| **状态泄漏**（旧/撤回答案上位） | 4.0% | **过时度重排（41%→5%）** |

但**召回饱和是词法方案的读数**。两个语义方案的召回只有 85.7% ——
**它们各自漏掉 BM25 能找到的题**，见结论 5。
所以「饱和」的准确说法是：**BM25 已经饱和**，不是「检索问题已解决」。

### 2. 两个最大的改善都来自元数据，不来自检索算法

- `engine` 过滤把**假阳率降到 1/4**（47.1% → 11.8%），nDCG 顺带 +2.7pt；
- 过时度重排把**状态泄漏降到 1/8**（41.4% → 5.1%），**recall/nDCG/MRR 零代价**。

而词法方案之间换算法（bigram / 标识符 / 单字 / RRF）**对这两个指标毫无作用** ——
它们不是检索算法能表达的东西。**「元数据过滤常比检索算法更重要」这句话现在有数了。**

### 3. 词表扩展是双刃：nDCG +5pt，假阳率 +11pt

扩展贡献了最大的单项 nDCG 增益（58.9 → 64.0），
但**同时把假阳率从 47.1% 抬到 58.8%** —— 它注入的别名会跨引擎串味。
`q079`（太刀的鞘）只在**开了扩展**之后才命中禁区条目。

**结论：扩展必须与 engine 过滤成对使用，不可单独开。**
成对时假阳率 17.6%，仍高于只过滤的 11.8% —— **扩展会部分抵消过滤**，这是净代价。

### 4. RRF 要求各方案强度接近 —— 词形融合负收益，词法+语义融合正收益

同一个 RRF，两种结果：

| 融合 | 召回 | nDCG | MRR | 判定 |
|---|---|---|---|---|
| `rrf-lex` = bigram + 标识符 + 单字 | 100% | **56.0% < 58.8%** | 0.654 | 负收益 |
| `rrf-hybrid` = BM25 + dense | 92.9% | **62.8% > 58.8%** | **0.782（最高）** | 正收益 |

差别在**被融进来的那个方案有多弱**：标识符 37%、单字 42% 的 nDCG，
融进去只是噪音；dense 的 62.2% 与 BM25 同级，融进去才是互补。
**RRF 不是免费的** —— 它假设各方案互补且强度接近，前半句常被记住，后半句常被忘。

### 5. 语义方案赢的是**无答案题**，词法方案赢的是**有答案的题**

总表看起来是「ColBERT nDCG 高 7.5pt、召回低 14pt」，像个普通的精度/召回权衡。
**按「库里有没有正确答案」切开之后，是两个相反的结论**（见上「必须按…再切一刀」那张表）。

逐题 nDCG 差值把来源指得很死 —— ColBERT 那 7.5pt 几乎全部来自 4 道题：

| 查询 | bm25 | colbert | 差 | 性质 |
|---|---|---|---|---|
| `q046` 皮肤常驻湿润 | **0.0%** | 100.0% | +100pt | 无答案，`must_hit` 空 |
| `q036` 物理抽搐 | **0.0%** | 37.6% | +37.6pt | 无答案，`must_hit` 空 |
| `q045` 自动处理贴图能读 tga | 36.7% | 72.6% | +35.9pt | 部分无答案 |
| `q043` 亮哥的 Chain 插件 | 43.1% | 63.1% | +20.0pt | 无答案，`must_hit` 空 |

**而在有 `must_hit` 的题上 BM25 反而赢**：`q038` −35.6pt · `q039` −18.4pt ·
`q037` −10.6pt · `q052` −9.2pt · `q044` −7.3pt · `q051` −4.4pt（差值为 colbert − bm25）。

**我先后两次把这条归因错了，这里记下来**：

1. 第一次说「语义方案降低召回、提升排序」—— 太笼统，掩盖了方向相反的两类；
2. 第二次说「7.5pt 来自 `helpful` 档」，依据是「must 均名次 1.42 < 2.43」。
   **那个 1.42 是选择效应**：它只对 ColBERT **召回到的** 12 题求平均，
   把它漏掉的两道最难的（`q038` 名次 39）排除在外了。
   **按深度 200 取名次消除选择效应后，BM25 才是最好的**：
   均值 **2.4** vs colbert 5.0 / dense 7.3 / hybrid 3.6，且 **14/14 全进 top-10**。

> 方法教训：**「只对命中的样本求平均」在检索评测里几乎总是错的** ——
> 漏掉的样本恰恰是难样本，把它们排除等于把最坏的情况从平均里删掉。
> 正确做法是**取足够深的名次**（本轮用 200），让每个样本都有数。

### 5b. 为什么这个分裂是合理的（而不是噪音）

两类题问的**根本不是同一件事**：

| | 有答案的题 | 无答案题 |
|---|---|---|
| 要找的 | **那一条**特定断言 | 「最接近的相关材料」 |
| 判据 | 术语/字段名精确对上 | 语义邻近 |
| 谁强 | **词法**（术语就是答案的指纹） | **语义**（没有指纹可对） |

这恰好对上本项目的产品形态：**无答案题的正确回答是「我不知道，但相关的有这些」**
（真实查询里 11/20 是无答案题）。**给「相关的有这些」挑材料，是语义检索的活。**

### 6. `q038`：我先预测错了方向，后来又拿它当了错的证据

**这一题的标注已在 2026-08-03 清空** —— 原 must_hit 那条断言
被领域作者判定为错并 retracted，所以它**不再进任何评分**。
下面保留这段是因为它记录了两个仍然成立的教训。

本轮之前我写过：`q038`（答案埋在长条目的表格备注里）**正好指向语义检索要回答的问题**。
实测：

| 方案 | `q038` 的 must_hit 名次 |
|---|---|
| `bm25` | **6** |
| `rrf-hybrid` | 26 |
| `colbert` | 39 |
| `dense` | **>50（压根没召回）** |

**完全反过来。** 而机制事后看很清楚：

- **dense 把整篇压成一个向量** —— 一条表格备注里的「发光强度」被两千字的其余内容
  **平均掉了**。文档越长，单个事实的信号越稀。这不是模型不够好，是**池化本身的性质**；
- **ColBERT 理论上能救**（逐 token 保留），但**它的文档侧被我截断在 512 token** ——
  而那条备注大概就在 512 之后。**我自己标注的偏置，正好在这一题上生效了。**

真正的教训不是「语义检索不行」，而是：
**「答案埋在长文档里」不是一个检索器问题，是一个粒度问题。**
我们的铁律「一个可检索单元 = 一个可独立回答的事实」在这一条上**没有被遵守** ——
`s5-mrl3-texture-slot-albedo` 是一张大表，里面塞了十几个独立事实。
**把它拆开，四个方案都能拿下；不拆，谁都得靠运气。**
→ 这比换检索器有用得多，也是本轮最该落地的一条。

### 7. 只看合成集会把**方案的排名**也搞反

| 方案 | 合成 nDCG | 真实 nDCG |
|---|---|---|
| `bm25` | **78.0%** | 58.8% |
| `colbert` | 72.2% | **66.3%** |

**在合成集上 BM25 赢 ColBERT 5.8pt；在真实集上 ColBERT 赢 BM25 7.5pt。**
排名**整个翻转**。

这比 F120（`b` 参数被调反）严重一个量级 —— F120 错的是一个超参，
这里错的是**选哪个检索器**。合成查询借用条目词汇，
**天生偏袒词形匹配**；用它评语义方案，等于让语义方案在对手的主场比赛。

### 8. 级联没有拿到「两者之长」，我把它的召回性质说错了

我给 `bm25→colbert` 写的说明是「召回上界 = BM25」。**那句话只对候选深度成立。**
候选池是 BM25 top-50，`q038` 的 must_hit 在 BM25 第 6 位、确实在池子里 ——
**但 ColBERT 重排把它推到了 10 名之外**，所以 `R@10` 仍是 85.7%，与纯 ColBERT 一样。

**继承的是 @50 的召回，不是 @10 的召回。** 重排器能把已召回的东西再丢掉，
这一点在「级联保住召回」这种说法里经常被忽略。

级联的收益是 nDCG **66.9%（全场最高）**，代价与纯 ColBERT 相同。
它不是折中方案，它就是「ColBERT 排序 + 少算 8 倍文档」（0.35s/查询 vs 1.03s）。

### 9. 试过一个无标签路由器，不成立

既然两类题各有赢家，自然的想法是**按题分流**。但**用 `gap` 标签分流是偷看答案**，
不能那么测。于是找了个无标签的代理量：**BM25 的顶分**（词法匹配有多确信）。

| | 中位顶分 | 范围 |
|---|---|---|
| 无答案题（n=11） | 29.41 | 8.16 – **172.29** |
| 有答案（n=9） | 31.46 | 19.91 – 84.52 |

**分不开。** 中位数几乎相同，区间几乎完全重叠，而且**顶分最高的两条都是无答案题**
（`q042` 172.29 · `q044` 132.57 —— 它们词法命中很强，只是库里没有完整答案）。
前两名分差也一样噪音。**n=20 本来也不够拟合一个路由器。**

> 这个否证结论有用：它挡住了一个**看起来很聪明、其实是在偷看标签**的设计。
> 「检索分数能不能判断库里有没有答案」—— 答案是不能，
> 因为**分数衡量的是词形匹配强度，不是知识完备性**。这两件事没有理由相关。

### 生产建议：不做路由，出**两个列表**

既然分不开、又不能偷看标签，就**别在检索层做这个决定** ——
把它交给**唯一有能力判断「我能不能答」的那一层**：生成层。

| 列表 | 用哪个方案 | 给下游的语义 |
|---|---|---|
| **答案候选** | `bm25` + 三个元数据开关 | 有答案题 nDCG **70.8%**、召回 **100%** |
| **相关材料** | `bm25→colbert` | 无答案题 nDCG **70.9%**（最高），且比纯 ColBERT 快 3 倍 |

LLM 拿到两个列表：**能从第一个列表答出来就答；答不出来就用第二个列表说**
**「我不知道，但相关的有这些」**。这正是真实查询的分布要求的 ——
**11/20 是无答案题**，「答不出来」是主流情形而不是例外。

### 三个可执行的下一步

1. **拆 `s5-mrl3-texture-slot-albedo` 这类「一篇装十几个事实」的大表条目** ——
   见结论 6。这比任何检索器改动的收益都大，且对**所有**方案同时生效；
2. **按上表出两个列表**，不要做路由器（结论 9）；
3. **`exception_to` 补 `dimension`** 已做（4/9 → 0/9，硬失败检查已加，F121）。

> 若要重跑 ColBERT 并解除截断偏置：把 `COLBERT_DOC_MAXLEN` 提到 8192，
> 代价是多向量内存（389 篇 × 8192 × 1024 × fp16 ≈ 6.5GB），需要分块打分而非全量驻留。
> **在做这件事之前先做第 1 条** —— 拆条目会让截断偏置自然消失，成本还低得多。
