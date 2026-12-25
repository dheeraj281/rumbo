"""
Private HTTP machinery for the Substack API client.

Shared httpx client, error handling, retry policy, quota management,
per-endpoint concurrency semaphores, and response caching.

Never import this module from outside src/substack/.
Callers use src/substack/api.py exclusively.

Standard: docs/guides/api.md
Substack specifics: docs/features/01-api-client/DESIGN.md
"""

from __future__ import annotations

from typing import Any

from src.core.http_client import AuthError as AuthError
from src.core.http_client import BaseHTTPClient, HTTPConfig
from src.core.http_client import BillingError as BillingError
from src.core.http_client import ConcurrencyError as ConcurrencyError
from src.core.http_client import InvalidRequestError as InvalidRequestError
from src.core.http_client import QuotaExceededError as QuotaExceededError
from src.core.http_client import RumboAPIError as RumboAPIError
from src.core.http_client import UpstreamError as UpstreamError

_client = BaseHTTPClient(
    HTTPConfig(
        base_url="https://apidirect.io",
        api_key_env="APIDIRECT_API_KEY",
        quota_limit=50,
        quota_warning=40,
        max_concurrent=10,
        error_map={
            (400, "missing_parameter"): InvalidRequestError,
            (400, "invalid_parameter"): InvalidRequestError,
            (401, "missing_api_key"): AuthError,
            (401, "invalid_api_key"): AuthError,
            (401, "user_not_found"): AuthError,
            (402, "payment_required"): QuotaExceededError,
            (403, "account_blocked"): AuthError,
            (429, "monthly_limit_exceeded"): QuotaExceededError,
            (429, "daily_limit_exceeded"): QuotaExceededError,
            (429, "concurrency_limit_exceeded"): ConcurrencyError,
            (429, "upstream_rate_limit"): ConcurrencyError,
            (500, "auth_error"): BillingError,
            (500, "billing_error"): BillingError,
            (502, "upstream_error"): UpstreamError,
            (502, "upstream_connection_error"): UpstreamError,
            (503, "service_unavailable"): UpstreamError,
            (503, "service_error"): UpstreamError,
            (503, "upstream_auth_error"): UpstreamError,
            (504, "upstream_timeout"): UpstreamError,
        },
    )
)


async def get(endpoint: str, params: dict[str, Any], cost_usd: float) -> dict[str, Any]:
    return await _client.get(endpoint, params, cost_usd)
