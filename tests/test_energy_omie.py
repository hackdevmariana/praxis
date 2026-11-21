import asyncio
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx
import time_machine

from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.result import ToolResult
from app.tools.energy.omie.schemas import OmieInput, OmieOutput
from app.tools.energy.omie.series import OMIE_URL
from app.tools.energy.omie.tool import omie_prices

CTX = ToolContext(request_id="test")
FIXTURE = Path(__file__).parent / "fixtures" / "marginalpdbc_20261113.1"
PAYLOAD = FIXTURE.read_text(encoding="latin-1")


def run(**kwargs: object) -> ToolResult[OmieOutput]:
    return asyncio.run(omie_prices(OmieInput.model_validate(kwargs), CTX))


def mock_omie(payload: str = PAYLOAD) -> respx.Route:
    return respx.get(OMIE_URL).mock(return_value=httpx.Response(200, text=payload))


def payload_for(day: date, periods: int) -> str:
    header = f"{day.year};{day.month:02d};{day.day:02d};"
    lines = ["MARGINALPDBC;"]
    lines.extend(header + f"{index};174.88;174.88;" for index in range(1, periods + 1))
    lines.append("*")
    return "\n".join(lines) + "\n"


@respx.mock
@time_machine.travel("2026-11-13T14:00:00Z", tick=False)
def test_golden_daily_prices() -> None:
    route = mock_omie()
    result = run(date="2026-11-13")

    assert result.data.period_count == 96
    assert result.data.periods[0].period == 1
    assert result.data.periods[0].start_time == "00:00"
    assert result.data.periods[0].price_eur_kwh == Decimal("0.17488")
    assert result.data.periods[3].start_time == "00:45"
    assert result.data.periods[-1].start_time == "23:45"
    assert result.data.min_price == Decimal("0.11933")
    assert result.data.min_period == 48
    assert result.data.max_price == Decimal("0.30000")
    assert result.data.max_period == 76
    assert result.data.avg_price == Decimal("0.18604")
    assert result.metadata_extra["source"] == "omie"
    assert result.metadata_extra["unit"] == "EUR/kWh"
    assert route.call_count == 1


@respx.mock
@time_machine.travel("2026-11-13T14:00:00Z", tick=False)
def test_portugal_uses_pt_column() -> None:
    payload = PAYLOAD.replace("2026;11;13;1;174.88;174.88;", "2026;11;13;1;100.00;174.88;")
    mock_omie(payload)

    spain = run(date="2026-11-13", zone="es")
    portugal = run(date="2026-11-13", zone="pt")

    assert spain.data.periods[0].price_eur_kwh == Decimal("0.17488")
    assert portugal.data.periods[0].price_eur_kwh == Decimal("0.10000")


@respx.mock
@time_machine.travel("2026-03-29T14:00:00Z", tick=False)
def test_spring_dst_has_92_periods() -> None:
    mock_omie(payload_for(date(2026, 3, 29), 92))
    result = run(date="2026-03-29")

    assert result.data.period_count == 92
    assert result.data.periods[-1].period == 92
    assert result.data.periods[-1].start_time == "22:45"


@respx.mock
@time_machine.travel("2026-10-25T14:00:00Z", tick=False)
def test_fall_dst_has_100_periods() -> None:
    mock_omie(payload_for(date(2026, 10, 25), 100))
    result = run(date="2026-10-25")

    assert result.data.period_count == 100
    assert result.data.periods[-1].start_time == "24:45"


@respx.mock
@time_machine.travel("2026-11-13T14:00:00Z", tick=False)
def test_second_call_uses_cache() -> None:
    route = mock_omie()

    run(date="2026-11-13")
    run(date="2026-11-13")

    assert route.call_count == 1


@respx.mock
@time_machine.travel("2026-11-13T14:00:00Z", tick=False)
def test_tomorrow_is_estimated() -> None:
    mock_omie(payload_for(date(2026, 11, 14), 96))
    result = run(date="2026-11-14")

    assert result.metadata_extra["is_estimated"] is True
    assert "provisional_prices" in result.warnings


@time_machine.travel("2026-11-13T14:00:00Z", tick=False)
def test_far_future_is_rejected_without_http() -> None:
    with pytest.raises(ToolError) as error:
        run(date="2026-11-16")

    assert error.value.code == ErrorCode.INVALID_PARAMS


@respx.mock
@time_machine.travel("2026-11-13T14:00:00Z", tick=False)
def test_missing_file_is_data_not_available() -> None:
    respx.get(OMIE_URL).mock(return_value=httpx.Response(404))

    with pytest.raises(ToolError) as error:
        run(date="2026-11-13")

    assert error.value.code == "data_not_available"


@respx.mock
@time_machine.travel("2026-11-13T14:00:00Z", tick=False)
def test_5xx_without_cache_is_unavailable() -> None:
    respx.get(OMIE_URL).mock(return_value=httpx.Response(503))

    with pytest.raises(ToolError) as error:
        run(date="2026-11-13")

    assert error.value.code == ErrorCode.PROVIDER_UNAVAILABLE


@respx.mock
@time_machine.travel("2026-11-13T14:00:00Z", tick=False)
def test_html_response_is_provider_unavailable() -> None:
    mock_omie("<html>error</html>")

    with pytest.raises(ToolError) as error:
        run(date="2026-11-13")

    assert error.value.code == ErrorCode.PROVIDER_UNAVAILABLE


@respx.mock
def test_expired_cache_falls_back_with_stale_warning() -> None:
    route = mock_omie()
    with time_machine.travel("2026-11-13T12:00:00Z", tick=False):
        first = run(date="2026-11-13")

    route.mock(return_value=httpx.Response(503))
    with time_machine.travel("2026-11-13T14:00:00Z", tick=False):
        stale = run(date="2026-11-13")

    assert "stale_data" in stale.warnings
    assert stale.data == first.data
    assert stale.metadata_extra["retrieved_at"] == first.metadata_extra["retrieved_at"]


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ("MARGINALPDBC;\n*", "data_not_available"),
        ("MARGINALPDBC;\n2026;11;13;1;174.88\n*", ErrorCode.PROVIDER_UNAVAILABLE),
        (
            "MARGINALPDBC;\n2026;11;XX;1;174.88;174.88;\n*",
            ErrorCode.PROVIDER_UNAVAILABLE,
        ),
        (
            "MARGINALPDBC;\n2026;11;12;1;174.88;174.88;\n*",
            ErrorCode.PROVIDER_UNAVAILABLE,
        ),
        (
            "MARGINALPDBC;\n2026;11;13;1;abc;abc;\n*",
            ErrorCode.PROVIDER_UNAVAILABLE,
        ),
    ],
)
@respx.mock
@time_machine.travel("2026-11-13T14:00:00Z", tick=False)
def test_malformed_file_variants(payload: str, expected: str) -> None:
    mock_omie(payload)

    with pytest.raises(ToolError) as error:
        run(date="2026-11-13")

    assert error.value.code == expected
