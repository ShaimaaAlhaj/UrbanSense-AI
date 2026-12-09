# Image Captioning / Visual Analysis Architecture
### Amman Urban Digital Twin · Phase 4 · Task 9

Design for the **visual module**: generating Arabic (dialect-aware) captions and urban
attribute descriptions for the Sentinel-2 satellite patches tied to grid cells. **Design
only — no model is trained and no captions are generated in this phase.**

> **Capability honesty.** Today the backend only **retrieves** a stored Sentinel-2 patch by
> `cell_id` (`heat_retrieval.get_image_by_cell`, intent `lookup_satellite_image` =
> *supported*). Captioning / attribute analysis of a patch or an uploaded image is
> `analyze_uploaded_image` = **planned** and must never be presented as working.

---

## 1. Inputs (grounded in the imagery work)

- **Source:** Sentinel-2 patches (~10 m resolution) aligned to the LST/HPI grid cells
  (see the UrbanSense imagery audit + integration data model). RGB (+ optionally NIR) tiles.
- **Caption seeds:** `Urban_Image_Annotation_Template.csv` +
  `Urban_Image_Annotation_Guidelines.md` (this folder) define the attributes humans label:
  greenery/vegetation, built density, paved/asphalt share, shade, water — the urban-heat
  relevant features that are actually visible at 10 m.
- **Resolution honesty:** features **not** reliably visible at 10 m (road defects, sidewalk
  condition, waste piles, drainage) are flagged in the guidelines as *likely not visible*;
  the model must not claim them. This is baked into the annotation template.

## 2. Two tasks, two heads

| Task | Output | Status |
|---|---|---|
| **Attribute tagging** | structured labels (greenery %, built-up, shade, water) per patch | planned, feasible at 10 m |
| **Caption generation** | 1–2 Arabic sentences (dialect-aware) describing the patch | planned |

Attribute tagging is prioritised: it is more reliable at 10 m and feeds the heat narrative
("هاي الخلية إسمنتية أكثر من خضرا، إلها علاقة بالحرارة العالية").

## 3. Architecture options (to evaluate later)

```
Sentinel-2 patch
   │  CNN / ViT encoder (ResN/EfficientNet or a remote-sensing ViT)
   ▼
image features
   ├── attribute head (multi-label) → greenery/built/shade/water
   └── caption decoder:
          A) template-filling from attributes (SAFE default, fully grounded)
          B) transformer decoder (Arabic) conditioned on image features (planned)
```

- **Option A (grounded template captions)** is the recommended first step: attributes →
  Arabic sentence templates (same placeholder discipline as the text side). No
  hallucination risk; dialect handled by the response generator
  (`../05_evaluation_integration/Dialect_Response_Generation_Strategy.md`).
- **Option B (learned Arabic decoder)** needs a paired image–Arabic-caption dataset that
  **does not exist yet**; building it is future work (ties to the 500-image data model).

## 4. Why not uploaded-image analysis now

- No trained vision model; no paired Arabic caption corpus; uploaded images have unknown
  provenance/resolution. Marked `planned`. The assistant answers such asks with the
  honest "(مُخطَّط) …" template already in the taxonomy.

## 5. Evaluation (when built)

- Attribute head: per-attribute F1 vs human labels (the template's reviewed labels).
- Captions: BLEU/ROUGE/CIDEr **plus** human adequacy/fluency + **dialect naturalness**
  (native raters) — automatic metrics alone are inadequate for dialect (see eval protocol).
- **Groundedness check:** every claimed attribute must be human-verifiable in the patch;
  penalise captions asserting non-visible features.

## 6. Integration with heat

Caption/attributes are an **explanatory layer** over the heat answer, not a data source for
temperature. The numeric heat/HPI always comes from the heat backend; the image module only
*describes* the surface. Cross-module contract in `System_Architecture.md`.

## 7. Scope guard

No CV training, no caption generation, no uploaded-image analysis in this phase. This
documents the design and the (honest) current retrieval-only capability.
