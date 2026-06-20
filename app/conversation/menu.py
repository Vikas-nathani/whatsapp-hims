"""Main menu interaction helpers."""

from app.conversation import appointment
from app.core.logger import get_logger
from app.services.mysql_client import mysql_client
from app.services.redis_client import redis_client
from app.services.wati import wati_client

log = get_logger()


def _clip_message(message: str, limit: int = 1000) -> str:
    """Trim oversized user content to a safe length."""

    trimmed = (message or "").strip()
    return trimmed[:limit]


async def show_main_menu(phone: str) -> None:
    """Show main menu and mark session as MAIN_MENU."""

    try:
        await redis_client.update_session(phone=phone, state="MAIN_MENU", flow=None, data={})
        menu_text = (
            "Welcome to BluAd Hospital 🏥\n"
            "Please choose an option:\n"
            "1. Book Appointment\n"
            "2. My Appointments\n"
            "3. Contact Us\n\n"
            "Reply with the number of your choice."
        )
        await wati_client.send_session_message(phone, menu_text)
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Failed to show main menu for {}: {}", phone, exc)
        raise


async def handle(phone: str, message: str, session: dict) -> None:
    """Handle user selection from main menu."""

    try:
        normalized = _clip_message(message).lower()

        if normalized == "1":
            patient = await mysql_client.get_patient_by_phone(phone)
            if patient is None:
                await wati_client.send_session_message(phone, "Please complete registration before booking an appointment.")
                return
            await appointment.start(phone=phone, patient_id=patient.id)
            return

        if normalized == "2":
            patient = await mysql_client.get_patient_by_phone(phone)
            if patient is None:
                await wati_client.send_session_message(phone, "No patient profile found. Please register first.")
                return

            appointments = await mysql_client.get_appointments_by_patient(patient.id)
            if not appointments:
                await wati_client.send_session_message(phone, "You have no appointments yet.")
                return

            lines = ["Your appointments:"]
            for index, apt in enumerate(appointments[:5], start=1):
                lines.append(
                    f"{index}. {apt.department} with Dr. {apt.doctor_name} on "
                    f"{apt.appointment_datetime:%d-%b-%Y %I:%M %p} ({apt.status})"
                )
            await wati_client.send_session_message(phone, "\n".join(lines))
            return

        if normalized == "3":
            await wati_client.send_session_message(
                phone,
                "You can reach BluAd Hospital at +91-90000-00000 or care@bluadhospital.example.",
            )
            return

        await wati_client.send_session_message(phone, "Invalid option. Please reply 1, 2, or 3.")
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Main menu handling failed for {}: {}", phone, exc)
        raise
