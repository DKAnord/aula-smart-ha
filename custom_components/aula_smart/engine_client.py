"""Async HTTP client for the local aula-local-engine (skole-parser) service."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import aiohttp


def _safe_endpoint_label(path: str) -> str:
    """Return path component only (no query/fragment/host) for safe error messages."""
    clean = urlsplit(path).path or "/"
    return clean[:80]


class EngineConnectionError(Exception):
    """Raised when aula-local-engine cannot be reached or returns an error."""


@dataclass(slots=True)
class EngineHealth:
    """Health & capabilities returned by GET /health."""

    ok: bool
    engine: str
    version: str
    parser_version: str
    ocr_enabled: bool
    ocr_available: bool
    onnx_enabled: bool
    onnx_available: bool
    onnx_ready: bool
    onnx_model_id: str | None


class AulaLocalEngineClient:
    """Thin async client talking strictly to the local aula-local-engine."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._timeout = aiohttp.ClientTimeout(total=timeout_seconds)

    @property
    def base_url(self) -> str:
        """Return normalized engine URL."""
        return self._base_url

    async def async_health(self) -> EngineHealth:
        """Fetch GET /health from the engine."""
        data = await self._request("GET", "/health")
        if not isinstance(data, dict) or not data.get("ok"):
            raise EngineConnectionError("Unexpected /health response")
        ocr = data.get("ocr") or {}
        onnx = data.get("onnxGate") or {}
        if not isinstance(ocr, dict) or not isinstance(onnx, dict):
            raise EngineConnectionError("Unexpected /health capabilities")
        return EngineHealth(
            ok=True,
            engine=str(data.get("engine", "aula-local-engine")),
            version=str(data.get("version", "")),
            parser_version=str(data.get("parserVersion", "unknown")),
            ocr_enabled=bool(ocr.get("enabled", False)),
            ocr_available=bool(ocr.get("available", False)),
            onnx_enabled=bool(onnx.get("enabled", False)),
            onnx_available=bool(onnx.get("available", False)),
            onnx_ready=bool(onnx.get("ready", False)),
            onnx_model_id=onnx.get("modelId"),
        )

    async def async_reconcile(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Run full cross-source reconciliation via POST /v1/reconcile."""
        data = await self._request("POST", "/v1/reconcile", json_body=payload)
        if not isinstance(data, dict) or not data.get("ok"):
            raise EngineConnectionError("Engine reconcile failed")
        return data

    async def async_parse_text(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Parse ad-hoc Danish text/HTML via POST /v1/parse/text."""
        data = await self._request("POST", "/v1/parse/text", json_body=payload)
        if not isinstance(data, dict) or not data.get("ok"):
            raise EngineConnectionError("Engine parse_text failed")
        return data

    async def async_parse_document(
        self,
        *,
        filename: str,
        mime_type: str,
        content_bytes: bytes | None = None,
        content_base64: str | None = None,
        today: str,
        child: str | None = None,
        published_date_iso: str | None = None,
        subject_hint: str | None = None,
        use_onnx_gate: bool | None = None,
    ) -> dict[str, Any]:
        """Parse a PDF or image locally via POST /v1/parse/document."""
        if content_base64 is not None:
            encoded = content_base64
        elif content_bytes is not None:
            encoded = base64.b64encode(content_bytes).decode("ascii")
        else:
            raise ValueError("Either content_bytes or content_base64 must be provided")
        body: dict[str, Any] = {
            "filename": filename,
            "mimeType": mime_type,
            "contentBase64": encoded,
            "today": today,
        }
        if child:
            body["child"] = child
        if published_date_iso:
            body["publishedDateIso"] = published_date_iso
        if subject_hint:
            body["subjectHint"] = subject_hint
        if use_onnx_gate is not None:
            body["useOnnxGate"] = use_onnx_gate

        data = await self._request(
            "POST", "/v1/parse/document", json_body=body, timeout_seconds=60.0
        )
        if not isinstance(data, dict) or not data.get("ok"):
            raise EngineConnectionError("Engine parse_document failed")
        return data

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float | None = None,
    ) -> Any:
        url = f"{self._base_url}{path}"
        safe_path = _safe_endpoint_label(path)
        timeout = (
            aiohttp.ClientTimeout(total=timeout_seconds)
            if timeout_seconds is not None
            else self._timeout
        )
        try:
            async with self._session.request(
                method, url, json=json_body, timeout=timeout, allow_redirects=False
            ) as resp:
                if 300 <= resp.status < 400:
                    raise EngineConnectionError(
                        f"HTTP {resp.status} redirect blocked from {safe_path}"
                    )
                if resp.status >= 400:
                    raise EngineConnectionError(
                        f"HTTP {resp.status} from {safe_path}"
                    )
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            err_name = type(err).__name__
            verb = (
                "Timeout"
                if isinstance(err, TimeoutError) or "timeout" in err_name.lower()
                else "Failed"
            )
            raise EngineConnectionError(
                f"{verb} calling {safe_path} ({err_name})"
            ) from None
