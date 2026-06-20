"""WATI service tests."""

from unittest.mock import AsyncMock

import httpx
import pytest

from app.core.exceptions import WATIException
from app.services.wati import WATIClient


class FakeResponse:
    """Minimal fake HTTP response object for service tests."""

    def __init__(self, status_code: int, payload: dict | None = None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text

    def json(self):
        """Return fake JSON payload."""

        return self._payload


class FakeAsyncClient:
    """Minimal fake async client with programmable response queue."""

    queue = []
    calls = []

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def post(self, endpoint: str, headers: dict, json: dict):
        self.calls.append({"endpoint": endpoint, "headers": headers, "json": json})
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.mark.asyncio
async def test_send_appointment_confirmation(monkeypatch) -> None:
    """Service should send expected template payload and log success."""

    client = WATIClient()
    log_message_mock = AsyncMock()
    monkeypatch.setattr("app.services.wati.mysql_client.log_message", log_message_mock)

    FakeAsyncClient.calls = []
    FakeAsyncClient.queue = [FakeResponse(200, payload={"id": "wati-1"})]
    monkeypatch.setattr("app.services.wati.httpx.AsyncClient", FakeAsyncClient)

    await client.send_appointment_confirmation(
        phone="917396459358",
        name="Vikas",
        hospital="BluAd Hospital",
        datetime="28-Apr-2026 10:00 AM",
        doctor="Dr. Arjun",
        dept="Orthopaedics",
        apt_id="77",
    )

    assert FakeAsyncClient.calls
    sent_payload = FakeAsyncClient.calls[0]["json"]
    assert sent_payload["template_name"] == "appointment_confirmation"
    assert sent_payload["receivers"][0]["whatsappNumber"] == "917396459358"
    log_message_mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_wati_api_failure(monkeypatch) -> None:
    """5xx response after retry should raise WATIException."""

    client = WATIClient()
    monkeypatch.setattr("app.services.wati.mysql_client.log_message", AsyncMock())

    FakeAsyncClient.calls = []
    FakeAsyncClient.queue = [
        FakeResponse(500, text="server error"),
        FakeResponse(500, text="server error"),
    ]
    monkeypatch.setattr("app.services.wati.httpx.AsyncClient", FakeAsyncClient)

    with pytest.raises(WATIException):
        await client.send_new_chat(phone="917396459358", name="Vikas")


@pytest.mark.asyncio
async def test_send_template_retry(monkeypatch) -> None:
    """Timeout on first try should retry and succeed on second response."""

    client = WATIClient()
    monkeypatch.setattr("app.services.wati.mysql_client.log_message", AsyncMock())

    FakeAsyncClient.calls = []
    FakeAsyncClient.queue = [
        httpx.TimeoutException("timeout"),
        FakeResponse(200, payload={"id": "wati-2"}),
    ]
    monkeypatch.setattr("app.services.wati.httpx.AsyncClient", FakeAsyncClient)

    result = await client.send_feedback_request(
        phone="917396459358",
        name="Vikas",
        doctor="Dr. Arjun",
        hospital="BluAd Hospital",
    )

    assert result["id"] == "wati-2"
    assert len(FakeAsyncClient.calls) == 2
