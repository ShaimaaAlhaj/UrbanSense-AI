# Revised Dialect Response Generation Strategy
### UrbanSense-AI · Phase 4.1 · audit item 7

The original pilot had **one response template per intent** (19 total), and `response_dialect`
produced no real text difference. This revision defines a **richer response framework** with
multiple valid phrasings per grounded result, genuinely distinct JO / PS / shared registers,
scientific accuracy, and contextual follow-ups — grounded in Alexandria (conversational
style) and Maknuune (Palestinian lexicon), and **never** using JODA MSA target text as a
dialect response target. **No generative model is trained here.**

---

## 1. Principle (unchanged, enforced)

Retrieve the **value** from the backend; generate the **sentence**. Templates keep
`{placeholders}`; the only allowed literal is the HPI `/100` scale ceiling (validator checks
0 fabricated numbers). Numbers never live in the dataset.

## 2. Response annotation framework (new)

Each record carries a **response bank**, not a single string:

```
responses: {
  jordanian:        ["…{observed_lst_c}…", "… (variant 2) …"],
  palestinian:      ["…", "…"],
  shared_levantine: ["…"],
  register:         {follow_up: "…", clarification: "…", refusal: "…"},
  dialect_naturalness: <native rating 1-5, filled by reviewer>,
  scientific_notes: "units °C; LST is surface not air; HPI 0-100; historical composite"
}
```

- ≥ 2 phrasings per available dialect per grounded result (breaks the one-template problem).
- Each phrasing is a **surface realisation of the same grounded value** — different wording,
  identical facts.
- Follow-up register handles multi-turn ("وهاي الخلية؟" → reuse context, new value).

## 3. Genuinely distinct registers (examples, placeholders only)

| Register | Example (cell temperature) |
|---|---|
| jordanian | «حرارة سطح الخلية {cell_id} حوالي {observed_lst_c} درجة.» |
| jordanian (v2) | «الخلية {cell_id} سخنة، حوالي {observed_lst_c}°م ع السطح.» |
| palestinian | «سخونة سطح الخلية {cell_id} تقريبًا {observed_lst_c} درجة.» |
| shared_levantine | «حرارة سطح الخلية {cell_id}: {observed_lst_c}°م.» |
| refusal (NO_DATA) | «الخلية {cell_id} مش ضمن الشبكة، ما عندي قراءة إلها.» |

`response_dialect` now **selects a real bank entry**; it is not cosmetic.

## 4. Grounding the dialect style (resources — analysis only)

- **Alexandria JO/PS conversations** → mine *conversational style* (turn openings, politeness,
  hedging, question forms) to make responses sound like real chat, not MSA. Style patterns
  only; no text copied as labels. Licence verified before any redistribution.
- **Maknuune (Palestinian lexicon, 36,302 entries, all 17 columns preserved)** → Palestinian
  lexical enrichment (word choice, synonyms) for the `palestinian` bank.
- **JODA is explicitly NOT used** as a dialect response target: its "Corrected Text" is a
  dialect→MSA rewrite (Phase-1 verified), so it would push responses toward MSA — the opposite
  of the goal. JODA stays a diacritization/MSA resource only.

## 5. Scientific accuracy guardrails

- Units stated (°C); LST labelled as **surface** temperature, not air/weather.
- HPI on 0–100 with the standard caveat (`HPI_CAVEAT_AR`); never implied as validated/certain.
- Historical composite framing (no "now"/"today" claims — those route to OUT_OF_SCOPE).
- Planned-capability answers keep the "(مُخطَّط) …" framing; refusals state the real reason.

## 6. Generation tiers (deployable path)

- **T1** template fill (exists in backend today).
- **T2** dialect response **bank** selection (this revision) — deployable, no model.
- **T3** constrained LLM surface realisation (planned) with value-pinning + a post-check that
  rejects any number not in the backend result and preserves refusals. Not built here.

## 7. Evaluation

- Native-speaker **dialect naturalness** (1–5) + adequacy, per register (automatic BLEU/ROUGE
  are weak for dialect — secondary only).
- **Groundedness**: 100% of numeric content traces to a backend value (automatic).
- **Refusal integrity**: NO_DATA / NOT_SUPPORTED / OUT_OF_SCOPE never become answers.

## 8. Scope guard

No generative training in this phase. The response **bank** is annotation + templates;
T3 generation is planned with guardrails.
