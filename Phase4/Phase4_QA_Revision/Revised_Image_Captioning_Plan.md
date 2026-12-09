# Revised Image Captioning Plan (two modalities)
### UrbanSense-AI · Phase 4.1 · audit item 10

The original design mixed satellite and street-level imagery. This revision **separates the
two visual modalities**, each with its own annotation schema, visible-attribute set, model
candidates, and evaluation — and specifies a **real** captioning experiment (pretrained
vision-language models + a CNN baseline), not template-filling masquerading as a learned
model. **No CV model is trained and no captions are generated in this phase.**

---

## 1. Two separate modalities

| | **A. Sentinel-2 satellite patches** | **B. Street-level / user-uploaded photos** |
|---|---|---|
| Source | Sentinel-2 ~10 m RGB tiles aligned to grid cells (existing) | phone/street photos (future; none exist yet) |
| Viewpoint | top-down, ~10 m/px | ground-level, high detail |
| Status | retrieval-by-cell **supported**; captioning **planned** | entirely **planned** (no data yet) |

**Do not conflate their schemas or claim one model serves both.**

## 2A. Sentinel-2 — visible attributes (resolution-honest)

Reliably inferable at ~10 m: **greenery/vegetation fraction, built-up density, bare soil,
broad water bodies, large shade masses, general land-cover mix.**

**NOT visible at 10 m — must not be claimed:** individual road defects, sidewalk condition,
waste piles, drainage faults, street furniture. The annotation template flags these as
*not visible at this resolution*; a caption asserting them is a groundedness failure.

Annotation schema (satellite): `greenery_level`, `built_up_level`, `bare_level`,
`water_present`, `shade_level`, `dominant_land_cover`, `caption_ar` (grounded, dialect-aware),
`not_visible_flags[]`.

## 2B. Street-level — visible attributes

Ground photos legitimately support: **road defects/potholes, sidewalk presence &
accessibility, vegetation/shade at eye level, waste accumulation, drainage/standing water,
visible infrastructure condition, pedestrian environment.**

Annotation schema (street): `road_condition`, `sidewalk_accessible`, `vegetation_shade`,
`waste_present`, `drainage_issue`, `infrastructure_notes`, `caption_ar`, `safety_flags[]`.

## 3. Real captioning experiment (design)

Compare, when run on Kaggle/Colab (GPU):

1. **Pretrained vision-language models** (zero-/few-shot then fine-tune): e.g. BLIP-2 /
   InstructBLIP / a multilingual VLM; for Arabic output, a VLM + Arabic decoder or
   post-translation into dialect via the response framework.
2. **CNN-based captioning baseline**: CNN encoder (ResNet/EfficientNet; or a remote-sensing
   encoder for satellite) + LSTM/Transformer decoder trained on paired image–Arabic captions.
3. **Grounded attribute→template** (control, honestly labelled): attributes → Arabic sentence.
   This is a **baseline/control**, explicitly **not** evidence of a learned captioning model.

Each experiment reports which modality it targets; a satellite model is never evaluated on
street data or vice-versa.

## 4. Hard honesty rules (audit)

- **Template filling is not a learned model.** Any template-generated caption is labelled as
  such and excluded from "captioning model implemented" claims.
- **No temperature from RGB.** Ordinary RGB photographs (or RGB satellite composites) are
  **not** used to infer actual temperature; heat values come only from the heat backend.
- **No fabricated captions** for images that do not exist; the street-level set has **no data
  yet** and is marked planned.
- Satellite captions never assert sub-resolution objects (§2A).

## 5. Data status

- Satellite: ~500-image integration data model exists (RGB standardized archive, 320 m
  patch context, upscaled from 32×32 native) — supports retrieval + attribute annotation; a
  paired Arabic-caption corpus does **not** exist yet.
- Street-level: no dataset; collection is future work (ties to the native-speaker protocol
  for the Arabic captions).

## 6. Evaluation

- Attribute heads: per-attribute F1 vs human labels.
- Captions: BLEU/ROUGE/CIDEr **plus** human adequacy/fluency + **dialect naturalness**;
  a **groundedness** check (every asserted attribute human-verifiable in the image;
  sub-resolution assertions penalised).
- Separate leaderboards per modality.

## 7. Scope guard

No CV training, no caption generation, no uploaded-image analysis in this phase. Current
real capability = Sentinel-2 **retrieval by cell**. Everything else is planned and labelled.
