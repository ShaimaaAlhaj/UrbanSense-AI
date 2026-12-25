# Connecting the MARBERTv2 dialect model

The assistant already has a socket for the model. It was tested in Phase 13 with hand-written outputs only: **no dialect model has been trained or connected yet**.

The model runs as its own small service on the same computer. The assistant sends it each message and checks everything that comes back. No file of the assistant has to be edited to connect a model.

```
message ─► assistant/backend/conversation.py  ask()
             1  the rules answer first
             2  nlp_gateway.after()  ──POST {"text","context"}──►  nlp/service/serve.py  ─►  model.py  (your model)
                     ◄── label, confidence, entity positions ──
             3  the gateway checks the reply, logs it, and either keeps the rule answer
                or asks the same rules a clearer question
```

## What to edit

| File | Your part |
|---|---|
| `nlp/service/model.py` | **The one file to edit.** `load()`, `intent_scores()`, `word_tags()`, and later `details()` |
| `nlp/service/model/` | Your trained checkpoints. Git ignores this folder |
| `.env` | Three lines that switch the connection on |

| File | Read it, normally do not change it |
|---|---|
| `nlp/NLP_Integration_Contract.json` | Exact request and reply format, with 43 examples |
| `nlp/taxonomy/` | The 19 intents, their ids, and the 31 BIO tags: exact copies of your Phase 4.1 files |
| `nlp/UrbanSense_Final_NLP_Annotation_Guide.xlsx` | The annotation guide. Start with sheet 00, then sheet 03 |
| `assistant/backend/nlp_gateway.py` | The checks, the thresholds and the label-to-question table |
| `assistant/backend/intent_classifier.py` | An older socket from Phase 10. **Do not use it**: it bypasses the checks above |

## Step 1. Try the connection without a model

```
.venv\Scripts\python nlp\service\serve.py --mock
```

In a second terminal:

```
.venv\Scripts\python nlp\service\check_service.py
```

It should end with `RESULT: connected correctly`. The mock only knows the examples of the contract, so its 43 of 43 means nothing about quality.

Now copy `.env.example` to `.env`, remove the `#` from the three NLP lines, set the mode to `assist`, and start the platform with the mock still running. Ask:

> طقطقلي على 71198 لو فيك

The rules cannot read this. With the mock connected the reply begins with «فهمت سؤالك هيك» and gives the temperature of cell 71198.

## Step 2. Put the model in

1. Install the model packages: `.venv\Scripts\python -m pip install -r nlp/service/requirements.txt`
2. Save the fine-tuned intent classifier (19 labels) to `nlp/service/model/intent/` and the entity tagger (31 BIO tags) to `nlp/service/model/entities/`, each with its tokenizer. Use `save_pretrained`.
3. Write the version, for example `0.1.0`, in `nlp/service/model/version.txt`.
4. Start the service without `--mock` and run `check_service.py` again.

If the tagger is not ready, leave its folder out. The intent alone is accepted, but questions that need a place, a cell or an amount then cannot be completed.

If you trained one joint model, for example BERT with a CRF, replace the three methods in `model.py`. They only have to return:

| Method | Returns |
|---|---|
| `intent_scores(text, context)` | 19 probabilities, in the id order of `Revised_Intent_Label_Map.json` |
| `word_tags(text, context)` | `[(start, end, "B-LOCATION"), …]`, one per word, with character positions in the original message |
| `details(text, context)` | Optional: `{"geo": {"operation", "metric", "level"}, "dialogue": {"act"}}` |

**Do not normalise the text before computing positions.** The assistant reads each entity from the original message by position and drops any entity that does not fit. If the training data was normalised, normalise a copy and map the positions back.

A word keeps its attached prefix, as in your entity schema: «بماركا» is one tagged word. The assistant removes the prefix itself.

## Step 3. Shadow mode first

```
URBANSENSE_NLP_URL=http://127.0.0.1:8790/predict
URBANSENSE_NLP_MODE=shadow
URBANSENSE_NLP_VERSION=0.1.0
```

| Mode | What it does |
|---|---|
| `off` | Default. The model is not called |
| `shadow` | The model is called and compared with the rules. **The user's answer does not change** |
| `assist` | The model's reading is used only when the rules did not understand the message |

Use the site for a while, then read the comparison:

```
.venv\Scripts\python nlp\service\read_log.py
```

The log is `assistant/logs/nlp_events.jsonl`. It never holds the message text, only a short digest, the labels, the confidence and the time.

## Step 4. Assist mode, and a decision you will face

Change the mode to `assist` when the disagreements look right. Three limits in `nlp_gateway.py` decide how much the model may do:

| Setting | Now | Meaning |
|---|---|---|
| `MIN_CONFIDENCE` | 0.60 | Starting value, never tuned, because no model existed |
| `MIN_MARGIN` | 0.10 | Distance to the second label. Also not tuned |
| `UNREAD` | "did not understand" and "out of scope" | The only outcomes the model may improve |

**`UNREAD` will probably hide much of the model's benefit.** When the rules recognise the place but not the request, they answer `GEO_METRIC_UNAVAILABLE`, and that outcome is not in `UNREAD`. For example, for «بدي اشوف شي زريعة بماركا قد 3 نقاط» the rules find Marka, do not know «زريعة», and refuse. A correct model reading is then logged and not used.

It was kept strict on purpose: the same outcome also covers real refusals, such as air temperature or complaints in Marka, and a model must not turn those into an answer. Widen it only after the shadow log shows that the model labels real refusals as `out_of_scope`, and run the test groups below before and after.

## What the model can never do

- Give a number, a temperature, a boundary or a scenario result. Every value comes from the data.
- Name a place, cell or amount that is not written in the message or already in the conversation.
- Turn an uploaded image, a complaint or an out-of-scope request into an answer.
- Stop the assistant. After 2 seconds, on an error, or with an unknown label, the rule answer is shown.

## Before training

These points come from the annotation guide and are still open:

1. **None of the 291 pilot sentences is human-approved, and all are synthetic.** Scores on them say little about real users.
2. **Sheet 03 lists 12 conflicts in the taxonomy.** The most important: ranking districts and asking for a share have no label of their own, and `follow_up_question` is a dialogue act, not an intent. Settle them and release a new taxonomy version before annotating.
3. The 111 questions in sheet 21 and the sets in `tests/evaluation` were seen during development. Do not train on them, and do not report them as an independent test.
4. A new major taxonomy version (2.x) is refused by the gateway until `TAXONOMY_VERSION`, `LABELS` and the `RUNTIME` table in `nlp_gateway.py` are updated together.

## Tests to run

| When | Command |
|---|---|
| After any change in `nlp/` or the gateway | `.venv\Scripts\python scripts\run_tests.py nlp` |
| Before merging | `.venv\Scripts\python scripts\run_tests.py quick`, then `.venv\Scripts\python scripts\run_tests.py live` |
| To measure the assistant **with** the model | Start the service, set the three variables, then `.venv\Scripts\python scripts\run_tests.py live --keep-model` |

`live` compares every frozen question with its stored Phase 13 result, so it shows exactly which answers a model improved or broke. In `shadow` mode nothing may change.
