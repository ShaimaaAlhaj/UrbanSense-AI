# Phase 4.1 — Independent Audit Response
### UrbanSense-AI · Amman Urban Digital Twin · 2026-12-05

This document answers each of the 12 audit findings with **what was wrong, what changed, and
before→after numbers**, and lists every **unresolved** problem honestly. All numbers come
from executed scripts, verified by an independent re-validator
(`Revised_Dataset_Validation.py`, **PASS, 0 errors/0 warnings, 291 records**) and executable
tokenizer tests (`Token_Alignment_Tests.py`, 5/5 data tests PASS; subword round-trip SKIPPED
— `transformers` not installed, not claimed as run).

> **Scope honored:** no model trained/fine-tuned; no large-scale synthetic generation (19
> curated additions only); heat model, website, chatbot and raw datasets untouched; no
> Streamlit; no fabricated metrics or human-review/agreement. All records remain
> `synthetic_illustrative` + `unverified`. Original Phase-4 files preserved; everything new is
> under `Phase4/Phase4_QA_Revision/`.

**Headline before → after**

| Metric | Before | After |
|---|---:|---:|
| Records | 300 | 291 |
| Unique queries | 270 | 288 |
| Exact-duplicate records | 30 | 0 (28 collapsed; 3 remaining are distinct multi-turn conversation turns, grouped) |
| Leakage groups (for splitting) | — (none) | 244 |
| Paraphrase groups | 151 | 167 |
| Min independent families / intent | 1 (compare_scenarios) | 4 |
| BIO↔char-offset reconstruction mismatches | 43 | 0 |
| Records with diacritics split into own tokens | 37 | 0 |
| Entity types with 0 examples | 3 | 0 (all 15 covered) |
| `handle_unavailable_data` used as an intent | 6 | 0 |
| Dialect labels that were really script (code_switch/arabizi) | 41 | 0 (moved to `script`) |
| Response templates | 19 (1/intent) | response-bank framework (design) |

---

## 1. Duplication & leakage — FIXED
**Was:** 300 records / 270 unique queries; 18 strings repeated (30 extra records);
`compare_scenarios` 14 recs / 5 queries / **1** paraphrase group; `explain_hpi` 6 recs / 1
group; 2 identical queries split across paraphrase groups.
**Now:** exact duplicates collapsed (28), distinct conversation turns preserved. A new
`leakage_group_id` is computed as **connected components** (union-find) over four relations:
(a) exact normalized-text equality, (b) conversation id, (c) generation template id, (d)
"differ only in numeric/cell args" = identical **digit-masked** normalized text under the same
intent. Result: **244 leakage groups**, every intent ≥ **4** independent families
(`compare_scenarios` 1→7, `explain_hpi` 1→8), and **0** queries spanning >1 leakage group.
Per-intent unique-query/family counts: `Dataset_Coverage_Report.csv`. Contextual turns were
**not** deleted.

## 2. BIO ↔ character-span consistency — FIXED
**Was:** 43 records where entity spans reconstructed from BIO ≠ stored character offsets; the
tokenizer `[\u0621-\u064A…]` excluded combining marks, so shadda/superscript-alef split into
their own tokens (37 records), and char offsets excluded a leading preposition clitic (بـ/لـ)
that BIO included.
**Now:** (i) a **Unicode-aware tokenizer** `[\u0621-\u065F\u0670-\u06D3]+ | [\u0660-\u0669]+ |
[A-Za-z0-9']+ | [^\s]` keeps letters + attached marks in one token (0 lone-mark tokens);
(ii) a documented **whole-token clitic policy** — the entity span is the whole token(s),
clitics included, and **character offsets are DERIVED from the tagged token boundaries**, so
BIO↔offset consistency holds **by construction** (`entity.value` still strips clitics to the
canonical form). An **independent** BIO→char reconstruction test plus token-span, non-overlap,
IOB2-validity, completeness, and cross-export (CSV/JSONL/BIO/CoNLL) checks all pass with **0**
violations. Tokenizer alignment has executable tests (`Token_Alignment_Tests.py`).

## 3. Entity coverage — FIXED
**Was:** LANDMARK, SCENARIO_ID, PERCENTAGE_POINT_CHANGE had **0** examples; PERCENTAGE had 3.
**Now:** all 15 types covered — LANDMARK 4, SCENARIO_ID 4 (G1/G2), PERCENTAGE_POINT_CHANGE 4,
PERCENTAGE 5 — via curated, clearly-synthetic additions. **Implicit** entities (semantically
present, no surface span) are kept in a separate `implicit_slots` list (start=−1) and are
**never** tagged or invented into BIO; explicit vs implicit is now an explicit distinction in
`Revised_Entity_Schema.json`.

## 4. Intent ↔ backend-argument alignment — FIXED (schema restructured)
**Was:** URB-0272 (compare two cells) kept only the 2nd cell in args; URB-0296 (HPI for a
cell) was mislabeled `handle_unavailable_data` with the wrong `lst_by_area` tool; scenario
rows with explicit cells used a generic `<area>` placeholder; missing-data/unsupported were
used as *intents*.
**Now:** six fields are **separated** — `primary_intent`, required entities, `backend_action`,
`backend_capability`, `runtime_status`, `requires_clarification` (verified against the real
`heat_retrieval.py` signatures, read-only). `handle_unavailable_data` is **no longer an
intent**: an out-of-grid cell keeps `get_cell_hpi`/`get_cell_temperature` with
`runtime_status=NO_DATA`; an unverified neighbourhood keeps `get_area_average_temperature`
with `NOT_SUPPORTED`. A new **`compare_locations`** intent carries both cell ids
(`cell_ids:[10432,58210]`); since the backend has **no compare-cells function** (only
`compare_areas`), it is `partial` / `PARTIAL_CLIENT_SIDE` (two `get_lst_by_cell` calls).

## 5. Heat scenarios (G1/G2) — CORRECTED + unresolved discrepancy flagged
**Verified (read-only):** the accessible heat project
(`D:\UrbanSense_Imagery\Heat_Integration_2026`) has observational `tree_fraction` (ESA
WorldCover) and a current-conditions LST predictor (`predictor_model_lst_c`,
`baseline_corrected_lst_c`), plus a **missing-population** HPI range (`hpi_scenario_lower/
upper`, explicitly *not* a CI). It **does NOT implement** a G1/G2 tree-canopy **mitigation**
scenario engine (no +3pp/+6pp canopy intervention, no predicted-LST-under-intervention, no
eligibility rules). `heat_retrieval.py` exposes no scenario function.
**Now:** mitigation stays **planned**. G1 (canopy **+3 percentage points**) and G2 (**+6pp**)
are encoded as **named planned scenarios** (`scenario_id` = G1/G2, `intervention_type` =
vegetation, `percentage_point_change` = +3pp/+6pp), `runtime_status = NOT_IMPLEMENTED`, with
**no fabricated ΔLST**. cool_roofs / shading / water-features (fountains) are flagged
`UNSUPPORTED_INTERVENTION` (outside the model's canopy design). **percentage** vs
**percentage-point** are now distinct entity types.
**⚠ Unresolved / needs owner confirmation:** if a G1/G2 scenario model exists elsewhere (e.g.
a Colab not on this machine), share it and the pilot can be upgraded from *planned* to
*supported* with real baseline-vs-predicted examples. Until then, presenting G1/G2 as
implemented would be fabrication and is refused.

## 6. Dialect quality — IMPROVED (identity vs style vs script separated)
**Was:** code_switch (38) and arabizi (3) were used as **dialect labels**, conflating script
with dialect; mix skewed.
**Now:** three independent fields — `dialect_label` (identity: jordanian/palestinian/
shared_levantine/msa), `writing_style`, `script` (arabic/mixed/arabizi). Code-switch/arabizi
are **script**, not dialect; underlying identity recovered from genuine markers, else
`shared_levantine` (never a forced country label on shared wording). After: identity =
jordanian 110 · shared_levantine 97 · palestinian 48 · msa 36; script = arabic 249 · mixed 36
· arabizi 6. A **native-speaker collection protocol**
(`Native_Speaker_Collection_Protocol.md`) targets Ammani JO + Palestinian to fix the balance
with real speech. **Unresolved:** the mix is still author-chosen and synthetic; only native
collection + review fixes ecological validity.

## 7. Dialect response generation — REFRAMED (design)
**Was:** 19 templates (one per intent); `response_dialect` produced no real text difference.
**Now:** `Revised_Dialect_Response_Strategy.md` defines a **response bank** (≥2 phrasings per
available dialect per grounded result; distinct JO/PS/shared registers; follow-up +
clarification + refusal registers; scientific-accuracy notes). Alexandria = conversational
**style** source; Maknuune = Palestinian lexical enrichment; **JODA MSA target text is
explicitly NOT used** (it is a dialect→MSA rewrite). Placeholders only; 0 fabricated numbers
(validator). **Unresolved:** real phrasings need native authoring (framework now; content via
the collection protocol). No generative model trained.

## 8. BERT + CRF architecture — CORRECTED
**Was:** first-subword scheme with `-100` ignore labels fed toward a CRF — invalid, because a
linear-chain CRF scores a **contiguous** path and cannot skip `-100` positions.
**Now:** `Revised_BERT_CRF_Architecture.md` specifies **word-level pooling before the CRF**
(first-subword/mean/max), a contiguous per-word emission sequence, a word-level mask (pad only),
IOB2 transition constraints, special-token exclusion, and char-span reconstruction via
`token_spans`. Executable alignment tests included; the real sub-word round-trip (T6) runs only
where `transformers` + weights exist and **SKIPs** otherwise (honestly, not claimed as run).

## 9. Preprocessing experiment design — CORRECTED
**Was:** E1–E5 bundled transforms; could not isolate lemmatization vs stop-word removal.
**Now:** `Revised_Preprocessing_Experiment_Plan.md` uses single-variable steps — P0 minimal ·
P1 normalization · P2 (+stop-words only) · P3 (+lemmatization only) · P4 (+both) — with
**stemming as a separate axis S1** (stem ≠ lemma, with a dialect-compatibility/garbling
check). For NER/BERT, **token-removing transforms are forbidden** (sequence + offsets
preserved). Splits use `leakage_group_id`.

## 10. Image captioning — SEPARATED into two modalities
**Was:** satellite and street-level mixed; template-filling implied a learned model.
**Now:** `Revised_Image_Captioning_Plan.md` fully separates **A. Sentinel-2** (10 m; greenery/
built/bare/shade/water only — road defects/sidewalks/waste/drainage flagged *not visible*)
from **B. street-level** (those detailed attributes). A real experiment compares pretrained
VLMs + a CNN baseline; attribute→template is labelled a **control, not** a learned model. No
temperature from RGB; no fabricated captions; street-level has **no data yet** (planned).

## 11. Human annotation — REBUILT (blind, independent)
**Was:** a single shared workbook exposing synthetic seed labels.
**Now:** two **independent, BLIND** workbooks (`Reviewer1_Independent.xlsx`,
`Reviewer2_Independent.xlsx`) — no seed labels, no cross-reviewer view — with original +
corrected query, dialect identity / style / script, intent, editable entity spans, add-missing
entities, backend arguments, dialect-naturalness rating, corrected response, confidence, notes;
plus `Adjudication_Workbook.xlsx` and a reproducible `Annotation_Export.py` that computes κ
**only over doubly-reviewed rows** and exports approved records to CSV/JSONL/BIO/CoNLL. Run
now: **0 reviewed / 0 approved** — reported honestly, **no fabricated agreement**.

## 12. Source-data verification — CONFIRMED
Re-verified against the raw files and the Phase-4 Task-1 report:
JODA raw **54,135 / 2,500 / 2,500**; **174** normalized train duplicates; train–valid overlap
**19**, train–test **16**, valid–test **3**; expected cleaned train **53,926**; validation/test
benchmark copies **byte-identical** (`processed/JODA/benchmark_original/`). Maknuune full CSV =
**36,302** entries, **all 17 original columns preserved** (+2 derived `*_clean` columns = 19
total; no original data dropped). Alexandria licensing remains **"verify at source"** (no local
licence file).
**Overlap-free JODA eval protocol (proposed, benchmark untouched):** keep the original
benchmark byte-identical; publish a derived **eval mask** that drops the 3 valid–test and 16/19
train-overlap items from *scoring only* (a side-car id list), and report metrics both on the
full benchmark (comparable) and on the masked, overlap-free subset. **Unresolved:**
semantic/paraphrase leakage in the source corpora is still **unmeasured** (8 GB budget); not
claimed eliminated.

---

## Unresolved problems (explicit)
1. **G1/G2 scenario engine not found** in the accessible heat project — mitigation stays
   *planned*; needs owner confirmation/sharing to become *supported* (item 5).
2. **Human review not done** — 0 reviewed/approved; IAA (intent/domain κ≥0.75, dialect κ≥0.70,
   entity token-F1≥0.85) is a gate, not yet met (item 11).
3. **Dialect mix still synthetic & author-chosen** — native collection required (item 6).
4. **Sub-word round-trip test not executed** — `transformers` unavailable locally; run on
   Kaggle/Colab (item 8).
5. **Semantic leakage in source corpora unmeasured**; Alexandria licensing unverified (item 12).
6. **291 records is still a QA pilot, not a training set** — do not train on it as-is.

## Deliverables (all under `Phase4/Phase4_QA_Revision/`)
Revised dataset (CSV/JSONL), Revised NER (BIO/CoNLL), Revised Intent Taxonomy + Entity Schema
(+ label map), Dataset Coverage Report, independent Revised validator (+ report), Token
Alignment Tests, Revised BERT-CRF / Preprocessing / Dialect-Response / Image-Captioning docs,
two blind reviewer workbooks + adjudication workbook + Annotation_Export (+ merge report &
empty approved exports), Native-Speaker Collection Protocol, and this response.
