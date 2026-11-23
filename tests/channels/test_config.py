from channels.config import RoutingSettings


def test_from_env_defaults_are_opt_in() -> None:
    settings = RoutingSettings.from_env({})

    assert settings.semantic_enabled is False
    assert settings.fallback_enabled is False
    assert settings.embedding_model == "intfloat/multilingual-e5-small"
    assert settings.semantic_threshold == 0.78
    assert settings.semantic_tie_margin == 0.02
    assert settings.embedding_cache_dir is None


def test_from_env_enables_backends() -> None:
    settings = RoutingSettings.from_env(
        {
            "PRAXIS_ROUTING_SEMANTIC": "fastembed",
            "PRAXIS_GATEWAY_LLM_FALLBACK": "delegated",
            "PRAXIS_ROUTING_SEMANTIC_THRESHOLD": "0.91",
            "PRAXIS_ROUTING_SEMANTIC_TIE_MARGIN": "0.05",
            "PRAXIS_ROUTING_EMBEDDING_CACHE_DIR": "/tmp/praxis-embeddings",
        }
    )

    assert settings.semantic_enabled is True
    assert settings.fallback_enabled is True
    assert settings.semantic_threshold == 0.91
    assert settings.semantic_tie_margin == 0.05
    assert settings.embedding_cache_dir == "/tmp/praxis-embeddings"


def test_from_env_ignores_invalid_numbers() -> None:
    settings = RoutingSettings.from_env(
        {
            "PRAXIS_ROUTING_SEMANTIC_THRESHOLD": "no-valido",
            "PRAXIS_ROUTING_SEMANTIC_TIE_MARGIN": "9",
        }
    )

    assert settings.semantic_threshold == 0.78
    assert settings.semantic_tie_margin == 0.02
