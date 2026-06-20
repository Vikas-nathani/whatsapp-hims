"""Appointment flow tests."""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.conversation import appointment, menu


@pytest.mark.asyncio
async def test_show_departments(monkeypatch, mock_db_and_redis) -> None:
    """Main menu option 1 should fetch and display departments."""

    monkeypatch.setattr("app.conversation.menu.mysql_client.get_patient_by_phone", AsyncMock(return_value=SimpleNamespace(id=7)))
    get_departments_mock = AsyncMock(
        return_value=[SimpleNamespace(name="Orthopaedics"), SimpleNamespace(name="Cardiology")]
    )
    update_session_mock = AsyncMock()
    send_message_mock = AsyncMock()

    monkeypatch.setattr("app.conversation.appointment.mysql_client.get_departments", get_departments_mock)
    monkeypatch.setattr("app.conversation.appointment.redis_client.update_session", update_session_mock)
    monkeypatch.setattr("app.conversation.appointment.wati_client.send_session_message", send_message_mock)

    await menu.handle("917396459358", "1", {"state": "MAIN_MENU", "flow": None, "data": {}})

    get_departments_mock.assert_awaited_once()
    assert "Orthopaedics" in send_message_mock.await_args.args[1]


@pytest.mark.asyncio
async def test_doctor_selection(monkeypatch, mock_db_and_redis) -> None:
    """Doctor selection step should fetch slots and move to slot state."""

    get_slots_mock = AsyncMock(return_value=[SimpleNamespace(id=3, slot_datetime=datetime(2026, 4, 28, 10, 0))])
    update_session_mock = AsyncMock()
    send_message_mock = AsyncMock()

    monkeypatch.setattr("app.conversation.appointment.mysql_client.get_available_slots", get_slots_mock)
    monkeypatch.setattr("app.conversation.appointment.redis_client.update_session", update_session_mock)
    monkeypatch.setattr("app.conversation.appointment.wati_client.send_session_message", send_message_mock)

    session = {
        "state": "APT_AWAITING_DOCTOR",
        "flow": "APPOINTMENT",
        "data": {
            "patient_id": 7,
            "department": "Orthopaedics",
            "doctors": [{"id": 11, "name": "Arjun", "qualification": "MS"}],
        },
    }

    await appointment.handle("917396459358", "1", session)

    get_slots_mock.assert_awaited_once_with(11)
    assert update_session_mock.await_args.kwargs["state"] == "APT_AWAITING_SLOT"


@pytest.mark.asyncio
async def test_slot_booking(monkeypatch, mock_db_and_redis) -> None:
    """Slot selection should create appointment, book slot, and send confirmation template."""

    get_patient_mock = AsyncMock(return_value=SimpleNamespace(id=7, name="Vikas"))
    book_appointment_mock = AsyncMock(return_value=SimpleNamespace(id=77, appointment_datetime=datetime(2026, 4, 28, 10, 0)))
    update_session_mock = AsyncMock()
    delete_session_mock = AsyncMock(return_value=True)
    send_confirmation_mock = AsyncMock()

    monkeypatch.setattr("app.conversation.appointment.mysql_client.get_patient_by_id", get_patient_mock)
    monkeypatch.setattr("app.conversation.appointment.mysql_client.book_appointment", book_appointment_mock)
    monkeypatch.setattr("app.conversation.appointment.redis_client.update_session", update_session_mock)
    monkeypatch.setattr("app.conversation.appointment.redis_client.delete_session", delete_session_mock)
    monkeypatch.setattr("app.conversation.appointment.wati_client.send_appointment_confirmation", send_confirmation_mock)

    session = {
        "state": "APT_AWAITING_SLOT",
        "flow": "APPOINTMENT",
        "data": {
            "patient_id": 7,
            "department": "Orthopaedics",
            "doctor": {"id": 11, "name": "Arjun"},
            "slots": [{"id": 3, "time": "2026-04-28T10:00:00", "display": "28-Apr-2026 10:00 AM"}],
        },
    }

    await appointment.handle("917396459358", "1", session)

    book_appointment_mock.assert_awaited_once()
    send_confirmation_mock.assert_awaited_once()

