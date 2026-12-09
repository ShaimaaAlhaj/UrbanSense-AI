# Phase 4 — Final Report (13 Points)
### UrbanSense-AI · Amman Urban Digital Twin · 2026-12-05

Phase 4 constructed the urban-domain NLP dataset, the annotation machinery, and the full
experimental design — **stopping before model training**, as required. All numbers below come
from executed validation (`05_evaluation_integration/Dataset_Validation.py`, **PASS, 0
errors**), not placeholders.

---

**1. Previous-phase verification (Task 1).** Verified Phases 2/3A/3B
(`01_verification_docs/Previous_Phase_Verification_Report.md`): Alexandria turn counts split
into Arabic-dialect vs English (7,721 JO / 17,152 PS dialect turns); **corrected** the
Maknuune over-dedup (626 dropped rows were real lexical variants → `maknuune_full.csv`, 36,302
rows); confirmed JODA leakage removal (exact/normalized = 0 after removal; semantic overlap
left explicitly **unmeasured**); recorded licenses and the narrow JO sub-dialect coverage.

**2. Pilot dataset (Task 2).** Built a **300-row** pilot (`02_pilot_annotation/`) in CSV +
JSONL: 9 domains, 19 intents, 151 paraphrase groups, 10 multi-turn conversations. Explicitly
`source_type=synthetic_illustrative`, `annotation_status=unverified`. Dialect mix: jo 115 ·
shared 58 · ps 47 · msa 39 · code-switch 38 · arabizi 3. **300 is a schema + QA harness, not a
training set.**

**3. Intent taxonomy (Task 3).** 19 intents × 9 domains
(`Urban_Intent_Taxonomy.json`, v1.0.0), each with Arabic gloss, required entities, map action,
status set, capability flag, and a canonical UPPER_SNAKE id (in `Intent_Label_Map.json`).
Derived by **read-only** inspection of the live backend — supported/partial/planned marked
honestly (134/14/152 pilot rows).

**4. NER / slot schema (Task 4).** 15 entity types → 31 BIO (IOB2) labels
(`Urban_Entity_Schema.json` v1.0.0 + `Entity_Label_Map.json`), with clitic policy (tag the whole
token), named-entity-vs-slot split, and implicit-slot handling. Exports: word-level BIO JSONL
(with `token_spans`), CoNLL (300 sentences / 1,864 tokens), char-level offsets.
`BIO_Annotation_Guidelines.md` documents the rules.

**5. Model-specific preprocessing + ablations (Task 5).** Per-family preprocessing
(`Model_Specific_Preprocessing.md`) on the two-view principle (dialect-preserving `*_clean`
vs matching-only `*_norm`); E1–E5 ablation grid (`Preprocessing_Experiment_Plan.md`) to
**measure** how much normalisation each model tolerates before dialect signal is lost; token↔
subword alignment (`Token_Alignment_Strategy.md`) with offset-based re-alignment and a unit
test.

**6. ML/DL architecture design (Task 6).** TF-IDF+SVM floor, BiLSTM/BiLSTM-CRF mid, Arabic
BERT (MARBERTv2 primary; AraBERTv2/CAMeLBERT-DA alternates) ceiling, and BERT+CRF for NER —
each with its own experiment-design doc, hyperparameters, baselines, seeds/variance protocol,
and ablations. **No weights, no metrics produced.**

**7. Geographic entity linking (Task 7).** Span → real spatial key (cell_id in the 41,524-cell
grid, or GAM — the only verified area) **or a grounded refusal** for known-but-unmapped
neighbourhoods; folding used for matching only. No fabricated coordinates, polygons, or
averages (`Geographic_Entity_Linking_Strategy.md`).

**8. Dialect response generation (Task 8).** "Retrieve the number, generate the sentence":
templates with `{placeholders}` (validator confirms **0** fabricated numeric answers; the HPI
"من 100" scale ceiling is the only documented constant). Tiers T1 (template, supported today) →
T2 (dialect template bank) → T3 (constrained LLM, value-pinned) with refusal-integrity
guardrails (`Dialect_Response_Generation_Strategy.md`).

**9. Image captioning / CV (Task 9).** Sentinel-2 patch module design
(`Image_Captioning_Architecture.md`): attribute tagging + grounded template captions
(Option A) first, learned Arabic decoder later. **Honest status:** retrieval-by-cell is
supported today; captioning/uploaded-image analysis is planned. Features not visible at 10 m
are flagged non-claimable.

**10. Extended dataset schema (Task 10).** 30-field record schema
(`Urban_Dataset_Schema.json` v0.2.0) covering text/views, dialect, intent(s), tokens/BIO/
entities/offsets, conversation context, tool grounding, response template, visualization,
capability, paraphrase group, provenance, and the **two-reviewer + adjudication** lifecycle —
plus integrity rules enforced by the validator.

**11. Annotation workbook (Task 11).** `Urban_Annotation_Workbook.xlsx` — 13 sheets, openpyxl:
README, 4 reference sheets (taxonomy, entity schema, dialect guide, BIO rules), independent
**Reviewer 1 / Reviewer 2** sheets (300 rows, dropdown data-validation + filters + frozen
headers), an Adjudication sheet (INDEX/MATCH formulas pulling both reviewers), 345-row
Entity-Spans review, Image annotation, IAA tracking, capability legend, change log. Seed labels
are the synthetic suggestions; **nothing is pre-agreed**.

**12. Evaluation methodology (Task 12).** `Urban_Evaluation_Protocol.md`: leakage-safe splits
(by paraphrase group + conversation id), per-task metrics (intent macro-F1; NER entity-F1 +
slot accuracy; dialect F1; linking accuracy; response adequacy/naturalness/groundedness),
baseline ladder incl. the current rule-based backend, IAA gates (intent/domain κ≥0.75, dialect
κ≥0.70, entity token-F1≥0.85), capability-aware reporting, and honesty checks. Mean ± std over
≥5 seeds (small data → variance shown, not hidden).

**13. System architecture (Task 13).** `System_Architecture.md`: the Phase-4 intent classifier
and NER model drop in **behind the existing `query_router.handle()` contract**, emitting the
same intent+entities the router already consumes — the running backend, website, chatbot, heat
model, and raw data stay untouched. 8 GB RAM → all tooling is memory-lean; training is offloaded
to Kaggle/Colab.

---

## Validation result (executed 2026-12-05)

```
STATUS = PASS   ERRORS = 0   WARNINGS = 0
records: csv=300 jsonl=300 bio=300 intent=300   (all parity-checked)
intents(taxonomy==map)=19   bio_labels=31   paraphrase_groups=151   conversations=10
offset_mismatches=0  bio_len_mismatches=0  invalid_iob2_transitions=0
unknown_bio_labels=0  bio_token_span_mismatches=0  templates_with_bare_numbers=0
planned_intents_with_real_tool=0  duplicate_record_ids=0
unlocated_entities=1  (documented implicit HPI concept in URB-0078, start=-1, excluded from BIO)
CoNLL: 1,864 tokens / 300 sentences (== JSONL token count)
```

## Methodological limitations (stated explicitly, per constraints)

1. The 300 rows are **synthetic & unverified** — a contract/QA harness, **not** a training set,
   and not population-representative. Native-speaker review + collection must precede training.
2. Dialect mix is author-chosen; real distribution needs user logs.
3. Planned-domain rows (mitigation, complaints, traffic, uploaded-image, multi-turn) describe
   *intended* behaviour; they train understanding only, never deployable answers, until the
   backend modules ship.
4. Amman sub-dialect coverage is thin in the source corpora; native collection must target it.
5. Semantic/paraphrase leakage in the **source** corpora remains unmeasured (8 GB budget);
   paraphrase grouping is applied to the **urban** dataset, not retrofitted to the sources.
6. No metrics exist yet — any results file is empty until real runs; fabricating metrics is
   forbidden.

## Stop point

Phase 4 is complete and validated. **Model training has not begun.** Next: human annotation &
review in the Excel workbook, clear the IAA gates, scale collection with native speakers, then
train on Kaggle/Colab against the frozen, leakage-safe splits.
