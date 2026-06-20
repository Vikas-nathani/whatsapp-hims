"""Central conversation router that dispatches messages by session state."""

from app.conversation import appointment, complaint, menu, registration
from app.core.logger import get_logger
from app.services.mysql_client import mysql_client
from app.services.redis_client import redis_client
from app.services.wati import wati_client

log = get_logger()


def _normalize(value: str) -> str:
    """Normalize user input for deterministic button/reply matching."""

    return value.strip().lower()


def _clip_message(message: str, limit: int = 1000) -> str:
    """Trim oversized user content to a safe length."""

    trimmed = (message or "").strip()
    return trimmed[:limit]


async def confirm_appointment(phone: str, session: dict) -> None:
    """Confirm latest appointment from session data when possible."""

    try:
        appointment_id = session.get("data", {}).get("appointment_id")
        if appointment_id is None:
            await wati_client.send_session_message(phone, "No appointment found to confirm.")
            return

        updated = await mysql_client.update_appointment_status(int(appointment_id), "confirmed")
        if updated is None:
            await wati_client.send_session_message(phone, "Appointment not found. Please contact support.")
            return
        await wati_client.send_session_message(phone, "Your appointment has been confirmed.")
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Failed to confirm appointment for {}: {}", phone, exc)
        raise


async def start_reschedule_flow(phone: str) -> None:
    """Start reschedule flow and ask user to pick a new slot."""

    try:
        await redis_client.set_session_flow(phone, flow="RESCHEDULE", initial_state="RESCHEDULE_AWAITING_SLOT")
        await wati_client.send_session_message(
            phone,
            "Reschedule request received. Please share your preferred date and time, and our team will assist.",
        )
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Failed to start reschedule flow for {}: {}", phone, exc)
        raise


async def book_waitlist_slot(phone: str, session: dict) -> None:
    """Handle positive waitlist action by moving user to booking flow."""

    try:
        patient = await mysql_client.get_patient_by_phone(phone)
        if patient is None:
            await wati_client.send_session_message(phone, "Please register first before booking.")
            return
        await wati_client.send_session_message(phone, "Great. Let's book your appointment now.")
        await appointment.start(phone, patient.id)
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Failed to process waitlist booking for {}: {}", phone, exc)
        raise


async def decline_waitlist(phone: str, session: dict) -> None:
    """Handle waitlist decline action and clear active flow."""

    try:
        waitlist_id = session.get("data", {}).get("waitlist_id")
        if waitlist_id is not None:
            await mysql_client.update_waitlist_status(int(waitlist_id), "skipped")
        await redis_client.update_session(phone, state="IDLE", flow=None, data={})
        await wati_client.send_session_message(phone, "No problem. You have been removed from this waitlist offer.")
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Failed to decline waitlist for {}: {}", phone, exc)
        raise


async def _handle_button_reply(phone: str, button_reply: str, session: dict) -> bool:
    """Process known button replies and return whether handled."""

    normalized = _normalize(button_reply)
    try:
        if normalized == "tell me more":
            await menu.show_main_menu(phone)
            return True
        if normalized in {"confirm", "confirm appointment"}:
            await confirm_appointment(phone, session)
            return True
        if normalized in {"reschedule", "reschedule appointment"}:
            await start_reschedule_flow(phone)
            return True
        if normalized == "yes book now":
            await book_waitlist_slot(phone, session)
            return True
        if normalized == "no thanks":
            await decline_waitlist(phone, session)
            return True
        if normalized == "give feedback":
            await wati_client.send_session_message(phone, "Please share your feedback in a few words.")
            return True
        return False
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Button handling failed for {}: {}", phone, exc)
        raise


async def handle_message(
    phone: str,
    message: str,
    button_reply: str | None = None,
    log_inbound: bool = True,
) -> None:
    """Route incoming message to the right flow handler by session state."""

    try:
        safe_message = _clip_message(message)
        inbound_content = button_reply or safe_message or ""

        session = await redis_client.get_or_create_session(phone)
        patient = await mysql_client.get_patient_by_phone(phone)

        if log_inbound:
            await mysql_client.log_message(
                {
                    "phone": phone,
                    "direction": "inbound",
                    "template_name": None,
                    "message_body": inbound_content,
                    "status": "received",
                }
            )

        if patient is None and session.get("flow") != "REGISTRATION":
            await registration.start(phone)
            return

        if button_reply is not None and await _handle_button_reply(phone, button_reply, session):
            return

        state = session.get("state")

        if patient is not None and state == "IDLE":
            normalized = _normalize(safe_message)
            if normalized in {"", "hi", "hello", "menu", "start"}:
                await menu.show_main_menu(phone)
            else:
                await menu.handle(phone, safe_message, session)
            return

        if isinstance(state, str) and state.startswith("REG_"):
            await registration.handle(phone, safe_message, session)
            return

        if isinstance(state, str) and state.startswith("APT_"):
            await appointment.handle(phone, safe_message, session)
            return

        if isinstance(state, str) and state.startswith("CC_"):
            await complaint.handle(phone, safe_message, session)
            return

        if state in {"MAIN_MENU", "IDLE"}:
            await menu.handle(phone, safe_message, session)
            return

        await wati_client.send_session_message(
            phone,
            "I could not understand that yet. Please type 'Hi' to see the menu options.",
        )
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Conversation routing failed for {}: {}", phone, exc)
        raise


async def route_incoming_message(phone: str, incoming_text: str, payload: dict) -> None:
    """Backward-compatible webhook entrypoint."""

    try:
        button_reply = payload.get("buttonText") if isinstance(payload, dict) else None
        await handle_message(phone=phone, message=incoming_text, button_reply=button_reply, log_inbound=False)
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Route incoming message failed for {}: {}", phone, exc)
        raise
