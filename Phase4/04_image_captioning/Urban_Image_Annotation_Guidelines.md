# Urban Image Captioning — Annotation Guidelines (Pilot)
### Amman Urban Digital Twin · Visual urban analysis

**Status:** pilot framework (Phase 4). Defines how to annotate urban images for captioning and
visual analysis. It does **not** create captions for real images automatically — all captions are
produced by **human annotators** looking at the actual image. Companion:
`Urban_Image_Annotation_Template.csv`.

> **Capability note.** Today the backend only *retrieves* a stored Sentinel-2 RGB patch by cell
> (`get_image_by_cell`). **Captioning / visual analysis of images is a PLANNED module** — mark all
> caption work accordingly and never present it as implemented.

---

## 1. Two image sources (keep separate)

| Source | What it is | What is visible | What is NOT visible |
|---|---|---|---|
| **Sentinel-2 RGB patch** (the existing 500-image set) | ~10 m satellite composite, upscaled from 32×32 native, ~320 m context | coarse land cover: vegetation vs built-up vs bare/paved, large roads, water | sidewalks, waste piles, drainage, road cracks, shade detail, individual objects |
| **Street-level photo** (PLANNED uploads) | ground photo | trees, asphalt, sidewalks, waste, drainage, road defects, shade | wide-area land cover, exact geolocation |

Choose the caption's claims to match what the source can actually show.

## 2. Golden rules

1. **Caption only what is visible.** Every claim in a caption must be backed by a region of the
   image (`visual_evidence`). If unsure, lower confidence in `uncertainty`, don't guess.
2. **Never infer temperature from an RGB image.** LST comes from the thermal/heat dataset, not from
   how "hot" a photo looks. Do not write surface-temperature claims in a caption.
3. **No captions for nonexistent images.** Only annotate images that exist and are referenced by a
   real `image_id` (+ `linked_cell_id` / coordinates when available).
4. **Resolution honesty (Sentinel-2).** Do NOT claim to see sidewalks, waste, drainage, or road
   cracks in a 10 m patch — mark them "not resolvable at this resolution" in `uncertainty`.
5. **Mark synthetic/illustrative rows** as such; they are not real observations.

## 3. Fields (see the template)

`image_id` · `image_source` · `license` · `coordinates_lat_lon` · `linked_cell_id` ·
`visible_objects` (controlled list below) · `urban_characteristics` (qualitative: built density,
vegetation fraction, paved fraction — low/medium/high) · `reference_caption_en` ·
`reference_caption_ar_msa` · `dialect_caption_jo_ps` (natural JO/PS) · `dialect_label` ·
`visual_evidence` (where in the image) · `uncertainty` · `annotator` · `human_review_status`.

**visible_objects controlled vocab:** `trees/greenery`, `asphalt/paved`, `buildings`,
`bare_ground`, `major_road`, `water`, `shade`, `sidewalk`, `waste`, `drainage`, `vehicles`, `other`.
(The last six are typically **street-level only**.)

## 4. Visual topics to cover (per the project)
tree canopy & greenery · asphalt & paved surfaces · buildings & urban density · shade & visible
environmental conditions · road defects · sidewalk condition & accessibility · waste accumulation ·
drainage problems. For each, state whether it is **visible in the given source** before captioning it.

## 5. Dialect captions
- Write a natural **Jordanian or Palestinian** caption; use `shared_levantine` wording when it is
  shared, and don't force a country label (same rule as the text guidelines).
- Keep the MSA reference caption factual and short; the dialect caption may be more conversational
  but must not add unseen claims.

## 6. Evidence & uncertainty
- `visual_evidence`: e.g. "green patches in upper-left quadrant", "wide grey strip = major road".
- `uncertainty`: low/medium/high + reason (resolution, ambiguity, occlusion). A claim the source
  cannot support = high uncertainty or omit.

## 7. Human review
Two annotators caption independently; a third adjudicates disagreements. `human_review_status`:
`illustrative_unverified → annotated → adjudicated → approved/rejected`. Caption-grounding is scored
in `Urban_Evaluation_Protocol.md` (does every claim have visible evidence?).

## 8. Scope reminders
No synthetic caption is a validated human caption. No temperature inference from RGB. Uploaded-image
analysis is planned, not built. Sentinel-2 licensing (Copernicus) to be verified before redistribution.
