import asyncio
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
import time_machine

from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.result import ToolResult
from app.tools.energy.pvpc_hourly.schemas import PvpcInput, PvpcOutput
from app.tools.energy.pvpc_hourly.series import ESIOS_URL
from app.tools.energy.pvpc_hourly.tool import pvpc_hourly

CTX = ToolContext(request_id="test")
FIXTURE = Path(__file__).parent / "fixtures" / "esios-pvpc-2026-11-13.json"
PAYLOAD = json.loads(FIXTURE.read_text(encoding="utf-8"))


def run(**kwargs: object) -> ToolResult[PvpcOutput]:
    return asyncio.run(pvpc_hourly(PvpcInput.model_validate(kwargs), CTX))


def mock_esios(payload: object | None = None) -> respx.Route:
    return respx.get(ESIOS_URL).mock(
        return_value=httpx.Response(200, json=PAYLOAD if payload is None else payload)
    )


def payload_for(day: str) -> object:
    payload = json.loads(json.dumps(PAYLOAD))
    for row in payload["PVPC"]:
        row["Dia"] = day
    return payload


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_golden_total_series() -> None:
    route = mock_esios()
    result = run(date="2026-11-13")

    assert len(result.data.hours) == 24
    assert result.data.hours[0].price_eur_kwh == Decimal("0.15911")
    assert result.data.hours[14].price_eur_kwh == Decimal("0.13051")
    assert result.data.min_price == Decimal("0.13051")
    assert result.data.min_hour == 14
    assert result.data.max_price == Decimal("0.40456")
    assert result.data.max_hour == 18
    assert result.data.avg_price == Decimal("0.22423")
    assert result.metadata_extra["source"] == "esios"
    assert result.metadata_extra["is_estimated"] is False
    assert result.warnings == []
    assert route.call_count == 1


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_energy_component_subtracts_teu() -> None:
    mock_esios()
    result = run(date="2026-11-13", component="energy")

    assert result.data.hours[0].price_eur_kwh == Decimal("0.15582")
    assert result.data.min_price == Decimal("0.09733")
    assert result.data.max_price == Decimal("0.30701")
    assert result.data.avg_price == Decimal("0.18086")


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_ceuta_uses_cym_series() -> None:
    payload = json.loads(json.dumps(PAYLOAD))
    payload["PVPC"][0]["CYM"] = "100,00"
    mock_esios(payload)

    peninsula = run(date="2026-11-13", zone="peninsula")
    ceuta = run(date="2026-11-13", zone="ceuta")

    assert peninsula.data.hours[0].price_eur_kwh == Decimal("0.15911")
    assert ceuta.data.hours[0].price_eur_kwh == Decimal("0.10000")
    assert ceuta.metadata_extra["timezone"] == "Europe/Madrid"


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_canaries_timezone() -> None:
    mock_esios()
    result = run(date="2026-11-13", zone="canarias")

    assert result.metadata_extra["timezone"] == "Atlantic/Canary"


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_optional_api_key_is_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    route = mock_esios()
    monkeypatch.setenv("PRAXIS_ESIOS_API_KEY", "test-token")

    run(date="2026-11-13")

    assert route.calls.last.request.headers["x-api-key"] == "test-token"


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_second_call_uses_cache() -> None:
    route = mock_esios()

    run(date="2026-11-13")
    run(date="2026-11-13", component="energy")

    assert route.call_count == 1


@respx.mock
@time_machine.travel("2026-11-13T20:30:00+01:00", tick=False)
def test_tomorrow_is_estimated() -> None:
    mock_esios(payload_for("14/11/2026"))
    result = run(date="2026-11-14")

    assert result.metadata_extra["is_estimated"] is True
    assert "provisional_prices" in result.warnings


@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_far_future_is_rejected_without_http() -> None:
    with pytest.raises(ToolError) as error:
        run(date="2026-11-16")

    assert error.value.code == ErrorCode.INVALID_PARAMS


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_missing_date_is_data_not_available() -> None:
    mock_esios({"message": "No values for specified archive"})

    with pytest.raises(ToolError) as error:
        run(date="2026-11-13")

    assert error.value.code == "data_not_available"


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_5xx_without_cache_is_unavailable() -> None:
    respx.get(ESIOS_URL).mock(return_value=httpx.Response(503))

    with pytest.raises(ToolError) as error:
        run(date="2026-11-13")

    assert error.value.code == ErrorCode.PROVIDER_UNAVAILABLE


@respx.mock
def test_expired_cache_falls_back_with_stale_warning() -> None:
    route = mock_esios()
    with time_machine.travel("2026-11-13T10:00:00Z", tick=False):
        first = run(date="2026-11-13")

    route.mock(return_value=httpx.Response(503))
    with time_machine.travel("2026-11-13T12:00:00Z", tick=False):
        stale = run(date="2026-11-13")

    assert "stale_data" in stale.warnings
    assert stale.data == first.data
    assert stale.metadata_extra["retrieved_at"] == first.metadata_extra["retrieved_at"]


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_malformed_row_is_provider_unavailable() -> None:
    payload = json.loads(json.dumps(PAYLOAD))
    payload["PVPC"][0]["Hora"] = "XX-YY"
    mock_esios(payload)

    with pytest.raises(ToolError) as error:
        run(date="2026-11-13")

    assert error.value.code == ErrorCode.PROVIDER_UNAVAILABLE


@pytest.mark.parametrize(
    "case",
    [
        "not_mapping",
        "bad_row",
        "missing_hour",
        "wrong_day",
        "bad_price",
        "missing_price",
    ],
)
@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_malformed_payload_variants(case: str) -> None:
    base: Any = json.loads(json.dumps(PAYLOAD))
    payload: Any = base
    if case == "not_mapping":
        payload = []
    elif case == "bad_row":
        payload = {"PVPC": ["bad"]}
    elif case == "missing_hour":
        row = dict(base["PVPC"][0])
        row.pop("Hora")
        payload = {"PVPC": [row]}
    elif case == "wrong_day":
        base["PVPC"][0]["Dia"] = "01/01/2020"
    elif case == "bad_price":
        base["PVPC"][0]["PCB"] = "abc"
    elif case == "missing_price":
        base["PVPC"][0]["PCB"] = None

    mock_esios(payload)
    with pytest.raises(ToolError) as error:
        run(date="2026-11-13")

    assert error.value.code == ErrorCode.PROVIDER_UNAVAILABLE
