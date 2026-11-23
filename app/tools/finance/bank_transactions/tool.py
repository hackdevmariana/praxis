from datetime import timedelta
from decimal import Decimal

from app.context import ToolContext
from app.money import quantize_money
from app.providers.banking import BankTransactionsResult, get_bank_connector
from app.providers.cache import TTLCache
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.finance.bank_transactions.schemas import (
    BankTransaction,
    BankTransactionsInput,
    BankTransactionsOutput,
)

_CACHE = TTLCache[BankTransactionsResult]()
_CACHE_TTL = timedelta(minutes=5)
_SOURCE_URL = "https://bankaccountdata.gocardless.com/api/v2/accounts/{account}/transactions/"


@tool(
    name="finance.bank_transactions",
    version="0.1.0",
    title="Movimientos bancarios de GoCardless",
    permissions=["finance.read"],
    data_classification="sensitive",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    open_world=True,
    mcp_description=(
        "Devuelve movimientos contabilizados de una cuenta bancaria conectada mediante "
        "GoCardless Bank Account Data y agrega entradas, salidas y saldo neto del periodo."
    ),
)
async def bank_transactions(
    params: BankTransactionsInput,
    ctx: ToolContext,
) -> ToolResult[BankTransactionsOutput]:
    connector = get_bank_connector(ctx)
    key = (
        f"{ctx.company_id or '-'}|{ctx.user_id or '-'}|{params.account_id}|"
        f"{params.date_from}|{params.date_to}"
    )
    entry = _CACHE.get(key)
    if entry is None:
        result = await connector.list_transactions(
            account_id=params.account_id,
            date_from=params.date_from,
            date_to=params.date_to,
        )
        entry = _CACHE.set(key, result, _CACHE_TTL)

    result = entry.value
    items = result.transactions[: params.limit]
    inflows = [item for item in items if item.amount >= 0]
    outflows = [item for item in items if item.amount < 0]
    inflow_total = sum((item.amount for item in inflows), Decimal("0"))
    outflow_total = sum((-item.amount for item in outflows), Decimal("0"))

    warnings: list[str] = []
    if not items:
        warnings.append("no_movements")
    if len(result.transactions) > len(items):
        warnings.append("result_limit_applied")

    data = BankTransactionsOutput(
        account_id=result.account_id,
        currency=result.currency,
        transactions=[
            BankTransaction(
                transaction_id=item.transaction_id,
                booking_date=item.booking_date,
                value_date=item.value_date,
                amount=item.amount,
                currency=item.currency,
                description=item.description,
                counterparty=item.counterparty,
                bank_code=item.bank_code,
            )
            for item in items
        ],
        transaction_count=len(items),
        inflow_count=len(inflows),
        outflow_count=len(outflows),
        inflow_total=quantize_money(inflow_total),
        outflow_total=quantize_money(outflow_total),
        net_total=quantize_money(inflow_total - outflow_total),
        last_updated=result.last_updated,
    )
    return tool_result(
        data,
        warnings=warnings,
        summary=(
            f"{data.transaction_count} movimientos; entradas {data.inflow_total} "
            f"{data.currency}; salidas {data.outflow_total} {data.currency}."
        ),
        metadata_extra={
            "source": "gocardless",
            "source_type": "connector",
            "source_url": _SOURCE_URL.format(account=params.account_id),
            "connector": "gocardless",
            "environment": "sandbox",
            "retrieved_at": entry.retrieved_at,
            "valid_until": entry.valid_until,
            "result_type": "connector_data",
            "is_estimated": False,
            "currency": result.currency,
        },
    )
