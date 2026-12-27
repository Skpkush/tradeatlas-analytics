"""HTTP client and exponential-backoff retry utilities."""

from __future__ import annotations

from typing import Any

import httpx
from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in {429, 500, 502, 503, 504}
    return False


def request_with_retry(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    max_attempts: int = 3,
) -> tuple[httpx.Response, int]:
    """Execute an HTTP request with exponential backoff and return (response, retry_count)."""
    attempts = {"count": 0}

    def _before_sleep(_state: RetryCallState) -> None:
        attempts["count"] += 1

    @retry(
        retry=retry_if_exception(_is_retryable),
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential(multiplier=1, min=1, max=16),
        before_sleep=_before_sleep,
        reraise=True,
    )
    def _do_request() -> httpx.Response:
        resp = client.request(method, url, params=params, headers=headers)
        resp.raise_for_status()
        return resp

    response = _do_request()
    return response, attempts["count"]
