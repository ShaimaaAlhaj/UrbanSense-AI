# Urban Dataset Collection Protocol
### Amman Urban Digital Twin · Phase 4 · Task 2

How the urban NLP dataset grows from the **300-row synthetic pilot** to a
human-authored, review-cleared corpus large enough for model training — **without**
fabricating data, locations, or backend results, and without large-scale synthetic
generation in this phase.

---

## 1. Why a pilot first

The pilot (`../02_pilot_annotation/Urban_Pilot_Dataset.csv`, 300 rows) exists to
**prove the schema, taxonomy, entity set and tooling** end-to-end before any expensive
human collection or any training. It is explicitly `synthetic_illustrative` and
`unverified`. 300 examples are **not** a training set (see restrictions); they are a
contract and a QA harness.

Realised pilot composition (validated 2026-12-05):

| Axis | Distribution |
|---|---|
| Records | 300 (151 paraphrase groups, 10 conversations) |
| Dialect | jordanian 115 · shared_levantine 58 · palestinian 47 · msa 39 · code_switch 38 · arabizi 3 |
| Domain | heat_lst 50 · HPI 30 · mitigation 40 · complaints 40 · traffic 30 · map 30 · image 30 · multi-turn 30 · ambiguous/unsupported 20 |
| Capability | supported 134 · partial 14 · planned 152 |

## 2. Source priority (most → least trusted)

1. **Native-authored** (`native_authored`): real Jordanian/Palestinian speakers write
   queries from prompts per domain. **Primary source for scale-up.**
2. **Real user logs** (`user_log`): once the web assistant is live, collect anonymised
   queries (consent + PII scrub). Highest ecological validity.
3. **Adapted from Alexandria** (`adapted_from_alexandria`): mine genuinely urban turns
   from the Alexandria JO/PS conversations as seeds (CC terms permitting) — re-annotated
   to this schema, never copied as labels.
4. **Synthetic illustrative** (`synthetic_illustrative`): template-based; **capped at the
   pilot** in this phase. Used only to cover rare intents until native data arrives.

Every row carries its `source_type`; models can be trained/ablated with or without
synthetic rows.

## 3. Collection workflow (per batch)

1. **Prompt native speakers** per domain/intent with capability context (what the system
   can actually answer) and the dialect they speak. Ask for natural phrasing, including
   misspellings and code-switching — do not sanitise.
2. **De-identify**: strip names, phone numbers, exact home addresses; keep neighbourhood
   references (needed for geo). Record consent.
3. **Pre-annotate** with the current parser (`arabic_nlp.parse`) to speed review — but the
   parser's output is a *suggestion*, never gold.
4. **Two-reviewer annotation + adjudication** in the Excel workbook (Task 11).
5. **Validate** every batch with `Dataset_Validation.py`; a batch with any error does not
   merge.
6. **Leakage-safe assignment** to train/val/test by paraphrase group **and** conversation
   id (§5).

## 4. Target size (post-pilot, for future training — not built here)

Indicative, to be revised after IAA on the pilot:

| Split | Target rows | Notes |
|---|---|---|
| Train | ~3 500 | stratified by domain × dialect |
| Validation | ~750 | tuning only |
| Test (held-out) | ~750 | frozen; never used for tuning/prompts |

Minimum per intent before it is "trainable": ≥ 150 examples across ≥ 2 dialects, ≥ 2
source types. Planned-capability intents are collected for NLU **understanding** only and
stay flagged `planned` until their backend module exists.

## 5. Leakage-safe splitting (same rule as Phase 3A)

- All turns of a `conversation_id` → one split.
- All members of a `paraphrase_group_id` → one split (near-duplicate normalized text).
- Test set is **frozen**; preprocessing, taxonomy and prompts are tuned on train/val only.
- Stratify by `domain` and `dialect_label`.

## 6. Ethics, licensing, privacy

- User logs require explicit consent + PII removal; store the scrub rule with the batch.
- Alexandria-derived seeds: confirm license terms before redistribution (Phase-1 flagged
  "verify at source"). Re-annotation is transformative; still cite the source.
- No personal data in any export; the user's own identity is never stored.
- Dialect labels are set by native speakers of that dialect (§IAA in the guidelines).

## 7. Explicit limitations (carried forward)

- The pilot's dialect mix is **author-chosen**, not population-representative; real
  distribution comes only from user logs.
- Planned-domain rows (mitigation, complaints, traffic, uploaded-image) describe *intended*
  behaviour; they must not train a model to claim those answers until the modules ship.
- Amman sub-dialect coverage is thin in the source corpora (Phase-1 finding); native
  collection must target Ammani phrasing deliberately.
