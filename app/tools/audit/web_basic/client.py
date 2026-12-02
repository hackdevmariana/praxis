"""Hardened HTTP client helpers for web_basic audit (anti-SSRF, TLS probe)."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.errors import ErrorCode, ToolError

_ALLOWED_PORTS = {80, 443}
_MAX_REDIRECTS = 5
_MAX_BODY_BYTES = 256 * 1024
_USER_AGENT = "PRAXIS-Audit/0.1"


@dataclass(frozen=True, slots=True)
class FetchResult:
    final_url: str
    status_code: int
    headers: dict[str, str]
    response_time_ms: int
    redirect_count: int


@dataclass(frozen=True, slots=True)
class TlsRawInfo:
    enabled: bool
    valid: bool | None
    issuer: str | None
    expires_at: datetime | None
    days_remaining: int | None


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ) or str(ip) in {"100.100.100.200"}


def normalize_url(raw_url: str) -> str:
    try:
        parts = urlsplit(raw_url.strip())
    except ValueError as error:
        raise ToolError(ErrorCode.INVALID_PARAMS, "La URL no es válida.") from error

    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"}:
        raise ToolError(ErrorCode.INVALID_PARAMS, "Solo se permiten URLs http o https.")
    if not parts.hostname:
        raise ToolError(ErrorCode.INVALID_PARAMS, "La URL debe incluir un host.")
    if parts.username or parts.password:
        raise ToolError(ErrorCode.INVALID_PARAMS, "La URL no puede incluir credenciales.")
    port = parts.port
    if port is None:
        port = 443 if scheme == "https" else 80
    if port not in _ALLOWED_PORTS:
        raise ToolError(ErrorCode.INVALID_PARAMS, "Solo se permiten puertos 80 o 443.")
    hostname = parts.hostname.lower()
    default_port = (scheme == "https" and port == 443) or (scheme == "http" and port == 80)
    netloc = hostname if default_port else f"{hostname}:{port}"
    path = parts.path or "/"
    return urlunsplit((scheme, netloc, path, parts.query, ""))


async def resolve_ips(host: str, port: int) -> list[str]:
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as error:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE, "No se pudo resolver el host de la URL."
        ) from error
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        ip = str(sockaddr[0])
        if ip not in ips:
            ips.append(ip)
    if not ips:
        raise ToolError(ErrorCode.PROVIDER_UNAVAILABLE, "No se pudo resolver el host de la URL.")
    return ips


async def assert_public_host(url: str) -> None:
    parts = urlsplit(url)
    host = parts.hostname
    if host is None:
        raise ToolError(ErrorCode.INVALID_PARAMS, "La URL debe incluir un host.")
    # literal IP fast path handled by resolver too, but validate directly as well
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        if _is_blocked_ip(literal):
            raise ToolError(
                ErrorCode.INVALID_PARAMS,
                "La URL apunta a una dirección no permitida.",
                details={"reason": "ssrf_blocked"},
            )
        return

    port = parts.port or (443 if parts.scheme == "https" else 80)
    ips = await resolve_ips(host, port)
    for ip_str in ips:
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if _is_blocked_ip(ip_obj):
            raise ToolError(
                ErrorCode.INVALID_PARAMS,
                "La URL apunta a una dirección no permitida.",
                details={"reason": "ssrf_blocked"},
            )


async def fetch_head_or_get(url: str, *, timeout_ms: int) -> FetchResult:
    current = normalize_url(url)
    timeout_s = timeout_ms / 1000
    redirects = 0

    async with httpx.AsyncClient(
        timeout=timeout_s,
        follow_redirects=False,
        headers={"User-Agent": _USER_AGENT, "Accept": "*/*"},
    ) as client:
        while True:
            await assert_public_host(current)
            start = asyncio.get_running_loop().time()
            try:
                response = await client.get(current)
            except httpx.TimeoutException as error:
                raise ToolError(
                    ErrorCode.PROVIDER_UNAVAILABLE,
                    "El sitio web no respondió a tiempo.",
                ) from error
            except httpx.HTTPError as error:
                raise ToolError(
                    ErrorCode.PROVIDER_UNAVAILABLE,
                    "No se pudo contactar con el sitio web.",
                ) from error
            elapsed_ms = int((asyncio.get_running_loop().time() - start) * 1000)
            try:
                status = response.status_code
                headers = {k.lower(): v for k, v in response.headers.items()}
                location = response.headers.get("location")
            finally:
                await response.aclose()

            if status in {301, 302, 303, 307, 308} and location:
                if redirects >= _MAX_REDIRECTS:
                    return FetchResult(
                        final_url=current,
                        status_code=status,
                        headers=headers,
                        response_time_ms=elapsed_ms,
                        redirect_count=redirects + 1,
                    )
                next_url = urlunsplit(urlsplit(str(httpx.URL(current).join(location))))
                current = normalize_url(next_url)
                redirects += 1
                continue

            return FetchResult(
                final_url=current,
                status_code=status,
                headers=headers,
                response_time_ms=elapsed_ms,
                redirect_count=redirects,
            )


def _probe_tls_sync(host: str, port: int = 443) -> TlsRawInfo:
    context = ssl.create_default_context()
    try:
        with (
            socket.create_connection((host, port), timeout=10) as sock,
            context.wrap_socket(sock, server_hostname=host) as tls_sock,
        ):
            cert: dict[str, Any] = tls_sock.getpeercert()  # type: ignore[assignment]
    except Exception:
        return TlsRawInfo(
            enabled=True,
            valid=False,
            issuer=None,
            expires_at=None,
            days_remaining=None,
        )

    issuer = None
    issuer_raw = cert.get("issuer")
    if isinstance(issuer_raw, tuple):
        parts: list[str] = []
        for rdn in cast(tuple[tuple[tuple[str, str], ...], ...], issuer_raw):
            for name, value in rdn:
                if name in {"organizationName", "commonName"}:
                    parts.append(value)
        issuer = ", ".join(dict.fromkeys(parts)) or None

    not_after = cert.get("notAfter")
    expires_at: datetime | None = None
    days_remaining: int | None = None
    if isinstance(not_after, str):
        try:
            expires_at = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=UTC)
            delta = expires_at - datetime.now(UTC)
            days_remaining = max(int(delta.total_seconds() // 86400), 0)
        except ValueError:
            expires_at = None

    valid = days_remaining is None or days_remaining >= 0
    return TlsRawInfo(
        enabled=True,
        valid=valid,
        issuer=issuer,
        expires_at=expires_at,
        days_remaining=days_remaining,
    )


async def probe_tls(host: str, port: int = 443) -> TlsRawInfo:
    return await asyncio.to_thread(_probe_tls_sync, host, port)
