# REST API

Interactive docs: `http://localhost:8000/docs` (Swagger) and `/redoc`.

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | backend, retrieval status, database stats |
| GET | `/api/texts` | texts/editions with passage counts |
| GET | `/api/diseases` | diseases with reference and formulation counts |
| GET | `/api/diseases/{id}` | passages grouped by section and by text (`by_text`), linked yogas |
| GET | `/api/yogas` / `/api/yogas/{id}` | formulations with source passage, ingredients, diseases |
| GET | `/api/passages/{id}` | one passage with lineage and linked entities |
| GET | `/api/search?q=&k=` | ranked passages, no generation |
| POST | `/api/ask` | grounded answer: `{"query": "…"}` |
| POST | `/api/admin/reload` | rebuild the in-memory index after imports |

## `POST /api/ask` response

```json
{
  "query": "Ingredients of Punarnava Mandura",
  "analysis": {"intents": ["ingredients", "formulation"],
               "entities": [{"kind": "yoga", "id": "punarnava_mandura", "name": "Punarnava Mandura", "surface": "Punarnava Mandura"}]},
  "safety": {"flag": "none", "message": ""},
  "abstained": false,
  "abstain_reason": null,
  "answer": "**Punarnava Mandura** · Kalpana: Mandura\nSource: Charaka Samhita, Chikitsa Sthana 16/93–94 [S1] …",
  "answer_mode": "extractive | model_verified | extractive_fallback | abstain | safety",
  "sources": [{"label": "S1", "id": "charaka.ci.16.93-94", "citation": "Charaka Samhita, Chikitsa Sthana 16/93–94",
               "sanskrit": "पुनर्नवा …", "translit": "punarnavā …", "hindi": null, "english": null,
               "interpretation": "…", "verification_status": "unverified", "edition": "…", "page": 235, "book_page": 407}],
  "verification": {"status": "grounded_by_construction", "passed": true, "invented_references": [],
                   "unsupported_quantities": [], "sentences": [], "cited_labels": ["S1"]},
  "evidence": {"sufficient": true, "reason": "entity_match", "detail": "…", "unmatched_terms": []},
  "retrieval": [{"id": "charaka.ci.16.93-94", "score": 0.08, "coverage": 1.0, "linked_to": ["Punarnava Mandura"]}],
  "backend": "extractive",
  "latency_ms": 3.1,
  "disclaimer": "Educational reference tool…"
}
```

`abstain_reason` is one of `no_indexed_references`, `too_vague`, `no_match`, `low_relevance`,
`model_abstained` or `emergency`.
