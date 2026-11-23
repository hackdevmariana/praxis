import re

from rapidfuzz import fuzz

from channels.entities import extract_entities
from channels.loader import load_intents
from channels.models import (
    ExecutionMethod,
    IntentDefinition,
    MatchMethod,
    RouteDecision,
    RouteStatus,
)
from channels.normalize import normalize_text
from channels.semantic import SemanticRouter

_FUZZY_THRESHOLD = 0.85
_TIE_MARGIN = 0.02


def _match_intent(
    intent: IntentDefinition,
    normalized: str,
) -> tuple[float, MatchMethod, str | None]:
    matched_example: str | None = None
    regex_hit = False

    for pattern in intent.patterns:
        if re.fullmatch(pattern, normalized) is not None:
            regex_hit = True
            matched_example = pattern
            break

    if regex_hit:
        return 1.0, MatchMethod.regex, matched_example

    fuzzy_score = 0.0
    for example in intent.examples:
        score = fuzz.token_sort_ratio(normalized, normalize_text(example)) / 100
        if score > fuzzy_score:
            fuzzy_score = score
            matched_example = example

    return fuzzy_score, MatchMethod.fuzzy, matched_example


def _with_entities(
    intent: IntentDefinition,
    message: str,
    *,
    confidence: float,
    execution_method: ExecutionMethod,
    match_method: MatchMethod,
    matched_example: str | None,
) -> RouteDecision:
    params, missing = extract_entities(intent.requires, message)
    if missing:
        return RouteDecision(
            status=RouteStatus.clarify,
            intent=intent.key,
            tool=intent.tool,
            confidence=confidence,
            execution_method=execution_method,
            match_method=match_method,
            matched_example=matched_example,
            missing_entities=missing,
            reason="missing_entities",
        )

    return RouteDecision(
        status=RouteStatus.routed,
        intent=intent.key,
        tool=intent.tool,
        params={**intent.params, **params},
        confidence=confidence,
        execution_method=execution_method,
        match_method=match_method,
        matched_example=matched_example,
    )


def route(
    message: str,
    intents: tuple[IntentDefinition, ...] | None = None,
    *,
    semantic: SemanticRouter | None = None,
) -> RouteDecision:
    definitions = intents if intents is not None else load_intents()
    normalized = normalize_text(message)

    ranked: list[tuple[float, IntentDefinition, MatchMethod, str | None]] = []
    for intent in definitions:
        score, method, example = _match_intent(intent, normalized)
        ranked.append((score, intent, method, example))
    ranked.sort(key=lambda item: item[0], reverse=True)

    if not ranked:
        return RouteDecision(status=RouteStatus.unrouted, reason="none")

    best_score, best_intent, best_method, best_example = ranked[0]
    if best_score < _FUZZY_THRESHOLD:
        if semantic is not None:
            match = semantic.match(message)
            if match is not None:
                return _with_entities(
                    match.intent,
                    message,
                    confidence=match.score,
                    execution_method=ExecutionMethod.semantic,
                    match_method=MatchMethod.semantic,
                    matched_example=match.example,
                )
        return RouteDecision(
            status=RouteStatus.unrouted,
            confidence=best_score,
            reason="none",
        )

    ties = [item for item in ranked if best_score - item[0] <= _TIE_MARGIN]
    if len(ties) > 1:
        return RouteDecision(
            status=RouteStatus.clarify,
            confidence=best_score,
            reason="ambiguous",
        )

    return _with_entities(
        best_intent,
        message,
        confidence=best_score,
        execution_method=ExecutionMethod.deterministic,
        match_method=best_method,
        matched_example=best_example,
    )
