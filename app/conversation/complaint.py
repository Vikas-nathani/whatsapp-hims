"""Chief complaint flow handlers."""

from datetime import datetime

from app.core.logger import get_logger
from app.services.mysql_client import mysql_client
from app.services.redis_client import redis_client
from app.services.wati import wati_client

log = get_logger()


def _clip_message(message: str, limit: int = 1000) -> str:
    """Trim oversized user content to a safe length."""

    trimmed = (message or "").strip()
    return trimmed[:limit]


async def handle(phone: str, message: str, session: dict) -> None:
    """Persist free-text complaint for state CC_AWAITING_COMPLAINT."""

    try:
        complaint_text = _clip_message(message)
        if not complaint_text:
            await wati_client.send_session_message(phone, "Please describe your concern in a few words.")
            return

        patient = await mysql_client.get_patient_by_phone(phone)
        if patient is None:
            await wati_client.send_session_message(phone, "Patient profile not found. Please register first.")
            await redis_client.delete_session(phone)
            return

        appointments = await mysql_client.get_appointments_by_patient(patient.id)
        upcoming = sorted(
            [
                apt
                for apt in appointments
                if apt.appointment_datetime >= datetime.utcnow()
                and str(apt.status) in {"booked", "confirmed", "rescheduled"}
            ],
            key=lambda apt: apt.appointment_datetime,
        )
        appointment_id = upcoming[0].id if upcoming else None

        await mysql_client.save_chief_complaint(
            {
                "patient_id": patient.id,
                "appointment_id": appointment_id,
                "complaint_text": complaint_text,
            }
        )

        await redis_client.update_session(
            phone=phone,
            state="CC_COMPLETE",
            flow="CHIEF_COMPLAINT",
            data={"appointment_id": appointment_id},
        )
        await redis_client.delete_session(phone)

        await wati_client.send_session_message(
            phone,
            "Thank you! 🙏 Our medical team has noted your concern:\n"
            f"'{complaint_text}'\n"
            "We will be prepared for your visit. See you soon! 🏥",
        )
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Chief complaint flow failed for {}: {}", phone, exc)
        raise


# Backward-compatible alias.
handle_complaint_step = handle
