"""Registration flow tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.conversation import engine, registration


@pytest.mark.asyncio
async def test_registration_start(monkeypatch, mock_db_and_redis) -> None:
    """Engine should start registration flow for unknown patient."""

    monkeypatch.setattr("app.conversation.engine.redis_client.get_or_create_session", AsyncMock(return_value={"flow": None, "state": "IDLE", "data": {}}))
    monkeypatch.setattr("app.conversation.engine.mysql_client.get_patient_by_phone", AsyncMock(return_value=None))
    monkeypatch.setattr("app.conversation.engine.mysql_client.log_message", AsyncMock())

    set_flow_mock = AsyncMock()
    send_message_mock = AsyncMock()
    monkeypatch.setattr("app.conversation.registration.redis_client.set_session_flow", set_flow_mock)
    monkeypatch.setattr("app.conversation.registration.wati_client.send_session_message", send_message_mock)

    await engine.handle_message(phone="917396459358", message="Hi")

    set_flow_mock.assert_awaited_once_with(
        phone="917396459358",
        flow="REGISTRATION",
        initial_state="REG_AWAITING_NAME",
    )
    send_message_mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_registration_name_step(monkeypatch, mock_db_and_redis) -> None:
    """Name step should store name and move to age state."""

    update_session_mock = AsyncMock()
    send_message_mock = AsyncMock()
    monkeypatch.setattr("app.conversation.registration.redis_client.update_session", update_session_mock)
    monkeypatch.setattr("app.conversation.registration.wati_client.send_session_message", send_message_mock)

    session = {"state": "REG_AWAITING_NAME", "flow": "REGISTRATION", "data": {}}
    await registration.handle("917396459358", "Vikas", session)

    assert update_session_mock.await_args.kwargs["state"] == "REG_AWAITING_AGE"
    assert update_session_mock.await_args.kwargs["data"]["name"] == "Vikas"


@pytest.mark.asyncio
async def test_registration_invalid_age(monkeypatch, mock_db_and_redis) -> None:
    """Invalid age input should keep state and re-ask user."""

    update_session_mock = AsyncMock()
    send_message_mock = AsyncMock()
    monkeypatch.setattr("app.conversation.registration.redis_client.update_session", update_session_mock)
    monkeypatch.setattr("app.conversation.registration.wati_client.send_session_message", send_message_mock)

    session = {"state": "REG_AWAITING_AGE", "flow": "REGISTRATION", "data": {"name": "Vikas"}}
    await registration.handle("917396459358", "abc", session)

    update_session_mock.assert_not_awaited()
    send_message_mock.assert_awaited_once()
    assert "valid age" in send_message_mock.await_args.args[1]


@pytest.mark.asyncio
async def test_registration_complete(monkeypatch, mock_db_and_redis) -> None:
    """Valid registration path should create patient and delete session."""

    update_session_mock = AsyncMock()
    delete_session_mock = AsyncMock(return_value=True)
    send_message_mock = AsyncMock()
    create_patient_mock = AsyncMock(return_value=SimpleNamespace(id=101))

    monkeypatch.setattr("app.conversation.registration.redis_client.update_session", update_session_mock)
    monkeypatch.setattr("app.conversation.registration.redis_client.delete_session", delete_session_mock)
    monkeypatch.setattr("app.conversation.registration.wati_client.send_session_message", send_message_mock)
    monkeypatch.setattr("app.conversation.registration.mysql_client.create_patient", create_patient_mock)

    await registration.handle(
        "917396459358",
        "Bengaluru",
        {
            "state": "REG_AWAITING_CITY",
            "flow": "REGISTRATION",
            "data": {"name": "Vikas", "age": 28, "gender": "male"},
        },
    )

    create_patient_mock.assert_awaited_once()
    assert create_patient_mock.await_args.args[0]["name"] == "Vikas"
    assert create_patient_mock.await_args.args[0]["phone"] == "917396459358"
    delete_session_mock.assert_awaited_once_with("917396459358")

