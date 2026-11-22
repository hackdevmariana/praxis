import asyncio
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.context import ToolContext
from app.result import ToolResult
from app.tools.finance.invoice_aging.schemas import InvoiceAgingInput, InvoiceAgingOutput
from app.tools.finance.invoice_aging.tool import invoice_aging

CTX = ToolContext(request_id="test")

BASE = {
    "reference_date": "2026-11-13",
    "invoices": [
        {
            "invoice_id": "A",
            "amount": "1000",
            "issue_date": "2026-11-01",
            "due_date": "2026-11-20",
        },
        {
            "invoice_id": "B",
            "amount": "2000",
            "issue_date": "2026-09-15",
            "due_date": "2026-10-15",
        },
        {
            "invoice_id": "C",
            "amount": "3000",
            "issue_date": "2026-07-15",
            "due_date": "2026-09-01",
        },
        {
            "invoice_id": "D",
            "amount": "400",
            "issue_date": "2026-07-01",
            "due_date": "2026-08-01",
            "paid_date": "2026-09-01",
        },
        {
            "invoice_id": "E",
            "amount": "500",
            "issue_date": "2026-05-01",
            "due_date": "2026-07-01",
        },
    ],
}


def run_result(**kwargs: object) -> ToolResult[InvoiceAgingOutput]:
    return asyncio.run(invoice_aging(InvoiceAgingInput.model_validate(kwargs), CTX))


def run(**kwargs: object) -> InvoiceAgingOutput:
    return run_result(**kwargs).data


def test_golden_case() -> None:
    result = run_result(**BASE)
    output = result.data

    assert result.warnings == []
    assert [(bucket.label, bucket.count, bucket.total) for bucket in output.buckets] == [
        ("current", 1, Decimal("1000.00")),
        ("1-30", 1, Decimal("2000.00")),
        ("31-60", 0, Decimal("0.00")),
        ("61-90", 1, Decimal("3000.00")),
        ("90+", 1, Decimal("500.00")),
    ]
    assert output.outstanding_count == 4
    assert output.outstanding_total == Decimal("6500.00")
    assert output.overdue_count == 3
    assert output.overdue_total == Decimal("5500.00")
    assert output.overdue_pct == Decimal("84.62")
    assert output.paid_count == 1
    assert output.paid_total == Decimal("400.00")
    assert output.total_invoiced == Decimal("6900.00")
    assert output.dso_estimate == Decimal("343.84")
    assert output.reference_date == date(2026, 11, 13)


def test_all_paid_warns() -> None:
    result = run_result(
        reference_date="2026-11-13",
        invoices=[
            {
                "invoice_id": "A",
                "amount": "1000",
                "issue_date": "2026-10-01",
                "due_date": "2026-10-31",
                "paid_date": "2026-11-13",
            }
        ],
    )
    output = result.data

    assert result.warnings == ["no_outstanding_invoices"]
    assert output.outstanding_count == 0
    assert output.overdue_pct is None
    assert output.dso_estimate == Decimal("0.00")
    assert output.paid_total == Decimal("1000.00")
    assert all(bucket.count == 0 for bucket in output.buckets)


def test_future_paid_date_counts_as_outstanding() -> None:
    output = run(
        reference_date="2026-11-13",
        invoices=[
            {
                "invoice_id": "A",
                "amount": "100",
                "issue_date": "2026-09-01",
                "due_date": "2026-10-01",
                "paid_date": "2026-12-01",
            }
        ],
    )

    assert output.outstanding_count == 1
    assert output.paid_count == 0
    assert output.buckets[2].total == Decimal("100.00")


def test_zero_amounts_warn_undefined_ratio() -> None:
    result = run_result(
        reference_date="2026-11-13",
        invoices=[
            {
                "invoice_id": "A",
                "amount": "0",
                "issue_date": "2026-09-01",
                "due_date": "2026-10-01",
            }
        ],
    )

    assert result.warnings == ["undefined_ratio"]
    assert result.data.total_invoiced == Decimal("0.00")
    assert result.data.dso_estimate is None


def test_metadata() -> None:
    result = run_result(**BASE)

    assert result.metadata_extra == {
        "source": "user_input",
        "source_type": "user_input",
        "result_type": "analysis",
        "is_estimated": True,
        "confidence": 0.8,
        "currency": "EUR",
        "legal_disclaimer_required": True,
    }


def test_invalid_inputs() -> None:
    with pytest.raises(ValidationError):
        InvoiceAgingInput.model_validate({"invoices": []})

    with pytest.raises(ValidationError):
        InvoiceAgingInput.model_validate(
            {
                "invoices": [
                    {
                        "invoice_id": "A",
                        "amount": "100",
                        "issue_date": "2026-11-13",
                        "due_date": "2026-11-01",
                    }
                ]
            }
        )

    with pytest.raises(ValidationError):
        InvoiceAgingInput.model_validate(
            {
                "invoices": [
                    {
                        "invoice_id": "A",
                        "amount": "100",
                        "issue_date": "2026-10-01",
                        "due_date": "2026-11-01",
                    },
                    {
                        "invoice_id": "A",
                        "amount": "200",
                        "issue_date": "2026-10-01",
                        "due_date": "2026-11-01",
                    },
                ]
            }
        )

    with pytest.raises(ValidationError):
        InvoiceAgingInput.model_validate(
            {
                "invoices": [
                    {
                        "invoice_id": "A",
                        "amount": "-1",
                        "issue_date": "2026-10-01",
                        "due_date": "2026-11-01",
                    }
                ]
            }
        )
