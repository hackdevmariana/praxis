import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from channels.loader import load_intents
from channels.models import EntityRequirement, IntentDefinition, MatchMethod, RouteStatus
from channels.router import route


def test_all_intents_are_read_only() -> None:
    from app.main import app as core_app

    assert core_app is not None
    from app.registry import registry

    for intent in load_intents():
        spec = registry.get(intent.tool)
        assert spec.read_only is True
        assert spec.requires_confirmation is False


@pytest.mark.parametrize(
    ("message", "intent", "tool"),
    [
        ("¿qué día es hoy?", "datetime.today", "datetime.calc"),
        ("¿qué día de la semana es mañana?", "datetime.weekday", "datetime.calc"),
        ("¿cuánto es el IVA de 1500?", "finance.vat_add", "finance.vat"),
        ("súmale el 21% a 300", "finance.vat_add", "finance.vat"),
        ("valida este email juan@example.com", "validation.email_phone", "validate.email_phone"),
        ("convierte 5 km a millas", "units.convert", "units.convert"),
        ("dame una paleta de colores moderna", "design.palette", "design.palette"),
        ("dame un sistema de diseño para una landing", "design.system", "design.system"),
        ("busca subvenciones para digitalizacion", "grants.search", "grants.search_bdns"),
        ("audita la web https://example.com", "audit.web", "audit.web_basic"),
    ],
)
def test_golden_routes(message: str, intent: str, tool: str) -> None:
    decision = route(message)

    assert decision.status is RouteStatus.routed
    assert decision.intent == intent
    assert decision.tool == tool
    assert decision.execution_method is not None
    assert decision.match_method in {MatchMethod.regex, MatchMethod.fuzzy}


def test_out_of_scope_is_unrouted() -> None:
    assert route("dime un chiste").status is RouteStatus.unrouted


def test_missing_entity_asks_for_clarification() -> None:
    decision = route("¿cuánto es el IVA?")

    assert decision.status is RouteStatus.clarify
    assert decision.missing_entities == ("Indica el importe",)


def test_ambiguous_intents_ask_for_clarification() -> None:
    requirements: tuple[EntityRequirement, ...] = ()
    intents = (
        IntentDefinition("a.one", "Uno", "finance.vat", {}, requirements, ("consulta datos",), ()),
        IntentDefinition("a.two", "Dos", "finance.vat", {}, requirements, ("consulta datos",), ()),
    )

    assert route("consulta datos", intents).reason == "ambiguous"


@settings(max_examples=25, deadline=None)
@given(st.text(max_size=80))
def test_route_is_deterministic(message: str) -> None:
    assert route(message) == route(message)
