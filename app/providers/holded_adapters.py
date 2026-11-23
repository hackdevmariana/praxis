from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, cast

import httpx

from app.errors import ErrorCode, ToolError
from app.providers.accounting import (
    AccountingAccountData,
    AccountingSnapshotResult,
    LedgerEntryData,
)

_DEFAULT_BASE_URL = "https://api.holded.com"
_DEFAULT_TIMEOUT = 10.0
_DEFAULT_MAX_PAGES = 10


def _mapping(value: object, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            f"Holded devolvió un campo {field} no válido.",
        )
    return cast("dict[str, Any]", value)


def _list(value: object, field: str) -> list[Any]:
    if not isinstance(value, list):
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            f"Holded devolvió un campo {field} no válido.",
        )
    return cast("list[Any]", value)


def _decimal(value: object, field: str) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            f"Holded devolvió un importe no válido en {field}.",
        ) from error


def _integer(value: object, field: str) -> int:
    try:
        return int(str(value))
    except (TypeError, ValueError) as error:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            f"Holded devolvió un entero no válido en {field}.",
        ) from error


def _date(value: object, field: str) -> date:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError) as error:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            f"Holded devolvió una fecha no válida en {field}.",
        ) from error


class HoldedAccountingConnector:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = _DEFAULT_BASE_URL,
        default_currency: str = "EUR",
        max_pages: int = _DEFAULT_MAX_PAGES,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> None:
        if not api_key:
            raise ValueError("api_key es obligatorio")
        if max_pages < 1:
            raise ValueError("max_pages debe ser positivo")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._default_currency = default_currency
        self._max_pages = max_pages
        self._timeout = timeout

    async def _get_json(
        self,
        path: str,
        *,
        params: dict[str, str | int],
    ) -> object:
        url = f"{self._base_url}{path}"
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_key}",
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
                "Holded no respondió a tiempo.",
            ) from error
        except httpx.HTTPError as error:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "No se pudo contactar con Holded.",
            ) from error

        if response.status_code == 401:
            raise ToolError(
                ErrorCode.CONNECTOR_AUTH_EXPIRED,
                "La API key de Holded no es válida.",
            )
        if response.status_code == 403:
            raise ToolError(
                ErrorCode.PERMISSION_DENIED,
                "La API key de Holded no tiene permisos de lectura contable.",
            )
        if response.status_code == 429:
            raise ToolError(
                ErrorCode.RATE_LIMITED,
                "Holded ha limitado la petición.",
            )
        if response.status_code >= 400:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                f"Holded respondió con HTTP {response.status_code}.",
            )
        try:
            return response.json()
        except ValueError as error:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "Holded devolvió una respuesta no válida.",
            ) from error

    async def _accounts(
        self,
        *,
        date_from: date,
        date_to: date,
    ) -> tuple[AccountingAccountData, ...]:
        payload = _mapping(
            await self._get_json(
                "/api/v2/accounting-accounts",
                params={"start_date": date_from.isoformat(), "end_date": date_to.isoformat()},
            ),
            "accounts",
        )
        items = _list(payload.get("items", []), "accounts.items")
        accounts: list[AccountingAccountData] = []
        for item in items:
            raw = _mapping(item, "account")
            group = raw.get("group")
            accounts.append(
                AccountingAccountData(
                    number=_integer(raw.get("number"), "account.number"),
                    name=str(raw.get("name") or ""),
                    group=str(group) if group else None,
                    debit=_decimal(raw.get("debit", "0"), "account.debit"),
                    credit=_decimal(raw.get("credit", "0"), "account.credit"),
                    balance=_decimal(raw.get("balance", "0"), "account.balance"),
                )
            )
        return tuple(accounts)

    async def _entries(
        self,
        *,
        date_from: date,
        date_to: date,
        account_number: int | None,
    ) -> tuple[tuple[LedgerEntryData, ...], str | None, bool]:
        entries: list[LedgerEntryData] = []
        cursor: str | None = None
        has_more = False

        for _ in range(self._max_pages):
            params: dict[str, str | int] = {
                "start_date": date_from.isoformat(),
                "end_date": date_to.isoformat(),
                "limit": 200,
            }
            if account_number is not None:
                params["account"] = account_number
            if cursor:
                params["cursor"] = cursor

            payload = _mapping(
                await self._get_json("/api/v2/ledger-entries", params=params),
                "entries",
            )
            items = _list(payload.get("items", []), "entries.items")
            for item in items:
                raw = _mapping(item, "entry")
                entries.append(
                    LedgerEntryData(
                        entry_id=str(raw.get("id") or ""),
                        entry_number=_integer(raw.get("entry_number", 0), "entry.entry_number"),
                        line=_integer(raw.get("line", 0), "entry.line"),
                        date=_date(raw.get("date"), "entry.date"),
                        description=str(raw.get("description") or ""),
                        account=_integer(raw.get("account"), "entry.account"),
                        debit=_decimal(raw.get("debit", "0"), "entry.debit"),
                        credit=_decimal(raw.get("credit", "0"), "entry.credit"),
                    )
                )

            next_cursor = payload.get("cursor")
            cursor = str(next_cursor) if next_cursor else None
            has_more = bool(payload.get("has_more", False))
            if not has_more or not cursor:
                break

        return tuple(entries), cursor, has_more

    async def snapshot(
        self,
        *,
        date_from: date,
        date_to: date,
        account_number: int | None,
        include_entries: bool,
    ) -> AccountingSnapshotResult:
        if date_to < date_from:
            raise ToolError(
                ErrorCode.INVALID_PARAMS,
                "date_to no puede ser anterior a date_from.",
            )

        accounts = await self._accounts(date_from=date_from, date_to=date_to)
        if not include_entries:
            return AccountingSnapshotResult(self._default_currency, accounts, (), None, False)

        entries, cursor, has_more = await self._entries(
            date_from=date_from,
            date_to=date_to,
            account_number=account_number,
        )
        return AccountingSnapshotResult(
            self._default_currency,
            accounts,
            entries,
            cursor,
            has_more,
        )
