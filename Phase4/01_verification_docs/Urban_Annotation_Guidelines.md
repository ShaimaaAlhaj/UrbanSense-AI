# Urban Assistant — Annotation Guidelines (Pilot)
### Amman Urban Digital Twin · Jordanian/Palestinian Arabic intent + entity dataset

**Status:** pilot framework (Phase 4). This defines *how* to annotate the domain
dataset. It does **not** create a large dataset yet — only the schema and a
**300-row** set of clearly-labelled **synthetic, unverified** illustrative examples
(`../02_pilot_annotation/Urban_Pilot_Dataset.csv`) that seed the human-annotation
workbook (`../02_pilot_annotation/Urban_Annotation_Workbook.xlsx`).

Companion files: `Urban_Intent_Taxonomy.json`, `Urban_Entity_Schema.json`,
`Urban_Dataset_Schema.json`, `../02_pilot_annotation/BIO_Annotation_Guidelines.md`,
`Urban_Dataset_Collection_Protocol.md`.

---

## 1. Golden rules

1. **Never fabricate numbers, locations, or backend results.** Numeric answers are
   produced by the backend at inference time. Annotate the *template* with
   placeholders (`{observed_lst_c}`), never a value.
2. **Capability honesty.** Mark `capability_status` by what the backend does **today**
   (`supported` / `partial` / `planned`). Never annotate a planned module as if it works.
   The supported set was read directly from the live backend (see §6).
3. **Don't over-label dialect.** Use `jordanian` / `palestinian` only on a genuine
   dialect marker. Shared Levantine wording → `shared_levantine`; formal → `msa`;
   mixed Arabic+Latin → `code_switch`.
4. **Preserve the user's wording.** `user_query` is verbatim. `normalized_text` is the
   *clean* view only (NFC + zero-width/tatweel removal + digit mapping + whitespace) —
   **not** an MSA rewrite.

---

## 2. Dialect labelling

| Signal | Label |
|---|---|
| قديش، هسا، منيح، بدي، لهجة إربد typical | `jordanian` |
| اديش، ايش، هلأ، منيح/كويس، مرkers فلسطينية | `palestinian` |
| شو، بدي، مش, hبدون مميّز حاسم لأحدهما | `shared_levantine` |
| فصحى كاملة (ماذا، كيف، الآن) | `msa` |
| عربي + كلمات لاتينية (LST, cell, map) | `code_switch` |

- **Jaccard ≈ 0.37** between JO and PS vocab (Phase-2 finding): a large shared core.
  When a marker is shared (e.g. `شو`, `بدي`), default to `shared_levantine` and set
  `dialect_label_confidence` lower (≤ 0.6).
- Code-switching is a **real feature** (~2–3% in Alexandria) — keep the Latin tokens;
  do not transliterate or delete them.
- Record genuine uncertainty via `dialect_label_confidence` rather than guessing.

## 3. Intent labelling

- Pick exactly one `intent` from `Urban_Intent_Taxonomy.json` (+ its `domain`).
- Under-specified query (topic clear, target missing) → intent `request_clarification`,
  `requires_clarification = true`.
- A clearly non-heat/HPI/image/map request (weather now, population, humidity) →
  `out_of_scope`.
- A known Amman neighbourhood with a heat ask → `handle_unavailable_data`
  (`capability_status = planned`/unsupported for neighbourhood geometry), **not** a
  fabricated average.

## 4. Entity annotation

- Tag spans as character offsets `[start, end)` over the **raw** `user_query`.
- Store the canonical value in `entity.value` (e.g. `cell_id` text `٧١١٩٨` → value `71198`).
- Longest meaningful span; no overlaps.
- A number is a `cell_id` only with a singular cell keyword; plural خلايا + number = `count`.
- Follow `Urban_Entity_Schema.json` for each type's boundaries, ambiguous cases, and
  geographic name resolution (GAM = only verified area; cell_id = primary spatial key).

## 5. Challenging cases (must be represented in the pilot)

| Case | How to annotate |
|---|---|
| **Ambiguous location** (عمّان = city vs municipality) | resolve to GAM for area-average; else general reference + note |
| **Misspelling** (الخليه، حراره) | keep raw; `normalized_query` fixes only encoding/whitespace; entity.value still resolves |
| **Follow-up** (وهاي الخلية؟) | `context_required = true`, intent `follow_up_question` (planned) |
| **Missing data** (cell outside grid / HPI pop. unavailable) | intent `handle_unavailable_data`, template states absence |
| **Unsupported request** (حي عبدون حرارته؟) | `handle_unavailable_data`, `capability_status` planned/unsupported |
| **Image question** (وصفيلي الصورة اللي رفعتها) | `analyze_uploaded_image` = planned; satellite-by-cell = supported |

## 6. Capability grounding (read-only backend inspection, 2026-12-05)

**Supported today** (real intents + routed tools in `arabic_nlp.py` / `query_router.py`):
`get_cell_temperature` (CELL_LST), `rank_hottest_cells` (TOP_HOT_CELLS),
`get_cell_hpi` (CELL_HPI), `rank_hpi_cells` (TOP_HPI_CELLS),
`get_area_average_temperature` (AREA_LST, GAM only), `lookup_satellite_image`
(SATELLITE_IMAGE_LOOKUP), `show_layer_on_map` / `show_locations_on_map` (MAP_REQUEST,
map_action), `request_clarification`, `handle_unavailable_data`, `out_of_scope`.

**Partial:** `get_area_average_temperature` (verified/GAM only), `explain_hpi` (static
caveat text `HPI_CAVEAT_AR`, no component breakdown tool).

**Planned (NOT implemented):** heat mitigation scenarios, citizen complaints, traffic,
uploaded-image analysis/captioning, neighbourhood-level geometry, multi-turn context.

## 7. Human validation & inter-annotator agreement (IAA)

1. **Two native annotators** (one Jordanian, one Palestinian) independently label each
   pilot item.
2. **Agreement targets:** intent & domain — Cohen's κ ≥ 0.75; dialect label — κ ≥ 0.70
   (lower expected, shared core); entity spans — token-level F1 ≥ 0.85.
3. **Adjudication:** a third reviewer resolves disagreements; `annotation_status` moves
   `unverified → annotated → adjudicated` (or `rejected`).
4. **Dialect review** is done by native speakers of the respective dialect; do not let a
   single annotator set both JO and PS labels alone.
5. Log κ/α per batch; do not scale up until the pilot clears the targets.

## 8. Leakage-safe splitting

- Split by **`conversation_id`** (all turns of a conversation stay in one split).
- Additionally cluster **paraphrases / near-duplicates** (normalized-text match, as in
  `Preprocessing_Pipeline.norm_text`) and keep a cluster within one split.
- Keep an **untouched held-out test set**; never use it to tune preprocessing, intents,
  or prompts (mirrors the JODA benchmark rule from Phase 3A).
- Target split (pilot → full): 70 / 15 / 15, stratified by `domain` and `dialect_label`.

## 9. Scope reminders (phase constraints)

- No model training/fine-tuning; no large-scale synthetic generation; no dataset merging.
- Raw datasets and the existing heat model / website / chatbot are untouched.
- Pilot examples are **synthetic & unverified** and labelled as such.
