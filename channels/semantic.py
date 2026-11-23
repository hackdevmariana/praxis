import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import import_module
from typing import Any, Protocol, cast

from channels.config import RoutingSettings
from channels.loader import load_intents
from channels.models import IntentDefinition
from channels.normalize import normalize_text

_FALLBACK_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
_CUSTOM_E5_SMALL = "intfloat/multilingual-e5-small"
_VECTOR_CACHE: dict[tuple[str, tuple[str, ...]], tuple[tuple[float, ...], ...]] = {}


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


@dataclass(frozen=True, slots=True)
class SemanticMatch:
    score: float
    intent: IntentDefinition
    example: str


@dataclass(slots=True)
class SemanticRouter:
    embedder: Embedder
    intents: tuple[IntentDefinition, ...]
    model_name: str = _CUSTOM_E5_SMALL
    threshold: float = 0.78
    tie_margin: float = 0.02
    query_prefix: str = "query: "
    passage_prefix: str = "passage: "
    _examples: tuple[tuple[IntentDefinition, str], ...] = field(init=False)
    _index: tuple[tuple[float, ...], ...] | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self._examples = tuple(
            (intent, example)
            for intent in self.intents
            for example in (intent.examples or (intent.description,))
        )

    def warmup(self) -> None:
        _ = self._index_vectors()

    def match(self, message: str) -> SemanticMatch | None:
        if not self._examples:
            return None

        try:
            query = f"{self.query_prefix}{normalize_text(message)}"
            vectors = self.embedder.embed([query])
        except Exception:
            return None

        if len(vectors) != 1 or not vectors[0]:
            return None

        query_vector = tuple(float(value) for value in vectors[0])
        index = self._index_vectors()
        ranked = sorted(
            (
                (_cosine(query_vector, vector), intent, example)
                for vector, (intent, example) in zip(index, self._examples, strict=True)
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        if not ranked:
            return None

        best_score, best_intent, best_example = ranked[0]
        if best_score < self.threshold:
            return None

        competing = any(
            score >= best_score - self.tie_margin and intent.key != best_intent.key
            for score, intent, _ in ranked[1:]
        )
        if competing:
            return None

        return SemanticMatch(
            score=max(0.0, min(1.0, best_score)),
            intent=best_intent,
            example=best_example,
        )

    def _index_vectors(self) -> tuple[tuple[float, ...], ...]:
        if self._index is not None:
            return self._index

        examples = tuple(example for _, example in self._examples)
        key = (self.model_name, examples)
        cached = _VECTOR_CACHE.get(key)
        if cached is None:
            texts = [f"{self.passage_prefix}{normalize_text(example)}" for example in examples]
            vectors = self.embedder.embed(texts)
            if len(vectors) != len(texts):
                raise ValueError("El embedder devolvió un número inesperado de vectores")
            cached = tuple(tuple(float(value) for value in vector) for vector in vectors)
            if len(_VECTOR_CACHE) > 64:
                _VECTOR_CACHE.clear()
            _VECTOR_CACHE[key] = cached

        self._index = cached
        return cached


class FastEmbedEmbedder:
    def __init__(self, model_name: str, cache_dir: str | None = None) -> None:
        self._model_name = model_name
        self._cache_dir = cache_dir
        self._model: Any | None = None

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if self._model is None:
            self._model = self._create_model()
        model = cast("Any", self._model)
        vectors = model.embed(list(texts))
        return [[float(value) for value in vector] for vector in vectors]

    def _create_model(self) -> Any:
        fastembed = import_module("fastembed")
        text_embedding = fastembed.TextEmbedding
        self._register_custom_model(text_embedding, fastembed)

        try:
            return self._build(text_embedding, self._model_name)
        except Exception:
            if self._model_name == _CUSTOM_E5_SMALL:
                return self._build(text_embedding, _FALLBACK_MODEL)
            raise

    def _build(self, text_embedding: Any, model_name: str) -> Any:
        options: dict[str, Any] = {"model_name": model_name}
        if self._cache_dir is not None:
            options["cache_dir"] = self._cache_dir
        return text_embedding(**options)

    def _register_custom_model(self, text_embedding: Any, fastembed: Any) -> None:
        if self._model_name != _CUSTOM_E5_SMALL:
            return

        add_custom_model = getattr(text_embedding, "add_custom_model", None)
        if add_custom_model is None:
            return

        pooling = getattr(fastembed, "PoolingType", None)
        model_source = getattr(fastembed, "ModelSource", None)
        if pooling is None or model_source is None:
            descriptions = import_module("fastembed.common.model_description")
            pooling = getattr(descriptions, "PoolingType", pooling)
            model_source = getattr(descriptions, "ModelSource", model_source)
        if pooling is None or model_source is None:
            return

        try:
            add_custom_model(
                model=_CUSTOM_E5_SMALL,
                pooling=pooling.MEAN,
                normalization=True,
                sources=model_source(hf=_CUSTOM_E5_SMALL),
                dim=384,
                model_file="onnx/model.onnx",
                size_in_gb=0.47,
            )
        except Exception:
            return


@lru_cache(maxsize=8)
def _cached_embedder(model_name: str, cache_dir: str | None) -> FastEmbedEmbedder:
    return FastEmbedEmbedder(model_name, cache_dir)


def build_semantic_router(
    settings: RoutingSettings,
    intents: Sequence[IntentDefinition] | None = None,
) -> SemanticRouter | None:
    if not settings.semantic_enabled:
        return None

    definitions = tuple(intents) if intents is not None else load_intents()
    try:
        embedder = _cached_embedder(settings.embedding_model, settings.embedding_cache_dir)
        router = SemanticRouter(
            embedder=embedder,
            intents=definitions,
            model_name=settings.embedding_model,
            threshold=settings.semantic_threshold,
            tie_margin=settings.semantic_tie_margin,
        )
        router.warmup()
    except Exception:
        return None
    return router


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0

    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return dot / (left_norm * right_norm)
