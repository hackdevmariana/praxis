import os
from collections.abc import Mapping
from dataclasses import dataclass

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_SEMANTIC_VALUES = frozenset({"fastembed", *_TRUE_VALUES})
_FALLBACK_VALUES = frozenset({"delegated", *_TRUE_VALUES})


def _float(
    environ: Mapping[str, str],
    key: str,
    default: float,
    *,
    low: float,
    high: float,
) -> float:
    raw = environ.get(key)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    if value < low or value > high:
        return default
    return value


@dataclass(frozen=True, slots=True)
class RoutingSettings:
    semantic_backend: str = ""
    embedding_model: str = "intfloat/multilingual-e5-small"
    semantic_threshold: float = 0.78
    semantic_tie_margin: float = 0.02
    embedding_cache_dir: str | None = None
    llm_fallback: str = ""

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "RoutingSettings":
        env = os.environ if environ is None else environ
        cache_dir = env.get("PRAXIS_ROUTING_EMBEDDING_CACHE_DIR", "").strip()
        return cls(
            semantic_backend=env.get("PRAXIS_ROUTING_SEMANTIC", "").strip().lower(),
            embedding_model=(
                env.get("PRAXIS_ROUTING_EMBEDDING_MODEL", "").strip()
                or "intfloat/multilingual-e5-small"
            ),
            semantic_threshold=_float(
                env,
                "PRAXIS_ROUTING_SEMANTIC_THRESHOLD",
                0.78,
                low=0.0,
                high=1.0,
            ),
            semantic_tie_margin=_float(
                env,
                "PRAXIS_ROUTING_SEMANTIC_TIE_MARGIN",
                0.02,
                low=0.0,
                high=0.5,
            ),
            embedding_cache_dir=cache_dir or None,
            llm_fallback=env.get("PRAXIS_GATEWAY_LLM_FALLBACK", "").strip().lower(),
        )

    @property
    def semantic_enabled(self) -> bool:
        return self.semantic_backend in _SEMANTIC_VALUES

    @property
    def fallback_enabled(self) -> bool:
        return self.llm_fallback in _FALLBACK_VALUES
