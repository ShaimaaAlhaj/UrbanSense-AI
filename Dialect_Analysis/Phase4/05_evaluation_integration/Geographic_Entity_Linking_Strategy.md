# Geographic Entity Linking Strategy
### Amman Urban Digital Twin · Phase 4 · Task 7

How a recognised location mention (NER output) is **resolved to a real spatial key** — or
**honestly refused** when no verified geometry exists. Grounded in the live backend; **no
fabricated coordinates, polygons, or averages, ever.**

---

## 1. The spatial keys (what is real)

| Key | Status | Resolver (today) |
|---|---|---|
| **cell_id** (41 524-cell ~100 m grid) | ✅ fully supported | validated against the grid; out-of-grid → `NO_DATA` |
| **GAM** (Greater Amman Municipality) | ✅ only verified **area** | `query_router.verified_gam_name()` |
| **neighbourhood** (صويلح، خلدا، عبدون…) | ⚠️ recognised, **no geometry** | matched to `KNOWN_NEIGHBOURHOODS` → **grounded NOT_SUPPORTED refusal** |
| **street / landmark** | planned (traffic/geocoder) | no resolver today |

## 2. Linking pipeline

```
NER span (LOCATION / NEIGHBORHOOD / STREET / LANDMARK / CELL_ID)
   │
   ├── CELL_ID  → parse int → validate in grid → cell_id   (supported)
   ├── area     → normalise alias → GAM?                    (supported, GAM only)
   ├── neighbourhood → match KNOWN_NEIGHBOURHOODS           → NOT_SUPPORTED (grounded refusal)
   │                 → no match → CLARIFICATION_REQUIRED
   └── street/landmark → (planned geocoder/gazetteer)       → planned
```

- **Normalisation for matching only** uses the folded view (`*_norm`: alef/ya/ta, tashkeel,
  spelling variants الجبيهة/جبيهة) — this is the *one* place folding is appropriate, and it
  is matching-only, never shown back or stored as gold.
- **Resolution always returns one of:** a real cell_id, GAM, a grounded refusal, or a
  clarification request. Never invented geometry.

## 3. Disambiguation rules

- `عمّان` alone: city vs municipality → resolve to **GAM** only for area-average intent;
  otherwise treat as a general reference and (if a number is needed) ask for a cell.
- cell_id vs count: a number is a cell only with a singular cell keyword (خلية/cell); plural
  خلايا + number = count (per `Urban_Entity_Schema.json`).
- Overlapping types (الدوار السابع = street-like circle vs landmark): prefer the longest
  span; record the ambiguity in reviewer notes.

## 4. Future gazetteer (planned, honest)

- A neighbourhood/street/landmark gazetteer **with verified geometry** would upgrade those
  from refusal to resolution. Candidate seeds: official GAM boundaries, OSM (license check),
  Maknuune-style Palestinian/Jordanian place-name lists for surface variants.
- Until polygons are verified, the system **refuses gracefully** rather than approximating —
  this is a feature (trust), not a gap to paper over.

## 5. Entity-linking evaluation

- **Linking accuracy** on the subset with a gold spatial key (cell_id, GAM).
- **Refusal correctness:** a known-but-unsupported neighbourhood must yield NOT_SUPPORTED,
  not a fabricated number (precision of refusals).
- **Clarification rate:** unresolved/ambiguous → clarification, measured vs wrong-resolution.

## 6. Integration contract

NER proposes the span; the **backend resolver owns the decision** (cell/GAM/refuse/clarify).
The model never fabricates a location or its data. See `System_Architecture.md`.

## 7. Scope guard

No new geometry, geocoder, or gazetteer is built in this phase. This documents resolution
against the **existing** verified keys and the honest-refusal policy for everything else.
