from collections.abc import Sequence

from channels.models import ExecutionMethod, IntentDefinition, MatchMethod, RouteStatus
from channels.normalize import normalize_text
from channels.router import route
from channels.semantic import SemanticRouter

_INTENTS = (
    IntentDefinition(
        "one.first",
        "Consulta uno",
        "finance.vat",
        {},
        (),
        ("consulta datos",),
        (),
    ),
    IntentDefinition(
        "two.second",
        "Consulta dos",
        "finance.vat",
        {},
        (),
        ("revisa informe",),
        (),
    ),
)
_MESSAGE = "consulta totalmente distinta"


class FakeEmbedder:
    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self._vectors = vectors

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [list(self._vectors.get(text, [0.0, 0.0])) for text in texts]


class BrokenEmbedder:
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise RuntimeError("modelo no disponible")


def _router(vectors: dict[str, list[float]], *, threshold: float = 0.78) -> SemanticRouter:
    return SemanticRouter(
        embedder=FakeEmbedder(vectors),
        intents=_INTENTS,
        model_name="fake-embedder",
        threshold=threshold,
    )


def test_semantic_route_uses_embedder() -> None:
    router = _router(
        {
            f"query: {normalize_text(_MESSAGE)}": [1.0, 0.0],
            "passage: consulta datos": [1.0, 0.0],
            "passage: revisa informe": [0.0, 1.0],
        }
    )

    decision = route(_MESSAGE, _INTENTS, semantic=router)

    assert decision.status is RouteStatus.routed
    assert decision.intent == "one.first"
    assert decision.match_method is MatchMethod.semantic
    assert decision.execution_method is ExecutionMethod.semantic
    assert decision.confidence >= 0.78


def test_semantic_low_score_is_unrouted() -> None:
    router = _router(
        {
            f"query: {normalize_text(_MESSAGE)}": [0.1, 0.1],
            "passage: consulta datos": [1.0, 0.0],
            "passage: revisa informe": [0.0, 1.0],
        },
        threshold=0.9,
    )

    decision = route(_MESSAGE, _INTENTS, semantic=router)

    assert decision.status is RouteStatus.unrouted
    assert decision.tool is None


def test_semantic_ambiguous_match_is_unrouted() -> None:
    router = _router(
        {
            f"query: {normalize_text(_MESSAGE)}": [1.0, 1.0],
            "passage: consulta datos": [1.0, 0.0],
            "passage: revisa informe": [0.0, 1.0],
        },
        threshold=0.5,
    )

    decision = route(_MESSAGE, _INTENTS, semantic=router)

    assert decision.status is RouteStatus.unrouted


def test_semantic_failure_fails_closed() -> None:
    router = SemanticRouter(embedder=BrokenEmbedder(), intents=_INTENTS)

    decision = route(_MESSAGE, _INTENTS, semantic=router)

    assert decision.status is RouteStatus.unrouted
    assert decision.tool is None


def test_semantic_route_is_deterministic() -> None:
    vectors = {
        f"query: {normalize_text(_MESSAGE)}": [1.0, 0.0],
        "passage: consulta datos": [1.0, 0.0],
        "passage: revisa informe": [0.0, 1.0],
    }
    router = _router(vectors)

    assert route(_MESSAGE, _INTENTS, semantic=router) == route(_MESSAGE, _INTENTS, semantic=router)
