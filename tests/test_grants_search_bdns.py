import asyncio
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import respx
import time_machine
from httpx import Response

from app.errors import ToolError
from app.tools.grants.search_bdns.schemas import GrantSort, SearchBdnsInput
from app.tools.grants.search_bdns.series import BDNS_URL, clear_cache, search_bdns

_FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "bdns-convocatorias.json").read_text(encoding="utf-8")
)


def _run(params: SearchBdnsInput):
    return asyncio.run(search_bdns(params))


@time_machine.travel("2026-06-01T12:00:00+02:00", tick=False)
def test_search_bdns_golden() -> None:
    clear_cache()
    with respx.mock(assert_all_called=True) as router:
        router.get(BDNS_URL).mock(return_value=Response(200, json=_FIXTURE))
        grants, total, _retrieved_at, warnings = _run(
            SearchBdnsInput(query="digitalizacion", page=1, page_size=20)
        )

    assert total == 3
    assert len(grants) == 3
    assert grants[0].grant_id == "123456"
    assert grants[0].status == "open"
    assert grants[2].status == "open"
    assert "no_deadline" in warnings


@time_machine.travel("2026-06-01T12:00:00+02:00", tick=False)
def test_search_bdns_local_filters() -> None:
    clear_cache()
    with respx.mock(assert_all_called=True) as router:
        router.get(BDNS_URL).mock(return_value=Response(200, json=_FIXTURE))
        grants, _total, _retrieved_at, warnings = _run(
            SearchBdnsInput(cnae="5610", province="Madrid", min_amount=Decimal("500"))
        )

    assert [g.grant_id for g in grants] == ["123456"]
    assert "items_missing_fields" in warnings


@time_machine.travel("2026-06-01T12:00:00+02:00", tick=False)
def test_search_bdns_amount_desc_sort() -> None:
    clear_cache()
    with respx.mock(assert_all_called=True) as router:
        router.get(BDNS_URL).mock(return_value=Response(200, json=_FIXTURE))
        grants, _total, _retrieved_at, _warnings = _run(SearchBdnsInput(sort=GrantSort.amount_desc))

    assert [g.grant_id for g in grants[:2]] == ["123457", "123456"]


@time_machine.travel("2026-06-01T12:00:00+02:00", tick=False)
def test_search_bdns_partial_results() -> None:
    clear_cache()
    page = {
        "content": [_FIXTURE["content"][0]],
        "totalElements": 200,
        "totalPages": 10,
        "number": 0,
        "size": 20,
        "last": False,
    }
    with respx.mock(assert_all_called=True) as router:
        route = router.get(BDNS_URL).mock(return_value=Response(200, json=page))
        _grants, _total, _retrieved_at, warnings = _run(SearchBdnsInput(cnae="5610"))

    assert route.call_count == 3
    assert "partial_results" in warnings


@time_machine.travel("2026-06-01T12:00:00+02:00", tick=False)
def test_search_bdns_empty() -> None:
    clear_cache()
    empty: dict[str, Any] = {**_FIXTURE, "content": [], "totalElements": 0}
    with respx.mock(assert_all_called=True) as router:
        router.get(BDNS_URL).mock(return_value=Response(200, json=empty))
        grants, total, _retrieved_at, warnings = _run(SearchBdnsInput(query="nada"))

    assert grants == []
    assert total == 0
    assert warnings == []


def test_search_bdns_invalid_amount_range() -> None:
    clear_cache()
    with pytest.raises(ToolError) as exc:
        _run(SearchBdnsInput(min_amount=Decimal("100"), max_amount=Decimal("10")))
    assert str(exc.value.code) == "invalid_params"


@time_machine.travel("2026-06-01T12:00:00+02:00", tick=False)
def test_search_bdns_provider_5xx() -> None:
    clear_cache()
    with respx.mock(assert_all_called=True) as router:
        router.get(BDNS_URL).mock(return_value=Response(503))
        with pytest.raises(ToolError) as exc:
            _run(SearchBdnsInput(query="ayudas"))
    assert str(exc.value.code) == "provider_unavailable"


@time_machine.travel("2026-06-01T12:00:00+02:00", tick=False)
def test_search_bdns_rate_limited() -> None:
    clear_cache()
    with respx.mock(assert_all_called=True) as router:
        router.get(BDNS_URL).mock(return_value=Response(429))
        with pytest.raises(ToolError) as exc:
            _run(SearchBdnsInput(query="ayudas"))
    assert str(exc.value.code) == "rate_limited"


def test_search_bdns_schema_rejects_cnae() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        SearchBdnsInput(cnae="56A")


def test_search_bdns_schema_rejects_page_size() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        SearchBdnsInput(page_size=51)


@time_machine.travel("2026-06-01T12:00:00+02:00", tick=False)
def test_grants_tool_smoke() -> None:
    from app.context import ToolContext
    from app.tools.grants.search_bdns.tool import grants_search_bdns

    clear_cache()
    ctx = ToolContext(
        company_id=None, user_id="u1", scopes=frozenset({"grants.read"}), request_id="r1"
    )
    with respx.mock(assert_all_called=True) as router:
        router.get(BDNS_URL).mock(return_value=Response(200, json=_FIXTURE))
        result = asyncio.run(grants_search_bdns(SearchBdnsInput(query="digitalizacion"), ctx))
    assert result.data.total == 3
    assert len(result.warnings) >= 0
    assert result.metadata_extra["source"] == "bdns"
