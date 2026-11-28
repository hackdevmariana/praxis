import asyncio
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from app.context import ToolContext
from app.providers.accounting import get_accounting_connector
from app.providers.adapters import configure_adapters
from app.providers.alerts import SmtpAlertNotifier, get_alert_notifier
from app.providers.banking import get_bank_connector
from app.providers.design import get_design_repository
from app.providers.document_adapters import (
    LocalFileDocumentRepository,
    LocalFileDocumentStore,
    TesseractInvoiceOcr,
    WeasyPrintInvoiceRenderer,
)
from app.providers.documents import (
    get_artifact_store,
    get_document_repository,
    get_document_store,
    get_invoice_ocr,
    get_invoice_renderer,
)
from app.providers.gocardless_adapters import GoCardlessBankConnector
from app.providers.google_calendar import get_calendar_connector
from app.providers.google_calendar_adapters import GoogleCalendarConnector
from app.providers.holded_adapters import HoldedAccountingConnector
from app.providers.renewals import get_renewal_repository
from app.providers.s3_document_adapters import S3DocumentRepository, S3DocumentStore
from app.providers.savings import get_savings_repository

CTX = ToolContext(request_id="test")


def test_configure_adapters_from_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env = {
        "PRAXIS_BANK_ADAPTER": "gocardless",
        "PRAXIS_GOCARDLESS_ACCESS_TOKEN": "bank-token",
        "PRAXIS_ACCOUNTING_ADAPTER": "holded",
        "PRAXIS_HOLDED_API_KEY": "holded-key",
        "PRAXIS_CALENDAR_ADAPTER": "google",
        "PRAXIS_GOOGLE_ACCESS_TOKEN": "token",
        "PRAXIS_DOCUMENTS_ADAPTER": "local",
        "PRAXIS_DOCUMENTS_DIR": str(tmp_path),
        "PRAXIS_PDF_RENDERER": "weasyprint",
        "PRAXIS_OCR_ADAPTER": "tesseract",
        "PRAXIS_ALERT_NOTIFIER": "smtp",
        "SMTP_HOST": "smtp.example.com",
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)

    configure_adapters(reset=True)

    assert isinstance(get_bank_connector(CTX), GoCardlessBankConnector)
    assert isinstance(get_accounting_connector(CTX), HoldedAccountingConnector)
    assert isinstance(get_calendar_connector(CTX), GoogleCalendarConnector)
    assert isinstance(get_document_store(CTX), LocalFileDocumentStore)
    assert isinstance(get_artifact_store(CTX), LocalFileDocumentStore)
    assert isinstance(get_document_repository(CTX), LocalFileDocumentRepository)
    assert isinstance(get_invoice_renderer(CTX), WeasyPrintInvoiceRenderer)
    assert isinstance(get_invoice_ocr(CTX), TesseractInvoiceOcr)
    assert isinstance(get_alert_notifier(CTX), SmtpAlertNotifier)


def test_configure_s3_document_adapters_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRAXIS_DOCUMENTS_ADAPTER", "s3")
    monkeypatch.setenv("PRAXIS_S3_BUCKET", "praxis-docs")
    monkeypatch.setenv("PRAXIS_S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("PRAXIS_S3_REGION", "us-east-1")
    monkeypatch.setenv("PRAXIS_S3_ACCESS_KEY_ID", "minio")
    monkeypatch.setenv("PRAXIS_S3_SECRET_ACCESS_KEY", "minio123")

    configure_adapters(reset=True)

    assert isinstance(get_document_store(CTX), S3DocumentStore)
    assert isinstance(get_artifact_store(CTX), S3DocumentStore)
    assert isinstance(get_document_repository(CTX), S3DocumentRepository)


def test_configure_sql_repositories_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.db.repositories import (
        SqlDesignTemplateRepository,
        SqlRenewalRepository,
        SqlSavingsRepository,
    )

    monkeypatch.setenv("PRAXIS_SAVINGS_REPOSITORY", "sql")
    monkeypatch.setenv("PRAXIS_RENEWAL_REPOSITORY", "sql")
    monkeypatch.setenv("PRAXIS_DESIGN_REPOSITORY", "sql")
    engine = create_async_engine("postgresql+asyncpg://praxis:praxis@localhost/praxis")
    try:
        configure_adapters(engine, reset=True)

        assert isinstance(get_savings_repository(CTX), SqlSavingsRepository)
        assert isinstance(get_renewal_repository(CTX), SqlRenewalRepository)
        assert isinstance(get_design_repository(CTX), SqlDesignTemplateRepository)
    finally:
        asyncio.run(engine.dispose())
