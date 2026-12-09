# Token-to-Subword Alignment Strategy
### Amman Urban Digital Twin · Phase 4 · Task 5/6

The gold BIO layer is on **whitespace+punct word tokens** (tokenizer-agnostic). Transformer
NER needs tags on **sub-word units** (WordPiece/SentencePiece). This document specifies the
loss-free alignment in both directions, with the Arabic-specific clitic case made explicit.

---

## 1. Why alignment is needed

- Gold: `['الخلية', '71198', '؟']` → `['O', 'B-CELL_ID', 'O']` (word level).
- MARBERTv2 WordPiece might split `الخلية` → `['ال', '##خلية']` and `71198` → `['711', '##98']`.
- The model predicts one label per sub-word; we must (a) spread word tags to sub-words for
  training, and (b) collapse sub-word predictions back to word tags for scoring and for
  mapping spans to `user_query` character offsets.

## 2. Word→subword (training time)

Use the tokenizer's **offset mapping** (`return_offsets_mapping=True`), the robust path, not
string matching:

1. Tokenize `user_query` with `offsets`.
2. For each sub-word, find which **word token** its char span falls inside (we already store
   `token_spans` per record in `Urban_NER_BIO.jsonl`).
3. Label assignment:
   - **First** sub-word of a word gets the word's tag (`B-`/`I-`/`O`).
   - **Continuation** sub-words get `I-<TYPE>` if the word tag was `B-/I-<TYPE>`, else a
     special **ignore index (-100)** so loss is computed on first-sub-word only
     (recommended default) — OR propagate `I-` (ablate both).
4. `[CLS]`, `[SEP]`, padding → label `-100` (ignored in loss).

```
word:    الخلية              71198            ؟
tag:     O                   B-CELL_ID        O
subword: ال  ##خلية          711  ##98        ؟
train:   O   -100            B-CELL_ID -100   O      # first-subword scheme
```

## 3. Subword→word (inference / scoring)

- Take the predicted tag of the **first sub-word** of each word as the word's tag.
- Reconstruct entity spans at word level, then map to character offsets via `token_spans`
  → guarantees predicted spans are expressed over the **original** `user_query`
  (the same frame the gold offsets use).
- Score with `seqeval` at entity level on the reconstructed word tags.

## 4. Arabic clitic handling

- Gold keeps clitics inside the word token (`وشارع` = one `B-STREET`). The sub-word
  tokenizer will usually split the clitic (`و` + `##شارع`); the alignment above handles this
  automatically because labels follow **word** boundaries, not morphemes.
- If a future version wants **morpheme-level** gold (e.g. Farasa segmentation), that becomes
  a *new view* with its own offsets; it does not change this word-level gold.
- Mixed-script tokens (arabizi, `LST`) align the same way via offsets.

## 5. Edge cases & tests

| Case | Handling |
|---|---|
| Unknown/`[UNK]` sub-word | still has offsets → maps to its word |
| Number split (`711`,`##98`) | both inside the `71198` word span → first=`B-CELL_ID` |
| Zero-length / special tokens | label `-100` |
| Punctuation `؟ ، %` | its own word token; `%` inside a PERCENTAGE span stays `I-PERCENTAGE` |
| Multi-word entity | `B-` on first word's first sub-word; `I-` thereafter |

**Alignment unit test (to run in the training notebook):** re-collapse gold sub-word labels
back to word labels and assert equality with the stored `bio_tags` for all 300 rows. Any
mismatch = alignment bug, fix before training.

## 6. Artifacts

- `Urban_NER_BIO.jsonl` provides `tokens`, `token_spans`, `bio_tags`, char-level `entities`
  — everything the alignment needs. No retokenisation of gold is required.
