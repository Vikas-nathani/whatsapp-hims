"""Registration flow state handlers."""

from app.core.logger import get_logger
from app.services.mysql_client import mysql_client
from app.services.redis_client import redis_client
from app.services.wati import wati_client

log = get_logger()


def _clip_message(message: str, limit: int = 1000) -> str:
    """Trim oversized user content to a safe length."""

    trimmed = (message or "").strip()
    return trimmed[:limit]


async def start(phone: str) -> None:
    """Start registration by asking for full name."""

    try:
        await redis_client.set_session_flow(phone=phone, flow="REGISTRATION", initial_state="REG_AWAITING_NAME")
        await wati_client.send_session_message(
            phone,
            "Welcome! 👋 Let's get you registered.\n\nWhat is your full name?",
        )
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Failed to start registration for {}: {}", phone, exc)
        raise


async def handle(phone: str, message: str, session: dict) -> None:
    """Process step-wise registration state transitions."""

    try:
        state = session.get("state")
        incoming = _clip_message(message)
        data = dict(session.get("data", {}))

        if not incoming:
            await wati_client.send_session_message(phone, "I did not catch that. Please enter a valid response.")
            return

        if state == "REG_AWAITING_NAME":
            data["name"] = incoming[:100]
            await redis_client.update_session(phone, state="REG_AWAITING_AGE", flow="REGISTRATION", data=data)
            await wati_client.send_session_message(
                phone,
                f"Nice to meet you, {data['name']}! 😊\n\nWhat is your age?",
            )
            return

        if state == "REG_AWAITING_AGE":
            if not incoming.isdigit() or not (1 <= int(incoming) <= 120):
                await wati_client.send_session_message(phone, "Please enter a valid age (e.g., 28)")
                return

            data["age"] = int(incoming)
            await redis_client.update_session(phone, state="REG_AWAITING_GENDER", flow="REGISTRATION", data=data)
            await wati_client.send_session_message(
                phone,
                "What is your gender?\n\n1. Male\n2. Female\n3. Other",
            )
            return

        if state == "REG_AWAITING_GENDER":
            normalized = incoming.lower()
            mapping = {
                "1": "male",
                "male": "male",
                "2": "female",
                "female": "female",
                "3": "other",
                "other": "other",
            }
            if normalized not in mapping:
                await wati_client.send_session_message(
                    phone,
                    "Please choose a valid option:\n1. Male\n2. Female\n3. Other",
                )
                return

            data["gender"] = mapping[normalized]
            await redis_client.update_session(phone, state="REG_AWAITING_CITY", flow="REGISTRATION", data=data)
            await wati_client.send_session_message(phone, "Which city are you from?")
            return

        if state == "REG_AWAITING_CITY":
            data["city"] = incoming[:100]
            patient = await mysql_client.create_patient(
                {
                    "name": str(data.get("name", "Unknown"))[:100],
                    "phone": phone,
                    "age": data.get("age"),
                    "gender": data.get("gender"),
                    "city": data.get("city"),
                    "is_active": True,
                }
            )
            await redis_client.update_session(phone, state="REG_COMPLETE", flow="REGISTRATION", data=data)
            await redis_client.delete_session(phone)
            await wati_client.send_session_message(
                phone,
                f"🎉 You are now registered!\n\nYour Patient ID: P{patient.id}\n\nType 'Hi' anytime to book appointments.",
            )
            return

        await wati_client.send_session_message(phone, "Registration input not expected here. Let's continue registration.")
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Registration flow failed for {}: {}", phone, exc)
        raise


# Backward-compatible aliases.
start_registration = start
handle_registration_step = handle
