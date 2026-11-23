import json
from pathlib import Path
from typing import Any, cast

import app.tools as _tools
from app.registry import registry
from channels.loader import load_intents
from channels.models import RouteStatus
from channels.router import route

_DATA_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "routing_phrases.json"
_phrases = cast(
    "list[dict[str, Any]]",
    json.loads(_DATA_PATH.read_text(encoding="utf-8"))["phrases"],
)


def test_tool_selection_accuracy_threshold() -> None:
    assert _tools is not None
    correct = 0

    for phrase in _phrases:
        decision = route(str(phrase["text"]))
        expected_intent = phrase.get("intent")

        if expected_intent is None:
            if decision.status is RouteStatus.unrouted and decision.tool is None:
                correct += 1
        elif decision.intent == expected_intent and decision.tool == phrase.get("tool"):
            correct += 1

    assert correct / len(_phrases) >= 0.95


def test_entity_accuracy_threshold() -> None:
    correct = 0
    total = 0

    for phrase in _phrases:
        expected = cast("dict[str, str]", phrase.get("entities") or {})
        if not expected:
            continue
        params = route(str(phrase["text"])).params or {}
        for key, value in expected.items():
            total += 1
            if params.get(key) == value:
                correct += 1

    assert total > 0
    assert correct / total >= 0.90


def test_no_false_positives_on_effectful_tools() -> None:
    for intent in load_intents():
        spec = registry.get(intent.tool)
        assert spec.read_only is True
        assert spec.requires_confirmation is False

    for phrase in _phrases:
        if phrase.get("intent") is None:
            assert route(str(phrase["text"])).tool is None
