# Scenario feasibility matrix

### Current status (as of 2026-10-30) -- read this first
Four interventions are operational end-to-end, including the UI: urban greening (`trees`),
cool roofs (`cool-roofs`), the combined scenario (`custom`, trees + cool roofs in one model
call -- see section 4), and, as of 2026-10-30, **reflective pavement** (`pavement`), shipped as
an explicitly labelled **EXPLORATORY** tier -- selectable and runnable, but disclosed everywhere
in the UI as resting on a remotely-sensed (not measured) area input. See "Reflective pavement:
implemented as exploratory (2026-10-30)" below for the full reasoning. Two interventions remain
NOT selectable: green roofs and rain gardens, plus "permeable paving" in its original
permeability sense (reflective pavement is a *different* intervention, not an implementation of
permeable paving -- the two must never be conflated; see section 3).
- **Implemented (exploratory) -- reflective pavement:** the 2026-10-29 pilot (see "Pilot result"
  below) correctly found that OSM alone could not supply a validated pavement-area layer. The
  2026-10-30 follow-up found and validated a genuinely different, citywide, remote-sensed source
  (JRC GHS-BUILT-C-MSZ satellite land-cover classification) and confirmed STATISTICALLY -- via an
  OLS decomposition of this model's OWN `albedo` predictor, not by assumption -- that the
  resulting pavement-fraction layer explains real variance in actual cell reflectance (R² rises
  from 0.4179 to 0.4858 when it is added; pavement coefficient t ≈ -74, p ≈ 0). This is a
  materially different, stronger evidentiary basis than the pilot's buffered-OSM estimate, which
  is why the scenario is now shipped -- clearly labelled exploratory, not withheld pending further
  work, and not presented with the same confidence as the three validated-reference scenarios
  above.
- **Blocked -- green roofs:** the dominant cooling mechanism (rooftop evapotranspiration / latent
  heat) has no predictor and needs a separate model term; and even the minor reflectance component
  cannot be set, because there is no consensus green-roof albedo (0.12-0.85) AND the per-roof
  baseline reflectance is not separable from the whole-cell `albedo` predictor, so the reflectance
  *change* to apply is indeterminate from available data. A 2026-10-30 remote-data search
  (satellite ET products, soil-moisture retrievals) confirmed this is not an area/input-sourcing
  gap that remote sensing can close -- see "Green roofs and rain gardens: remote-data search
  (2026-10-30)" below.
- **Blocked -- rain gardens & permeable-paving-as-permeability:** the dominant thermal mechanisms
  (infiltration / moisture-dependent evaporation, with porosity changing thermal inertia) have no
  predictor, so the model cannot represent them credibly in either direction. Convergent multi-source
  evidence of dry-summer warming is real-world *context* for interpreting the intervention, not the
  modelling blocker, and predicted warming is never itself a rejection reason (see section 3). As
  with green roofs, no remote data source changes this: the missing ingredient is a MECHANISM
  (infiltration/soil-moisture dynamics), not an input layer that could be sourced remotely.

Sections 1-3 were substantively re-researched on 2026-10-28 against primary/peer-reviewed
literature (see each "Evidence update (2026-10-28)" subsection), given implementation plans on
2026-10-29, and re-examined for remote-data options on 2026-10-30. Reflective pavement is now
implemented; green roofs and rain gardens remain informational cards because the blocker in both
cases is a missing model mechanism, which no remote dataset can supply.

This document evaluates the three scenario cards NOT connected to the model (`green-roofs`,
`rain-gardens`, `permeable-paving` -- see `dist/data.js`). It exists because a card appearing
in the interface is not evidence that it is scientifically implementable with this project's
model and data -- each one is assessed independently against the same eight questions, and a
status (operational / exploratory-feasible / unavailable-research-pending) is assigned only
when the reasoning supports it. Nothing here changes the model, its predictors, or its
training data.

Shared context for all four: the model's 12 predictors are `ndvi, ndbi, elevation_m,
slope_deg, built_up_fraction, tree_fraction, bare_fraction, aspect_sin, aspect_cos, albedo,
built_up_wc2021, building_height_ghsl2018` (see `backend/engine.py`, `Final_Predictor_Order.txt`).
Only two predictors have an established, verified, literature-sourced intervention
transformation in this project: `tree_fraction`/`ndvi` (urban greening, Phase 10) and
`albedo` (cool roofs, Phase 12-14). Any new scenario has to route through a change in one
or more of these 12 predictors -- there is no mechanism for the model to respond to
anything else (e.g. infiltration rate, irrigation, substrate moisture, indoor-outdoor heat
transfer), because those are not columns in the training data.

---

## 1. Green roofs

| Question | Answer |
|---|---|
| What does the user specify? | Currently nothing -- no `parameters` array exists for `id:'green-roofs'` in `dist/data.js`. If connected, a plausible input would be a roof area/percentage and a vegetation type (extensive/intensive), analogous to the cool-roof card. |
| Which processes would change? | Roof-surface albedo (modest increase, ~0.15-0.25 for a vegetated roof vs ~0.08-0.15 for typical dark roofing -- smaller than a white cool-roof coating's range), evapotranspiration/latent heat flux from the substrate and plants (the literature-documented DOMINANT cooling mechanism for green roofs), substrate thermal mass/insulation changes, and substrate moisture content (irrigation-dependent, a human decision this project cannot observe). |
| What existing predictors/data could represent this? | `albedo` could, in principle, absorb a modest reflectance increase the same way the cool-roof scenario already does -- using the SAME building-footprint roof-fraction layer (`data/roof_fraction_by_cell.csv`) built for cool roofs. This is the only mechanistically-honest reuse available. |
| What important mechanisms are missing? | Evapotranspiration/latent heat flux -- the dominant real-world green-roof cooling pathway -- has no representation in this model at all; no predictor encodes substrate moisture, plant transpiration, or irrigation. `tree_fraction`/`ndvi` are NOT a valid stand-in: they were derived from satellite land-cover classification of GROUND-level woody tree canopy, not rooftop sedum/grass vegetation, and Amman's training imagery almost certainly contains too few real green roofs for the model to have learned any roof-specific vegetation-to-LST relationship in the first place -- any `tree_fraction` bump would be borrowing a ground-vegetation effect size and silently relabelling it as a rooftop effect. This is exactly the substitution the audit brief instructs against. |
| Is the current model suitable? | Only partially, and only for the smaller of the two cooling mechanisms (reflectance). Using `albedo` alone would systematically UNDERSTATE a real green roof's cooling (it omits the usually-larger evapotranspiration term), not merely approximate it. |
| What additional data/modelling would be needed? | A literature-sourced, Amman-appropriate green-roof reflectance range (not yet researched in this session); ideally a fine-resolution urban microclimate or building-energy model (e.g. ENVI-met, EnergyPlus) to represent evapotranspiration and thermal mass -- a different modelling paradigm from this project's empirical grid-cell ML approach, not a natural extension of it. |
| Can meaningful validation be performed? | Not against this project's data: there is no known inventory of existing green roofs in Amman to check the model's (or any proxy's) predictions against, and the one component this model could represent (reflectance) is the smaller contributor, so even a good model-fit on that term would not validate the omitted, larger term. |
| What can honestly be reported? | A reflectance-only partial proxy could be built using the SAME roof-fraction and eligibility infrastructure as cool roofs, but it would need to be labelled, prominently, as excluding the dominant cooling mechanism -- i.e. a disclosed LOWER BOUND, not a green-roof simulation. Given that caveat is easy to lose in a UI card, and no reflectance source has been verified yet, this is **not implemented**. |
| **Status** | **Not established with this model/data (research-pending).** This is not a claim that green roofs are impossible to model in principle, only that this project's current predictors and data do not support a defensible estimate. See the evidence update directly below for what a literature search actually found when asked to source the reflectance range this row originally flagged as missing -- the answer sharpens, rather than removes, the blocker. |

### Evidence update (2026-10-28)
The 2026-10-25 draft above left open the possibility of a disclosed, reflectance-only
"lower bound" proxy once a literature reflectance range was sourced. A literature search was
carried out for this review; the result is that sourcing a range did not clear that bar --
it revealed two independent problems, both found in peer-reviewed sources, not assumed:

1. **No consensus reflectance range, unlike cool-roof coatings.** This project's existing
   cool-roof pathway uses an EPA-sourced, narrow, product-driven range (typical roofing
   ~5-15% reflectance, purpose-made cool coatings ~85-90% -- see `backend/engine.py`
   `COOLROOF_APPLICATION_INPUT_MAX_PP`). Green roofs have no equivalent single authority.
   Measured green-roof solar reflectance values found in this search ranged from as low as
   0.12 up to 0.85 depending on vegetation health, growing-medium coverage, season and
   measurement method, and at least one comparison found a green roof LESS reflective than
   the specific conventional roof it was measured against. Picking any one number would be
   picking a side in an active measurement disagreement, not applying a settled figure.
2. **The dominant mechanism can collapse entirely without irrigation, which this project
   cannot observe or assume.** Li, D., Bou-Zeid, E., & Oppenheimer, M. (2014). "The
   effectiveness of cool and green roofs as urban heat island mitigation strategies."
   *Environmental Research Letters*, 9(5), 055002. https://doi.org/10.1088/1748-9326/9/5/055002
   (fetched and read in this session) models both strategies explicitly: cool roofs cool by
   raising albedo (a property that does not depend on water), while "the essence of the green
   roof strategy is to increase the latent heat flux" (evapotranspiration) -- and the paper
   states plainly that under drought conditions "the cooling effect provided by green roofs is
   almost completely eliminated." Amman's baseline period (JJA, summer) is the city's dry
   season; this project has no data on whether a hypothetical future green roof would be
   irrigated, and per this audit's own constraints must not assume an observation it does not
   have. The two findings compound: even if a single defensible reflectance number existed,
   using it alone would still misrepresent an intervention whose real-world cooling depends on
   an irrigation assumption this project is not in a position to make either way.

   This also means the earlier framing ("a reflectance-only lower bound would UNDERSTATE
   cooling by omitting evapotranspiration") was itself too optimistic -- the honest statement
   is that the sign and size of the omitted effect are unknown without an irrigation
   assumption, not merely that it is "probably smaller than the true effect."

**Revised path forward, if ever pursued:** this would need (a) a single defensible reflectance
source chosen with a documented rationale (not an average of disagreeing studies), explicitly
labelled as a lower bound; (b) an explicit, disclosed irrigation assumption (e.g. "unirrigated,
conservative" or "assumes irrigation, upper-bound-only" -- never left implicit); and (c) UI
language that states the evapotranspiration term is omitted by name, not just "a simplification."
Absent that, shipping any numeric result for this intervention would misrepresent genuine
scientific uncertainty as a model output -- it remains unavailable for simulation, not
"nearly ready."

### Implementation plan (2026-10-29)

**Proposed calculation method and mechanisms it would represent.** The only model-representable
mechanism is the roof-surface albedo change, applied through the EXISTING cool-roof machinery
(`_make_scenario_coolroof` in `backend/engine.py`): `d_albedo = roof_area_fraction x treated_fraction
x reflectance_change`, fed to the trained model as a changed whole-cell `albedo`. The dominant
mechanism -- rooftop evapotranspiration / latent-heat flux -- would NOT be represented by any
predictor.

**Available project data vs. what is additionally needed.**
- *Available, and clean:* the per-cell roof-area fraction (`data/roof_fraction_by_cell.csv`, from
  ML building footprints) is the SAME strong area basis cool roofs already use. The area side of
  this intervention is not the blocker.
- *Missing, mechanism side:* (a) a single defensible green-roof albedo value with a documented
  rationale -- the literature spread is 0.12-0.85 ([Li, Bou-Zeid & Oppenheimer 2014](https://doi.org/10.1088/1748-9326/9/5/055002);
  multiple measurement studies), i.e. no settled figure; and (b) a rooftop-evapotranspiration /
  latent-heat term, which no open 100 m dataset supplies for Amman and which the current model
  has no column for.

**Is the current XGBoost model suitable?** No -- but the reason must be stated carefully.

*Correction (2026-10-29) to an earlier draft of this row.* A previous version argued the albedo-only
proxy would give the "wrong sign" because the median cell `albedo` (~0.24) is >= a green-roof surface
value (~0.2). **That argument is invalid and is withdrawn.** The `albedo` predictor is a WHOLE-CELL
broadband albedo that integrates roofs, pavement, vegetation and bare ground together; it is NOT the
roof's own surface albedo, so comparing it to a roof-surface value establishes nothing about the
intervention's direction. (The cool-roof pathway never uses an absolute roof albedo either -- it
applies a reflectance *change* scaled by roof area.)

*The actual, corrected blocker.* Two things, neither of which depends on the sign of any prediction:
1. The dominant cooling mechanism -- rooftop evapotranspiration / latent-heat flux -- has no
   predictor at all, so the model cannot represent the main reason green roofs cool, in either
   direction. This alone is sufficient.
2. Even the minor reflectance component cannot be set defensibly: there is no consensus green-roof
   albedo (literature spread 0.12-0.85), AND to apply the cool-roof machinery you need the
   reflectance *change* = (green-roof reflectance - the roof's CURRENT reflectance), but the current
   per-roof reflectance is not separable from the whole-cell `albedo` predictor. So the change to
   apply is indeterminate from available data -- an honest "cannot compute", not a demonstrated wrong
   sign.

A defensible green-roof simulation therefore requires a SEPARATE model component (a roof
energy-balance / latent-heat term, e.g. an ENVI-met or building-energy derived adjustment) plus a
way to establish per-roof baseline reflectance -- not a reuse of the current predictors. Note that a
*correctly represented* green-roof model predicting warming on some cells would be a legitimate
result, not grounds for rejection; the rejection here is mechanism non-representability, not an
outcome sign.

**Validation, assumptions, limitations.** There is no known inventory of existing green roofs in
Amman to validate against, so even the albedo term could not be checked locally; the ET term could
not be validated at all with current data. Any implementation would carry an irreversible
disclosure burden (ET omitted; irrigation unknown) that is easy to lose in a UI card.

**Exact missing piece + smallest practical next action.** Missing: a roof-level latent-heat/ET
adjustment term (modelling step), plus an irrigation assumption that is observable or explicitly
declared. Smallest next action: run a bounded ENVI-met (or EnergyPlus roof-module) sensitivity
study for 2-3 representative Amman roof types under a stated irrigation regime to produce a
defensible delta-LST-per-unit-roof-area lookup; only then is a green-roof layer worth building. Until
that exists, green roofs stay an informational, non-selectable card.

---

## 2. Rain gardens

| Question | Answer |
|---|---|
| What does the user specify? | Currently nothing configured. A rain garden is a small, engineered bioretention feature (typically a few to a few tens of square metres) that captures and infiltrates stormwater runoff, usually combined with planting. |
| Which processes would change? | Infiltration rate and runoff volume/peak flow (the primary, intended benefit -- stormwater management and water quality, not heat), transient evaporative cooling from temporarily pooled/infiltrating water, and a small, local increase in vegetation cover. |
| What existing predictors/data could represent this? | In principle a marginal `tree_fraction`/`ndvi`/`bare_fraction` shift if the garden adds planting over previously bare or paved ground -- but see the next row. |
| What important mechanisms are missing? | Everything hydrological: infiltration rate, soil permeability, drainage, and standing-water evaporation have no representation among the 12 predictors. More fundamentally, this is a **scale mismatch**: a rain garden's footprint (tens of m²) is a small fraction of one percent of a 100 m x 100 m (10,000 m²) model cell -- far below the model's effective sensitivity, so even a "correct" predictor nudge at the cell level would be indistinguishable from noise. |
| Is the current model suitable? | No, independent of data availability -- the grid resolution itself cannot resolve a site-scale feature like this. |
| What additional data/modelling would be needed? | A fundamentally different tool: fine-resolution urban microclimate modelling (sub-10 m, e.g. ENVI-met) or a hydrological model (e.g. SWMM) for the stormwater benefit. Neither is an extension of this project's 100 m empirical LST model. |
| Can meaningful validation be performed? | No, not within this project's data or resolution. |
| What can honestly be reported? | Rain gardens' primary, real benefit is hydrological (runoff reduction, water quality, localised microclimate comfort), not a measurable change in 100 m-resolution summer LST. Presenting any LST number for this intervention would misrepresent a hydrological benefit as a thermal one -- explicitly the thing this audit was told not to do. |
| **Status** | **Not established with this model/data (research-pending).** See the evidence update below: the scale-mismatch reasoning in this row, as originally written, OVERSTATED the blocker by only considering a single isolated rain garden -- the real, narrower blocker is the complete absence of any moisture/infiltration predictor, which holds regardless of scale. |

### Evidence update (2026-10-28)
The 2026-10-25 draft above argued rain gardens were blocked primarily by scale: "a rain
garden's footprint... is far below the model's effective sensitivity." Per this audit's
explicit instruction not to treat 100 m resolution alone as proof of impossibility without
evaluating intervention extent and aggregation, this claim was checked against rain-garden
sizing design guidance rather than assumed. The check shows the original framing was
**overstated for an aggregated/city-scale deployment**, though the underlying conclusion
(not implementable now) still holds, for a different and more specific reason:

- Design guidance compiled from several stormwater-management manuals and EPA's green
  infrastructure materials (Washington State Department of Ecology; Maryland stormwater
  design guidance; EPA's Green Infrastructure toolbox -- summarized via literature search in
  this session; individual source PDFs could not be rendered as readable text by this
  session's tooling, so these figures are cited as secondary/compiled guidance, not a direct
  quote verified against each primary document) indicate individual rain gardens are commonly
  sized at roughly 1-7% of their own contributing (impervious) drainage area, with typical
  individual footprints from about 1 to over 100 m².
- A single, isolated rain garden retrofit is indeed a small fraction of a 100 m x 100 m
  (10,000 m²) model cell, as the original row said. But a **coordinated, cell-wide retrofit
  program** -- treating most of a cell's impervious surface (parking lots, courtyards, road
  verges) with a connected network of rain gardens -- is a different, legitimate scale to
  evaluate: at a representative ~50% built-up fraction (mid-range of this project's own
  25-90% eligibility band), that is roughly 5,000 m² of impervious area per cell, and at a
  5-7% rain-garden-to-impervious ratio, an aggregated program could plausibly occupy on the
  order of 2.5-3.5% of a cell's total area -- not obviously below the model's sensitivity, and
  this project has not tested where that sensitivity threshold actually lies.
- **This does not make the intervention implementable.** Even granting a non-trivial
  aggregate area, the actual cooling mechanism -- infiltration, soil moisture retention, and
  evaporative cooling from temporarily held water -- still has no representation among this
  model's 12 predictors (none encode moisture, permeability, or drainage). The only
  "available" proxy would be nudging `tree_fraction`/`ndvi`/`bare_fraction` for any planting
  the rain garden adds, which would attribute a hydrological intervention's effect to "more
  trees" -- precisely the mislabelling this audit was told to avoid, independent of whether
  the area affected is 0.01% or 3% of a cell.

**Revised blocker, stated precisely:** not a scale mismatch (a sufficiently aggressive,
coordinated deployment could plausibly clear the area threshold), but a **missing-mechanism**
problem -- no predictor in this model represents infiltration, soil moisture, or evaporative
cooling from retained water, at any scale. **Path forward, if ever pursued:** would require
either a new predictor derived from a hydrological/moisture dataset (not available to this
project) and a retraining/validation cycle on that basis, or a separate, explicitly-labelled
hydrological or microclimate model entirely -- not an extension of the current LST regression.

### Implementation plan (2026-10-29)

**Proposed calculation method and mechanisms it would represent.** A rain garden's representable
footprint on the 12 predictors is at most a small conversion of `bare_fraction`/sealed area to
vegetated cover (a `tree_fraction`/`ndvi` nudge). That captures only the minor vegetation-albedo/
shading component and, critically, would be **operationally identical to the existing urban-greening
scenario** applied to a tiny area -- so it adds no new, honest capability. The dominant mechanisms
(infiltration, soil-moisture retention, evaporation from retained water) have no predictor.

**Available project data vs. what is additionally needed.** Available: the land-cover fractions
(`tree_fraction`, `bare_fraction`) that the greening scenario already uses. Missing: (a) a rain-garden
siting/area inventory for Amman (none exists); (b) a soil-moisture or infiltration predictor at 100 m
for the JJA baseline window (none available); (c) a defensible way to separate a rain garden's thermal
effect from "a bit more vegetation", which the greening scenario already models.

**Is the current XGBoost model suitable?** No, and not as a partial approximation either -- any
delta it could produce is indistinguishable from the greening scenario, so presenting it as "rain
gardens" would mislabel the dominant (hydrological) purpose as a thermal one. A defensible treatment
requires a SEPARATE hydrological or site-scale microclimate model (e.g. SWMM for the runoff benefit,
ENVI-met for any microclimate effect), not this LST regression.

**Validation, assumptions, limitations.** No local rain-garden inventory and no moisture predictor
means neither the vegetation term nor the (dominant) hydrological term could be validated here. The
honest scientific statement is that a rain garden's primary, real benefit (stormwater management) is
outside this tool's scope entirely.

**Exact missing piece + smallest practical next action.** Missing: a soil-moisture/infiltration
predictor (modelling + data step) OR an explicit decision that rain gardens are evaluated by a
separate hydrological tool. Smallest next action: none within this LST model -- scope rain gardens to
a dedicated stormwater/microclimate study and keep the card informational. This is the one
intervention of the three with no partial path through the current model.

---

## 3. Permeable paving

| Question | Answer |
|---|---|
| What does the user specify? | Currently nothing configured. Replacing impervious paving (asphalt/concrete, typically roads, parking, plazas) with a porous/permeable material. |
| Which processes would change? | Surface albedo (varies by product -- some permeable pavers are lighter than standard asphalt, but the difference is typically modest and product-specific, unlike a purpose-made cool-roof coating), subsurface moisture retention and evaporative cooling (the mechanism most often cited for permeable pavement's heat benefit), and primarily infiltration/runoff (a hydrological benefit, same category as rain gardens). |
| What existing predictors/data could represent this? | `built_up_wc2021` would likely NOT change at all -- permeable paving is still a non-vegetated, non-bare "built-up" land-cover class in a satellite classification; the sensor cannot distinguish paving material. `albedo` could represent a reflectance-only proxy, and this project now has the pieces to scope WHERE such paving could apply: `built_up_wc2021` minus the roof-fraction layer already built for cool roofs (`data/roof_fraction_by_cell.csv`) gives an approximate non-roof (paved/road) impervious fraction per cell -- a genuinely available, not-yet-used data asset. |
| What important mechanisms are missing? | Moisture-driven evaporative cooling -- the mechanism most associated with this intervention's summer heat benefit in the literature -- has no predictor. This matters more than usual here: Amman's climate is semi-arid with rain concentrated outside JJA, and the model's baseline is specifically the **summer** (JJA 2021-2025) LST. A mechanism that depends on recent rainfall/retained moisture is seasonally weak-to-absent for exactly the season this model predicts, which undercuts the premise that permeable paving would show much summer cooling via its main real pathway in Amman specifically (as opposed to a wetter climate). |
| Is the current model suitable? | Only for a minor, product-specific reflectance effect, and even that has not been sourced from literature in this session -- no reflectance-delta number for permeable vs. standard paving has been verified, unlike the EPA-sourced range used for cool roofs. |
| What additional data/modelling would be needed? | A verified literature reflectance range specific to permeable paving products (not yet researched); ideally a seasonal-moisture-aware microclimate model to represent the dominant mechanism, which is out of scope for this project's empirical approach. |
| Can meaningful validation be performed? | Not with current data -- no local measurements of permeable-paving reflectance or post-installation LST exist for Amman. |
| What can honestly be reported? | A reflectance-only partial proxy is theoretically buildable using the derived non-roof-impervious-fraction idea above, but it would (a) need its own literature reflectance source, not yet found, and (b) still omit the mechanism most relevant to summer performance in a semi-arid climate. Shipping it now would risk implying a validated summer cooling effect that the dominant real mechanism does not support at this time of year. |
| **Status** | **Not established with this model/data (research-pending).** The evidence update below found a primary source directly measuring this intervention (not a generic pavement-color comparison), and the result is a sharper, stronger blocker than "an unsourced assumption": in dry conditions the measured effect ran in the WRONG direction. |

### Evidence update (2026-10-28)
The 2026-10-25 draft above flagged that no reflectance-delta number specific to permeable
(as opposed to merely light-coloured) paving had been sourced. A literature search in this
session found a study that measures permeable vs. impermeable pavement directly, which
changes the picture:

Li, H., Harvey, J.T., Holland, T.J., & Kayhanian, M. (2013). "The use of reflective and
permeable pavements as a potential practice for heat island mitigation and stormwater
management." *Environmental Research Letters*, 8(1), 015023.
https://doi.org/10.1088/1748-9326/8/1/015023 (fetched and read in this session) instrumented
matched asphalt test sections differing only in permeability. Two findings directly bear on
this project:

1. **The commonly-cited reflectance benefit is confounded with material/colour choice, not
   permeability itself.** The paper's own permeable-asphalt sections had LOW albedo (same
   dark material as standard asphalt) -- its permeable sections with higher albedo were a
   different material (concrete pavers), a colour choice independent of permeability. A cell's
   satellite-derived `built_up_wc2021` land-cover class cannot see either paving material or
   its permeability (confirmed already in the 2026-10-25 draft), so there is no path to a
   permeability-specific reflectance delta that is not actually just "choose a lighter-coloured
   surface," a decision unrelated to drainage performance.
2. **Under dry conditions, the measured effect was warming, not cooling.** The paper reports
   permeable asphalt test sections approximately 5°C WARMER than impermeable asphalt sections
   before irrigation, reversing to approximately 5°C cooler after irrigation -- i.e. "the
   cooling effect highly depends on the availability of moisture near the surface layer and
   the evaporation rate" (quoted from the paper). Amman's baseline period is JJA (dry season);
   absent an observable irrigation/wetting assumption (which this project is not in a position
   to make, per the same reasoning as the green-roof section above), the directly-measured,
   dry-season expectation for this specific intervention is not modest cooling -- it is
   plausibly no benefit or a worse outcome than standard paving.

**This is a stronger basis for "not established" than the 2026-10-25 draft had**: the original
text said the summer-cooling premise was merely "undercut" by a seasonally weak mechanism; the
primary source instead directly measured the dry-condition case reversing sign. Implementing
this as a scenario with any positive-cooling framing would not be a simplification of a real
effect -- it would assert the opposite of what the one directly-relevant measurement found for
dry conditions matching Amman's baseline season.

**Path forward, if ever pursued:** would require either (a) local or regionally-relevant
wet/dry seasonal moisture data to justify which regime applies (not available), or (b) scoping
the intervention down to an explicitly-labelled "light-coloured paving" reflectance scenario
(reusing the `built_up_wc2021` minus roof-fraction derived non-roof impervious layer as the
area basis) that makes no permeability/stormwater claim at all -- a different, narrower
intervention than "permeable paving," and still blocked on sourcing a defensible,
material-specific (not permeability-specific) reflectance range.

### Implementation plan (2026-10-29)

This section was asked NOT to reject permeable paving on a single study. It does not. The
permeability-as-cooling premise is now rejected on **convergent, multi-source evidence** for the
dry regime that matches Amman's JJA baseline; separately, the adjacent **reflective-pavement**
mechanism is examined on its own merits and found sound but blocked on a specific, now-quantified
data gap -- not dismissed.

**A. Permeable paving (permeability mechanism) -- examined, not rejected on one study.**
- *Materials/moisture/climate of the primary source.* [Li et al. 2013](https://doi.org/10.1088/1748-9326/8/1/015023)
  instrumented matched sections in California (a Mediterranean, dry-summer climate comparable to
  Amman). Its permeable *asphalt* was dark (albedo ~0.08-0.09, same as standard asphalt), so colour
  was controlled; the only variable was permeability. Dry: permeable ~5 degC WARMER; after wetting:
  ~5 degC cooler. Mechanism: the porous structure has lower heat capacity and thermal conductivity,
  so a dry porous surface runs hotter, and the cooling is evaporation-dependent.
- *Corroboration (so the conclusion does not rest on one study).* A field study found permeable
  concrete ~10 degC WARMER than impermeable concrete under dry conditions, attributing it to the
  same low-thermal-inertia physics ([Environments 2025, 12(6):192](https://doi.org/10.3390/environments12060192));
  a cool-pavement review likewise states that in dry-summer regions without irrigation, permeable
  concrete can exceed conventional-pavement temperatures ([MDPI Sustainability 2022, 14(9):5159](https://doi.org/10.3390/su14095159)).
  The wetted-cooling results everywhere depend on water that Amman's summer does not supply.
- *Conclusion, stated precisely (corrected 2026-10-29).* Two separate points that must not be
  conflated. (a) **Real-world context:** convergent evidence in climates like Amman's indicates the
  permeability mechanism likely does not cool, and may warm, in dry summer -- useful for a
  policymaker's expectations. (b) **The modelling blocker (the decisive one):** the permeability
  thermal mechanism -- porosity lowering thermal inertia, plus moisture-dependent evaporation -- has
  no predictor in this model, so the model cannot represent permeable paving *credibly in either
  direction*, warming OR cooling. The blocker is mechanism non-representability, not the sign of the
  outcome. Predicted warming is never itself grounds for rejection in this project: the existing
  greening and cool-roof scenarios already report per-cell warming honestly where the model produces
  it, and are not rejected for it. So permeable-paving-as-permeability is set aside because the
  method cannot represent its mechanism, and the warming evidence is corroborating context for why it
  would also be a poor choice in Amman's summer -- not the reason the model declines to simulate it.

**B. Reflective / "cool" pavement (albedo mechanism) -- the genuinely adjacent, model-compatible
intervention, and why it is "feasible next" rather than "done now".**
- *Mechanism and model fit.* Raising pavement surface albedo reduces absorbed shortwave and lowers
  surface temperature. This is the SAME physics the cool-roof pathway already uses, and `albedo` is a
  real model predictor that is **surface-agnostic** -- the model responds to whole-cell albedo
  regardless of whether the change came from a roof or a road. So, unlike green roofs (wrong-sign
  risk) or rain gardens (redundant with greening), the reflective-pavement mechanism is both correct
  and directly representable, reusing `_make_scenario_coolroof`'s area-weighted albedo update
  verbatim with a pavement area fraction in place of the roof fraction.
- *Input values are now sourced (not invented).* EPA/LBNL cool-pavement references give defensible
  albedo ranges: new asphalt ~0.05-0.10, aged asphalt ~0.10-0.15, new gray concrete ~0.35-0.40,
  reflective coatings on asphalt initial albedo >0.5, reflective concrete up to ~0.77
  ([EPA Reducing Urban Heat Islands, Ch.5 Cool Pavements](https://www.epa.gov/heatislands/heat-island-compendium);
  [LBNL Heat Island Group](https://heatisland.lbl.gov/coolscience/cool-pavements)). A realistic
  application input (e.g. asphalt ~0.10 raised to a coated ~0.40-0.50, i.e. +30-40 reflectance
  points) is directly analogous to the cool-roof application-input ceiling and could be set the same
  way.
- *The one real blocker, quantified this round: there is no defensible per-cell pavement-AREA basis.*
  The brief said not to treat `built_up_fraction - roof` as verified pavement area without examining
  the limitations. Examined, from two angles on this project's actual data:
  1. `built_up_wc2021 - roof_fraction` gives a median of 0.55 and is internally inconsistent
     (roof > built_up on 3.7% of cells). WorldCover's "built-up" is a broad land-cover class --
     roofs are empirically only ~27% of it (`building_footprint_fraction / built_up_wc2021` median
     ~0.27, see `DATA_SOURCES.md`) -- so the remaining ~73% is yards, bare ground, vegetation gaps
     and narrow streets, NOT impervious pavement. The subtraction overstates treatable pavement,
     which would overstate the albedo change and the cooling.
  2. The other predictor, `built_up_fraction`, tracks buildings themselves (corr 0.85 with roof
     fraction; `built_up_fraction - roof` median only ~0.03 and negative on 23% of cells), so it is
     not a pavement measure either.
  There is no dedicated pavement/road-surface area layer in the project, and no 100 m impervious-
  pavement product was found for Amman. Shipping reflective pavement on either broken proxy would
  fabricate the very area basis the brief warned against.
- *Secondary disclosed limitation.* Even with a correct area basis, raising pavement albedo increases
  reflected shortwave onto pedestrians, which can raise mean-radiant-temperature / worsen pedestrian
  comfort even as LST falls (EPA cool-pavement caveat). This is a disclosure, not an LST-modelling
  blocker, but it must be stated in any UI that ships it.

**Model suitability verdict.** For permeability: a SEPARATE seasonal-moisture model is required, and
the dry-season evidence argues against a summer benefit regardless. For reflective pavement: the
CURRENT XGBoost model IS suitable (same validated albedo pathway, same `TRAIN_MAX` domain guard, same
k-NN support diagnostic); only the input area layer is missing.

**Validation, assumptions, limitations.** Once a measured pavement-area layer exists, reflective
pavement would be validated exactly as cool roofs are: unit reproduction against the albedo update,
`TRAIN_MAX` domain enforcement, and the multivariate support diagnostic flagging out-of-domain
combinations. Assumption: area-weighted sub-pixel albedo linearity (same as cool roofs). Limitation:
albedo-only captures none of any (irrelevant, in dry summer) evaporative term -- which is correct for
reflective pavement, whose benefit IS reflectance.

**Exact missing data + smallest practical next action.** Missing: a measured per-cell impervious-
pavement-area fraction. Smallest next action (bounded, ~1 data-engineering task): rasterize
OpenStreetMap road + parking + pedestrian-area geometry for the Amman study bbox to the existing
100 m grid, applying documented per-highway-class width defaults (a standard, citable heuristic --
NOT an invented cooling coefficient), to produce `data/pavement_fraction_by_cell.csv` with an
explicit coverage/confidence flag per cell; alternatively adopt a published global/urban impervious-
surface product if one at adequate resolution is licence-compatible. With that layer in place,
reflective pavement is a near-mechanical clone of the cool-roof subsystem (engine function, eligibility,
UI card, exports, tests) using the EPA-sourced albedo range above. Until then it stays an
informational, non-selectable card -- but it is the ONE of the three with a clear, short, and fully
model-compatible path to becoming selectable.

### Pilot result (2026-10-29) -- the area gap was actually tested, not assumed
A small, reproducible pavement-data pilot was run over one documented 1 km^2 urban-core window
(100 cells) to test whether a defensible pavement-area basis can be obtained. Full method, numbers and
provenance: [`pilot_pavement/PILOT_REPORT.md`](pilot_pavement/PILOT_REPORT.md). Key outcomes:
- **OSM road geometry is available and usable** (192 centre-lines in the window, 79% with a
  `surface` tag). It yields a central estimate of **13.6% pavement**, far more realistic than the
  `built_up_wc2021 - roof` proxy's **58%** (confirmed ~4x over-estimate).
- **But the area is 100% assumption-driven:** 0% of roads carry a width tag and there are 0 mapped
  pavement polygons, so every square metre is a buffered-centre-line estimate from assumed widths,
  with a **~30% spread** across defensible width assumptions. Nothing is "measured".
- **No independent validation path exists in current data:** both candidate proxies correlate **~0**
  per-cell with the OSM estimate, so the OSM estimate's error cannot even be bounded against anything
  the project already has.
- **The model-side translation IS defensible:** coating asphalt (~0.10) to ~0.45 on the estimated
  pavement fraction keeps every pilot cell's whole-cell albedo inside the training domain
  [0.101, 0.545] (0/100 cells exceed `TRAIN_MAX`), so the `albedo` predictor, its domain clip and the
  k-NN support diagnostic all apply unchanged. Compatibility is NOT the blocker.
- **Decision: not implemented.** The blocker is the *unvalidatable* pavement-area input (plus a
  stacked baseline-albedo assumption), not the mechanism or the predictor. **Smallest next step:**
  manually digitise true pavement polygons for ~5-10 of the pilot cells (or obtain a measured
  impervious-surface layer) to give the OSM-buffer method a documented error bound; only then build
  the scenario. This is a sharper, evidence-based version of the earlier "needs a pavement-area
  layer" -- the layer can be *produced*, but cannot yet be *trusted* without one short validation.

### Reflective pavement: implemented as exploratory (2026-10-30)
The pilot above correctly rejected OSM-only pavement area as unvalidatable. Rather than stopping
there, a second, citywide remote-sensing source was investigated and found to clear the bar the
OSM pilot could not:

1. **Source identified and verified.** JRC's **GHS-BUILT-C-MSZ R2023A** (Global Human Settlement
   Layer, Built-up Characteristics, Morphological Settlement Zone product) is a public, no-auth,
   10 m resolution raster classifying every pixel into categories including `5 = road surface`
   within the built environment, alongside vegetation/water/residential/non-residential classes.
   It is fetched via `/vsicurl/` windowed reads (no full-file download) from its public S3 bucket.
   **Correction disclosed in the build script's own docstring:** the first fetch attempt pulled the
   wrong product (`ghs-built-c-fun`, which only encodes 3 functional-use classes and cannot
   distinguish roads), was discovered to be wrong by its narrow value range, and was discarded
   before being used anywhere -- the eventual `-msz` fetch was cross-checked against the identical
   window to confirm it carries the full expected legend.
2. **Per-cell pavement fraction built citywide**, not just for the pilot window: the share of
   `road surface`-classified pixels per 100 m model cell, for all 41,524 cells
   (`scripts/build_pavement_fraction.py` -> `data/pavement_fraction_by_cell.csv`). Cells outside
   GHS-BUILT-C's classified settlement zone are recorded with an explicit
   `pavement_data_coverage_status = "outside_settlement_zone"`, never silently treated as zero
   pavement (26,851 cells classified; 14,673 outside the settlement zone).
3. **Statistically validated against this model's OWN predictor, not assumed useful.** An OLS
   decomposition of `albedo ~ roof_fraction + pavement_fraction + tree_fraction + bare_fraction`
   was run over the full grid: adding `pavement_fraction` raises R² from 0.4179 to 0.4858, with a
   pavement coefficient of -0.1285 (t ≈ -74.1, p ≈ 0) -- i.e. a one-unit increase in detected
   pavement fraction is associated with a 0.1285 drop in whole-cell albedo, holding the other
   land-cover shares fixed. This independently implies a local pavement albedo of ~0.121, which
   matches EPA/LBNL's published asphalt reflectance range (0.05-0.15) without having been tuned to
   it. Full report: `data/pavement_build_report.txt`.
4. **One documented, disclosed limitation.** GHS-BUILT-C's 10 m pixels under-detect streets
   narrower than ~10 m (a single pixel spanning a narrow street plus adjacent built-up area is
   likely to be classified as the dominant non-road class). This makes the layer's pavement
   estimate **conservative (biased low), not inflated** -- the opposite failure direction from the
   earlier OSM-buffer pilot, which had no error bound in either direction. This is disclosed in
   the UI's exploratory notice, the scenario's `scenarioDisclaimer`, and `DATA_SOURCES.md`.
5. **Why this clears the bar the OSM pilot did not:** the pilot's rejection reason was
   specifically "no independent validation path exists" (proxies correlated ~0 with the OSM
   estimate). GHS-BUILT-C's pavement-fraction layer DOES have an independent validation path --
   it was tested directly against this model's own measured `albedo` predictor and found to carry
   real, statistically significant explanatory power, with an implied baseline reflectance that
   independently matches published asphalt values. That is a materially stronger evidentiary
   basis than "plausible OSM buffer, unconfirmed against anything."
6. **Decision: implemented, labelled EXPLORATORY, kept separate from permeable paving.** The
   scenario (`backend/engine.py`'s `run_pavement_scenario_with_suggestions`, mirroring the
   cool-roof architecture exactly: area-weighted albedo update, the same `TRAIN_MAX` domain clip,
   the same k-NN support diagnostic) is shipped as a third UI tier -- distinct from both the fully
   validated reference scenarios (trees/cool-roofs/custom) and the still-blocked research-stage
   cards -- with its own application-input ceiling (40 pp, more conservative than cool roofs' 85 pp,
   reflecting that this models pavement COATINGS, not full reflective-concrete reconstruction), its
   own eligibility reasons (`excluded_outside_settlement_zone`, `excluded_below_min_pavement_fraction`,
   reusing cool-roof's `excluded_no_albedo_headroom`/`excluded_not_in_hottest_20pct` screening
   directly, since that logic is generic), 15 passing backend tests
   (`backend/test_pavement_scenario.py`), and no alternatives/suggestions engine yet (matching the
   `custom` scenario's precedent of shipping a validated core before building a recommendations
   layer on top of it). **"Reflective pavement" is never described as, or substituted for,
   "permeable paving"** -- they remain two separate catalogue entries with two separate mechanisms
   (reflectance vs. porosity/infiltration), and permeable paving's permeability sense remains
   blocked for the reasons in section 3 below.

### Green roofs and rain gardens: remote-data search (2026-10-30)
Unlike pavement, the blockers for green roofs (section 1) and rain gardens (section 2) were never
"we lack a measured area/input layer" -- they are "the model has no predictor for the dominant
physical mechanism" (rooftop evapotranspiration/latent heat; soil infiltration/moisture
dynamics). A remote-data search was carried out anyway, specifically to check whether this
framing was actually correct or whether an overlooked remote product could close the gap:
- **Satellite evapotranspiration products** (e.g. MODIS MOD16, SSEBop) estimate ET at 500 m-1 km
  resolution over NATURAL and agricultural land cover; none are validated for individual urban
  rooftops, and at this resolution a single pixel covers many buildings of mixed roof types,
  making a per-roof or even per-100m-cell ET signal unrecoverable. This is a resolution/validity
  mismatch, not a missing-dataset problem that a different product would fix.
- **Satellite soil-moisture retrievals** (e.g. ESA CCI, SMAP) are explicitly flagged by their own
  documentation as unreliable over dense urban/built-up land cover -- the microwave and
  optical/thermal signals these products rely on are dominated by impervious surfaces and
  buildings, not sub-surface soil moisture, which is exactly the quantity a rain-garden or
  bioswale infiltration estimate would need. Urban areas are a known, documented exclusion zone
  for these products, not an edge case this project happened to fall into.
- **Conclusion:** both blockers are genuine missing-MECHANISM problems, not missing-INPUT-LAYER
  problems. No remote dataset supplies evapotranspiration at rooftop scale or soil-moisture
  dynamics in dense urban fabric at any resolution useful to a 100 m grid-cell LST model. This is
  reported directly rather than as a generic "data not available" conclusion: the specific
  products checked, the specific resolution/validity reason each fails, and the fact that this
  is a mechanism gap (requiring a different model, e.g. a building-energy or urban microclimate
  tool, not a different input layer) are all stated explicitly so a future search is not repeated
  from scratch.

---

## 4. Custom scenario

| Question | Answer |
|---|---|
| What does the user specify? | Currently nothing configured (`id:'custom'` has no `parameters`). The brief's instruction is explicit: treat "custom scenario" as a **controlled configuration mechanism**, not an automatically-validated independent intervention. |
| Which processes would change? | Whatever the user configures -- which is exactly the risk: an open-ended "change any predictor by any amount" control would let a user request combinations never seen in training data, with no guarantee the model's response is meaningful there. |
| What existing predictors/data could represent this? | The two ALREADY-VALIDATED pathways this project has: a `tree_fraction`/NDVI change (greening) and an `albedo` change (cool roofs). Both already have real eligibility rules, capacity limits, and the multivariate k-NN support diagnostic that flags when a requested combination falls outside the model's well-represented data region. |
| What important mechanisms are missing? | None beyond what greening/cool-roofs already lack -- IF "custom" is scoped to combining only those two existing, validated predictor changes. A genuinely open-ended "pick any of the 12 predictors" control would reintroduce every missing-mechanism problem of the other three scenarios above, without any of their (even partial) literature grounding. |
| Is the current model suitable? | Yes, for the SCOPED version: applying a tree-cover delta and a roof-reflectance delta to the SAME predictor vector in ONE model call (not two separate scenario runs added together -- the brief explicitly warns against summing independent scenario estimates as if effects were additive). A single combined `XGBoost(scenario)` call with both predictors changed captures any interaction between them correctly, because it is one real model evaluation, not an arithmetic combination of two. |
| What additional data/modelling would be needed? | None -- this reuses `backend/engine.py`'s existing eligibility, capacity-limiting and k-NN support-diagnostic machinery for both predictors at once. No new data, no new coefficients. |
| Can meaningful validation be performed? | Yes, the same way: the existing `backend/reproduce_check.py`-style exact-value checks apply, and the combined-support diagnostic is evaluated against the same fixed reference population used for the two existing scenarios -- not a new, unvalidated check. |
| What can honestly be reported? | A combined greening+cool-roof "custom" scenario is a legitimate, defensible extension: both of its components are already validated; the only genuinely new code is routing two deltas into one predictor vector and one model call, which is a mechanical generalisation, not a new scientific claim. It must still be labelled as a single joint what-if (not a sum of two separate interventions' marketing claims), and multivariate support must be (and is) computed for the actual combined predictor state, not inherited from either single-predictor run. |
| **Status** | **Operational end-to-end, including the UI** (updated 2026-10-25; an earlier entry in this document said the UI was intentionally not yet connected -- superseded by the work below). `POST /api/scenario {"type":"custom", ...}` accepts optional `tree_increase_pp` and/or `roof_reflectance_pp` (+ cool-roof's existing `treated_fraction_pct`/`data_mode`/`prioritize_hottest_20pct`), reusing the exact greening and cool-roof predictor-update and eligibility logic, combined into ONE `XGBoost` call -- see `backend/engine.py`'s `run_custom_combined_scenario_with_suggestions`. The setup page now has explicit "include greening" / "include cool roofs" toggles (`dist/data.js`'s `custom` catalogue entry, `modelScenarioIds` includes `custom`), the pre-run eligibility preview shows the independent tree/roof/both/union breakdown (`backend/engine.py`'s `custom_eligibility_breakdown`, wired into `dist/simulation.js`), and the results dashboard has a dedicated combined-scenario detail card (`dist/results.js`'s `renderCustomDetail`, `#customDetailCard` in `dist/results.html`) showing per-component requested/applied values, independently-reported eligible/modified counts, capacity limits, and roof data-coverage/fallback provenance -- never discarded when combining interventions. CSV/GeoJSON/settings exports carry the full combined schema (`dist/downloads.js`). Verified (`backend/custom_scenario_check.py`, 8/8 checks; full real-browser round-trip, see the delivery report's test section): a tree-only or roof-only custom request reproduces its standalone scenario's output to within floating-point precision; a combined request's delta-LST was independently re-derived outside the function under test and matched exactly; for the 1,641 cells modified by both components in a +6pp/+20pp test run, the joint model evaluation differed from a naive additive sum of the two standalone deltas by a mean of 0.073 degC -- a measured, non-trivial confirmation that combining interventions requires one joint model call, not summed independent estimates. No alternatives/recommendations engine exists for this combined pathway yet (the results card says so explicitly, and the suggestions panel stays empty rather than showing single-component recommendations as if they were joint evidence). This does NOT make "custom" an open-ended any-predictor control -- it is scoped to the two already-validated pathways, per the brief's instruction to treat it as a controlled configuration mechanism. |

---

## 5. Trees, cool roofs, and custom — out-of-sample validation and delta-LST uncertainty (2026-10-31 audit)

This section extends the pre-existing G1/G2 reproducibility check (`backend/reproduce_check.py`) with genuinely new analysis for the three operational scenarios. Nothing in this section changed the model, retrained anything, or altered any scenario's code or parameters.

### 5.1 What G1/G2 actually establish (re-confirmed, not re-litigated)
`backend/reproduce_check_report.txt` (existing file, read not re-run, since the underlying script writes to disk) shows **ALL CHECKS PASSED** as of its last run (2026-10-29): the deployed backend reproduces the original research notebook's G1 (+3pp, mean cooling 0.3709°C over 2,289 eligible cells) and G2 (+6pp, 0.5716°C) outputs to within 1e-6°C, cell by cell. **This is a software-reproducibility check: it confirms the deployed code recomputes the same numbers the original notebook already computed once, not that those numbers match any independently observed or field-measured cooling.** The two claims must not be conflated; the UI's reference-tested copy (`policyTier_reference_tested`, `compareRule_reference_check` in `dist/experience.js`) was reworded in this audit to state this explicitly (see Data/Communication Changes below).

### 5.2 New: out-of-spatial-block validation of `B_NDVI` (trees)
The project's existing `fold_2km` column (`backend_inputs/data/Phase4_Extended_Dataset.csv`, the same pre-existing 5-fold/2km scheme `Final_Model_Card.txt` uses for the main model -- not newly created by this audit) was reused to test the empirical NDVI~tree_fraction slope (`B_NDVI = 0.31165`, used by `backend/engine.py`'s `_make_scenario`). **Method, precisely**: for each of the 5 folds k, TRAIN = "comparable urban" cells (rules B/C1/C2/C3 -- fixed, data-independent thresholds: `built_up_wc2021` in [0.25, 0.90], `bare_fraction`<=0.50, `slope_deg`<=15, none of which depend on fold, NDVI, or tree_fraction) in the 4 folds OTHER than k; TEST = the same rule applied to fold k alone, never touched while fitting. Two distinct questions were kept separate (2026-10-31 correction: an earlier version of this section partly conflated them):

**(a) Geographic stability** -- do independently-fit slopes from different regions agree in sign and rough magnitude?

| Held-out fold | n train (comparable) | n test (comparable) | B_NDVI (train-only, 4 folds) | B_NDVI (held-out fold, independently fit on itself) |
|---|---|---|---|---|
| 1 | 9,650 | 2,943 | +0.3150 | +0.2923 |
| 2 | 10,150 | 2,443 | +0.3125 | +0.2973 |
| 3 | 10,121 | 2,472 | +0.3160 | +0.2855 |
| 4 | 10,173 | 2,420 | +0.3043 | +0.3263 |
| 5 | 10,278 | 2,315 | +0.3086 | +0.3309 |

Train-only re-estimates (0.3043-0.3160) stay close to the citywide in-sample value (0.31165); the held-out-fold's OWN independent fit (0.2855-0.3309) is noisier but the same sign and order of magnitude in every fold. **Verified: geographically stable** -- no fold produces a reversed or qualitatively different relationship.

**(b) Out-of-sample predictive performance** -- does the TRAIN-fit slope, applied to a held-out fold it never saw, actually predict that fold's NDVI better than a trivial baseline?

| Held-out fold | RMSE: train-fit slope → held-out bins | RMSE: train-fold mean only (no tree info) → held-out bins | Skill (RMSE reduction vs. mean-only) |
|---|---|---|---|
| 1 | 0.0231 | 0.0522 | 55.7% |
| 2 | 0.0224 | 0.0611 | 63.4% |
| 3 | 0.0236 | 0.0509 | 53.5% |
| 4 | 0.0208 | 0.0627 | 66.8% |
| 5 | 0.0266 | 0.0622 | 57.3% |

**Verified: genuine out-of-sample predictive skill**, not just stability -- the train-fit slope cuts prediction error by 53.5-66.8% (mean 59.3%) relative to a naive "guess the training mean" baseline, in every one of the 5 held-out geographic blocks with no exceptions.

**Leakage check (explicit)**: the comparability mask depends only on `built_up_wc2021`/`bare_fraction`/`slope_deg` against fixed thresholds -- never on `ndvi` or `tree_fraction` (the outcome and treatment variables), so the TEST set's own outcomes never influenced which cells were eligible for either the train or test fit. No global statistic (e.g. `MU`/`SD`/`TRAIN_MIN`/`TRAIN_MAX`, used elsewhere in the engine) is injected into this fitting procedure. The bin edges and the n>=30 filter are fixed constants, not data-derived. No leakage found.

**What this does NOT establish**: whether the slope reflects a causal "planting trees raises NDVI by this much" relationship versus a correlational pattern in where trees already grow -- both checks above test the statistical/predictive stability of the correlation, not its causal interpretation. They also do not validate the tree SCENARIO's delta-LST output directly -- only this one upstream parameter (`B_NDVI`) within it; see section 5.3a below for how much this specific parameter's cross-fold range actually moves the final scenario result.

### 5.3 New: combined-scenario interaction across multiple configurations (not one example)

**2026-10-31 correction**: the table below originally listed only a "mean interaction" column (the SIGNED mean) immediately after quoting `custom_scenario_check.py`'s own figure (0.0735°C, which is a MEAN OF ABSOLUTE VALUES) in the surrounding prose, without stating that these are two different statistics -- giving the misleading appearance that 0.0120°C and 0.0735°C disagreed. They do not: both were re-derived live at the identical configuration (tree=+6pp, roof=+20pp, treated=100%, `data_mode="standard"`, scope=all, same baseline `st["P0"]`, identical `tree_mask & roof_mask` denominator of 1,641 cells) and reproduce each other's inputs exactly. The table now reports both statistics explicitly, for every configuration tested:

`backend/custom_scenario_check.py` was re-run live in this audit (it only prints, writes no files) and reconfirmed 8/8 passing. This audit additionally tested four more configurations (citywide, `_compute_core_custom`'s own merge logic, no scenario code touched):

| Configuration | n cells modified by both | **Signed mean** (joint − naive sum, can cancel) | **Mean absolute value** (matches `custom_scenario_check.py`'s own formula) | Median (signed) | Range (signed) | Mean \|naive sum\| magnitude |
|---|---|---|---|---|---|---|
| tree +3pp / roof +10pp / 100% | 1,641 | −0.0015°C | 0.0369°C | 0.0000°C | [−0.313, +0.267] | 0.527°C |
| tree +6pp / roof +20pp / 100% | 1,641 | +0.0120°C | 0.0735°C | 0.0000°C | [−0.354, +0.826] | 0.913°C |
| tree +6pp / roof +20pp / 50% | 1,641 | −0.0026°C | 0.0507°C | 0.0000°C | [−0.357, +0.492] | 0.728°C |
| tree +10pp / roof +40pp / 100% | 1,641 | +0.1782°C | 0.2387°C | +0.1390°C | [−0.679, +1.588] | 1.695°C |
| tree +15pp / roof +60pp / 100% | 1,641 | +0.2941°C | 0.3736°C | +0.2612°C | [−0.850, +2.178] | 2.401°C |

At the reference +6pp/+20pp/100% configuration specifically: of the 1,641 jointly-eligible cells, 788 (48.0%) show the joint prediction cooling LESS than the naive sum would suggest, and 731 (44.5%) show it cooling MORE -- a roughly even, mixed-sign split, which is why the signed mean (+0.0120°C) is much smaller than the mean absolute deviation (0.0735°C): the two directions partially cancel in the signed average rather than compounding.

**Verified**: non-additivity (by either statistic) is small at modest intervention magnitudes and grows substantially at larger ones -- consistent with cells approaching the model's trained albedo/tree-fraction domain, where the joint response becomes sub-additive. The signed mean staying close to zero while the absolute mean grows is itself evidence that this is a genuinely MIXED-DIRECTION statistical effect, not a one-directional bonus. **Not established**: whether this non-additivity reflects a genuine physical interaction (e.g., shading changing a roof's effective temperature) or is simply the statistical response surface XGBoost learned for that region of predictor space -- this project's data cannot distinguish the two, and the combined scenario's disclaimer and UI copy must not describe the interaction as a confirmed synergistic physical effect, in either direction.

### 5.3a How much does B_NDVI's own cross-fold spread move the final tree-scenario result?
Using the cross-fold train-fit range from section 5.2 (0.3043-0.3160) in place of the production value (0.31165), re-run through the exact production formula (`backend/engine.py::_make_scenario`), for the two reference points:

| Scenario | Mean cooling, modified cells, at B_NDVI=0.3043 | at production B_NDVI=0.31165 | at B_NDVI=0.3160 | Spread | Spread as % of production estimate |
|---|---|---|---|---|---|
| G1 (+3pp) | 0.3691°C | 0.3709°C | 0.3725°C | 0.0034°C | 0.9% |
| G2 (+6pp) | 0.5654°C | 0.5716°C | 0.5746°C | 0.0092°C | 1.6% |

**This is a deterministic sensitivity propagation of ONE parameter's observed geographic range, not a confidence interval.** It captures only `B_NDVI`'s own cross-fold variability, not the XGBoost model's own prediction uncertainty, the capacity formula, or eligibility. Within that narrow scope: the tree scenario's headline effect sizes are not materially sensitive to which 2 km blocks `B_NDVI` happens to be fit on (under 2% movement).

### 5.4 Delta-LST uncertainty — investigated, not computed, and why
Every scenario (trees, cool roofs, custom, pavement) reports a point-estimate `delta_lst`, with **no uncertainty interval published anywhere in this project for that quantity specifically**. This audit investigated the methods listed as feasible candidates and found:
- **Fold-specific model predictions / ensemble spread**: NOT constructible from existing artifacts. Only one trained model file exists (`backend_inputs/model/final_xgboost_model.json`); no per-fold models or per-cell out-of-fold residuals were saved by the original pipeline (`backend_inputs/data/Final_Baseline_LST_Predictions.csv` has only the full-data prediction and the observed value, not fold-held-out predictions). `Final_Model_Card.txt`'s RMSE/R² figures are AGGREGATE summary statistics from the original notebook's run, not reconstructible per-cell residuals. Computing this properly would require retraining 5 fold-specific models, which is out of scope without a separate, explicit decision to do so.
- **Baseline RMSE as a stand-in for delta-LST uncertainty**: explicitly rejected. `Final_Model_Card.txt` reports 1.17–1.23°C absolute-prediction RMSE for the full predictor-combination population; this is not scenario-specific and does not account for correlated/cancelling error between a baseline and scenario prediction for the SAME cell, which is the usual justification for using deltas at all. Neither assuming it transfers directly, nor assuming it cancels, is supported by any computation in this project.
- **Sensitivity propagation of an uncertain INPUT (not model error)**: this IS computable and was already done for pavement's own fraction-measurement uncertainty (see the pavement sections) and, as of this audit, for the tree scenario's `B_NDVI` parameter (section 5.3a: under 2% movement in G1/G2's headline figures across its observed cross-fold range). This is the one genuinely defensible "uncertainty-adjacent" quantity available without new data or retraining -- it characterizes sensitivity to ONE named, measured source of parameter variation, not a calibrated confidence interval covering all sources of error, and must never be labelled as one. Fold-to-fold PARAMETER variation (section 5.2) is itself a different quantity from this propagated SENSITIVITY range, which is different again from a predictive uncertainty interval -- none of the three should be substituted for either of the others.
- **In-sample residuals (`Final_Baseline_LST_Predictions.csv`'s `observed_lst_c − baseline_corrected_lst_c`)**: considered and explicitly rejected as an uncertainty proxy. `Final_Model_Card.txt` itself states full-data in-sample RMSE (0.924°C) is "optimistic by construction; do not report as accuracy" -- using it as a delta-LST uncertainty stand-in would repeat exactly the substitution this audit was told not to make, only with a weaker (in-sample, not even out-of-fold) number.
- **Conclusion (unresolved, stated plainly rather than estimated)**: a numerically defensible delta-LST confidence or prediction interval cannot currently be computed from this repository's artifacts. The minimum additional artifact needed is either (a) retrained fold-specific models (or saved per-cell out-of-fold residuals from a future retraining), enabling a genuine ensemble-spread or residual-bootstrap estimate of delta-LST uncertainty, or (b) an independent observational dataset of realized LST before/after a comparable real intervention, which would support a causal/physical uncertainty estimate rather than a purely statistical one. Neither currently exists in this project.

---

## Summary

No scenario above combines cooling estimates additively across interventions, and none infers moisture, irrigation, infiltration or roof structure from unrelated predictors.

### History: original summary table, written 2026-10-25 (superseded by the 2026-10-28 table below)
> | Scenario | Status | Primary blocker |
> |---|---|---|
> | Urban greening | Operational (pre-existing) | -- |
> | Cool roofs | Operational (pre-existing, audited) | -- |
> | Custom (tree + roof combined) | Operational end-to-end, including the UI (updated 2026-10-25) | -- |
> | Green roofs | Not established with this model/data (research-pending) | Dominant mechanism (evapotranspiration) has no predictor; `tree_fraction` reuse would be invalid |
> | Rain gardens | Not established with this model/data (research-pending) | Demonstrated scale mismatch (feature << cell area) + missing hydrology predictors |
> | Permeable paving | Not established with this model/data (research-pending) | Unsourced reflectance assumption + dominant mechanism (moisture) seasonally weak in JJA |

**Update (2026-10-28):** the primary blockers for the three research-stage rows below were
re-derived against primary/peer-reviewed sources (see each section's "Evidence update
(2026-10-28)" subsection) and are stated more precisely here than in the original table.
Separately, the custom (tree+roof combined) pathway's UI had five implementation bugs
(per-cell data loss on export, stale component-activation state, an eligibility preview that
always showed the union instead of only the active component(s), a misleading default on the
roof-treatment input, and inconsistent API validation) found and fixed after this table was
first written -- see `INTEGRATION.md`'s dated phase history for the fix record. Its
"operational" status was correct at the mechanism/methodology level throughout; the bugs were
in the website layer around it, not in the underlying joint-model approach described above.

| Scenario | Status | Primary blocker |
|---|---|---|
| Urban greening | Operational (pre-existing) | -- |
| Cool roofs | Operational (pre-existing, audited) | -- |
| **Custom (tree + roof combined)** | **Operational end-to-end, including the UI** | -- |
| Green roofs | Not established with this model/data (research-pending) | No consensus reflectance range (0.12-0.85 across studies); dominant mechanism (evapotranspiration) is undisputedly absent AND can collapse entirely without an irrigation assumption this project cannot make (Li et al. 2014) |
| Rain gardens | Not established with this model/data (research-pending) | Missing-mechanism problem (no infiltration/moisture predictor at any scale) -- NOT primarily a scale mismatch as originally stated; an aggregated cell-wide program could plausibly reach a measurable area share |
| Permeable paving | Not established with this model/data (research-pending) | Reflectance benefit is confounded with paving colour/material, not permeability; a primary source (Li et al. 2013) directly measured permeable pavement running ~5°C WARMER than standard pavement under dry conditions matching Amman's JJA baseline season |

### Status after the 2026-10-29 implementation-planning round (superseded below)
This round produced a concrete implementation plan per intervention (see each section's
"Implementation plan (2026-10-29)") and classified each into one of three tiers. The key new
finding: the reflective-pavement *mechanism* is fully model-compatible (the `albedo` predictor is
surface-agnostic) and its input values are now sourced, so permeable paving moves from a flat
"blocked" to a split verdict -- permeability blocked, reflective-pavement **feasible-next** on one
named, bounded data gap. (This table is kept for its dated history; see the 2026-10-30 table
immediately below for the current status, after the GHS-BUILT-C breakthrough superseded the
pilot's "not yet shipped" pavement verdict.)

| Scenario | Tier | Evidence / reason | Exact gap + smallest next action |
|---|---|---|---|
| Urban greening | **Implemented** | Validated vs G1/G2 cell-by-cell | -- |
| Cool roofs | **Implemented** | `albedo` pathway, EPA-sourced input ceiling | -- |
| Custom (tree + roof) | **Implemented** | One joint model call; 8/8 independent checks | -- |
| Reflective / cool pavement | **Feasible next (pilot done, not shipped)** | Pilot (2026-10-29, `pilot_pavement/`) confirmed the `albedo` translation is in-domain (0/100 cells exceed `TRAIN_MAX`) and OSM gives a realistic 13.6% pavement estimate (vs the 58% WorldCover proxy) | **Blocker:** pavement AREA is 100% width-assumed (~30% spread) and has NO validation path (proxies corr ~0). **Next:** digitise true pavement polygons for ~5-10 cells (or get a measured impervious layer) to bound the OSM estimate's error, then clone the cool-roof subsystem |
| Green roofs | **Blocked** | Dominant mechanism (roof ET) unrepresentable (sufficient on its own); AND the reflectance change is indeterminate -- no consensus green-roof albedo (0.12-0.85) and per-roof baseline reflectance is not separable from the whole-cell `albedo` predictor. (NOT "wrong sign": that earlier whole-cell-vs-roof-surface comparison was invalid and is withdrawn.) | **Missing:** a roof latent-heat/ET model term + a per-roof baseline-reflectance basis. **Next:** bounded ENVI-met/EnergyPlus roof-module sensitivity study for Amman roof types |
| Rain gardens | **Blocked** | Dominant mechanism (infiltration/moisture) unrepresentable at any scale; vegetation term is redundant with the greening scenario | **Missing:** a soil-moisture/infiltration predictor. **Next:** none within this LST model -- evaluate via a separate stormwater/microclimate tool |
| Permeable paving (permeability) | **Blocked** | Mechanism (porosity thermal inertia + moisture-dependent evaporation) has no predictor, so unrepresentable in either direction. Convergent dry-summer warming evidence (Li 2013, Environments 2025, MDPI 2022) is interpretive context, not the blocker; warming is not itself a rejection reason | **Missing:** a predictor for the permeability thermal mechanism (does not exist for this climate/model). **Next:** none as "permeable paving"; pursue reflective pavement instead |

### Status after the 2026-10-30 remote-data round (current)
A citywide, statistically-validated remote-sensing source (GHS-BUILT-C-MSZ) was found and tested
for pavement area, superseding the 2026-10-29 pilot's OSM-based "not yet shippable" verdict.
Green roofs and rain gardens were re-examined via a dedicated remote-data search and remain
blocked for the same, now explicitly confirmed, reason: a missing model MECHANISM, not a missing
input layer.

| Scenario | Tier | Evidence / reason | Exact gap + smallest next action |
|---|---|---|---|
| Urban greening | **Implemented** | Validated vs G1/G2 cell-by-cell | -- |
| Cool roofs | **Implemented** | `albedo` pathway, EPA-sourced input ceiling | -- |
| Custom (tree + roof) | **Implemented** | One joint model call; 8/8 independent checks | -- |
| Reflective pavement | **Implemented (exploratory)** | GHS-BUILT-C-MSZ pavement-fraction layer statistically validated against this model's own `albedo` predictor (R² 0.4179 -> 0.4858, pavement coef t≈-74, p≈0; implied albedo ≈0.121 matches EPA asphalt range) | **Limitation (disclosed, not blocking):** 10 m resolution undercounts streets narrower than ~10 m (conservative, not inflated). **Next (optional):** a small licensed-imagery manual-interpretation sample could sharpen the narrow-street undercount estimate, but is not required to ship the current exploratory scenario |
| Green roofs | **Blocked** | Dominant mechanism (roof ET) unrepresentable; reflectance change indeterminate (no consensus albedo, no per-roof baseline separable from whole-cell `albedo`). 2026-10-30 remote-data search confirmed no satellite ET product is valid at rooftop/cell scale | **Missing:** a roof latent-heat/ET model term + a per-roof baseline-reflectance basis -- neither obtainable remotely. **Next:** bounded ENVI-met/EnergyPlus roof-module sensitivity study for Amman roof types |
| Rain gardens | **Blocked** | Dominant mechanism (infiltration/moisture) unrepresentable at any scale. 2026-10-30 remote-data search confirmed satellite soil-moisture products explicitly exclude dense urban land cover as unreliable | **Missing:** a soil-moisture/infiltration predictor -- not obtainable remotely for urban Amman. **Next:** none within this LST model -- evaluate via a separate stormwater/microclimate tool |
| Permeable paving (permeability) | **Blocked** | Mechanism (porosity thermal inertia + moisture-dependent evaporation) has no predictor, so unrepresentable in either direction. Reflective pavement (above) is a SEPARATE intervention and does not substitute for this | **Missing:** a predictor for the permeability thermal mechanism (does not exist for this climate/model). **Next:** none as "permeable paving"; reflective pavement is the implemented, mechanism-distinct alternative |

### الجدول العربي لحالة التدخلات (محدَّث 2026-10-30)

| التدخل | الحالة | الدليل / السبب | الفجوة الدقيقة وأصغر خطوة تالية |
|---|---|---|---|
| التشجير الحضري | **مُنفَّذ** | مُتحقَّق منه خليةً بخلية مقابل G1/G2 | — |
| الأسطح العاكسة | **مُنفَّذ** | مسار `albedo`، وسقف إدخال من مصادر EPA | — |
| سيناريو مجمَّع (تشجير + أسطح) | **مُنفَّذ** | استدعاء نموذج واحد مشترك؛ 8/8 فحوص مستقلة | — |
| الرصف العاكس (استكشافي) | **مُنفَّذ (استكشافي)** | طبقة نسبة الرصف من GHS-BUILT-C-MSZ (أقمار صناعية، دقة 10م) تحقَّقت إحصائيًا مقابل متنبّئ `albedo` نفسه (R² من 0.4179 إلى 0.4858؛ معامل الرصف t≈-74، p≈0؛ انعكاسية ضمنية ≈0.121 تطابق مدى EPA للإسفلت) | **قيد مُفصَح عنه (لا يمنع النشر):** دقة 10م تُقلّل تقدير الشوارع الأضيق من ~10م (تحفّظ لا مبالغة). **التالي (اختياري):** عيّنة صغيرة من تفسير يدوي لصور مرخَّصة قد تُحسّن تقدير الشوارع الضيقة، لكنها غير ضرورية لنشر السيناريو الاستكشافي الحالي |
| الأسطح الخضراء | **محجوب** | الآلية المهيمنة (تبخّر–نتح السطح) غير قابلة للتمثيل؛ وتغيّر الانعكاسية غير محدَّد. بحث بيانات عن بُعد (2026-10-30) أكّد عدم وجود منتج تبخّر-نتح بالأقمار الصناعية صالح على مستوى السطح أو الخلية | **ناقص:** حدّ حرارة كامنة للسطح + أساس لانعكاسية السطح الحالية — كلاهما غير متاح عن بُعد. **التالي:** دراسة حساسية محدودة بـ ENVI-met/EnergyPlus لأنواع أسطح عمّان |
| حدائق المطر | **محجوب** | الآلية المهيمنة (تسرّب/رطوبة) غير قابلة للتمثيل بأي مقياس. بحث بيانات عن بُعد (2026-10-30) أكّد أن منتجات رطوبة التربة بالأقمار الصناعية تستثني صراحةً المناطق الحضرية الكثيفة لعدم الموثوقية | **ناقص:** متنبّئ رطوبة تربة/تسرّب — غير متاح عن بُعد لعمّان الحضرية. **التالي:** لا شيء ضمن نموذج LST — تُقيَّم بأداة مياه أمطار/مناخ محلي منفصلة |
| الرصف المنفذ (النفاذية) | **محجوب** | الآلية (مسامية تخفض العطالة الحرارية + تبخّر يعتمد على الرطوبة) بلا متنبّئ، فلا تُمثَّل في أي اتجاه. الرصف العاكس (أعلاه) تدخل منفصل ولا يُعوّض عن هذا | **ناقص:** متنبّئ لآلية النفاذية الحرارية (غير موجود لهذا المناخ/النموذج). **التالي:** لا شيء كـ"رصف منفذ"؛ الرصف العاكس هو البديل المُنفَّذ المختلف الآلية |
