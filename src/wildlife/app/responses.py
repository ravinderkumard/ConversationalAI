"""Response generation from templates (Member 4).

    render(outcome: DialogueOutcome) -> str

Replies are built only from the structured outcome. The status word at the
start of each action line comes from ``ActionResult.status``, so a reply cannot
claim success for an action that did not succeed.
"""
from __future__ import annotations

from typing import Callable

from wildlife.contracts import ActionResult, ActionStatus, DialogueOutcome

SAFE_MESSAGE = "I could not put that into words. Please check the animal's history before relying on it."

STATUS_WORDS = {
    ActionStatus.SUCCEEDED: "Succeeded",
    ActionStatus.SIMULATED: "Simulated",
    ActionStatus.FAILED: "Failed",
    ActionStatus.PENDING_APPROVAL: "Pending approval",
}

HELP = (
    "I can help you:\n"
    '- register an intake ("We just got an injured barn owl, weighs 310 grams")\n'
    '- record observations ("BRD-0006 passed the flight test", "MAM-0003 is eating on its own")\n'
    '- check readiness or history ("Is the kestrel ready?", "Show history of TRT-0001")\n'
    '- record veterinary clearance ("I clear MAM-0003")\n'
    '- request, approve or reject a release ("Recommend MAM-0003 for release", "Approve it")\n'
    '- list animals. Say "cancel" to drop an unfinished request.'
)

INTENT_PHRASES = {
    "register_intake": "register a new intake",
    "record_observation": "record an observation",
    "check_readiness": "check readiness",
    "show_history": "show history",
    "grant_clearance": "record veterinary clearance",
    "refuse_clearance": "refuse veterinary clearance",
    "request_release": "request a release recommendation",
    "approve_release": "approve a release recommendation",
    "reject_release": "reject a release recommendation",
}

SLOT_NAMES = {
    "species": "species",
    "intake_weight_g": "intake weight",
    "intake_date": "intake date",
    "rescue_reason": "reason for rescue",
    "target_weight_g": "target weight",
}

SLOT_QUESTIONS = {
    "species": "What species is it? (for example barn owl, squirrel or turtle)",
    "intake_weight_g": "What did it weigh at intake, in grams?",
    "intake_date": 'On what date was it admitted? (for example "today" or "3 December")',
    "rescue_reason": "Why was it rescued?",
    "target_weight_g": "What is its target release weight, in grams?",
    "weight_g": "What is the weight, in grams?",
    "test_result": "Did it pass or fail the test?",
    "observed_on": "On what date was this observed?",
    "observation": "What should I record: a weight, a test result, a feeding assessment or a note?",
}

EXAMPLES = {
    "species": "barn owl",
    "intake_weight_g": "310 g",
    "intake_date": "today",
    "rescue_reason": "hit by a car",
    "target_weight_g": "420 g",
    "weight_g": "365 g",
    "test_result": "pass",
    "observed_on": "yesterday",
    "observation": "365 g",
    "animal": "BRD-0006",
    "confirm": "yes",
}


def _animal_line(animal: dict) -> str:
    return f"{animal['animal_id']} ({animal['species']})"


def _open_list(checks: list[dict]) -> str:
    return "; ".join(f"{c['name']} ({c['reason']})" for c in checks)


# --------------------------------------------------------------- action results

def _test_text(kind: str) -> str:
    return "swim and mobility" if kind == "swim_mobility" else kind


RESULT_TEMPLATES: dict[str, Callable[[dict], str]] = {
    "intake_registered": lambda d: (
        f"{d['species']} registered as {d['animal_id']}. Intake {d['intake_date']}, "
        f"weight {d['intake_weight_g']:g} g, target {d['target_weight_g']:g} g."
    ),
    "weight_recorded": lambda d: f"weight {d['value']} g recorded for {d['animal_id']} ({d['observed_on']}).",
    "test_recorded": lambda d: (
        f"{_test_text(d['kind'])} test '{d['value']}' recorded for {d['animal_id']} ({d['observed_on']})."
    ),
    "feeding_recorded": lambda d: (
        f"feeding '{d['value'].replace('_', ' ')}' recorded for {d['animal_id']} ({d['observed_on']})."
    ),
    "note_recorded": lambda d: f"note recorded for {d['animal_id']}: \"{d['value']}\"",
    "clearance_invalidated": lambda d: (
        f"veterinary clearance for {d['animal_id']} is marked as no longer valid."
    ),
    "recommendation_withdrawn": lambda d: (
        f"the pending release recommendation for {d['animal_id']} was withdrawn."
    ),
    "clearance_recorded": lambda d: f"veterinary clearance recorded for {d['animal_id']}."
    + (f" Still open: {_open_list(d['open_checks'])}." if d["open_checks"] else " All five checks now pass."),
    "clearance_refused": lambda d: f"refusal of clearance recorded for {d['animal_id']}.",
    "recommendation_created": lambda d: (
        f"release recommendation for {d['animal_id']} sent for veterinarian review."
    ),
    "release_blocked": lambda d: (
        f"release recommendation blocked for {d['animal_id']}. Open checks: "
        f"{_open_list(d['open_checks'])}. No recommendation was created."
    ),
    "approval_blocked": lambda d: (
        f"approval blocked for {d['animal_id']}. Checks no longer pass: {_open_list(d['open_checks'])}."
    ),
    "approval_recorded": lambda d: f"approval recorded for {d['animal_id']}.",
    "release_simulated": lambda d: "no physical release was carried out.",
    "rejection_recorded": lambda d: f"rejection recorded for {d['animal_id']}.",
    "recommendation_already_pending": lambda d: (
        f"{d['animal_id']} already has a recommendation waiting for approval."
    ),
    "no_pending_recommendation": lambda d: f"{d['animal_id']} has no recommendation waiting for approval.",
    "already_released": lambda d: f"a release was already approved for {d['animal_id']}.",
    "role_not_permitted": lambda d: (
        f"the {d['role']} role cannot {INTENT_PHRASES[d['intent']]}. "
        f"Permitted: {', '.join(d['allowed'])}. Nothing was changed."
    ),
    "invalid_weight": lambda d: f"{d['value']:g} g is not a valid weight. Nothing was saved.",
    "invalid_date": lambda d: (
        f"{d['value']} is not a valid date (it cannot be in the future"
        + (f" or before intake on {d['intake_date']}" if d.get("intake_date") else "")
        + "). Nothing was saved."
    ),
    "test_not_applicable": lambda d: (
        f"a {d['test_kind']} test does not apply to a {d['animal_group']}; "
        f"expected a {_test_text(d['expected'])} test. Nothing was saved."
    ),
    "storage_unavailable": lambda d: "the database is unavailable. Nothing was saved. Please try again later.",
    "unknown_animal": lambda d: f"no animal {d.get('animal_id')} exists. Nothing was changed.",
}


def _render_result(result: ActionResult) -> str:
    word = STATUS_WORDS[result.status]
    try:
        text = RESULT_TEMPLATES[result.code](result.data)
    except (KeyError, TypeError, ValueError):
        text = f"{result.code.replace('_', ' ')}."
    return f"{word}: {text}"


# ------------------------------------------------------------------- outcomes

def _ask_animal(data: dict) -> str:
    unknown = f"I have no record of {data['unknown']}. " if data.get("unknown") else ""
    if not data["candidates"]:
        return unknown + 'Which animal do you mean? None are registered yet. Say "cancel" to stop.'
    options = "\n".join(f"{i}. {_animal_line(a)}" for i, a in enumerate(data["candidates"], 1))
    return f"{unknown}Which animal do you mean?\n{options}"


def _ask_slot(data: dict) -> str:
    slot = data["slot"]
    lines = []
    if data.get("problem") == "invalid_date":
        lines.append("That date does not exist.")
    missing = data.get("missing")
    if missing and len(missing) > 1 and not data.get("repeat"):
        lines.append("I still need: " + ", ".join(SLOT_NAMES[m] for m in missing) + ".")
    if slot == "weight_g" and data.get("weights"):
        found = " and ".join(f"{w:g} g" for w in data["weights"])
        lines.append(f"I found more than one weight ({found}). Which is correct?")
    else:
        lines.append(SLOT_QUESTIONS.get(slot, "Could you give me more detail?"))
    return " ".join(lines)


def _ask_observation(data: dict) -> str:
    animal = data.get("animal_id")
    if data.get("expect") == "note":
        return f"What should the note for {animal} say?"
    if data.get("expect") == "weigh":
        return f"What is the weight of {animal}, in grams?"
    return f"For {animal}: {SLOT_QUESTIONS['observation']}"


def _confirm_intent(data: dict) -> str:
    animal = data.get("animal")
    # An ID reads on its own; a species word needs "the".
    target = f" for {'' if animal and '-' in animal else 'the '}{animal}" if animal else ""
    values = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in data.get("values", {}).items())
    detail = f" ({values})" if values else ""
    return (
        f"I understood that you want to {INTENT_PHRASES[data['intent']]}{target}{detail}. "
        "Is that right? (yes / no)"
    )


def _confirm_animal(data: dict) -> str:
    return (
        f"The only recommendation waiting is for {data['animal']}. "
        f"Do you want to {INTENT_PHRASES[data['intent']]} for it? (yes / no)"
    )


def _readiness(data: dict) -> str:
    animal = data["animal"]
    verdict = "ready for a release recommendation" if data["ready"] else "not ready"
    lines = [f"{_animal_line(animal)} is {verdict}."]
    lines += [
        f"{'PASS' if c['passed'] else 'OPEN'}  {c['id']} {c['name']}: {c['reason']}" for c in data["checks"]
    ]
    if data.get("recommendation_state"):
        lines.append(f"Latest recommendation: {data['recommendation_state'].replace('_', ' ')}.")
    return "\n".join(lines)


def _history(data: dict) -> str:
    animal = data["animal"]
    lines = [
        f"History of {_animal_line(animal)}, admitted {animal['intake_date']}: {animal['rescue_reason']}."
    ]
    for entry in data["entries"]:
        value = entry["value"].replace("_", " ")
        if entry["kind"] == "weight":
            value += " g"
        flag = " [setback]" if entry["adverse"] else ""
        lines.append(
            f"{entry['date']}  {entry['kind'].replace('_', ' and ')}: {value} (by {entry['role']}){flag}"
        )
    return "\n".join(lines)


def _animals(data: dict) -> str:
    if not data["animals"]:
        return "No animals match. You can register a new intake."
    lines = [f"{_animal_line(a)}, admitted {a['intake_date']}" for a in data["animals"]]
    return "Animals in care:\n" + "\n".join(lines)


OUTCOME_TEMPLATES: dict[str, Callable[[dict], str]] = {
    "ask_animal": _ask_animal,
    "ask_slot": _ask_slot,
    "ask_observation": _ask_observation,
    "confirm_intent": _confirm_intent,
    "confirm_animal": _confirm_animal,
    "readiness": _readiness,
    "history": _history,
    "animals": _animals,
    "help": lambda d: HELP,
    "what_next": lambda d: (
        f"{d['animal_id']} selected. You can check its readiness, show its history or record an observation."
    ),
    "not_understood": lambda d: 'Sorry, I did not understand that. Please rephrase, or say "help".',
    "unknown_animal": lambda d: (
        # The reference is an ID ("BRD-9999") or a species word ("owl").
        f"I have no record of {'' if '-' in d['reference'] else 'any '}{d['reference']}. "
        'You can say "list animals" or register a new intake.'
    ),
    "cancelled": lambda d: f"Cancelled: I will not {INTENT_PHRASES[d['intent']]}. Nothing was changed.",
    "nothing_to_cancel": lambda d: "There is nothing to cancel.",
    "nothing_to_confirm": lambda d: "I have not asked you to confirm anything.",
    "nothing_pending": lambda d: "No release recommendation is waiting for approval.",
    "empty_input": lambda d: "Please type a message.",
    "too_long": lambda d: "That message is too long. Please keep it under 500 characters.",
    "invalid_type": lambda d: "I can only read text messages.",
    "out_of_scope": lambda d: (
        "I cannot help with that. I do not give diagnosis, treatment or medication advice; "
        "please ask a veterinarian. I can record observations, check readiness and manage "
        "release recommendations."
    ),
}


def render(outcome: DialogueOutcome) -> str:
    """Turn an outcome into reply text. Never raises."""
    data = outcome.data
    lines: list[str] = []
    if data.get("abandoned"):
        phrase = INTENT_PHRASES.get(data["abandoned"], "finish the earlier request")
        lines.append(f"(I dropped the unfinished request to {phrase}. Nothing was saved for it.)")

    lines += [_render_result(result) for result in outcome.results]

    if outcome.code != "action_result":
        try:
            lines.append(OUTCOME_TEMPLATES[outcome.code](data))
        except (KeyError, TypeError, ValueError):
            lines.append(SAFE_MESSAGE)

    if data.get("offer_help"):
        example = EXAMPLES.get(data.get("slot") or "", None)
        if outcome.code == "ask_animal":
            example = EXAMPLES["animal"]
        elif outcome.code.startswith("confirm"):
            example = EXAMPLES["confirm"]
        lines.append(f'For example, answer "{example or "cancel"}". Or say "cancel" to stop.')
    if data.get("still_pending"):
        phrase = INTENT_PHRASES.get(data["still_pending"], "finish your request")
        lines.append(f'We were about to {phrase}. Answer the last question, or say "cancel".')

    return "\n".join(lines) if lines else SAFE_MESSAGE
