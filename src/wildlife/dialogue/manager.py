"""Dialogue manager: the state machine of docs/architecture.md, Figure 5.

    handle(parse, session_id, role) -> DialogueOutcome

The manager decides *what happens next*. It does not write replies (that is
``app/responses.py``) and does not change records (that is ``domain``).

Outcome kinds and codes returned:
    ask      ask_animal, ask_slot, ask_observation
    confirm  confirm_intent, confirm_animal
    result   action_result            (``results`` holds the ActionResults)
    info     readiness, history, animals, help, what_next, not_understood,
             unknown_animal, cancelled, nothing_to_cancel, nothing_to_confirm,
             nothing_pending, empty_input, too_long, invalid_type
    decline  out_of_scope
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import Optional

from wildlife.contracts import (
    ALLOWED_ROLES,
    ActionResult,
    ActionStatus,
    Command,
    DialogueOutcome,
    DomainPort,
    ParseResult,
    Role,
    StorageUnavailable,
    UnknownAnimal,
)
from wildlife.dialogue import resolver
from wildlife.dialogue.state import SessionState, SessionStore

INPUT_ERRORS = ("empty_input", "too_long", "invalid_type")
CONTROL_INTENTS = {"confirm", "deny", "cancel"}

# Asked in this order; anything already known is skipped.
INTAKE_SLOTS = ("species", "intake_weight_g", "intake_date", "rescue_reason", "target_weight_g")
OBSERVATION_SLOTS = ("weight_g", "test_kind", "test_result", "feeding", "note", "adverse")
# Questions whose answer is free text.
FREE_TEXT_AWAITING = ("rescue_reason", "observation")
# A rejected value is dropped from the slots and asked for again.
RETRYABLE = {"invalid_weight": "weight_g", "invalid_date": "observed_on"}


class DialogueManager:
    def __init__(self, domain: DomainPort, store: SessionStore) -> None:
        self.domain = domain
        self.store = store

    def handle(
        self, parse: ParseResult, session_id: str, role: Role, today: Optional[date] = None
    ) -> DialogueOutcome:
        today = today or date.today()
        state = self.store.load(session_id)
        if state.role and state.role != role.value:
            state.clear_pending()  # context rule 7: the current animal is kept
        state.role = role.value

        try:
            outcome = self._route(parse, state, role, today)
        except StorageUnavailable:
            outcome = DialogueOutcome(
                "result", "action_result",
                results=[ActionResult(ActionStatus.FAILED, "storage_unavailable")],
            )
        except UnknownAnimal as exc:
            state.clear_pending()
            state.current_animal_id = None
            outcome = DialogueOutcome("info", "unknown_animal", {"reference": str(exc)})

        outcome.data["current_animal_id"] = state.current_animal_id
        self.store.save(state)
        return outcome

    # ---------------------------------------------------------------- routing

    def _route(self, parse: ParseResult, state: SessionState, role: Role, today: date) -> DialogueOutcome:
        for error in INPUT_ERRORS:
            if error in parse.errors:
                return DialogueOutcome("info", error)

        intent = parse.intent
        # A guess from the encoder is never accepted as "yes", "no" or "cancel".
        if parse.source == "encoder" and intent in CONTROL_INTENTS:
            intent = "unknown"

        if intent == "cancel":
            had_pending = state.pending_intent
            state.clear_pending()
            if had_pending:
                return DialogueOutcome("info", "cancelled", {"intent": had_pending})
            return DialogueOutcome("info", "nothing_to_cancel")

        if state.pending_intent is None:
            return self._start(intent, parse, state, role, today)

        if state.awaiting == "confirm":
            if intent == "confirm":
                state.awaiting = None
                state.failed_attempts = 0
                return self._advance(state, role, today)
            if intent == "deny":
                pending = state.pending_intent
                state.clear_pending()
                return DialogueOutcome("info", "cancelled", {"intent": pending})

        # Help and out-of-scope questions are answered without losing the request.
        if intent in ("help", "out_of_scope"):
            if not (state.awaiting in FREE_TEXT_AWAITING and not parse.text.endswith("?")):
                outcome = self._start_info(intent)
                outcome.data["still_pending"] = state.pending_intent
                return outcome

        if self._is_new_request(intent, parse, state):
            abandoned = state.pending_intent
            state.clear_pending()
            outcome = self._start(intent, parse, state, role, today)
            outcome.data["abandoned"] = abandoned  # context rule 5
            return outcome

        if state.awaiting == "confirm":
            return self._unanswered(state, self._confirmation(state))
        return self._continue(parse, state, role, today)

    @staticmethod
    def _is_new_request(intent: str, parse: ParseResult, state: SessionState) -> bool:
        """Is this a different request, rather than an answer to our question?"""
        if intent in ("unknown", "confirm", "deny", "help", "out_of_scope"):
            return False
        other_animal = parse.entities.get("animal_id") not in (None, state.slots.get("animal_id"))
        collecting = state.pending_intent in ("register_intake", "record_observation")
        # "weight is 420 g" looks like an observation but may answer our question.
        if intent == "record_observation" and parse.confidence < 1.0 and collecting:
            return other_animal and (
                state.pending_intent == "register_intake" or "animal_id" in state.slots
            )
        if intent == state.pending_intent:
            return other_animal and "animal_id" in state.slots
        if parse.source == "encoder":
            return state.awaiting not in FREE_TEXT_AWAITING
        return True

    def _start_info(self, intent: str) -> DialogueOutcome:
        if intent == "help":
            return DialogueOutcome("info", "help")
        return DialogueOutcome("decline", "out_of_scope")

    def _start(
        self, intent: str, parse: ParseResult, state: SessionState, role: Role, today: date
    ) -> DialogueOutcome:
        if intent in ("help", "out_of_scope"):
            return self._start_info(intent)
        if intent in ("confirm", "deny"):
            return DialogueOutcome("info", "nothing_to_confirm")
        if intent == "list_animals":
            group = parse.entities.get("animal_group")
            animals = [asdict(a) for a in self.domain.find_animals(group=group)]
            return DialogueOutcome("info", "animals", {"animals": animals, "group": group})
        if intent == "unknown":
            return self._unclear(parse, state)

        slots = self._slots_from(intent, parse)

        allowed = ALLOWED_ROLES.get(intent)
        if allowed is not None and role not in allowed:
            # Refuse now, before collecting anything. The domain records the refusal.
            found = resolver.resolve(slots["_ref"], state.current_animal_id, self.domain)
            if found.animal_id and intent != "register_intake":
                state.current_animal_id = found.animal_id
            results = self.domain.execute(
                Command(intent, role, {"animal_id": found.animal_id}), today
            )
            return DialogueOutcome("result", "action_result", {"intent": intent}, results)

        state.pending_intent = intent
        state.slots = slots
        if "invalid_date" in parse.errors:
            slots["_bad_date"] = True
        if "multiple_weights" in parse.errors:
            slots["_weights"] = parse.entities["weight_candidates"]

        # Section 6.2: an encoder-only reading never changes data without a "yes".
        if parse.source == "encoder" and allowed is not None:
            state.awaiting = "confirm"
            return self._confirmation(state)
        return self._advance(state, role, today)

    def _unclear(self, parse: ParseResult, state: SessionState) -> DialogueOutcome:
        """No intent, but the message may still name an animal ("BRD-0007", "the owl")."""
        ref = resolver.reference_from(parse.entities)
        if ref:
            found = resolver.resolve(ref, None, self.domain)
            if found.unknown:
                return DialogueOutcome("info", "unknown_animal", {"reference": found.unknown})
            if found.animal_id:
                state.current_animal_id = found.animal_id
                return DialogueOutcome("info", "what_next", {"animal_id": found.animal_id})
        return DialogueOutcome("info", "not_understood")

    @staticmethod
    def _slots_from(intent: str, parse: ParseResult) -> dict:
        entities = parse.entities
        slots: dict = {"_ref": resolver.reference_from(entities)}
        if intent == "register_intake":
            mapping = {
                "species": "species", "animal_group": "animal_group", "weight_g": "intake_weight_g",
                "target_weight_g": "target_weight_g", "date": "intake_date", "reason": "rescue_reason",
            }
            # A bare group word ("a new turtle") is accepted as the species.
            for source, slot in mapping.items():
                if source in entities:
                    slots[slot] = entities[source]
        elif intent == "record_observation":
            for key in OBSERVATION_SLOTS:
                if key in entities:
                    slots[key] = entities[key]
            if "date" in entities:
                slots["observed_on"] = entities["date"]
            lowered = parse.text.lower()
            for word in ("note", "weigh", "test", "feed"):
                if word in lowered:
                    slots["_expect"] = word
                    break
            slots["_text"] = parse.text
        return slots

    # -------------------------------------------------------------- answering

    def _continue(
        self, parse: ParseResult, state: SessionState, role: Role, today: date
    ) -> DialogueOutcome:
        if state.awaiting == "animal":
            return self._choose_animal(parse, state, role, today)

        if "invalid_date" in parse.errors:
            return self._unanswered(state, self._question(state), problem="invalid_date")
        before = dict(state.slots)
        if "multiple_weights" in parse.errors:
            state.slots["_weights"] = parse.entities["weight_candidates"]
        elif state.pending_intent == "register_intake":
            self._fill_intake(parse, state)
        else:
            self._fill_observation(parse, state)

        if state.slots == before:
            return self._unanswered(state, self._question(state))
        state.failed_attempts = 0
        return self._advance(state, role, today)

    def _choose_animal(
        self, parse: ParseResult, state: SessionState, role: Role, today: date
    ) -> DialogueOutcome:
        found = resolver.choose(parse.text, parse.entities, state.candidates, self.domain)
        if found.animal_id:
            state.slots["animal_id"] = state.current_animal_id = found.animal_id
            state.candidates = []
            state.awaiting = None
            state.failed_attempts = 0
            if state.pending_intent == "record_observation":
                for key in OBSERVATION_SLOTS:  # "BRD-0006, 190 g"
                    if key in parse.entities:
                        state.slots[key] = parse.entities[key]
            return self._advance(state, role, today)
        if found.candidates:
            state.candidates = found.candidates
        question = self._ask_animal(state, state.candidates)
        if found.unknown:
            question.data["unknown"] = found.unknown
        return self._unanswered(state, question)

    @staticmethod
    def _fill_intake(parse: ParseResult, state: SessionState) -> None:
        """Take every value in the answer that is still missing or was asked for."""
        slots, entities, awaiting = state.slots, parse.entities, state.awaiting

        def take(slot: str, value: object) -> None:
            if value is not None and (slot not in slots or awaiting == slot):
                slots[slot] = value

        if "species" in entities and ("species" not in slots or awaiting == "species"):
            slots["species"] = entities["species"]
            slots["animal_group"] = entities["animal_group"]
        take("target_weight_g", entities.get("target_weight_g"))
        take("intake_date", entities.get("date"))
        take("rescue_reason", entities.get("reason"))

        weight = entities.get("weight_g", entities.get("number"))
        if weight is not None:
            if awaiting == "target_weight_g":
                slots["target_weight_g"] = weight
            else:
                take("intake_weight_g", weight)

        if awaiting == "rescue_reason" and "rescue_reason" not in slots:
            only_data = set(entities) & {"date", "number", "weight_g", "target_weight_g"}
            if parse.intent not in ("confirm", "deny") and not (only_data and len(parse.text.split()) <= 4):
                slots["rescue_reason"] = parse.text

    @staticmethod
    def _fill_observation(parse: ParseResult, state: SessionState) -> None:
        slots, entities, awaiting = state.slots, parse.entities, state.awaiting
        found = {key: entities[key] for key in OBSERVATION_SLOTS if key in entities}
        slots.update(found)
        if "date" in entities:
            slots["observed_on"] = entities["date"]
            slots.pop("_bad_date", None)
        number = entities.get("number")
        if number is not None and (awaiting == "weight_g" or awaiting == "observation"):
            slots["weight_g"] = number
        if "weight_g" in slots:
            slots.pop("_weights", None)
        # "Add a note for the turtle" -> "bright and alert"
        if (
            awaiting == "observation"
            and slots.get("_expect") == "note"
            and not found
            and number is None
            and parse.intent not in ("confirm", "deny")
        ):
            slots["note"] = parse.text

    # --------------------------------------------------------------- progress

    def _advance(self, state: SessionState, role: Role, today: date) -> DialogueOutcome:
        """Ask for the next missing thing, or execute the request."""
        if state.pending_intent == "register_intake":
            return self._advance_intake(state, role, today)

        slots = state.slots
        if "animal_id" not in slots:
            question = self._resolve_animal(state)
            if question is not None:
                return question

        intent = state.pending_intent
        if intent == "check_readiness":
            return self._show_readiness(state, today)
        if intent == "show_history":
            return self._show_history(state)
        if intent == "record_observation":
            if slots.get("_bad_date"):
                state.awaiting = "observed_on"
                return self._question(state, problem="invalid_date")
            if "_weights" in slots and "weight_g" not in slots:
                state.awaiting = "weight_g"
                return self._question(state)
            if "test_kind" in slots and "test_result" not in slots and "note" not in slots:
                state.awaiting = "test_result"
                return self._question(state)
            if not any(key in slots for key in OBSERVATION_SLOTS if key != "test_kind"):
                state.awaiting = "observation"
                return self._question(state)
            if slots.get("adverse") and not any(
                k in slots for k in ("weight_g", "test_result", "feeding", "note")
            ):
                slots["note"] = slots["_text"]  # keep the user's description of the setback
        return self._execute(state, role, today)

    def _resolve_animal(self, state: SessionState) -> Optional[DialogueOutcome]:
        """Put ``animal_id`` into the slots, or return the question to ask."""
        ref = state.slots.get("_ref", {})
        intent = state.pending_intent

        # "Approve it" with no animal in context: look at what is waiting.
        deciding = intent in ("approve_release", "reject_release")
        named = any(key in ref for key in resolver.REFERENCE_KEYS)
        if deciding and not named and not state.current_animal_id:
            pending = self.domain.pending_recommendations()
            if not pending:
                state.clear_pending()
                return DialogueOutcome("info", "nothing_pending")
            if len(pending) == 1:
                state.slots["animal_id"] = state.current_animal_id = pending[0]
                state.awaiting = "confirm"
                return self._confirmation(state, code="confirm_animal")
            return self._ask_animal(state, pending)

        found = resolver.resolve(ref, state.current_animal_id, self.domain)
        if found.animal_id:
            state.slots["animal_id"] = state.current_animal_id = found.animal_id
            return None
        if found.unknown:
            state.clear_pending()
            return DialogueOutcome("info", "unknown_animal", {"reference": found.unknown})
        candidates = found.candidates or [a.animal_id for a in self.domain.find_animals()]
        return self._ask_animal(state, candidates)

    def _advance_intake(self, state: SessionState, role: Role, today: date) -> DialogueOutcome:
        slots = state.slots
        # Reject bad values as soon as they are given; nothing is saved (N2).
        for name in ("intake_weight_g", "target_weight_g", "intake_date"):
            if name in slots:
                error = self.domain.validate_value(name, slots[name], today)
                if error:
                    value = slots.pop(name)
                    state.awaiting = name
                    question = self._question(state)
                    question.results = [
                        ActionResult(ActionStatus.FAILED, error, {"field": name, "value": value})
                    ]
                    return question

        problem = "invalid_date" if slots.pop("_bad_date", False) else None
        missing = [name for name in INTAKE_SLOTS if name not in slots]
        if "_weights" in slots:
            del slots["_weights"]
        if missing:
            state.awaiting = missing[0]
            return self._question(state, problem=problem)
        return self._execute(state, role, today)

    def _execute(self, state: SessionState, role: Role, today: date) -> DialogueOutcome:
        intent = state.pending_intent
        values = {k: v for k, v in state.slots.items() if not k.startswith("_")}
        results = self.domain.execute(Command(intent, role, values), today)

        if len(results) == 1 and results[0].code in RETRYABLE:
            slot = RETRYABLE[results[0].code]
            state.slots.pop(slot, None)
            state.awaiting = slot
            question = self._question(state)
            question.results = results
            return question

        if results and results[0].code == "intake_registered":
            state.current_animal_id = results[0].data["animal_id"]
        state.clear_pending()
        return DialogueOutcome("result", "action_result", {"intent": intent}, results)

    # ------------------------------------------------------------ read-only

    def _show_readiness(self, state: SessionState, today: date) -> DialogueOutcome:
        animal = self.domain.get_animal(state.slots["animal_id"])
        report = self.domain.evaluate_readiness(animal.animal_id, today)
        data = {
            "animal": asdict(animal),
            "ready": report.ready,
            "checks": [asdict(c) for c in report.checks],
            "recommendation_state": self.domain.recommendation_state(animal.animal_id),
        }
        state.clear_pending()
        return DialogueOutcome("info", "readiness", data)

    def _show_history(self, state: SessionState) -> DialogueOutcome:
        animal = self.domain.get_animal(state.slots["animal_id"])
        entries = [asdict(e) for e in self.domain.get_history(animal.animal_id)]
        state.clear_pending()
        return DialogueOutcome("info", "history", {"animal": asdict(animal), "entries": entries})

    # ------------------------------------------------------------- questions

    def _ask_animal(self, state: SessionState, candidates: list[str]) -> DialogueOutcome:
        state.awaiting = "animal"
        state.candidates = candidates
        listed = [asdict(self.domain.get_animal(c)) for c in candidates if self._exists(c)]
        return DialogueOutcome("ask", "ask_animal", {"intent": state.pending_intent, "candidates": listed})

    def _exists(self, animal_id: str) -> bool:
        try:
            self.domain.get_animal(animal_id)
        except UnknownAnimal:
            return False
        return True

    def _question(self, state: SessionState, problem: Optional[str] = None) -> DialogueOutcome:
        """The question for ``state.awaiting``."""
        slots = state.slots
        data = {
            "intent": state.pending_intent,
            "slot": state.awaiting,
            "animal_id": slots.get("animal_id"),
            "problem": problem,
        }
        if state.pending_intent == "register_intake":
            data["missing"] = [name for name in INTAKE_SLOTS if name not in slots]
            data["species"] = slots.get("species")
            return DialogueOutcome("ask", "ask_slot", data)
        data["expect"] = slots.get("_expect")
        data["test_kind"] = slots.get("test_kind")
        data["weights"] = slots.get("_weights")
        code = "ask_observation" if state.awaiting == "observation" else "ask_slot"
        return DialogueOutcome("ask", code, data)

    def _confirmation(self, state: SessionState, code: str = "confirm_intent") -> DialogueOutcome:
        ref = state.slots.get("_ref", {})
        data = {
            "intent": state.pending_intent,
            "animal": state.slots.get("animal_id") or ref.get("animal_id") or ref.get("species")
            or state.slots.get("species") or state.current_animal_id,
            "values": {k: v for k, v in state.slots.items() if not k.startswith("_") and k != "animal_id"},
        }
        return DialogueOutcome("confirm", code, data)

    @staticmethod
    def _unanswered(
        state: SessionState, question: DialogueOutcome, problem: Optional[str] = None
    ) -> DialogueOutcome:
        """Repeat the question; after two misses show an example (context rule 6)."""
        state.failed_attempts += 1
        question.data["repeat"] = True
        question.data["offer_help"] = state.failed_attempts >= 2
        if problem:
            question.data["problem"] = problem
        return question
