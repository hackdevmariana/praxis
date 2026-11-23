from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, cast
from urllib.parse import quote

import httpx

from app.errors import ErrorCode, ToolError
from app.providers.banking import BankTransactionData, BankTransactionsResult

_DEFAULT_BASE_URL = "https://bankaccountdata.gocardless.com"
_DEFAULT_TIMEOUT = 10.0


def _mapping(value: object, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            f"GoCardless devolvió un campo {field} no válido.",
        )
    return cast("dict[str, Any]", value)


def _list(value: object, field: str) -> list[Any]:
    if not isinstance(value, list):
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            f"GoCardless devolvió un campo {field} no válido.",
        )
    return cast("list[Any]", value)


def _decimal(value: object, field: str) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            f"GoCardless devolvió un importe no válido en {field}.",
        ) from error


def _date(value: object, field: str) -> date:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError) as error:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            f"GoCardless devolvió una fecha no válida en {field}.",
        ) from error


class GoCardlessBankConnector:
    def __init__(
        self,
        access_token: str,
        *,
        base_url: str = _DEFAULT_BASE_URL,
        default_currency: str = "EUR",
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> None:
        if not access_token:
            raise ValueError("access_token es obligatorio")
        self._access_token = access_token
        self._base_url = base_url.rstrip("/")
        self._default_currency = default_currency
        self._timeout = timeout

    async def _get_json(
        self,
        url: str,
        *,
        params: dict[str, str],
    ) -> object:
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._access_token}",
        }
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                follow_redirects=True,
            ) as client:
                response = await client.get(url, params=params, headers=headers)
        except httpx.TimeoutException as error:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "GoCardless no respondió a tiempo.",
            ) from error
        except httpx.HTTPError as error:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "No se pudo contactar con GoCardless.",
            ) from error

        if response.status_code == 401:
            raise ToolError(
                ErrorCode.CONNECTOR_AUTH_EXPIRED,
                "El token de GoCardless ha caducado.",
            )
        if response.status_code == 403:
            raise ToolError(
                ErrorCode.PERMISSION_DENIED,
                "El token de GoCardless no tiene permisos para esa cuenta.",
            )
        if response.status_code == 429:
            raise ToolError(
                ErrorCode.RATE_LIMITED,
                "GoCardless ha limitado la petición.",
            )
        if response.status_code >= 400:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                f"GoCardless respondió con HTTP {response.status_code}.",
            )
        try:
            return response.json()
        except ValueError as error:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "GoCardless devolvió una respuesta no válida.",
            ) from error

    async def list_transactions(
        self,
        *,
        account_id: str,
        date_from: date | None,
        date_to: date | None,
    ) -> BankTransactionsResult:
        params: dict[str, str] = {}
        if date_from is not None:
            params["date_from"] = date_from.isoformat()
        if date_to is not None:
            params["date_to"] = date_to.isoformat()

        account = quote(account_id, safe="")
        url = f"{self._base_url}/api/v2/accounts/{account}/transactions/"
        payload = _mapping(await self._get_json(url, params=params), "response")
        transactions_raw = _list(
            _mapping(payload.get("transactions"), "transactions").get("booked", []),
            "booked",
        )

        transactions: list[BankTransactionData] = []
        for index, item in enumerate(transactions_raw):
            raw = _mapping(item, "transaction")
            amount_raw = _mapping(raw.get("transactionAmount"), "transactionAmount")
            currency = str(amount_raw.get("currency") or self._default_currency).upper()
            booking_date = _date(raw.get("bookingDate") or raw.get("valueDate"), "bookingDate")
            value_date_raw = raw.get("valueDate")
            value_date = _date(value_date_raw, "valueDate") if value_date_raw else None
            description = str(
                raw.get("remittanceInformationUnstructured")
                or raw.get("additionalInformation")
                or ""
            )
            counterparty = raw.get("debtorName") or raw.get("creditorName")
            bank_code = raw.get("bankTransactionCode")
            transactions.append(
                BankTransactionData(
                    transaction_id=str(raw.get("transactionId") or f"tx-{index + 1}"),
                    booking_date=booking_date,
                    value_date=value_date,
                    amount=_decimal(amount_raw.get("amount"), "transactionAmount.amount"),
                    currency=currency,
                    description=description,
                    counterparty=str(counterparty) if counterparty else None,
                    bank_code=str(bank_code) if bank_code else None,
                )
            )

        currency = transactions[0].currency if transactions else self._default_currency
        last_updated_raw = payload.get("last_updated")
        last_updated = _date(last_updated_raw, "last_updated") if last_updated_raw else None
        return BankTransactionsResult(
            account_id=account_id,
            currency=currency,
            transactions=tuple(transactions),
            last_updated=last_updated,
        )
