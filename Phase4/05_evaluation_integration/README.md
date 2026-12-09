# 05 — Evaluation & Integration
### Amman Urban Digital Twin · Phase 4

Cross-cutting design + the dataset validator. **No models are trained or evaluated here.**

| File | Task | Contents |
|---|---|---|
| `Dataset_Validation.py` | — | memory-lean validator (stdlib csv/json). Checks row parity, schema, intent/label consistency, IOB2 validity, char-offset integrity, token-span integrity, no-fabricated-numbers, planned-capability honesty, split integrity. |
| `Dataset_Validation_Report.json` | — | machine-readable result of the last run (**PASS, 0 errors** on 2026-12-05). |
| `Geographic_Entity_Linking_Strategy.md` | 7 | span → real spatial key (cell_id/GAM) or **grounded refusal**; no fabricated geometry. |
| `Dialect_Response_Generation_Strategy.md` | 8 | retrieve the number, generate the dialect sentence; template tiers T1–T3 + value-pinning guardrails. |
| `Urban_Evaluation_Protocol.md` | 12 | metrics, leakage-safe splits, baselines ladder, IAA gates, honesty/grounding checks, capability-aware reporting. |
| `System_Architecture.md` | 13 | how Phase-4 models plug into the **existing** backend non-destructively; module status map; 8 GB → train off-box. |

## Run the validator

```powershell
cd D:\Dialect_Analysis\Phase4\05_evaluation_integration
$env:PYTHONIOENCODING="utf-8"; python Dataset_Validation.py
```

Exit code 0 = PASS (no errors). Warnings (if any) are listed and also written to the report.
The HPI scale ceiling "من 100" is a documented fixed constant, not a retrieved value, and is
excluded from the bare-number check.

## Last result (2026-12-05)

```
records: csv=300 jsonl=300 bio=300 intent=300
intents(taxonomy/map)=19/19  bio_labels=31
paraphrase_groups=151  conversations=10
offset_mismatches=0  bio_len_mismatches=0  invalid_iob2_transitions=0
unknown_bio_labels=0  bio_token_span_mismatches=0  templates_with_bare_numbers=0
unlocated_entities=1 (documented implicit HPI concept, start=-1)
CoNLL tokens=1864 sentences=300  ·  ERRORS=0  WARNINGS=0  ·  STATUS=PASS
```
