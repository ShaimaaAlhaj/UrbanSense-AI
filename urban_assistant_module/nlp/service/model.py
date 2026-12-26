# -*- coding: utf-8 -*-
"""Connected MARBERTv2 dialect intent model."""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.environ.get("MARBERT_MODEL_DIR", os.path.join(HERE, "model"))
TAXONOMY = os.path.join(HERE, "..", "taxonomy")
MAX_PIECES = 64


def _json(name):
    with open(os.path.join(TAXONOMY, name), encoding="utf-8") as f:
        return json.load(f)


def normalize_ar(text: str) -> str:
    text = str(text)
    text = re.sub(r"[إأآا]", "ا", text)
    text = re.sub(r"ى", "ي", text)
    text = re.sub(r"ة", "ه", text)
    text = re.sub(r"[ًٌٍَُِّْـ]", "", text)
    return re.sub(r"\s+", " ", text).strip()


_MAP = _json("Revised_Intent_Label_Map.json")["id_to_intent"]
LABELS = [_MAP[str(i)] for i in range(len(_MAP))]  # 19 labels in taxonomy id order
_MAP = _json("Revised_Entity_Schema.json")["id_to_bio_label"]
BIO = [_MAP[str(i)] for i in range(len(_MAP))]
WORD = re.compile("[\u0621-\u065F\u0670-\u06D3]+|[\u0660-\u0669]+|[A-Za-z0-9']+|[^\\s]")


class DialectModel:
    name = "marbertv2-dialect"
    version = "0.1.0"

    def load(self):
        import torch
        from transformers import (
            AutoModelForSequenceClassification,
            AutoModelForTokenClassification,
            AutoTokenizer,
        )
        self.torch = torch
        intent = os.path.join(MODEL_DIR, "intent")
        entities = os.path.join(MODEL_DIR, "entities")

        if not os.path.isdir(intent):
            raise SystemExit(
                "No model found in %s\nPut the fine-tuned checkpoint there, or start "
                "serve.py with --mock to try the connection first." % intent
            )

        self.tok_i = AutoTokenizer.from_pretrained(intent, use_fast=True)
        self.net_i = AutoModelForSequenceClassification.from_pretrained(intent).eval()

        # Map model's id2label -> taxonomy LABELS order safely (handles 23 -> 19)
        cfg = self.net_i.config
        self.model_to_tax = {}
        for mid, mlabel in cfg.id2label.items():
            mid_int = int(mid)
            mlabel_str = str(mlabel)
            if mlabel_str in LABELS:
                self.model_to_tax[mid_int] = LABELS.index(mlabel_str)

        self.tok_e = self.net_e = None
        if os.path.isdir(entities):
            self.tok_e = AutoTokenizer.from_pretrained(entities, use_fast=True)
            self.net_e = AutoModelForTokenClassification.from_pretrained(entities).eval()

        v = os.path.join(MODEL_DIR, "version.txt")
        if os.path.exists(v):
            with open(v, encoding="utf-8") as f:
                self.version = f.read().strip()

    def intent_scores(self, text, context):
        """19 probabilities in taxonomy label-id order."""
        norm_text = normalize_ar(text)
        with self.torch.no_grad():
            x = self.tok_i(
                norm_text,
                return_tensors="pt",
                truncation=True,
                padding="max_length",
                max_length=MAX_PIECES,
            )
            probs = self.net_i(**x).logits.softmax(-1)[0].tolist()

        out = [0.0] * len(LABELS)
        for mid_int, p in enumerate(probs):
            if mid_int in self.model_to_tax:
                out[self.model_to_tax[mid_int]] += float(p)
        total = sum(out)
        if total > 0:
            out = [p / total for p in out]
        return out

    def word_tags(self, text, context):
        """[(start, end, BIO tag)] - empty until entities checkpoint is added."""
        words = [m.span() for m in WORD.finditer(text)]
        if self.net_e is None or not words:
            return []
        x = self.tok_e(
            [text[a:b] for a, b in words],
            is_split_into_words=True,
            return_tensors="pt",
            truncation=True,
            max_length=MAX_PIECES,
        )
        with self.torch.no_grad():
            ids = self.net_e(**x).logits[0].argmax(-1).tolist()
        first = {}
        for piece, word in enumerate(x.word_ids(0)):
            if word is not None:
                first.setdefault(word, ids[piece])
        return [(a, b, BIO[first[i]]) for i, (a, b) in enumerate(words) if i in first]

    def details(self, text, context):
        return {}