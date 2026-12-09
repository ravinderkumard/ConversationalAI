"""The NLU entry point: ``parse(text, today)`` -> ``ParseResult``.

Pipeline:  clean -> extract entities -> rules -> (encoder fallback) -> result.

Settings come from environment variables so they are recorded and repeatable:
    WILDLIFE_USE_ENCODER        "1" (default) or "0" to run on rules only
    WILDLIFE_ENCODER_MODEL      default sentence-transformers/all-MiniLM-L6-v2
    WILDLIFE_ENCODER_THRESHOLD  default 0.40

If the encoder cannot be loaded, parsing continues on rules alone. The failure
is remembered (the load is not retried on every message) and is visible in
``encoder_status()`` for /health.
"""
from __future__ import annotations

import logging
import os
import threading
from datetime import date
from typing import Callable, Optional

from wildlife.contracts import ParseResult
from wildlife.nlu import preprocess
from wildlife.nlu.entities import extract_entities
from wildlife.nlu.intent_encoder import (
    DEFAULT_MODEL,
    DEFAULT_THRESHOLD,
    EncoderUnavailable,
    IntentEncoder,
)
from wildlife.nlu.intent_rules import match_rules

ERR_ENCODER_UNAVAILABLE = "encoder_unavailable"

logger = logging.getLogger(__name__)

# Entities that only make sense for some intents. A "because ..." inside a
# release request is not a rescue reason, so it is dropped.
_FREE_TEXT_INTENTS = {
    "reason": {"register_intake", "unknown"},
    "note": {"record_observation", "unknown"},
}

# A short message that is mostly data ("420 g", "the owl", "yesterday") is an
# answer to a question, not a new request. It skips the encoder.
_ANSWER_MAX_WORDS = 4
_ANSWER_ENTITIES = {
    "number", "weight_g", "target_weight_g", "date", "species", "animal_group",
    "animal_id", "test_kind", "test_result", "feeding",
}


class Parser:
    def __init__(
        self,
        encoder_factory: Optional[Callable[[], IntentEncoder]] = None,
        model_name: str = DEFAULT_MODEL,
        threshold: float = DEFAULT_THRESHOLD,
    ) -> None:
        self.model_name = model_name
        self.threshold = threshold
        self._factory = encoder_factory
        self._encoder: Optional[IntentEncoder] = None
        self._tried = False
        self._error: Optional[str] = None
        self._lock = threading.Lock()  # the API serves requests from several threads

    # ---------------------------------------------------------------- encoder

    def _get_encoder(self) -> Optional[IntentEncoder]:
        if self._factory is None:
            return None
        with self._lock:
            if not self._tried:
                self._tried = True
                try:
                    self._encoder = self._factory()
                except EncoderUnavailable as exc:
                    self._error = str(exc)
        return self._encoder

    def encoder_status(self) -> dict:
        self._get_encoder()
        return {
            "enabled": self._factory is not None,
            "available": self._encoder is not None,
            "model": self.model_name,
            "threshold": self.threshold,
            "error": self._error,
        }

    # ------------------------------------------------------------------ parse

    def parse(self, text: object, today: Optional[date] = None) -> ParseResult:
        today = today or date.today()
        cleaned = preprocess.clean(text)
        shown = cleaned.text or (text if isinstance(text, str) else "")

        if not cleaned.usable:
            return ParseResult(
                text=shown, intent="unknown", confidence=0.0, source="none",
                entities={}, errors=list(cleaned.errors),
            )

        entities, errors = extract_entities(cleaned.lowered, cleaned.text, today)

        matched = match_rules(cleaned.lowered, entities)
        if matched:
            intent, confidence = matched
            source = "rule"
        elif self._is_answer_like(cleaned.lowered, entities):
            intent, confidence, source = "unknown", 0.0, "none"
        else:
            intent, confidence, source = self._fallback(cleaned.text, errors)

        for key, allowed in _FREE_TEXT_INTENTS.items():
            if intent not in allowed:
                entities.pop(key, None)

        return ParseResult(
            text=cleaned.text, intent=intent, confidence=round(confidence, 4),
            source=source, entities=entities, errors=errors,
        )

    # ---------------------------------------------------------------- helpers

    @staticmethod
    def _is_answer_like(lowered: str, entities: dict) -> bool:
        return (
            len(lowered.split()) <= _ANSWER_MAX_WORDS
            and any(key in entities for key in _ANSWER_ENTITIES)
        )

    def _fallback(self, text: str, errors: list[str]) -> tuple[str, float, str]:
        if self._factory is None:
            return "unknown", 0.0, "none"
        encoder = self._get_encoder()
        if encoder is None:
            errors.append(ERR_ENCODER_UNAVAILABLE)
            return "unknown", 0.0, "none"
        try:
            intent, score, _ = encoder.classify(text)
        except Exception:  # a model failure must not stop the conversation
            logger.exception("Encoder failed; continuing on rules only")
            errors.append(ERR_ENCODER_UNAVAILABLE)
            return "unknown", 0.0, "none"
        if intent is None:
            return "unknown", score, "none"
        return intent, score, "encoder"


# ------------------------------------------------------------ default parser

_default: Optional[Parser] = None


def build_parser(use_encoder: Optional[bool] = None) -> Parser:
    """Build a parser from the environment settings (see module docstring)."""
    if use_encoder is None:
        use_encoder = os.environ.get("WILDLIFE_USE_ENCODER", "1") != "0"
    model = os.environ.get("WILDLIFE_ENCODER_MODEL", DEFAULT_MODEL)
    threshold = float(os.environ.get("WILDLIFE_ENCODER_THRESHOLD", DEFAULT_THRESHOLD))

    factory = None
    if use_encoder:
        def factory() -> IntentEncoder:
            return IntentEncoder(model_name=model, threshold=threshold)

    return Parser(encoder_factory=factory, model_name=model, threshold=threshold)


def get_parser() -> Parser:
    global _default
    if _default is None:
        _default = build_parser()
    return _default


def parse(text: object, today: Optional[date] = None) -> ParseResult:
    """Public entry point used by the pipeline (docs/architecture.md, 10.2)."""
    return get_parser().parse(text, today)


def encoder_status() -> dict:
    return get_parser().encoder_status()
