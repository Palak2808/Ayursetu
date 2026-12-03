# Grounding & Safety Architecture

**Core principle:** AI assists discovery and explanation. Every answer remains traceable to its cited
classical source, and when the sources do not support an answer, the system abstains.

## 1. System overview

```mermaid
flowchart LR
    U[User query<br/>English · Hindi · Sanskrit · roman] --> G{Clinical guard}
    G -- emergency --> E[Urgent-care message<br/>no retrieval, no model]
    G -- ok / personal --> Q[Query understanding<br/>disease · yoga · intent]
    Q --> R[Hybrid retrieval<br/>BM25 + ChromaDB → RRF<br/>+ curated entity links]
    R --> J{Evidence<br/>sufficient?}
    J -- no --> A[Abstain:<br/>'insufficient evidence']
    J -- yes --> M[Source mapping<br/>Samhita · Sthana · Adhyaya · Shloka]
    M --> C[Context assembly<br/>numbered sources S1…Sn<br/>≤ 2,200 chars]
    C --> L[AyurParam<br/>context-QA template]
    L --> V{Citation verifier}
    V -- pass --> OK[Answer + source cards]
    V -- fail --> X[Discard model text →<br/>extractive answer from DB]
    M -. no model / personal question .-> X
    KB[(SQLite knowledge base<br/>texts · passages · diseases · yogas<br/>review status · audit log)] --- R
    KB --- M
```

| Layer | Implementation | File |
|---|---|---|
| User interface | Dependency-free SPA, served by FastAPI | `frontend/` |
| API | FastAPI with OpenAPI docs | `app/main.py`, `app/service.py` |
| Query understanding | Alias dictionary over phonetic keys, intent patterns (EN/HI) | `app/retrieval/query.py` |
| Retrieval | BM25 over phonetic word keys + character trigrams; optional multilingual-e5 vectors in ChromaDB; Reciprocal Rank Fusion; curated-link boost | `app/retrieval/` |
| Generation | AyurParam via Transformers or Ollama | `app/llm/backends.py` |
| Verification | Marker, reference, quantity and sentence-support checks | `app/safety/verifier.py` |
| Knowledge base | SQLite (single source of truth) | `app/schema.sql` |

## 2. The source-grounding mechanism

### 2.1 Curated knowledge base, not raw text
The unit of knowledge is a **passage**: one shloka or a verse range, with
`text → sthana → adhyaya → shloka_start/shloka_end`, the original Devanagari (never machine-edited
after review), generated IAST, translations, the PDF page, how it was digitised (`curated`, `pdf_text`,
`ocr`), OCR confidence, and a **verification status** (`verified`, `unverified`, `demo_unverified`, `rejected`).

On top of passages sit **curated links**: `disease_passages` (with the section: nidana, samprapti,
chikitsa_sutra, yoga, pathya…), `yoga_passages`, `yoga_ingredients` (with *quantity as stated*, never
converted to modern units) and `yoga_diseases`. These links form a small knowledge graph that drives the
disease-wise and formulation-wise views and the strongest retrieval signal.

### 2.2 Script-independent retrieval
Users type *pandu*, *pāṇḍu*, *Panduroga* or *पाण्डु*. Every word in passages and queries is reduced to a
**phonetic key** (Devanagari → IAST → strip diacritics → fold common romanisations: *sh→s*, *ch→c*,
aspirates, doubled vowels, *ri→r*). BM25 indexes these keys plus character trigrams, so compound words in
Sanskrit (*harītakīcūrṇayutaiḥ*) are found by their parts (*haritaki*).

### 2.3 Fusion and entity linking
Lexical and dense rankings are fused with RRF (k = 60). Passages linked to a disease or formulation detected
in the query get a large boost, and a further boost when the link's section matches the intent (a *chikitsa*
question prefers `chikitsa_sutra` passages, an *ingredients* question prefers `yoga` passages). Results below
25 % of the top fused score are dropped.

### 2.4 Evidence sufficiency (abstention before generation)
The model is only called when the retriever judges the evidence sufficient:

| Situation | Decision |
|---|---|
| Disease/yoga recognised **and** it has linked passages | answer |
| Disease/yoga recognised but **no passages indexed** (e.g. Amavata in the seed) | abstain: `no_indexed_references` |
| Query has no topic words ("treatment") | abstain: `too_vague` |
| Best passage covers ≥ 50 % of the query's topic words (intent words like *treatment* excluded) | answer |
| A topic word occurs in **no** indexed passage (e.g. *constipation*) | coverage needed rises to 75 %, and the answer names the missing word |
| Dense similarity ≥ 0.82 (when vectors are enabled) | answer |
| Otherwise | abstain: `low_relevance` |

### 2.5 Context assembly for a 2,048-token model
AyurParam's context window is 2,048 tokens. Sources are numbered `[S1]…[Sn]` in rank order. Each block
contains the citation, the shloka, the translation/interpretation and (for formulations) the ingredient
list, within a 2,200-character budget. If a block does not fit, its shloka text is dropped first (it is still
shown to the user); if it still does not fit, the source is left out. The prompt uses AyurParam's documented
context-QA template:

```
<context> RULES … SOURCES: [S1] Charaka Samhita, Chikitsa Sthana 16/40 / Shloka: … / Meaning: … <user> question … <assistant>
```

The rules tell the model to use only the numbered sources, cite each sentence, never mention a text or verse
not in the sources, never add ingredients, doses or procedures, never give personal advice, and reply
`INSUFFICIENT_EVIDENCE` when the sources do not answer. Decoding is greedy (temperature 0) by default.

## 3. Safety verification protocol

### 3.1 Before retrieval: the clinical guard (`app/safety/guard.py`)
* **Emergency** (chest pain, breathlessness, unconsciousness, poisoning, self-harm, also in Hindi) gives an
  urgent-care message (India: 112; Tele-MANAS 14416). No retrieval or generation happens.
* **Personal medical** ("I have…", "my child…", "how much should I take", "मुझे…") still shows the classical
  references, but the model is **not** used. The answer is assembled from the database and prefixed with a
  boundary notice that this is not a prescriber.

### 3.2 After generation: the citation verifier (`app/safety/verifier.py`)
Every model answer is checked against exactly the sources that were in its prompt:

1. **Marker check:** every `[S#]` must refer to a supplied source.
2. **Invented-reference check:** any `adhyaya/shloka` pattern (`16/40`, `44.16`, `16/93–94`) must match a
   supplied source's chapter and verse range.
3. **Quantity check:** numbers with units (g, mg, ml, pala, tola, masha, tablets, times, days…) must appear
   in the source text.
4. **Sentence support:** each content sentence must cite a source, and at least 45 % of its topic words
   must occur in the cited source(s), matched by phonetic key so Devanagari and roman both count.

The answer passes only if checks 1–3 find nothing and at least 70 % of sentences are supported.
A failing answer is **discarded**, and the user sees the database-composed answer with a notice
explaining why. The rejected text is kept in the trace panel for transparency. A model reply of
`INSUFFICIENT_EVIDENCE` is honoured as an abstention.

### 3.3 Grounded-by-construction fallback (`app/llm/extractive.py`)
The fallback never generates free text about Ayurveda. It arranges database fields: citations, curated
interpretations, ingredient tables. Anything not documented is stated as "not documented in the indexed
sources". It is the default answer engine when no model is configured, so the system is safe to demo
without a GPU.

### 3.4 Human-in-the-loop
* Every record carries its review status, which is shown on every card.
* `AYUR_VERIFIED_ONLY=true` restricts retrieval to expert-verified passages (recommended for production).
* Records are checked outside the app: corrections and the `verified` status are made in the curated JSON
  export and re-imported (`python -m ingest.import_curated`).
* Ingestion never creates formulations on its own. Suspected formulation names go to `candidate_mentions`
  for a reviewer to accept.

### 3.5 Audit
Every answer is written to `audit_log`: query, intents, safety flag, retrieved passage ids and scores,
final answer, verifier report, backend and whether it abstained. This supports error analysis and
expert spot checks.

## 4. Trust rules → mechanisms

| Trust rule (from the proposal) | Mechanism |
|---|---|
| No invented citations | Invented-reference + marker checks; citations rendered from DB fields, not model text |
| No unsupported formulation claims | Ingredients only from `yoga_ingredients`; quantity check; "not documented" placeholders |
| Original source text visible | Every answer shows source cards with the Devanagari shloka and lineage |
| Expert verification | Verification status on every record, curated-JSON re-import, `AYUR_VERIFIED_ONLY` |
| Clear "insufficient evidence" response | Evidence judge before generation; `INSUFFICIENT_EVIDENCE` token after |
| Not a prescriber | Clinical guard; personal questions never reach the model |

## 5. Known limitations
* The sentence-support check is lexical. A sentence can reuse source words while misstating their relation
  (e.g. reversing an instruction). Expert review of high-traffic answers and an NLI-based checker are planned.
* Phonetic keys merge some distinct words (e.g. aspirated/unaspirated pairs). This favours recall; precision
  comes from fusion and entity links.
* Coverage thresholds were set on a small development set and should be re-tuned with an
  expert-built gold set (see `eval/`).
