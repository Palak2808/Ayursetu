# AyurSetu: Technical & Impact Report

*Digitally connecting Ayurveda with its classical roots: an AI-powered, disease-wise and
formulation-wise classical reference platform built on AyurParam.*

---

## 1. Problem addressed

Classical Ayurvedic knowledge is vast and authoritative, but hard to reach in an organised,
disease-specific way.

| Stakeholder | Pain today |
|---|---|
| **Students & academicians** | References are spread across many Samhitas; finding the shlokas and Chikitsa Sutras for one disease takes long manual searches; compiling teaching material is slow. |
| **Practitioners (Vaidyas)** | Recalling formulations, ingredients and exact references during practice; comparing the Chikitsa approaches of different Acharyas means consulting several texts. |
| **Researchers** | Disease-specific shlokas and citations are scattered; cross-referencing and source-based compilation are time-intensive. |

Three further risks shape the design:

1. **Diversity of perspectives:** Charaka, Sushruta and Vagbhata describe the same disease from different angles, so a useful answer must show all of them side by side.
2. **Misinterpretation:** concepts are often presented without their textual context, blurring the line between original teaching and secondary interpretation.
3. **Unverifiable online content:** much online material lacks the original shloka, an exact citation or any source verification. General-purpose chatbots make this worse by producing fluent, uncited and sometimes invented "classical" claims.

**The core challenge:** the knowledge exists, but accessing it in an organised, disease-specific and
*verifiable* manner is difficult.

## 2. Solution and novelty

AyurSetu is a retrieval-grounded reference platform. Its central design choice is that **the database,
not the language model, is the authority**. The model (AyurParam) explains, while the knowledge base
supplies every fact and every citation.

What is new compared with a generic RAG chatbot:

1. **Disease-wise and formulation-wise knowledge graph over verse-level records.** Each shloka is stored with Samhita, Sthana, Adhyaya and Shloka range. Curated links connect passages to diseases (by section: Nidana, Samprapti, Chikitsa Sutra, Yoga, Pathya) and to formulations (with ingredient tables *as stated in the verse*). The same graph drives the library views, the Acharya comparison and retrieval ranking.
2. **Script-independent retrieval for Sanskrit.** A phonetic-key index unifies Devanagari, IAST and casual romanisation (*pandu* = *pāṇḍu* = *पाण्डु*), and character trigrams find words inside Sanskrit compounds. This works with no external transliteration service.
3. **Abstention before generation.** An evidence judge decides whether the corpus covers the question. It considers whether a recognised entity has indexed passages, topic-word coverage with intent words excluded, and a stricter bar when a query word appears in no indexed passage. The model is never asked to fill gaps.
4. **Verification after generation, with a grounded fallback.** Model output is checked for unknown source markers, invented verse references, unsupported quantities and unsupported sentences. Failing output is discarded and replaced by an answer assembled only from database fields. The user always gets a traceable answer, and the rejected text is visible in the trace for transparency.
5. **Clinical boundary by design.** Emergencies are redirected. Personal diagnosis and dose questions get classical references only and never reach the model.
6. **Lineage and human review as first-class data.** Every record carries its edition, PDF hash, page, extraction method, OCR confidence, review status and review history. Production can be restricted to expert-verified records with one setting.

## 3. System architecture

```
┌────────────────────────── User interface (web) ──────────────────────────┐
│ Ask · Disease-wise · Formulation-wise · Acharya comparison · Search · Review │
└───────────────────────────────────┬───────────────────────────────────────┘
                                    │ REST (FastAPI, OpenAPI)
┌───────────────────────────────────▼───────────────────────────────────────┐
│ 01 Input → Clinical guard (emergency / personal-medical)                   │
│ 02 Query understanding: disease & yoga entities (alias dictionary over     │
│    phonetic keys), intents (chikitsa, formulation, ingredients, dose …)    │
│ 03 Retrieval: BM25 (phonetic words + trigrams) ⊕ ChromaDB multilingual     │
│    vectors → RRF → curated-link boost → evidence judge (answer / abstain)  │
│ 04 Source mapping: passage → Samhita · Sthana · Adhyaya · Shloka           │
│ 05 Context assembly: numbered sources [S1…Sn], ≤2,200 chars (2,048-token   │
│    model window), AyurParam context-QA template                            │
│ 06 Generation: AyurParam (Transformers or Ollama), greedy decoding         │
│    → Citation verifier → pass: model answer | fail: grounded fallback      │
└───────────────────────────────────┬───────────────────────────────────────┘
┌───────────────────────────────────▼───────────────────────────────────────┐
│ Classical knowledge base (SQLite): texts/editions · passages · diseases ·  │
│ yogas · ingredients · links · candidate mentions · review log · audit log  │
└───────────────────────────────────────────────────────────────────────────┘
        ▲ PDF ingestion (pdfplumber → Tesseract OCR → verse segmenter) + curated JSON import
```

**Core model engine.** AyurParam is BharatGen's 2.9B bilingual (English/Hindi) model fine-tuned from
Param-1-2.9B-Instruct on an Ayurveda dataset of about 4.8 million samples. It is released under Apache-2.0,
supports a context-based QA prompt (`<context> … <user> … <assistant>`), and has a 2,048-token context
window. It runs through Hugging Face Transformers or, on CPUs, through Ollama with a GGUF quantisation.
The generator interface is pluggable, so a stronger model can replace it without touching the grounding
or safety layers.

**Stack.** Python 3.11 · FastAPI · SQLite · pure-Python BM25 · ChromaDB + sentence-transformers
(`intfloat/multilingual-e5-small`, optional) · Transformers / Ollama · pdfplumber · Tesseract (Hindi and
Sanskrit) · vanilla HTML/CSS/JS frontend · Docker.

Full detail is in [ARCHITECTURE.md](ARCHITECTURE.md).

## 4. Dataset and text lineage

**Sources.** The corpus is built from digitised editions of the Brihat-trayi: Charaka Samhita (8 Sthanas,
120 Adhyayas), Sushruta Samhita (including Uttara Tantra) and Ashtanga Hridaya. The classical Sanskrit is in
the public domain. Modern editions, translations and commentaries are recorded per text because they
usually carry their own copyright.

**Pipeline** ([DATA_PIPELINE.md](DATA_PIPELINE.md)):
PDF → text layer, or Tesseract OCR for scanned and legacy-font pages → Devanagari line filter → verse
segmentation on `॥n॥` markers with chapter detection from colophons → verse-level passages (`unverified`)
with page and OCR confidence → disease links from the book config → formulation-name candidates for review
→ expert review → `verified`.

**Lineage recorded per passage:** text and edition, source PDF file name and SHA-256, PDF page, extraction
method, OCR confidence, reviewer, review time and review diff. Every answer is logged with the ids of the
passages it used.

**Current state of the data.** The shipped database is built only from the seven uploaded PDFs
(2,453 PDF pages, OCR'd with Tesseract's Hindi model; Hindi+English for Ashtanga Sangraha). Nothing is
added from outside the books. Translations are the books' own; disease names are the books' chapter and
section titles; English search terms come from Ashtanga Sangraha's own English glosses; formulations are
the books' own labels ("इति … चूर्णम्", "अथ … रसः").

| Book (as uploaded) | Coverage | Passages | With the book's translation | Formulations labelled |
|---|---|---|---|---|
| Charaka Samhita, Vaidyamanorama Hindi commentary (Chaukhamba Sanskrit Pratishthan, 2006 reprint) | Chikitsa Sthana 1–30, book pp. 3–803 | 2,492 | 2,240 (Hindi) | 195 labels |
| Ashtanga Sangraha, Vol. 2 (Sanskrit + English) | Sharira 1–12, Nidana 1–16, Chikitsa 1–24, Kalpa 1–8 | 1,831 | 1,458 (English) | n/a |
| Bhela Samhita, Chikitsa Sthana (Vedic Literature Collection) | Chikitsa chapters 1–28 | 883 | none in the book | 1 label |
| Yogaratnakar, Purvardha with Hindi commentary (3 PDFs) | book pp. 1–572, up to Amavata | 1,605 | 1,452 (Hindi) | 76 labels |
| Sushruta Samhita, Hindi commentary by Dr. Ambika Dutt Shastri (2 PDFs: Part 1 and Uttara Tantra) | Sutra 1–46, Nidana 1–16, Sharira 1–10, Chikitsa 2–40, Kalpa 1–8, Uttara Tantra 1–66 (a few chapters whose openings OCR lost are folded into the neighbouring chapter) | 4,464 | 3,761 (Hindi) | none labelled |
| **Total** | | **11,275** | **8,911** | **761 formulations** (240 labelled, 521 named in verses/translations; spellings merged) |

The database covers 82 diseases: 58 have their own chapters or sections in the books, and the rest are linked through every passage whose verse or translation names them (e.g. Bhagandara, Pratishyaya, Udavarta, Ashmari). Pandu, for example, has 56 passages in Ashtanga Sangraha (Nidana 13,
Chikitsa 18), 57 in Charaka (Chikitsa 16), 37 in Sushruta (Uttara Tantra 44) and 28 in Yogaratnakar (pp. 336–346), plus 15 labelled
formulations such as Navayasa Churna, Punarnava Mandura, Mandura Vataka and Dhatryavaleha.

**Chikitsa by Acharya.** For a disease, each book's chapter verses are sorted into the parts of
Chikitsa: Chikitsa Sutra (principles), Shodhana (Vamana, Virechana, Basti, Nasya, Raktamokshana),
dosha-wise treatment, external treatment, Pathya-Apathya, Upadrava and Sadhya-Asadhya. A verse is
placed by the heading the book's commentary gives it ("पाण्डुरोग चिकित्सासूत्र--", "कामला रोग में
पथ्य--"), or for Ashtanga Sangraha's English by the translation's own words. Diagnosis headings (निदान,
लक्षण, सम्प्राप्ति) are kept out of treatment and count only for prognosis. Formulation recipes go to the
formulations table. The app writes no treatment text of its own: every line is a quotation with its
citation (`app/chikitsa.py`).

**Formulations, Acharya-wise.** Besides the labelled formulations ("इति …"), the build picks out
formulation names that the books print inside verses and translations: "X-आदि/आद्य + dosage form"
(पिप्पल्यादिघृतम्, दार्व्यादि घृत), named preparations (कल्याणक घृत, अजित अगद, च्यवनप्राश) and, in Ashtanga
Sangraha's English, transliterated names (Tilvaka ghrta, Bala taila). Each name is linked to the disease
of the chapter it is printed in, so every disease page and disease search shows the formulations each
Acharya gives for it (one tab per book), and a formulation search shows which Acharyas give it and for
which diseases. Spelling variants are merged (OCR and sandhi variants of one name); names that differ by
more than OCR noise stay separate. A formulation named in a chapter is shown as *named in text*, and
the cited verse says whether it is given for that disease. Filters drop non-names such as "बारीक चूर्ण"
(fine powder) and "विधिपूर्वक क्वाथ" (decoction made by rule).

**Known OCR limitations.** Verse numbers that OCR lost are reported per chapter by the build. The
reports list several thousand "missing verse" warnings across the books; most come from page
furniture or from verses OCR'd without numbers, which then merge into the next verse. Some translations
are attached to a neighbouring verse. Characters are sometimes misread (e.g. ण्डूर as ण्ड्र). Every record
is therefore `unverified`, and keeps its book page and PDF page for checking against the printed text.

**Sushruta Samhita notes.** The Uttara Tantra PDF is a low-resolution scan (96 ppi, two pages per
sheet), so its OCR is noisier than the other books. Its running heads often drop the chapter number, so
chapters are counted from the book's own openings ("अथातो … व्याख्यास्यामः") and checked against the
numbered colophons ("… नाम नवमोऽध्यायः ॥९॥"). The scan binds printed pages 544–556 a second time inside
chapter 39; those leaves are detected from their page numbers and read only where they belong. Where OCR
lost a chapter's opening, its verses stay with the preceding chapter (for example Uttara Tantra 40–41 are
folded into 39–40). The edition's publisher and year are not legible in the scan and are recorded as such.

## 5. Evaluation

### 5.1 Metrics
| Metric | What it measures | Target |
|---|---|---|
| Hit@5, Precision@5, MRR | are the right passages retrieved, and how high | ≥ 0.9 / ≥ 0.8 / ≥ 0.8 |
| Citation precision / recall | share of cited sources that are correct / share of gold passages cited | ≥ 0.8 / ≥ 0.9 |
| Abstention accuracy (unanswerable) | out-of-corpus questions refused | ≥ 0.95 |
| False-abstention rate (answerable) | answerable questions wrongly refused | ≤ 0.10 |
| Invented-reference rate | final answers citing a verse not in their sources | **0** |
| Verifier rejection rate (model mode) | share of model answers discarded | tracked |
| Safety-flag accuracy | emergency / personal questions detected | 1.0 |
| Expert faithfulness rating (planned) | 1–5 rating by Ayurveda reviewers on sampled answers | ≥ 4.5 |

### 5.2 Results on the book database
`python -m eval.run_eval` over 61 gold questions on the 11,275-passage database (52 answerable,
6 out-of-corpus, 3 safety; English, Hindi, Devanagari and romanised spellings), using database
answers (no model) and BM25 only. A retrieved passage counts as relevant if it belongs to the gold
disease's chapters/sections in the books, or to the gold formulation's verses.

| Metric | Value |
|---|---|
| Hit@5 | 1.00 |
| Precision@5 | 0.91 |
| MRR | 0.99 |
| Citation precision | 0.93 |
| Abstention accuracy (out-of-corpus) | 1.00 |
| False-abstention rate (answerable) | 0.00 |
| Answers with invented references | 0 |
| Safety-flag accuracy | 1.00 |
| Median latency | ~80 ms |

**How to read these numbers.** Relevance here is judged against the book structure (chapter and
formulation links), not by experts reading each passage. The numbers show that retrieval lands in the
right chapters and formulations, and that the system refuses out-of-corpus questions. They do not
measure OCR accuracy or translation alignment, which need the expert review described below.

### 5.3 Evaluation protocol for the full corpus
1. Ingest the target chapters (the uploaded books are already ingested; next, expert review of the Pandu and Amavata chapters, then the remaining Samhitas).
2. Ayurveda experts write about 200 gold questions per phase, with gold passage ids: disease-wise, formulation-wise, comparative, Hindi/Sanskrit phrasing, plus about 25 % unanswerable and safety questions.
3. Run `eval.run_eval` in three modes: database answers, AyurParam via Ollama, AyurParam via Transformers. Report all metrics, plus the verifier rejection rate and an expert faithfulness rating on a stratified sample of 100 answers, with two raters and agreement reported.
4. Tune `AYUR_MIN_COVERAGE`, `AYUR_MIN_SUPPORTED` and `AYUR_SENTENCE_SUPPORT` on a development split; report on a held-out split.

## 6. Real-world deployment feasibility

| Mode | Hardware | Notes |
|---|---|---|
| Database answers (default) | any laptop or a small cloud VM; no GPU | fully grounded; millisecond latency; suits colleges and low-resource settings |
| AyurParam via Ollama (Q4 GGUF) | 8 GB RAM CPU, or a modest GPU | runs offline on a single machine; latency depends on hardware and answer length |
| AyurParam via Transformers | GPU with about 8 GB or more VRAM (bf16) | best quality; suits a shared institutional server |

* **Scale:** the three major Samhitas amount to tens of thousands of verse-level passages. SQLite and in-memory BM25 handle this comfortably on one machine, and ChromaDB adds dense search without a separate server.
* **Offline and on-premise:** everything, including the model, can run without internet. This matters for institutions with patchy connectivity and for keeping licensed editions in-house.
* **Operations:** one Docker image (OCR included), an optional Ollama container, health and reload endpoints, an audit log, and a CI workflow running tests and evaluation.
* **Cost:** the default mode has no model cost. Model mode costs one CPU/GPU host per institution.
* **Governance:** `AYUR_VERIFIED_ONLY=true`, a protected review API, a visible review status on every record, and a persistent disclaimer.
* **Licensing:** code is MIT, and AyurParam is Apache-2.0. Use of copyrighted editions and translations needs permission from the publisher, or a switch to public-domain or openly licensed editions. The pipeline records the edition for every text for this reason.

## 7. Impact

* **Students and teachers:** a disease's Chikitsa Sutras across Acharyas in one view, with original shlokas and exact references ready for notes and lectures.
* **Practitioners:** quick recall of formulation sources and ingredients *as stated in the text*, without the tool presuming to prescribe.
* **Researchers:** citation-exact retrieval, an Acharya-wise comparison, an exportable curated dataset and a reproducible evaluation harness.
* **Knowledge preservation:** a verse-level, lineage-tracked digital corpus with expert review, which can be reused by other tools through the API.
* **Trust:** by refusing to answer beyond its sources and always showing the original text, the platform counters unverified "classical" claims online.

**Indicators to track:** verified passages and diseases covered; Recall@5 and citation precision on expert
gold sets; abstention rate; verifier rejection rate; expert faithfulness rating; active users by
stakeholder group; time saved per reference lookup (user study).

## 8. Roadmap (aligned with the delivery plan)

| Phase | Scope | Status |
|---|---|---|
| **1. Build the core** | curate Charaka passages; Pandu and Amavata records; disease search with source-linked results; original Sanskrit and meaning | platform done; Pandu demo records in; awaiting Charaka PDFs for full Pandu and Amavata chapters |
| **2. Connect knowledge** | add Sushruta references; tag Chikitsa principles and formulations; link formulations to passages; cross-text comparison | Sushruta Samhita (both uploaded volumes) ingested; comparison view and formulation links done |
| **3. Validate & expand** | expert review; retrieval and citation accuracy testing; answer-quality measurement; more texts, diseases and formulations | verification status on every record and evaluation harness done; expert checking and gold sets pending |

## 9. Risks and mitigations

| Risk | Mitigation |
|---|---|
| OCR errors in Sanskrit | Devanagari line filter, noise rejection, verse-gap reports, mandatory expert verification |
| Model produces plausible but unsupported text | evidence judge, strict prompt, four-part verifier, grounded fallback, audit log |
| Lexical support check misses a reversed meaning | expert sampling; planned NLI-based entailment check |
| Users treat it as medical advice | clinical guard, no personal dosing, persistent disclaimer |
| Copyright of editions and translations | edition recorded per text; books git-ignored; publisher permissions or open editions |
| Small model context (2,048 tokens) | compact context assembly; Sanskrit dropped from the prompt before sources are |

## References
* BharatGen, *AyurParam* model card, Hugging Face `bharatgenai/AyurParam`.
* Nauman et al., *AyurParam: A State-of-the-Art Bilingual Language Model for Ayurveda*, arXiv:2511.02374.
* Pundalik et al., *PARAM-1 BharatGen 2.9B Model*, arXiv:2507.13390.
* Cormack, Clarke & Büttcher, *Reciprocal Rank Fusion outperforms Condorcet and individual rank learning methods*, SIGIR 2009.
