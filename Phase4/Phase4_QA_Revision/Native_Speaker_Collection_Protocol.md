# Native-Speaker Data Collection Protocol
### UrbanSense-AI · Phase 4.1 · audit item 6

A protocol to replace the synthetic pilot's author-chosen phrasing with **natural,
population-grounded** Jordanian (Ammani) and Palestinian Arabic — because the pilot's
dialect mix is unbalanced and its phrasing is repetitive. **No large-scale synthetic
generation**; all synthetic records stay `synthetic_illustrative` + `unverified` until a
native speaker verifies them.

---

## 1. Why (grounded in the audit)

Corrected pilot dialect **identity** (script/style now separated out):

| dialect_identity | records |
|---|---|
| jordanian | 110 |
| shared_levantine | 97 |
| palestinian | 48 |
| msa | 36 |

Palestinian is under-represented and Ammani JO is thin in the source corpora (Phase-1
finding: Alexandria JO = single Irbidi sub-dialect; Amman absent). Natural collection must
deliberately target **Ammani JO** and **Palestinian** urban speech.

## 2. Separate the three axes (do not conflate)

- **dialect_identity**: jordanian / palestinian / shared_levantine / msa — a linguistic
  identity set by a **native speaker of that dialect**.
- **writing_style**: colloquial / formal / terse / verbose.
- **script**: arabic / mixed (code-switch) / arabizi (Latin-script Arabic).

Rules: code-switching and arabizi are **script**, not dialect — never let them replace the
dialect label. Shared Levantine wording (شو/بدي/مش) stays `shared_levantine`; **do not force
a country label** without a genuine JO- or PS-specific marker.

## 3. Recruitment & targets

- ≥ 6 contributors: ≥ 3 native **Ammani Jordanian**, ≥ 3 native **Palestinian** (varied
  sub-dialects). At least one MSA-fluent contributor for formal phrasing.
- Target balance per intent: ≥ 150 examples/intent at scale, each ≥ 2 dialect identities
  and ≥ 2 scripts; cap any single contributor at ~30% of an intent to avoid idiolect bias.
- Collect **supported** intents heavily (deployable) and **planned** intents for NLU
  understanding only (flagged planned).

## 4. Elicitation method (natural, not templated)

- Give contributors a **situation**, not a sentence to copy: e.g. "You want to know how hot
  grid cell 71198 is — ask the assistant however you naturally would." Encourage variants,
  misspellings, code-switching; **do not sanitise**.
- Collect 3–5 natural paraphrases per situation from different speakers → real paraphrase
  families (feeds `paraphrase_group_id` / `leakage_group_id`).
- Include multi-turn dialogues (follow-ups) with real context.
- Capture dialect naturalness self-rating + the contributor's dialect identity.

## 5. Consent, privacy, licensing

- Written consent; data used for research. Contributor identity stored **separately**, never
  in the dataset. The project owner's own identity/email is never stored in any export.
- PII scrub: remove personal names, phone numbers, exact home addresses; keep neighbourhood
  references (needed for geo). Record the scrub rule with each batch.
- Alexandria-derived *style seeds* only after confirming CC terms (Phase-1 "verify at
  source"); re-annotation is transformative but cite the source.

## 6. Annotation & QA (links to the workbooks)

1. Pre-tokenize with the Unicode-aware tokenizer; pre-fill nothing semantic.
2. Two **independent, blind** reviewers (`Reviewer1_Independent.xlsx`,
   `Reviewer2_Independent.xlsx`) — no seed labels, no cross-view.
3. Adjudicate disagreements (`Adjudication_Workbook.xlsx`); merge/export with
   `Annotation_Export.py` (computes real κ only over doubly-reviewed rows).
4. **IAA gate before scale-up:** intent/domain κ ≥ 0.75; dialect κ ≥ 0.70 (shared core
   lowers ceiling); entity token-F1 ≥ 0.85. κ/α logged per batch; **no fabricated scores**.
5. Validate every batch with `Revised_Dataset_Validation.py`; a batch with any error does
   not merge.

## 7. Scale-up plan

Pilot (synthetic, QA) → native pilot (~300 natural, verified) → clear IAA gates → full set
(~5 000) stratified by intent × dialect × script, split by `leakage_group_id` +
conversation. Training only afterwards, on Kaggle/Colab.

## 8. Scope guard

No model training, no large-scale synthetic generation. This protocol governs *human*
collection; until it runs, the dataset stays explicitly synthetic & unverified.
