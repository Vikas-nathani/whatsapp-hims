"""Appointment booking flow state handlers."""

from datetime import datetime

from app.core.config import get_settings
from app.core.logger import get_logger
from app.services.mysql_client import mysql_client
from app.services.redis_client import redis_client
from app.services.wati import wati_client

log = get_logger()


def _clip_message(message: str, limit: int = 1000) -> str:
    """Trim oversized user content to a safe length."""

    trimmed = (message or "").strip()
    return trimmed[:limit]


async def start(phone: str, patient_id: int) -> None:
    """Start appointment flow by listing departments."""

    try:
        departments = await mysql_client.get_departments()
        if not departments:
            await wati_client.send_session_message(phone, "No departments are available currently.")
            return

        dept_names = [dept.name for dept in departments]
        await redis_client.update_session(
            phone=phone,
            state="APT_AWAITING_DEPT",
            flow="APPOINTMENT",
            data={"patient_id": patient_id, "departments": dept_names},
        )

        lines = ["Please select a department:\n"]
        lines.extend([f"{index + 1}. {name}" for index, name in enumerate(dept_names)])
        await wati_client.send_session_message(phone, "\n".join(lines))
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Failed to start appointment flow: {}", exc)
        raise


async def handle(phone: str, message: str, session: dict) -> None:
    """Process appointment state transitions from department to slot booking."""

    try:
        state = session.get("state")
        data = dict(session.get("data", {}))
        incoming = _clip_message(message)

        if not incoming:
            await wati_client.send_session_message(phone, "Please enter a valid option.")
            return

        if state == "APT_AWAITING_DEPT":
            departments = data.get("departments", [])
            if not incoming.isdigit() or not (1 <= int(incoming) <= len(departments)):
                await wati_client.send_session_message(phone, "Invalid option. Please choose a valid department number.")
                return

            selected_department = departments[int(incoming) - 1]
            doctors = await mysql_client.get_doctors_by_department(selected_department)
            if not doctors:
                await wati_client.send_session_message(phone, "No doctors found for this department. Please select another.")
                return

            data["department"] = selected_department
            data["doctors"] = [
                {
                    "id": doctor.id,
                    "name": doctor.name,
                    "qualification": doctor.qualification or "Qualification not specified",
                }
                for doctor in doctors
            ]
            await redis_client.update_session(
                phone,
                state="APT_AWAITING_DOCTOR",
                flow="APPOINTMENT",
                data=data,
            )

            lines = [f"Available doctors in {selected_department}:"]
            lines.extend(
                [
                    f"{index + 1}. Dr. {doctor['name']} ({doctor['qualification']})"
                    for index, doctor in enumerate(data["doctors"])
                ]
            )
            await wati_client.send_session_message(phone, "\n".join(lines))
            return

        if state == "APT_AWAITING_DOCTOR":
            doctors = data.get("doctors", [])
            if not incoming.isdigit() or not (1 <= int(incoming) <= len(doctors)):
                await wati_client.send_session_message(phone, "Invalid option. Please choose a valid doctor number.")
                return

            selected_doctor = doctors[int(incoming) - 1]
            slots = await mysql_client.get_available_slots(int(selected_doctor["id"]))
            if not slots:
                await wati_client.send_session_message(phone, "No slots available for this doctor. Please choose another doctor.")
                return

            data["doctor"] = selected_doctor
            data["slots"] = [
                {
                    "id": slot.id,
                    "time": slot.slot_datetime.isoformat(),
                    "display": slot.slot_datetime.strftime("%d-%b-%Y %I:%M %p"),
                }
                for slot in slots
            ]
            await redis_client.update_session(
                phone,
                state="APT_AWAITING_SLOT",
                flow="APPOINTMENT",
                data=data,
            )

            lines = [f"Available slots for Dr. {selected_doctor['name']}:"]
            lines.extend([f"{index + 1}. {slot['display']}" for index, slot in enumerate(data["slots"])])
            await wati_client.send_session_message(phone, "\n".join(lines))
            return

        if state == "APT_AWAITING_SLOT":
            slots = data.get("slots", [])
            if not incoming.isdigit() or not (1 <= int(incoming) <= len(slots)):
                await wati_client.send_session_message(phone, "Invalid option. Please choose a valid slot number.")
                return

            selected_slot = slots[int(incoming) - 1]
            patient_id = data.get("patient_id")
            patient = await mysql_client.get_patient_by_id(int(patient_id)) if patient_id else None
            if patient is None:
                await wati_client.send_session_message(phone, "Patient profile not found. Please register first.")
                await redis_client.delete_session(phone)
                return

            doctor_name = data.get("doctor", {}).get("name", "Unknown")
            department = data.get("department", "General")
            hospital = get_settings().hospital_name
            appointment = await mysql_client.book_appointment(
                patient_id=patient.id,
                doctor_name=doctor_name,
                department=department,
                hospital=hospital,
                slot_id=int(selected_slot["id"]),
            )

            await redis_client.update_session(
                phone,
                state="APT_COMPLETE",
                flow="APPOINTMENT",
                data={"appointment_id": appointment.id},
            )
            await redis_client.delete_session(phone)

            await wati_client.send_appointment_confirmation(
                phone=phone,
                name=patient.name,
                hospital=hospital,
                datetime=appointment.appointment_datetime.strftime("%d-%b-%Y %I:%M %p"),
                doctor=doctor_name,
                dept=department,
                apt_id=str(appointment.id),
            )
            return

        await wati_client.send_session_message(phone, "Unexpected input. Please choose a valid option from the list.")
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Appointment flow failed for {}: {}", phone, exc)
        raise


# Backward-compatible aliases.
start_appointment_flow = start
handle_appointment_step = handle
