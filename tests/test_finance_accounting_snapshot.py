import asyncio
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import cast

import httpx
import pytest
import respx
from pydantic import ValidationError

from app.context import ToolContext
from app.errors import ToolError
from app.providers.accounting import (
    AccountingAccountData,
    AccountingSnapshotResult,
    LedgerEntryData,
    set_accounting_connector,
)
from app.providers.holded_adapters import HoldedAccountingConnector
from app.result import ToolResult
from app.tools.finance.accounting_snapshot.schemas import (
    AccountingSnapshotInput,
    AccountingSnapshotOutput,
)
from app.tools.finance.accounting_snapshot.tool import accounting_snapshot

CTX = ToolContext(
    request_id="test",
    company_id="company-1",
    scopes=frozenset({"finance.read"}),
)
FIXTURES = Path(__file__).parent / "fixtures"
ACCOUNTS = json.loads((FIXTURES / "holded-accounting-accounts.json").read_text("utf-8"))
PAGE_1 = json.loads((FIXTURES / "holded-ledger-page-1.json").read_text("utf-8"))
PAGE_2 = json.loads((FIXTURES / "holded-ledger-page-2.json").read_text("utf-8"))
ACCOUNTS_URL = "https://api.holded.com/api/v2/accounting-accounts"
ENTRIES_URL = "https://api.holded.com/api/v2/ledger-entries"


class FakeAccountingConnector:
    def __init__(self, result: AccountingSnapshotResult) -> None:
        self.result = result
        self.calls = 0

    async def snapshot(
        self,
        *,
        date_from: date,
        date_to: date,
        account_number: int | None,
        include_entries: bool,
    ) -> AccountingSnapshotResult:
        self.calls += 1
        return self.result


def sample_result() -> AccountingSnapshotResult:
    return AccountingSnapshotResult(
        currency="EUR",
        accounts=(
            AccountingAccountData(
                4300, "Clientes", "4", Decimal("1500"), Decimal("500"), Decimal("1000")
            ),
        ),
        entries=(
            LedgerEntryData(
                "entry-1",
                1,
                0,
                date(2026, 11, 2),
                "Factura 2026-001",
                4300,
                Decimal("1500"),
                Decimal("0"),
            ),
            LedgerEntryData(
                "entry-1",
                1,
                1,
                date(2026, 11, 2),
                "Factura 2026-001",
                7000,
                Decimal("0"),
                Decimal("1500"),
            ),
        ),
        cursor=None,
        has_more=False,
    )


def run(**overrides: object) -> ToolResult[AccountingSnapshotOutput]:
    payload: dict[str, object] = {
        "date_from": "2026-11-01",
        "date_to": "2026-11-30",
    }
    payload.update(overrides)
    return asyncio.run(accounting_snapshot(AccountingSnapshotInput.model_validate(payload), CTX))


def test_accounting_snapshot_without_connector_fails_closed() -> None:
    with pytest.raises(ToolError) as error:
        run()

    assert error.value.code == "connector_not_connected"


def test_accounting_snapshot_aggregates_and_formats() -> None:
    set_accounting_connector(FakeAccountingConnector(sample_result()))

    result = run()

    assert result.data.account_count == 1
    assert result.data.entry_count == 2
    assert result.data.total_debit == Decimal("1500.00")
    assert result.data.total_credit == Decimal("1500.00")
    assert result.data.net_balance == Decimal("0.00")
    assert result.data.currency == "EUR"
    assert result.warnings == []
    assert result.metadata_extra["source"] == "holded"
    assert result.metadata_extra["result_type"] == "connector_data"
    assert result.data.entries[0].description == "Factura 2026-001"


def test_accounting_snapshot_warns_on_missing_data() -> None:
    empty = AccountingSnapshotResult("EUR", (), (), None, False)
    set_accounting_connector(FakeAccountingConnector(empty))

    result = run()

    assert result.warnings == ["no_accounts", "no_entries"]


def test_accounting_snapshot_warns_on_pagination() -> None:
    partial = AccountingSnapshotResult(
        "EUR",
        sample_result().accounts,
        sample_result().entries,
        "next-page",
        True,
    )
    set_accounting_connector(FakeAccountingConnector(partial))

    result = run()

    assert "pagination_incomplete" in result.warnings


def test_accounting_snapshot_uses_cache() -> None:
    connector = FakeAccountingConnector(sample_result())
    set_accounting_connector(connector)

    run()
    run()

    assert connector.calls == 1


def test_accounting_snapshot_rejects_inverted_dates() -> None:
    with pytest.raises(ValidationError):
        AccountingSnapshotInput(
            date_from=date(2026, 11, 10),
            date_to=date(2026, 11, 1),
        )


@respx.mock
def test_holded_adapter_paginates_ledger_entries() -> None:
    respx.get(ACCOUNTS_URL).mock(return_value=httpx.Response(200, json=ACCOUNTS))
    route = respx.get(ENTRIES_URL).mock(
        side_effect=[
            httpx.Response(200, json=PAGE_1),
            httpx.Response(200, json=PAGE_2),
        ]
    )
    connector = HoldedAccountingConnector("key", max_pages=5)

    result = asyncio.run(
        connector.snapshot(
            date_from=date(2026, 11, 1),
            date_to=date(2026, 11, 30),
            account_number=4300,
            include_entries=True,
        )
    )

    assert route.call_count == 2
    first_call = cast("respx.models.Call", route.calls[0])
    second_call = route.calls.last
    assert first_call.request.headers["Authorization"] == "Bearer key"
    assert first_call.request.url.params["account"] == "4300"
    assert second_call.request.url.params["cursor"] == "next-page"
    assert result.currency == "EUR"
    assert len(result.accounts) == 3
    assert len(result.entries) == 5
    assert result.has_more is False
    assert sum((item.debit for item in result.entries), Decimal("0")) == Decimal("2000.00")
    assert sum((item.credit for item in result.entries), Decimal("0")) == Decimal("1700.00")


@respx.mock
def test_holded_adapter_skips_entries_when_not_requested() -> None:
    accounts_route = respx.get(ACCOUNTS_URL).mock(return_value=httpx.Response(200, json=ACCOUNTS))
    entries_route = respx.get(ENTRIES_URL)
    connector = HoldedAccountingConnector("key")

    result = asyncio.run(
        connector.snapshot(
            date_from=date(2026, 11, 1),
            date_to=date(2026, 11, 30),
            account_number=None,
            include_entries=False,
        )
    )

    assert accounts_route.call_count == 1
    assert entries_route.call_count == 0
    assert result.entries == ()
    assert result.has_more is False


@respx.mock
@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "connector_auth_expired"),
        (403, "permission_denied"),
        (429, "rate_limited"),
        (503, "provider_unavailable"),
    ],
)
def test_holded_adapter_maps_errors(status: int, code: str) -> None:
    respx.get(ACCOUNTS_URL).mock(return_value=httpx.Response(status, json={"summary": "error"}))
    connector = HoldedAccountingConnector("key")

    with pytest.raises(ToolError) as error:
        asyncio.run(
            connector.snapshot(
                date_from=date(2026, 11, 1),
                date_to=date(2026, 11, 30),
                account_number=None,
                include_entries=False,
            )
        )

    assert error.value.code == code
