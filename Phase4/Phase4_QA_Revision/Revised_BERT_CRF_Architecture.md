# Revised BERT + CRF Architecture (word-level CRF)
### UrbanSense-AI · Phase 4.1 · audit item 8

The original design labelled sub-words with a first-subword scheme and `-100` ignore
indices. **A linear-chain CRF cannot consume `-100` ignore labels**: the CRF scores a
*contiguous* path over every position it sees, so "holes" (ignored continuation sub-words)
break the transition sequence and the partition function. The fix is to **pool to word
level before the CRF** so the CRF runs over a clean, contiguous word sequence.

**Design only — nothing is trained here.** Executable alignment tests:
`Token_Alignment_Tests.py` (T6 runs the real sub-word round-trip only where `transformers`
+ weights are available; otherwise it SKIPs and says so).

---

## 1. Corrected stack

```
raw user_query (dialect-preserving)
  │  Arabic BERT sub-word tokenizer (return_offsets_mapping=True)
  ▼
sub-word embeddings  h_1..h_m   (+ [CLS]/[SEP]/pad)
  │  WORD POOLING  (align sub-words -> words via offsets / word_ids)
  ▼
WORD embeddings  w_1..w_k       (k = number of whitespace word tokens; contiguous)
  │  Linear emission  d_model -> 31
  ▼
emission matrix  E ∈ R[k × 31]
  │  Linear-chain CRF over the k WORD positions, word-mask all-True (pad=False)
  ▼
Viterbi -> word-level BIO (length k)
  ▼
char-span reconstruction via stored token_spans  -> offsets over user_query
```

The CRF's sequence length is **k words**, never the sub-word count — so there are **no
`-100` positions inside the CRF** and the mask is a simple contiguous True-run per example.

## 2. Word pooling options (ablate)

- **First-sub-word selection** (default): `w_i = h_(first subword of word i)`.
- **Mean pooling**: `w_i = mean(h over word i's sub-words)`.
- **Max pooling**: elementwise max.

Pooling happens **before** emission + CRF, so whichever is chosen, the CRF always sees
exactly `k` contiguous word vectors.

## 3. Masks, special tokens, padding (explicit)

- `[CLS]`, `[SEP]`, and padding sub-words have `word_id = None` → **excluded** from pooling;
  they never reach the CRF.
- Batch: pad the **word** sequences to the batch max `k`; CRF `mask[i, :k_i] = True`,
  `False` on padding. `torchcrf`/`pytorch-crf` require the first timestep of every sequence
  to be unmasked — guaranteed since `k_i ≥ 1`.
- Transition matrix 31×31 (+start/end); impossible IOB2 transitions (`O→I-*`,
  `B-X→I-Y`, `I-X→I-Y`) initialised to −∞ and kept (matches the validator's IOB2 rule).

## 4. Diacritics & clitics (aligned with the dataset)

- Gold BIO is on **whitespace word tokens** with the Unicode-aware tokenizer
  (`[ء-ٰٟ-ۓ]+ …`), so combining marks (shadda U+0651, superscript alef
  U+0670) stay inside their word — no lone-mark tokens (validator: 0).
- **Whole-token clitic policy**: a proclitic (ب/ل/ك/و/ف, ال) is part of the word's span;
  `entity.value` holds the clean canonical form. The sub-word tokenizer may split the
  clitic internally, but pooling returns to the **word**, so the clitic cannot cause a
  gold/pred boundary mismatch. No morphological segmenter dependency.

## 5. Char-span reconstruction (the contract)

Word-level BIO → entity word spans → `token_spans[i]` → character offsets over
`user_query`. This is exactly the inverse the dataset uses, so predicted spans are
expressed in the **same frame** as gold (`Revised_Dataset_Validation.py` asserts gold
round-trips with 0 mismatches over 291 records).

## 6. Training config (for Kaggle/Colab — not run here)

| Item | Default | Ablate |
|---|---|---|
| encoder | MARBERTv2 | AraBERTv2, CAMeLBERT-DA |
| pooling | first-subword | mean, max |
| head | CRF (word-level) | softmax (control) |
| max words | 48 | 64 |
| LR enc / CRF | 2e-5 / 1e-3 | — |
| epochs | ≤20 + early stop on val entity-F1 | — |
| seeds | 5 (mean ± std) | — |

## 7. Tests (executable, honest)

`Token_Alignment_Tests.py`: T1 tokenizer determinism, T2 no lone marks, T3 span↔token,
T4 BIO→char reconstruction == stored offsets, T5 IOB2 validity (all PASS on 291 rows);
**T6** builds the real sub-word→word collapse with `AutoTokenizer` and asserts it returns
the word BIO — run on an environment with `transformers` + cached weights. The suite marks
T6 SKIPPED (not passed) when the library/model is absent.

## 8. Scope guard

No weights, no training, no metrics in this phase. Serving still resolves entity **values**
via the backend (grid/GAM/refusal); the model proposes spans only.
