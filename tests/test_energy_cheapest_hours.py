import asyncio
import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx
import time_machine

from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.result import ToolResult
from app.tools.energy.cheapest_hours.schemas import CheapestHoursInput, CheapestHoursOutput
from app.tools.energy.cheapest_hours.tool import cheapest_hours
from app.tools.energy.pvpc_hourly.series import ESIOS_URL

CTX = ToolContext(request_id="test")
FIXTURE = Path(__file__).parent / "fixtures" / "esios-pvpc-2026-11-13.json"
PAYLOAD = json.loads(FIXTURE.read_text(encoding="utf-8"))


def run(**kwargs: object) -> ToolResult[CheapestHoursOutput]:
    return asyncio.run(cheapest_hours(CheapestHoursInput.model_validate(kwargs), CTX))


def mock_esios(day: str = "13/11/2026") -> respx.Route:
    payload = json.loads(json.dumps(PAYLOAD))
    for row in payload["PVPC"]:
        row["Dia"] = day
    return respx.get(ESIOS_URL).mock(return_value=httpx.Response(200, json=payload))


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_golden_contiguous_four_hours() -> None:
    route = mock_esios()
    result = run(date="2026-11-13", hours_needed=4, consumption_kwh="10")

    assert result.data.start_hour == 2
    assert result.data.end_hour == 6
    assert [item.hour for item in result.data.selected_hours] == [2, 3, 4, 5]
    assert result.data.avg_price == Decimal("0.13701")
    assert result.data.max_price == Decimal("0.14677")
    assert result.data.estimated_cost == Decimal("1.37")
    assert route.call_count == 1


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_golden_contiguous_six_hours() -> None:
    mock_esios()
    result = run(date="2026-11-13", hours_needed=6)

    assert result.data.start_hour == 0
    assert result.data.end_hour == 6
    assert result.data.avg_price == Decimal("0.14296")
    assert result.data.max_price == Decimal("0.15911")
    assert result.data.estimated_cost is None


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_golden_individual_six_hours() -> None:
    mock_esios()
    result = run(date="2026-11-13", hours_needed=6, contiguous=False)

    assert [item.hour for item in result.data.selected_hours] == [1, 2, 3, 4, 5, 14]
    assert result.data.avg_price == Decimal("0.13819")
    assert result.data.max_price == Decimal("0.15062")


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_full_day_average() -> None:
    mock_esios()
    result = run(date="2026-11-13", hours_needed=24)

    assert result.data.avg_price == Decimal("0.22423")


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_component_is_forwarded_to_pvpc_series() -> None:
    mock_esios()
    result = run(date="2026-11-13", hours_needed=4, component="energy")

    assert result.data.start_hour == 11
    assert result.data.avg_price == Decimal("0.10017")


@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_hours_out_of_range() -> None:
    with pytest.raises(ValueError):
        run(date="2026-11-13", hours_needed=25)


@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_unknown_zone_is_invalid_params() -> None:
    with pytest.raises(ToolError) as error:
        run(date="2026-11-13", hours_needed=4, zone="mars")

    assert error.value.code == ErrorCode.INVALID_PARAMS


@respx.mock
@time_machine.travel("2026-11-13T20:30:00+01:00", tick=False)
def test_provisional_warning_is_inherited() -> None:
    mock_esios("14/11/2026")
    result = run(date="2026-11-14", hours_needed=4)

    assert "provisional_prices" in result.warnings
    assert result.metadata_extra["is_estimated"] is True


@respx.mock
@time_machine.travel("2026-11-13T12:00:00Z", tick=False)
def test_provider_error_is_propagated() -> None:
    respx.get(ESIOS_URL).mock(return_value=httpx.Response(503))

    with pytest.raises(ToolError) as error:
        run(date="2026-11-13", hours_needed=4)

    assert error.value.code == ErrorCode.PROVIDER_UNAVAILABLE
