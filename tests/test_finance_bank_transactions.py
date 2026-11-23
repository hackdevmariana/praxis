import asyncio
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import ValidationError

from app.context import ToolContext
from app.errors import ToolError
from app.providers.banking import (
    BankTransactionData,
    BankTransactionsResult,
    set_bank_connector,
)
from app.providers.gocardless_adapters import GoCardlessBankConnector
from app.result import ToolResult
from app.tools.finance.bank_transactions.schemas import (
    BankTransactionsInput,
    BankTransactionsOutput,
)
from app.tools.finance.bank_transactions.tool import bank_transactions

CTX = ToolContext(
    request_id="test",
    company_id="company-1",
    scopes=frozenset({"finance.read"}),
)
FIXTURE = Path(__file__).parent / "fixtures" / "gocardless-transactions.json"
PAYLOAD = json.loads(FIXTURE.read_text(encoding="utf-8"))
TRANSACTIONS_URL = "https://bankaccountdata.gocardless.com/api/v2/accounts/account-1/transactions/"


class FakeBankConnector:
    def __init__(self, result: BankTransactionsResult) -> None:
        self.result = result
        self.calls = 0

    async def list_transactions(
        self,
        *,
        account_id: str,
        date_from: date | None,
        date_to: date | None,
    ) -> BankTransactionsResult:
        self.calls += 1
        return self.result


def sample_result() -> BankTransactionsResult:
    return BankTransactionsResult(
        account_id="account-1",
        currency="EUR",
        transactions=(
            BankTransactionData(
                "tx-1",
                date(2026, 11, 2),
                date(2026, 11, 2),
                Decimal("2500.00"),
                "EUR",
                "NOMINA",
                "EMPRESA",
                "PMNT",
            ),
            BankTransactionData(
                "tx-2",
                date(2026, 11, 5),
                None,
                Decimal("-1200.50"),
                "EUR",
                "ALQUILER",
                "ARENDADORA",
                None,
            ),
        ),
        last_updated=date(2026, 11, 20),
    )


def run(**overrides: object) -> ToolResult[BankTransactionsOutput]:
    payload: dict[str, object] = {"account_id": "account-1"}
    payload.update(overrides)
    return asyncio.run(bank_transactions(BankTransactionsInput.model_validate(payload), CTX))


def test_bank_transactions_without_connector_fails_closed() -> None:
    with pytest.raises(ToolError) as error:
        run()

    assert error.value.code == "connector_not_connected"


def test_bank_transactions_aggregates_and_formats() -> None:
    set_bank_connector(FakeBankConnector(sample_result()))

    result = run()

    assert result.data.transaction_count == 2
    assert result.data.inflow_total == Decimal("2500.00")
    assert result.data.outflow_total == Decimal("1200.50")
    assert result.data.net_total == Decimal("1299.50")
    assert result.warnings == []
    assert result.metadata_extra["source"] == "gocardless"
    assert result.metadata_extra["source_type"] == "connector"
    assert result.data.transactions[1].counterparty == "ARENDADORA"


def test_bank_transactions_applies_limit() -> None:
    set_bank_connector(FakeBankConnector(sample_result()))

    result = run(limit=1)

    assert result.data.transaction_count == 1
    assert "result_limit_applied" in result.warnings


def test_bank_transactions_empty_result_warns() -> None:
    empty = BankTransactionsResult("account-1", "EUR", (), None)
    set_bank_connector(FakeBankConnector(empty))

    result = run()

    assert result.data.transaction_count == 0
    assert "no_movements" in result.warnings


def test_bank_transactions_uses_cache_per_company() -> None:
    connector = FakeBankConnector(sample_result())
    set_bank_connector(connector)

    run()
    run()
    other_ctx = ToolContext(request_id="other", company_id="company-2")
    asyncio.run(
        bank_transactions(
            BankTransactionsInput(account_id="account-1"),
            other_ctx,
        )
    )

    assert connector.calls == 2


def test_bank_transactions_rejects_inverted_dates() -> None:
    with pytest.raises(ValidationError):
        BankTransactionsInput(
            account_id="account-1",
            date_from=date(2026, 11, 10),
            date_to=date(2026, 11, 1),
        )


@respx.mock
def test_gocardless_adapter_parses_booked_transactions() -> None:
    route = respx.get(TRANSACTIONS_URL).mock(return_value=httpx.Response(200, json=PAYLOAD))
    connector = GoCardlessBankConnector("token")

    result = asyncio.run(
        connector.list_transactions(
            account_id="account-1",
            date_from=date(2026, 11, 1),
            date_to=date(2026, 11, 30),
        )
    )

    assert route.call_count == 1
    assert route.calls.last.request.headers["Authorization"] == "Bearer token"
    assert route.calls.last.request.url.params["date_from"] == "2026-11-01"
    assert len(result.transactions) == 4
    assert result.currency == "EUR"
    assert result.last_updated == date(2026, 11, 20)
    assert sum((item.amount for item in result.transactions), Decimal("0")) == Decimal("1554.30")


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
def test_gocardless_adapter_maps_errors(status: int, code: str) -> None:
    respx.get(TRANSACTIONS_URL).mock(return_value=httpx.Response(status, json={"summary": "error"}))
    connector = GoCardlessBankConnector("token")

    with pytest.raises(ToolError) as error:
        asyncio.run(
            connector.list_transactions(
                account_id="account-1",
                date_from=None,
                date_to=None,
            )
        )

    assert error.value.code == code
