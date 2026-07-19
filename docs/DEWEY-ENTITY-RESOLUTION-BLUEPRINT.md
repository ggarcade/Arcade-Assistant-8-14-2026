# Decoupled Entity Resolution: A Modern Architecture Pattern for High-Scale Semantic Query-to-Asset Resolution

> **Source:** Gemini Deep Research via Pre-Dev Research Pipeline (June 21, 2026)
> **Notebooks Used:** Architecture Fundamentals + Supabase Fundamentals
> **Purpose:** Architectural blueprint for refactoring Dewey's monolithic resolver

## The Architectural Failure of Monolithic Resolvers

In high-performance interactive systems, such as a voice- and text-driven game knowledge concierge, bridging the gap between natural language inputs and a physical asset registry is a primary engineering challenge. A common architectural anti-pattern is the compilation of a monolithic "resolver" file that attempts to parse, map, clean, and coordinate queries within a single codebase. Over time, this file typically balloons into thousands of lines of fragile regular expressions, inline intent-detection conditions, hardcoded platform-mapping arrays, and nested fallback routines.

This monolithic structure suffers from acute structural fragility, particularly when maintained by multiple independent developers or automated coding agents. Because the system lacks clean physical boundaries, a localized patch introduced to resolve a specific query variation—such as adjusting a regular expression to handle a game sequel—frequently alters the parsing behavior of adjacent query families, inducing a continuous loop of regressions.

The root of this instability lies in the conflation of capability and reliability. Monolithic patterns treat the language model and the resolver as a unified execution block, violating basic separation-of-concern principles. In a production-grade query-to-asset pipeline, the Large Language Model (LLM) must function strictly as the source of truth for semantic parameter extraction, whereas a structured local database must operate as the absolute source of truth for physical assets.

To decouple these systems, the pipeline must be refactored into a layered architecture. By dividing the query-to-asset transition into distinct, isolated operational phases, engineers can isolate changes, prevent cross-layer regressions, and establish deterministic execution paths.

| Architectural Layer | Monolithic Resolver (Legacy Pattern) | Decoupled Entity Resolution Pipeline |
|---|---|---|
| Model Access & Parsing | Loose string matching, regex-based intent parsing, and unconstrained LLM text generation. | Constrained decoding utilizing strict schemas to output standardized parameter contracts. |
| Candidate Retrieval | Iterative string matching, brute-force substring searches, and direct database queries. | High-recall local candidate generation utilizing SQLite FTS5 with trigram tokenization. |
| Resolution & Precision | Hardcoded conditional rules and heuristic scores that fail on borderline matches. | Three-tier scoring system separating auto-acceptance, auto-rejection, and LLM-judged candidates. |
| Orchestration & Fallback | Multi-thousand-line nested conditional blocks that break on localized modifications. | Decoupled sequence of single-responsibility handlers using the Chain of Responsibility pattern. |
| Governance & Operations | Reactive patch fixes based on isolated production failures with no regression validation. | Automated regression testing using a Golden Set and standardized metrics run on every commit. |

## The Decoupled Five-Layer Blueprint

To eliminate the seams of failure associated with monolithic designs, the system must be structured around five explicit layers: Model Access, Knowledge Retrieval, Orchestration, Interface, and Governance. This decoupled model ensures that the processing of an incoming query follows a predictable path where each transition is mediated by a strictly typed contract.

```
 ──> [ Layer 1: Model Access (Extraction & Intent) ]
                                                     │
                                           Parsed Schema Contract
                                                     │
                                                     ▼
 <──
                                                     ▲
                                            Resolved Asset Match
                                                     │
                                                     ▼
```

The first layer manages interactions with the language model, converting the unstructured user query into standard variables. The second layer queries the local index to retrieve potential candidate matches. The third layer acts as the governor of the pipeline, coordinating the execution of business logic, mapping rules, and fallback strategies. The fourth layer handles user session state, managing inputs from physical channels such as voice transcription and displaying final images. The fifth layer provides automated observability, validation, and performance tracking.

## Semantic Intent Parsing and Structured Extraction

The entry point of the pipeline is the Model Access layer, which converts unstructured text and voice inputs into a structured data contract. Relying on prompt engineering to produce raw JSON strings is a primary source of runtime failures. LLMs are non-deterministic text generators; as query complexity increases, prompt-based JSON outputs frequently fail due to missing fields, trailing commentary, or invalid formatting.

To achieve production-grade stability, the pipeline implements native structured outputs using constrained decoding. During inference, the API limits token generation to only those tokens that satisfy a defined schema, such as a Pydantic or Zod model. This constraint layer operates at the token-selection phase, guaranteeing that the model output adheres to the specified fields and types with zero parser overhead.

```python
from pydantic import BaseModel, Field
from typing import Optional

class ExtractedGameQuery(BaseModel):
    raw_query: str = Field(description="The original user voice or text input.")
    canonical_title: str = Field(description="The normalized semantic name of the game.")
    platform: Optional[str] = Field(None, description="The identified hardware platform.")
    intent: str = Field(description="The resolved objective, e.g., 'retrieve_box_art'.")
```

For a concierge handling voice and text inputs, the voice channel introduces unique challenges such as homophones, acoustic distortion, and transcription artifacts. Transcription software often converts "Halo" to "Haylow" or splits terms like "Starcraft" into "Star Craft." To address this phonetic noise, the parser incorporates a normalization step that runs concurrently with semantic extraction.

## Local Candidate Generation via SQLite FTS5

Once the query parameters have been extracted, the system must search the local art index. For a 226,000-entry database, vector databases or high-dimensional embeddings can introduce unnecessary latency, memory overhead, and hosting costs. Since the local index functions as the source of truth for physical images, a relational database equipped with a fast full-text indexing engine provides a more efficient approach.

SQLite, configured with the FTS5 full-text search module, is well-suited for local asset catalogs of this scale. By using a trigram tokenizer, SQLite breaks stored names and query terms into overlapping three-character blocks.

```sql
CREATE VIRTUAL TABLE v_local_art_index USING fts5 (
    asset_id UNINDEXED,
    normalized_title,
    platform,
    filepath UNINDEXED,
    tokenize = 'trigram'
);
```

## The Three-Tier Scoring and Precision Judgment Framework

While SQLite FTS5 is highly effective for candidate retrieval, character-based engines struggle to differentiate closely related titles, such as "Dark Souls" and "Dark Souls II". These cases often yield similar text-distance scores, but they represent entirely different physical games with distinct artwork.

To solve this, the pipeline applies a three-tier scoring and judgment structure. This design separates retrieval (recall) from evaluation (precision), assigning the resource-intensive task of semantic validation only to borderline cases.

```
              
                             │
            Compute Match Confidence Score (S)
                             │
         ┌───────────────────┼───────────────────┐
         │                   │                   │
         ▼                   ▼                   ▼
     S >= 0.95        0.75 <= S < 0.95        S < 0.75
         │                   │                   │
  [ Auto-Accept ]      [ LLM Judge ]     
         │                   │                   │
         ▼                   ▼                   ▼
   Serve Asset        Validate Match       Run Fallback
```

- **Tier 1: Auto-Accept (S >= 0.95)** — Exact match on normalized alias. Bypass LLM, avoid latency/cost.
- **Tier 2: LLM Judge (0.75 <= S < 0.95)** — Ambiguous match. Forward to a fast model for semantic validation.
- **Tier 3: Auto-Reject (S < 0.75)** — All candidates too low. Send to fallback chain.

## Decoupled Fallback Orchestration via Chain of Responsibility

The primary point of failure in monolithic systems is the resolver file, where multiple developers or agents patch isolated issues within a single control flow. The Chain of Responsibility (CoR) pattern decouples the request logic from the individual processing steps by structuring the pipeline as a series of independent, modular handlers.

| Handler Name | Execution Order | Processing Responsibility | Fallback Criteria |
|---|---|---|---|
| ExactMatchHandler | 1 | Exact lookup against normalized title + platform | No exact match; delegates to FTS5 |
| FTS5TrigramHandler | 2 | Trigram search on SQLite index | Score ambiguous; delegates to LLM Judge |
| LLMJudgeHandler | 3 | Semantic validation via LLM | All candidates rejected |
| PlatformFallbackHandler | 4 | Maps to alternate platform assets | No alternate exists |
| SeriesDefaultHandler | 5 | Resolves to series-level default | No series match |
| GenericFallbackHandler | 6 | Serves default placeholder | Terminal handler |

## Governance, Evaluation, and Regression Prevention

### The Golden Set Methodology

The system maintains an offline evaluation database known as the Golden Set — a curated collection of representative and challenging user queries, paired with the correct canonical title, target platform, and expected image asset ID.

Categories:
- **Standard Queries:** Direct, typo-free inputs
- **Abbreviated Queries:** Common acronyms and shortened names
- **Voice-Transcription Queries:** Common acoustic errors
- **Ambiguous Queries:** Titles sharing partial matching strings
- **Out-of-Distribution Queries:** Irrelevant requests that should reject gracefully

The Golden Set begins with approximately 50 critical test cases and expands over time.

### Automated Evaluation Metrics

- **nDCG (Normalized Discounted Cumulative Gain):** Ranking quality
- **Precision@K:** Percentage of relevant candidates retrieved
- **Recall@K:** Ability to retrieve the correct asset within top K

---

## Works Cited

1. The Modern Beginner's Guide to Programming Fundamentals
2. Entity resolution with Elasticsearch & LLMs, Part 1 — https://www.elastic.co/search-labs/blog/entity-resolution-llm-elasticsearch
3. Chain of Responsibility Design Pattern — https://algomaster.io/learn/lld/chain-of-responsibility
4. Entity resolution with Elasticsearch, Part 3 — https://www.elastic.co/search-labs/blog/elasticsearch-entity-resolution-llm-function-calling
5. LLM Structured Output in 2026 — https://dev.to/pockit_tools/llm-structured-output-in-2026-stop-parsing-json-with-regex-and-do-it-right-34pk
6. Structured Outputs | xAI Docs — https://docs.x.ai/developers/model-capabilities/text/structured-outputs
7. SQLite FTS5 Extension — https://sqlite.org/fts5.html
8. Full-Text Search: Trigram Tokenizer — https://davidmuraya.com/blog/sqlite-fts5-trigram-name-matching/
9. Using GPT-4o-mini as Entity Resolution Judge — https://pub.towardsai.net/using-gpt-4o-mini-as-an-entity-resolution-judge-95-precision-for-0-04-b216d44a7f20
10. Chain of Responsibility Design Pattern — https://www.geeksforgeeks.org/system-design/chain-responsibility-design-pattern/
11. LLM evaluation metrics — https://www.evidentlyai.com/llm-guide/llm-evaluation-metrics
12. What is LLM evaluation? — https://www.braintrust.dev/articles/llm-evaluation-guide
13. Entity resolution with Elasticsearch, Part 2 — https://www.elastic.co/search-labs/blog/elasticsearch-entity-resolution-llm-semantic-search
