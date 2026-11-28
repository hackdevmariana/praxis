from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine

from app.providers.accounting import set_accounting_connector
from app.providers.alerts import SmtpAlertNotifier, set_alert_notifier, set_alert_rule_repository
from app.providers.banking import set_bank_connector
from app.providers.contracts import set_contract_repository
from app.providers.design import set_design_repository
from app.providers.document_adapters import (
    LocalFileDocumentRepository,
    LocalFileDocumentStore,
    TesseractInvoiceOcr,
    WeasyPrintInvoiceRenderer,
)
from app.providers.documents import (
    set_artifact_store,
    set_document_adapters,
    set_document_repository,
)
from app.providers.gocardless_adapters import GoCardlessBankConnector
from app.providers.google_calendar import set_calendar_connector, set_event_repository
from app.providers.google_calendar_adapters import (
    GoogleCalendarConnector,
    RefreshTokenProvider,
    StaticTokenProvider,
)
from app.providers.holded_adapters import HoldedAccountingConnector
from app.providers.renewals import set_renewal_repository
from app.providers.s3_document_adapters import S3Config, S3DocumentRepository, S3DocumentStore
from app.providers.savings import set_savings_repository


def _flag(name: str, *, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, ""))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, ""))
    except ValueError:
        return default


def configure_adapters(engine: AsyncEngine | None = None, *, reset: bool = False) -> None:
    """Instala los adaptadores reales indicados por variables de entorno."""
    if reset:
        set_bank_connector(None)
        set_accounting_connector(None)
        set_calendar_connector(None)
        set_event_repository(None)
        set_contract_repository(None)
        set_alert_rule_repository(None)
        set_alert_notifier(None)
        set_document_adapters()
        set_document_repository(None)
        set_artifact_store(None)
        set_savings_repository(None)
        set_renewal_repository(None)
        set_design_repository(None)

    if os.getenv("PRAXIS_CALENDAR_ADAPTER", "").lower() == "google":
        static_token = os.getenv("PRAXIS_GOOGLE_ACCESS_TOKEN")
        if static_token:
            tokens = StaticTokenProvider(static_token)
        else:
            client_id = os.getenv("GOOGLE_CLIENT_ID")
            client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
            refresh_token = os.getenv("GOOGLE_REFRESH_TOKEN")
            if client_id and client_secret and refresh_token:
                tokens = RefreshTokenProvider(
                    client_id=client_id,
                    client_secret=client_secret,
                    refresh_token=refresh_token,
                    token_url=os.getenv("GOOGLE_TOKEN_URL", "https://oauth2.googleapis.com/token"),
                )
            else:
                tokens = None
        if tokens is not None:
            set_calendar_connector(GoogleCalendarConnector(tokens))

    if os.getenv("PRAXIS_BANK_ADAPTER", "").lower() == "gocardless":
        access_token = os.getenv("PRAXIS_GOCARDLESS_ACCESS_TOKEN")
        if access_token:
            set_bank_connector(
                GoCardlessBankConnector(
                    access_token,
                    base_url=os.getenv(
                        "PRAXIS_GOCARDLESS_BASE_URL",
                        "https://bankaccountdata.gocardless.com",
                    ),
                    default_currency=os.getenv("PRAXIS_GOCARDLESS_CURRENCY", "EUR"),
                    timeout=_float("PRAXIS_GOCARDLESS_TIMEOUT", 10.0),
                )
            )

    if os.getenv("PRAXIS_ACCOUNTING_ADAPTER", "").lower() == "holded":
        api_key = os.getenv("PRAXIS_HOLDED_API_KEY")
        if api_key:
            max_pages = _int("PRAXIS_HOLDED_MAX_PAGES", 10)
            set_accounting_connector(
                HoldedAccountingConnector(
                    api_key,
                    base_url=os.getenv("PRAXIS_HOLDED_BASE_URL", "https://api.holded.com"),
                    default_currency=os.getenv("PRAXIS_HOLDED_CURRENCY", "EUR"),
                    max_pages=max_pages if max_pages > 0 else 10,
                    timeout=_float("PRAXIS_HOLDED_TIMEOUT", 10.0),
                )
            )

    store = None
    renderer = None
    ocr = None
    repository = None
    documents_adapter = os.getenv("PRAXIS_DOCUMENTS_ADAPTER", "").lower()
    if documents_adapter == "local":
        root = Path(os.getenv("PRAXIS_DOCUMENTS_DIR", "/var/lib/praxis/documents"))
        store = LocalFileDocumentStore(root)
        repository = LocalFileDocumentRepository(root)
    elif documents_adapter == "s3":
        bucket = os.getenv("PRAXIS_S3_BUCKET", "").strip()
        if bucket:
            config = S3Config(
                bucket=bucket,
                endpoint_url=os.getenv("PRAXIS_S3_ENDPOINT_URL") or None,
                region_name=os.getenv("PRAXIS_S3_REGION", "us-east-1"),
                access_key_id=os.getenv("PRAXIS_S3_ACCESS_KEY_ID") or None,
                secret_access_key=os.getenv("PRAXIS_S3_SECRET_ACCESS_KEY") or None,
                force_path_style=_flag("PRAXIS_S3_FORCE_PATH_STYLE", default=False),
                signed_url_ttl_seconds=_int("PRAXIS_S3_SIGNED_URL_TTL_SECONDS", 900),
                server_side_encryption=os.getenv("PRAXIS_S3_SERVER_SIDE_ENCRYPTION") or None,
            )
            store = S3DocumentStore(config)
            repository = S3DocumentRepository(config)
    if os.getenv("PRAXIS_PDF_RENDERER", "").lower() == "weasyprint":
        renderer = WeasyPrintInvoiceRenderer()
    if os.getenv("PRAXIS_OCR_ADAPTER", "").lower() == "tesseract":
        ocr = TesseractInvoiceOcr(languages=os.getenv("PRAXIS_TESSERACT_LANGUAGES", "spa+eng"))
    if store is not None or renderer is not None or ocr is not None:
        set_document_adapters(store, renderer, ocr)
    if store is not None:
        set_artifact_store(store)
    if repository is not None:
        set_document_repository(repository)

    if engine is not None:
        from app.db.repositories import (
            SqlAlertRuleRepository,
            SqlContractRepository,
            SqlEventRepository,
            SqlRenewalRepository,
            SqlSavingsRepository,
        )

        if os.getenv("PRAXIS_EVENT_REPOSITORY", "").lower() == "sql":
            set_event_repository(SqlEventRepository(engine))
        if os.getenv("PRAXIS_CONTRACT_REPOSITORY", "").lower() == "sql":
            set_contract_repository(SqlContractRepository(engine))
        if os.getenv("PRAXIS_ALERT_REPOSITORY", "").lower() == "sql":
            set_alert_rule_repository(SqlAlertRuleRepository(engine))
        if os.getenv("PRAXIS_SAVINGS_REPOSITORY", "").lower() == "sql":
            set_savings_repository(SqlSavingsRepository(engine))
        if os.getenv("PRAXIS_RENEWAL_REPOSITORY", "").lower() == "sql":
            set_renewal_repository(SqlRenewalRepository(engine))
        if os.getenv("PRAXIS_DESIGN_REPOSITORY", "").lower() == "sql":
            from app.db.repositories import SqlDesignTemplateRepository

            set_design_repository(SqlDesignTemplateRepository(engine))

    if os.getenv("PRAXIS_ALERT_NOTIFIER", "").lower() == "smtp":
        host = os.getenv("SMTP_HOST", "")
        if host:
            set_alert_notifier(
                SmtpAlertNotifier(
                    host=host,
                    port=_int("SMTP_PORT", 587),
                    username=os.getenv("SMTP_USER"),
                    password=os.getenv("SMTP_PASSWORD"),
                    sender=os.getenv("SMTP_SENDER", "praxis@localhost"),
                    use_tls=_flag("SMTP_USE_TLS", default=True),
                )
            )
