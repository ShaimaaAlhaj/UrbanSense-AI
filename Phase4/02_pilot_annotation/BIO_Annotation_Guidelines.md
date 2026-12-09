# BIO / Slot Annotation Guidelines — Urban NLP Pilot
### Amman Urban Digital Twin · token-level NER + slot filling (Phase 4 · Task 4)

These are the operational rules a human annotator (or reviewer of the synthetic
seed) follows to produce the **gold BIO layer**. They are enforced by
`../05_evaluation_integration/Dataset_Validation.py` and matched by the tokenizer
in `build_phase4_data.py`. The authoritative label vocabulary is
`Entity_Label_Map.json` (31 BIO labels, IOB2).

> **Pilot status:** the 300 pilot rows are **synthetic & unverified** (`source_type =
> synthetic_illustrative`). Human reviewers *verify* the BIO layer in the Excel
> workbook; nothing here is presented as gold-by-humans until adjudication.

---

## 1. Tokenization (fixed)

Gold BIO is defined on **whitespace + punctuation word tokens**, produced by one regex:

```
TOK = [Arabic letters]+ | [Arabic-Indic digits]+ | [A-Za-z0-9']+ | [^\s]
```

- Arabic word, digit run (Western `71198` **or** Arabic-Indic `٧١١٩٨`), Latin/alphanumeric
  token, or a single other character (e.g. `؟`, `%`, `،`) each become **one token**.
- One tag per token. `len(tokens) == len(bio_tags)` always.
- This token layer is **tokenizer-agnostic**: the model's own sub-word tokenizer
  (WordPiece/SentencePiece) is re-aligned to it at training time — see
  `../03_preprocessing_model_design/Token_Alignment_Strategy.md`.

## 2. IOB2 rules

- `B-<TYPE>` = first token of an entity; `I-<TYPE>` = a continuation token; `O` = outside.
- An `I-<TYPE>` may appear **only** right after `B-<TYPE>` or `I-<TYPE>` of the **same**
  type. No `I-` may open an entity. (Validator: `invalid_iob2_transitions` must be 0.)
- Entities never overlap. Prefer the **longest meaningful** span.

## 3. Clitics (Arabic-specific)

- **Tag the whole orthographic token, clitics included.** Proclitics (`ال`, `بـ`, `لـ`,
  `وـ`, `كـ`) and pronominal enclitics stay inside the one token and inside its tag.
  Example: a street written `وشارع` (و+شارع) is still one `B-STREET` token.
- Do **not** split a clitic into its own token or tag. Sub-token morphology is the
  model tokenizer's job; the gold layer stays on raw tokens so it is stable across models.
- Multi-word entities get `B-` then `I-…`: `شارع المدينة المنورة` →
  `B-STREET I-STREET I-STREET`.

## 4. Numbers

| Surface | Tag | Note |
|---|---|---|
| cell number bound to خلية/cell | `B-CELL_ID` | `الخلية 71198` → `71198` is `B-CELL_ID`; `الخلية` is `O` |
| ranking quantity | `B-TOP_K` | `أعلى 10 خلايا` → `10` is `B-TOP_K` |
| percentage / delta | `B-PERCENTAGE` / `B-PERCENTAGE_POINT_CHANGE` | include the `%`/sign token if separate |
| Arabic-Indic digits | same as above | `٧١١٩٨` is one token, tagged like `71198` |

A bare number with **no** cell keyword and **no** ranking context → leave `O` and set the
record to `requires_clarification`.

## 5. Named entities vs slots (same layer, two consumers)

- **Named entities** (resolved by a geocoder/gazetteer): `LOCATION`, `NEIGHBORHOOD`,
  `STREET`, `LANDMARK`, `TIME_REFERENCE` → evaluated as entity-level NER F1.
- **Slots** (typed tool arguments): `CELL_ID`, `METRIC`, `TOP_K`, `SCENARIO_ID`,
  `INTERVENTION_TYPE`, `PERCENTAGE`, `PERCENTAGE_POINT_CHANGE`, `COMPLAINT_CATEGORY`,
  `TRAFFIC_INDICATOR`, `IMAGE_REFERENCE` → evaluated as slot accuracy + value normalisation.
- The split is recorded in `Entity_Label_Map.json → named_entity_vs_slot`.

## 6. Implicit slots (the only "unlocated" entities)

Some slots are **semantically present but have no surface span** — e.g. the HPI concept in
*«ليش الخلية تطلع أولوية عالية؟»* (no literal "مؤشر الأولوية" string). Record these in
`entities` with `start = -1, end = -1` and **exclude** them from `bio_tags` and
`character_offsets`, so they never create a phantom NER span. These are expected and are
the only entries the validator counts as `unlocated_entities` (pilot: **1**).

## 7. Value normalisation (`entity.value`)

Keep the surface in `entity.text`; put the canonical value in `entity.value`:

| Type | text (surface) | value (canonical) |
|---|---|---|
| cell_id | `٧١١٩٨` | `71198` (int) |
| count | `خمس` / `5` | `5` (int) |
| area | `امانة عمان` | `GAM` |
| intervention_type | `تشجير` | `vegetation` |
| map_layer / metric | `خريطة الحرارة` | `lst` |
| complaint_category | `نفايات` | `waste` |

## 8. CoNLL export

`Urban_NER_CoNLL.txt` is `token<TAB>BIO`, one token per line, blank line between
sentences (300 sentences, 1 864 tokens). `#` lines are comments. It is generated from the
same gold layer; do not hand-edit it — edit the source and regenerate.

## 9. What a reviewer checks in the workbook

1. token span is correct and minimal-but-complete (clitics kept);
2. BIO type is right and IOB2-valid;
3. `entity.value` normalisation is correct;
4. named-entity vs slot assignment matches §5;
5. implicit slots are marked `start=-1`, not force-fit onto a token.

Agreement target for entity spans: **token-level F1 ≥ 0.85** (see
`../05_evaluation_integration/Urban_Evaluation_Protocol.md`).
