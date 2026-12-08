"""Fallback intent handling with a pre-trained sentence encoder.

How it works (docs/architecture.md, section 6.2):
  * ``all-MiniLM-L6-v2`` turns a sentence into a 384-number vector; sentences
    with similar meaning end up close together.
  * At start-up every example sentence in data/intent_examples.json is encoded
    once and the vectors are normalised to length 1.
  * For a message that no rule matched, the message is encoded the same way.
    The dot product with each example is then its cosine similarity.
  * The intent of the most similar example wins, but only if the similarity is
    at least ``threshold``. Otherwise the answer is "no intent" and the
    assistant asks the user to rephrase.

The encoder never extracts entities and never decides anything about an
animal. A result from here is always confirmed with the user before data
changes (dialogue manager, Member 2).

``encode_fn`` can be injected so the logic is unit-tested without downloading
the model.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Iterable, Optional

import numpy as np

DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_THRESHOLD = 0.40  # chosen on tests/data/nlu_dev.json with wildlife.nlu.tune
EXAMPLES_PATH = Path(__file__).parent / "data" / "intent_examples.json"

EncodeFn = Callable[[list[str]], "np.ndarray"]


class EncoderUnavailable(RuntimeError):
    """The model or its library could not be loaded."""


def load_examples(path: Path = EXAMPLES_PATH) -> dict[str, list[str]]:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _load_sentence_transformer(model_name: str) -> EncodeFn:
    try:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(model_name)
    except Exception as exc:  # missing package, no network, no disk, ...
        raise EncoderUnavailable(f"{type(exc).__name__}: {exc}") from exc

    def encode(texts: list[str]) -> np.ndarray:
        return model.encode(
            list(texts), convert_to_numpy=True, show_progress_bar=False, batch_size=32
        )

    return encode


def _normalise(matrix: np.ndarray) -> np.ndarray:
    matrix = np.atleast_2d(np.asarray(matrix, dtype=float))
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms


class IntentEncoder:
    def __init__(
        self,
        examples: Optional[dict[str, list[str]]] = None,
        threshold: float = DEFAULT_THRESHOLD,
        model_name: str = DEFAULT_MODEL,
        encode_fn: Optional[EncodeFn] = None,
    ) -> None:
        self.threshold = threshold
        self.model_name = model_name
        examples = examples if examples is not None else load_examples()

        self._labels: list[str] = []
        self._texts: list[str] = []
        for intent, sentences in examples.items():
            for sentence in sentences:
                self._labels.append(intent)
                self._texts.append(sentence)

        self._encode = encode_fn or _load_sentence_transformer(model_name)
        self._matrix = _normalise(self._encode(self._texts))

    def classify(self, text: str) -> tuple[Optional[str], float, Optional[str]]:
        """Return ``(intent, score, nearest_example)``.

        ``intent`` is None when the best score is below the threshold. The score
        and nearest example are always returned, for logging and tuning.
        """
        vector = _normalise(self._encode([text]))[0]
        scores = self._matrix @ vector
        best = int(np.argmax(scores))
        score = float(scores[best])
        intent = self._labels[best] if score >= self.threshold else None
        return intent, score, self._texts[best]

    def scores_by_intent(self, text: str) -> dict[str, float]:
        """Best score for every intent. Used when tuning the threshold."""
        vector = _normalise(self._encode([text]))[0]
        scores = self._matrix @ vector
        best: dict[str, float] = {}
        for label, score in zip(self._labels, scores):
            best[label] = max(best.get(label, -1.0), float(score))
        return best
