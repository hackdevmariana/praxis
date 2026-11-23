from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from app.context import ToolContext
from app.errors import ErrorCode, ToolError


@dataclass(frozen=True, slots=True)
class AccountingAccountData:
    number: int
    name: str
    group: str | None
    debit: Decimal
    credit: Decimal
    balance: Decimal


@dataclass(frozen=True, slots=True)
class LedgerEntryData:
    entry_id: str
    entry_number: int
    line: int
    date: date
    description: str
    account: int
    debit: Decimal
    credit: Decimal


@dataclass(frozen=True, slots=True)
class AccountingSnapshotResult:
    currency: str
    accounts: tuple[AccountingAccountData, ...]
    entries: tuple[LedgerEntryData, ...]
    cursor: str | None
    has_more: bool


class AccountingConnector(Protocol):
    async def snapshot(
        self,
        *,
        date_from: date,
        date_to: date,
        account_number: int | None,
        include_entries: bool,
    ) -> AccountingSnapshotResult: ...


class UnconfiguredAccountingConnector:
    async def snapshot(
        self,
        *,
        date_from: date,
        date_to: date,
        account_number: int | None,
        include_entries: bool,
    ) -> AccountingSnapshotResult:
        raise ToolError(
            ErrorCode.CONNECTOR_NOT_CONNECTED,
            "Holded no está conectado.",
        )


_connector: AccountingConnector = UnconfiguredAccountingConnector()


def get_accounting_connector(ctx: ToolContext) -> AccountingConnector:
    return _connector


def set_accounting_connector(connector: AccountingConnector | None) -> None:
    global _connector
    _connector = connector or UnconfiguredAccountingConnector()
