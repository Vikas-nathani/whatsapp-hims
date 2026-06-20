"""Webhook API behavior tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest


@pytest.mark.asyncio
async def test_webhook_verification(async_client, monkeypatch) -> None:
    """GET verification should return challenge when token is valid."""

    monkeypatch.setattr(
        "app.api.webhook.get_settings",
        lambda: SimpleNamespace(webhook_verify_token="secret-token"),
    )

    response = await async_client.get(
        "/webhook/wati",
        params={"hub.verify_token": "secret-token", "hub.challenge": "abc123"},
    )

    assert response.status_code == 200
    assert response.text == "abc123"


@pytest.mark.asyncio
async def test_webhook_text_message(async_client, monkeypatch) -> None:
    """Text payload should call conversation engine with phone and text body."""

    handle_message_mock = AsyncMock()
    log_message_mock = AsyncMock()

    monkeypatch.setattr("app.api.webhook.handle_message", handle_message_mock)
    monkeypatch.setattr("app.api.webhook.mysql_client.log_message", log_message_mock)

    payload = {
        "id": "msg_id_123",
        "waId": "917396459358",
        "timestamp": "1714276800",
        "type": "text",
        "text": {"body": "Hello"},
        "senderName": "Vikas",
    }

    response = await async_client.post("/webhook/wati", json=payload)

    assert response.status_code == 200
    handle_message_mock.assert_awaited_once_with(
        phone="917396459358",
        message="Hello",
        button_reply=None,
        log_inbound=False,
    )


@pytest.mark.asyncio
async def test_webhook_button_reply(async_client, monkeypatch) -> None:
    """Interactive button payload should pass button title to engine handler."""

    handle_message_mock = AsyncMock()
    log_message_mock = AsyncMock()

    monkeypatch.setattr("app.api.webhook.handle_message", handle_message_mock)
    monkeypatch.setattr("app.api.webhook.mysql_client.log_message", log_message_mock)

    payload = {
        "id": "msg_id_124",
        "waId": "917396459358",
        "timestamp": "1714276900",
        "type": "interactive",
        "interactive": {
            "type": "button_reply",
            "button_reply": {"id": "btn_1", "title": "Confirm"},
        },
    }

    response = await async_client.post("/webhook/wati", json=payload)

    assert response.status_code == 200
    handle_message_mock.assert_awaited_once_with(
        phone="917396459358",
        message="",
        button_reply="Confirm",
        log_inbound=False,
    )


@pytest.mark.asyncio
async def test_webhook_status_update(async_client, monkeypatch) -> None:
    """Status update should call message status update helper."""

    update_status_mock = AsyncMock()
    monkeypatch.setattr("app.api.webhook.mysql_client.update_message_status", update_status_mock)

    payload = {
        "id": "msg_id_123",
        "status": "delivered",
        "timestamp": "1714276850",
    }

    response = await async_client.post("/webhook/wati", json=payload)

    assert response.status_code == 200
    update_status_mock.assert_awaited_once_with("msg_id_123", "delivered")


@pytest.mark.asyncio
async def test_webhook_invalid_payload(async_client) -> None:
    """Invalid payload must still return 200 to avoid WATI retries."""

    response = await async_client.post("/webhook/wati", json={})

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
"""Webhook endpoint smoke tests."""

from app.main import app


def test_app_metadata_loaded() -> None:
    """Verify FastAPI app object is created with expected metadata."""

    assert app.title == "WhatsApp HIMS Middleware"
