from datetime import date
from decimal import Decimal

from app.context import ToolContext
from app.money import quantize_money
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.finance.invoice_aging.schemas import (
    AgingBucket,
    InvoiceAgingInput,
    InvoiceAgingOutput,
)

BUCKET_LABELS = ("current", "1-30", "31-60", "61-90", "90+")


def _bucket_label(due_date: date, reference_date: date) -> str:
    days_overdue = (reference_date - due_date).days
    if days_overdue <= 0:
        return "current"
    if days_overdue <= 30:
        return "1-30"
    if days_overdue <= 60:
        return "31-60"
    if days_overdue <= 90:
        return "61-90"
    return "90+"


@tool(
    name="finance.invoice_aging",
    version="0.1.0",
    title="Antigüedad de facturas pendientes",
    permissions=["finance.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Clasifica facturas aportadas por antigüedad de vencimiento, calcula importes "
        "pendientes y vencidos y estima el DSO con los datos aportados."
    ),
)
async def invoice_aging(
    params: InvoiceAgingInput, ctx: ToolContext
) -> ToolResult[InvoiceAgingOutput]:
    bucket_counts = {label: 0 for label in BUCKET_LABELS}
    bucket_totals = {label: Decimal("0") for label in BUCKET_LABELS}
    paid_count = 0
    paid_total = Decimal("0")
    outstanding_count = 0
    outstanding_total = Decimal("0")
    overdue_count = 0
    overdue_total = Decimal("0")
    total_invoiced = Decimal("0")

    for invoice in params.invoices:
        amount = quantize_money(invoice.amount)
        total_invoiced = quantize_money(total_invoiced + amount)
        is_paid = invoice.paid_date is not None and invoice.paid_date <= params.reference_date
        if is_paid:
            paid_count += 1
            paid_total = quantize_money(paid_total + amount)
            continue

        outstanding_count += 1
        outstanding_total = quantize_money(outstanding_total + amount)
        if invoice.due_date < params.reference_date:
            overdue_count += 1
            overdue_total = quantize_money(overdue_total + amount)
        label = _bucket_label(invoice.due_date, params.reference_date)
        bucket_counts[label] += 1
        bucket_totals[label] = quantize_money(bucket_totals[label] + amount)

    overdue_pct = (
        None if outstanding_total == 0 else quantize_money(overdue_total / outstanding_total * 100)
    )
    dso_estimate = (
        None
        if total_invoiced == 0
        else quantize_money(outstanding_total / total_invoiced * params.period_days)
    )

    warnings: list[str] = []
    if outstanding_count == 0:
        warnings.append("no_outstanding_invoices")
    if total_invoiced == 0:
        warnings.append("undefined_ratio")

    return tool_result(
        InvoiceAgingOutput(
            buckets=[
                AgingBucket(label=label, count=bucket_counts[label], total=bucket_totals[label])
                for label in BUCKET_LABELS
            ],
            outstanding_count=outstanding_count,
            outstanding_total=outstanding_total,
            overdue_count=overdue_count,
            overdue_total=overdue_total,
            overdue_pct=overdue_pct,
            paid_count=paid_count,
            paid_total=paid_total,
            total_invoiced=total_invoiced,
            dso_estimate=dso_estimate,
            reference_date=params.reference_date,
            currency=params.currency,
        ),
        warnings=warnings,
        metadata_extra={
            "source": "user_input",
            "source_type": "user_input",
            "result_type": "analysis",
            "is_estimated": True,
            "confidence": 0.8,
            "currency": params.currency,
            "legal_disclaimer_required": True,
        },
    )
