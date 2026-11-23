from datetime import timedelta
from decimal import Decimal

from app.context import ToolContext
from app.money import quantize_money
from app.providers.accounting import AccountingSnapshotResult, get_accounting_connector
from app.providers.cache import TTLCache
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.finance.accounting_snapshot.schemas import (
    AccountingAccount,
    AccountingSnapshotInput,
    AccountingSnapshotOutput,
    LedgerEntry,
)

_CACHE = TTLCache[AccountingSnapshotResult]()
_CACHE_TTL = timedelta(minutes=5)
_SOURCE_URL = "https://api.holded.com/api/v2/ledger-entries"


@tool(
    name="finance.accounting_snapshot",
    version="0.1.0",
    title="Instantánea contable de Holded",
    permissions=["finance.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    open_world=True,
    mcp_description=(
        "Devuelve el plan de cuentas y los apuntes contables de Holded para un periodo, "
        "con totales de debe, haber y saldo neto."
    ),
)
async def accounting_snapshot(
    params: AccountingSnapshotInput,
    ctx: ToolContext,
) -> ToolResult[AccountingSnapshotOutput]:
    connector = get_accounting_connector(ctx)
    key = (
        f"{ctx.company_id or '-'}|{ctx.user_id or '-'}|{params.date_from}|{params.date_to}|"
        f"{params.account_number}|{params.include_entries}"
    )
    entry = _CACHE.get(key)
    if entry is None:
        result = await connector.snapshot(
            date_from=params.date_from,
            date_to=params.date_to,
            account_number=params.account_number,
            include_entries=params.include_entries,
        )
        entry = _CACHE.set(key, result, _CACHE_TTL)

    result = entry.value
    total_debit = sum((item.debit for item in result.entries), Decimal("0"))
    total_credit = sum((item.credit for item in result.entries), Decimal("0"))
    warnings: list[str] = []
    if not result.accounts:
        warnings.append("no_accounts")
    if params.include_entries and not result.entries:
        warnings.append("no_entries")
    if result.has_more:
        warnings.append("pagination_incomplete")

    data = AccountingSnapshotOutput(
        period_start=params.date_from,
        period_end=params.date_to,
        currency=result.currency,
        accounts=[
            AccountingAccount(
                number=item.number,
                name=item.name,
                group=item.group,
                debit=item.debit,
                credit=item.credit,
                balance=item.balance,
            )
            for item in result.accounts
        ],
        entries=[
            LedgerEntry(
                entry_id=item.entry_id,
                entry_number=item.entry_number,
                line=item.line,
                date=item.date,
                description=item.description,
                account=item.account,
                debit=item.debit,
                credit=item.credit,
            )
            for item in result.entries
        ],
        account_count=len(result.accounts),
        entry_count=len(result.entries),
        total_debit=quantize_money(total_debit),
        total_credit=quantize_money(total_credit),
        net_balance=quantize_money(total_debit - total_credit),
        has_more=result.has_more,
    )
    return tool_result(
        data,
        warnings=warnings,
        summary=(
            f"{data.account_count} cuentas y {data.entry_count} apuntes; "
            f"debe {data.total_debit} {data.currency}; haber {data.total_credit} {data.currency}."
        ),
        metadata_extra={
            "source": "holded",
            "source_type": "connector",
            "source_url": _SOURCE_URL,
            "connector": "holded",
            "environment": "sandbox",
            "retrieved_at": entry.retrieved_at,
            "valid_until": entry.valid_until,
            "result_type": "connector_data",
            "is_estimated": False,
            "currency": result.currency,
        },
    )
