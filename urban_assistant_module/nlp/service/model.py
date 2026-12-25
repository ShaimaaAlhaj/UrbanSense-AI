# -*- coding: utf-8 -*-
"""THE FILE TO EDIT: this is where the trained MARBERTv2 model is loaded and asked.

The default code expects two ordinary Hugging Face checkpoints, fine-tuned from UBC-NLP/MARBERTv2:

    nlp/service/model/intent/      19-label sequence classifier   (ids: taxonomy/Revised_Intent_Label_Map.json)
    nlp/service/model/entities/    31-label token classifier, BIO (ids: taxonomy/Revised_Entity_Schema.json)

The entities folder may be missing: the service then reports no entities.
For one joint model (for example with a CRF layer) keep the class and replace the three methods.
Nothing else in the project has to change.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.environ.get("MARBERT_MODEL_DIR", os.path.join(HERE, "model"))
TAXONOMY = os.path.join(HERE, "..", "taxonomy")
MAX_PIECES = 128


def _json(name):
    with open(os.path.join(TAXONOMY, name), encoding="utf-8") as f:
        return json.load(f)


_MAP = _json("Revised_Intent_Label_Map.json")["id_to_intent"]
LABELS = [_MAP[str(i)] for i in range(len(_MAP))]                      # position = label id
_MAP = _json("Revised_Entity_Schema.json")["id_to_bio_label"]
BIO = [_MAP[str(i)] for i in range(len(_MAP))]
# The word split of the entity schema: a word keeps its diacritics and attached prefixes («بماركا»).
WORD = re.compile("[\u0621-\u065F\u0670-\u06D3]+|[\u0660-\u0669]+|[A-Za-z0-9']+|[^\\s]")


class DialectModel:
    name = "marbertv2-dialect"
    version = "not set"

    def load(self):
        """Called once at start. Put `version.txt` next to the checkpoints: it is written to the log."""
        import torch
        from transformers import (AutoModelForSequenceClassification, AutoModelForTokenClassification,
                                  AutoTokenizer)
        self.torch = torch
        intent, entities = os.path.join(MODEL_DIR, "intent"), os.path.join(MODEL_DIR, "entities")
        if not os.path.isdir(intent):
            raise SystemExit("No model found in %s\nPut the fine-tuned checkpoint there, or start "
                             "serve.py with --mock to try the connection first." % intent)
        self.tok_i = AutoTokenizer.from_pretrained(intent, use_fast=True)
        self.net_i = AutoModelForSequenceClassification.from_pretrained(intent).eval()
        self._same_order(self.net_i.config, LABELS, "intent")
        self.tok_e = self.net_e = None
        if os.path.isdir(entities):
            self.tok_e = AutoTokenizer.from_pretrained(entities, use_fast=True)
            self.net_e = AutoModelForTokenClassification.from_pretrained(entities).eval()
            self._same_order(self.net_e.config, BIO, "entities")
        v = os.path.join(MODEL_DIR, "version.txt")
        if os.path.exists(v):
            with open(v, encoding="utf-8") as f:
                self.version = f.read().strip()

    @staticmethod
    def _same_order(cfg, names, what):
        """A checkpoint trained with another label order would answer wrongly without any error."""
        if cfg.num_labels != len(names):
            raise SystemExit("%s model has %d labels, the taxonomy has %d" % (what, cfg.num_labels, len(names)))
        got = [str(cfg.id2label.get(i)) for i in range(len(names))]
        if got != names and not got[0].startswith("LABEL_"):
            raise SystemExit("%s model: the label order differs from the taxonomy" % what)
        if got[0].startswith("LABEL_"):
            print("WARNING: the %s checkpoint has no label names. The taxonomy order is assumed." % what)

    def intent_scores(self, text, context):
        """19 probabilities in label-id order."""
        with self.torch.no_grad():
            x = self.tok_i(text, return_tensors="pt", truncation=True, max_length=MAX_PIECES)
            return self.net_i(**x).logits.softmax(-1)[0].tolist()

    def word_tags(self, text, context):
        """[(start, end, BIO tag)] with one tag per word: the tag of the word's first piece."""
        words = [m.span() for m in WORD.finditer(text)]
        if self.net_e is None or not words:
            return []
        x = self.tok_e([text[a:b] for a, b in words], is_split_into_words=True, return_tensors="pt",
                       truncation=True, max_length=MAX_PIECES)
        with self.torch.no_grad():
            ids = self.net_e(**x).logits[0].argmax(-1).tolist()
        first = {}
        for piece, word in enumerate(x.word_ids(0)):
            if word is not None:
                first.setdefault(word, ids[piece])
        return [(a, b, BIO[first[i]]) for i, (a, b) in enumerate(words) if i in first]

    def details(self, text, context):
        """Optional: {"geo": {"operation", "metric", "level"}, "dialogue": {"act"}}.
        Leave it empty until a model for interfaces B and C exists. Do not guess here."""
        return {}
