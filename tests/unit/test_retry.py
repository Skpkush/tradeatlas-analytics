"""Tests for waiting as long as the server asks."""

from __future__ import annotations

import httpx
import pytest

from ingestion.retry import request_with_retry


def _client(status: int, retry_after: str) -> httpx.Client:
    responses = iter([httpx.Response(status, headers={"Retry-After": retry_after}), httpx.Response(200)])
    return httpx.Client(transport=httpx.MockTransport(lambda _r: next(responses)))


def test_waits_for_the_time_the_server_asks(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr("tenacity.nap.time.sleep", slept.append)
    response, retries = request_with_retry(_client(403, "68"), "GET", "https://example.test")
    assert (response.status_code, retries, slept) == (200, 1, [69])


def test_very_long_wait_fails_instead_of_hanging() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        request_with_retry(_client(403, "80000"), "GET", "https://example.test")
