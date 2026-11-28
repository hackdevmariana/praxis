import pytest

from app.audit import NoopExecutionLogStore, set_execution_log_store
from app.idempotency import InMemoryIdempotencyStore, set_idempotency_store
from app.providers.accounting import set_accounting_connector
from app.providers.alerts import set_alert_notifier, set_alert_rule_repository
from app.providers.banking import set_bank_connector
from app.providers.cache import clear_all_caches
from app.providers.contracts import set_contract_repository
from app.providers.design import set_design_repository
from app.providers.documents import (
    set_artifact_store,
    set_document_adapters,
    set_document_repository,
)
from app.providers.google_calendar import set_calendar_connector, set_event_repository
from app.providers.renewals import set_renewal_repository
from app.providers.savings import set_savings_repository


@pytest.fixture(autouse=True)
def clear_runtime_state() -> None:
    clear_all_caches()
    set_idempotency_store(InMemoryIdempotencyStore())
    set_execution_log_store(NoopExecutionLogStore())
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
