import json
import ast
import pandas as pd
from transformers import AutoTokenizer

DATA_PATH = "Dialect_Analysis/Phase4/Phase4_QA_Revision/Revised_Urban_Pilot_Dataset.csv"
REPORT_PATH = "Dialect_Analysis/marbert_t6_alignment_report.json"
MODEL_NAME = "UBC-NLP/MARBERTv2"
ARABIC_PREFIXES = ("بهال", "به", "وال", "فال", "كال", "عال", "هال", "ال", "ب", "ل", "و", "ف", "ك", "ه")

tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
df = pd.read_csv(DATA_PATH, encoding="utf-8-sig")

text_col = next(c for c in ["user_query", "query", "text", "utterance"] if c in df.columns)
ent_col = next((c for c in ["entities", "ner_entities", "spans", "annotations"] if c in df.columns), None)

total_rows = len(df)
max_len_exceeded = 0
implicit_skipped = 0
explicit_entities = 0
strict_aligned = 0
clitic_adjusted_aligned = 0
misaligned_examples = []

for idx, row in df.iterrows():
    text = str(row[text_col])
    enc = tokenizer(text, return_offsets_mapping=True, truncation=False)
    offsets = enc["offset_mapping"]
    tokens = tokenizer.convert_ids_to_tokens(enc["input_ids"])

    if len(tokens) > 128:
        max_len_exceeded += 1

    if ent_col and pd.notna(row[ent_col]):
        raw_ents = row[ent_col]
        try:
            ents = json.loads(raw_ents) if isinstance(raw_ents, str) and raw_ents.strip().startswith("[") else ast.literal_eval(str(raw_ents))
        except Exception:
            ents = []

        if isinstance(ents, list):
            for ent in ents:
                if not isinstance(ent, dict) or "start" not in ent or "end" not in ent:
                    continue
                s, e = int(ent["start"]), int(ent["end"])
                if ent.get("implicit") is True or (s == 0 and e == 0 and str(ent.get("text", "")) == ""):
                    implicit_skipped += 1
                    continue

                explicit_entities += 1
                matched_tokens = [
                    (tok, ts, te)
                    for tok, (ts, te) in zip(tokens, offsets)
                    if not (ts == 0 and te == 0) and te > s and ts < e
                ]
                if not matched_tokens:
                    misaligned_examples.append({"row_index": int(idx), "text": text, "entity": ent, "matched_subwords": []})
                    continue

                tok_start, tok_end = matched_tokens[0][1], matched_tokens[-1][2]
                prefix_span = text[tok_start:s] if tok_start < s else ""
                if tok_start == s and tok_end == e:
                    strict_aligned += 1
                    clitic_adjusted_aligned += 1
                elif tok_end == e and prefix_span in ARABIC_PREFIXES:
                    clitic_adjusted_aligned += 1
                else:
                    misaligned_examples.append({
                        "row_index": int(idx),
                        "text": text,
                        "entity": ent,
                        "matched_subwords": matched_tokens
                    })

effective_rate = round((clitic_adjusted_aligned / explicit_entities * 100), 2) if explicit_entities > 0 else 100.0

report = {
    "test_id": "T6_MARBERTv2_Subword_Alignment",
    "model_tokenizer": MODEL_NAME,
    "dataset_checked": DATA_PATH,
    "total_rows": total_rows,
    "rows_exceeding_128_tokens": max_len_exceeded,
    "implicit_entities_skipped": implicit_skipped,
    "explicit_span_entities_checked": explicit_entities,
    "strict_boundary_aligned": strict_aligned,
    "clitic_aware_aligned": clitic_adjusted_aligned,
    "true_misaligned_count": len(misaligned_examples),
    "effective_alignment_pct": effective_rate,
    "status": "PASS" if len(misaligned_examples) == 0 else "WARN_REVIEW_RESIDUAL",
    "residual_misaligned": misaligned_examples[:10]
}

with open(REPORT_PATH, "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

print(json.dumps({k: v for k, v in report.items() if k != "residual_misaligned"}, ensure_ascii=False, indent=2))
