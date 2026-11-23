from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from app.context import ToolContext
from app.errors import ErrorCode, ToolError


@dataclass(frozen=True, slots=True)
class BankTransactionData:
    transaction_id: str
    booking_date: date
    value_date: date | None
    amount: Decimal
    currency: str
    description: str
    counterparty: str | None
    bank_code: str | None


@dataclass(frozen=True, slots=True)
class BankTransactionsResult:
    account_id: str
    currency: str
    transactions: tuple[BankTransactionData, ...]
    last_updated: date | None


class BankConnector(Protocol):
    async def list_transactions(
        self,
        *,
        account_id: str,
        date_from: date | None,
        date_to: date | None,
    ) -> BankTransactionsResult: ...


class UnconfiguredBankConnector:
    async def list_transactions(
        self,
        *,
        account_id: str,
        date_from: date | None,
        date_to: date | None,
    ) -> BankTransactionsResult:
        raise ToolError(
            ErrorCode.CONNECTOR_NOT_CONNECTED,
            "GoCardless no está conectado.",
        )


_connector: BankConnector = UnconfiguredBankConnector()


def get_bank_connector(ctx: ToolContext) -> BankConnector:
    return _connector


def set_bank_connector(connector: BankConnector | None) -> None:
    global _connector
    _connector = connector or UnconfiguredBankConnector()
