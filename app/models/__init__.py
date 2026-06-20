"""SQLAlchemy model base and model imports for metadata discovery."""

from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase


class Base(AsyncAttrs, DeclarativeBase):
    """Declarative base class for all ORM models."""


from app.models.appointment import Appointment, ChiefComplaint, Department, Doctor, Slot, Waitlist
from app.models.message_log import MessageLog
from app.models.patient import Patient

__all__ = [
    "Base",
    "Patient",
    "Appointment",
    "ChiefComplaint",
    "MessageLog",
    "Waitlist",
    "Doctor",
    "Department",
    "Slot",
]
