"""Async MySQL access layer and repository-style operations."""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.exceptions import DatabaseException
from app.core.logger import get_logger
from app.models import Base
from app.models.appointment import (
    Appointment,
    AppointmentStatusEnum,
    ChiefComplaint,
    Department,
    Doctor,
    Slot,
    Waitlist,
)
from app.models.message_log import MessageLog
from app.models.patient import Patient

log = get_logger()


class MySQLClient:
    """Centralized MySQL operations for all domain workflows."""

    def __init__(self) -> None:
        self._engine = None
        self._session_factory: async_sessionmaker[AsyncSession] | None = None

    async def connect(self) -> None:
        """Create async engine and validate DB connectivity."""

        settings = get_settings()
        try:
            self._engine = create_async_engine(settings.mysql_async_dsn, pool_pre_ping=True)
            self._session_factory = async_sessionmaker(self._engine, expire_on_commit=False)
            async with self._engine.begin() as conn:
                await conn.run_sync(lambda _: None)
            log.info("Connected to MySQL at {}:{}", settings.mysql_host, settings.mysql_port)
        except SQLAlchemyError as exc:
            log.exception("MySQL connection failed: {}", exc)
            raise DatabaseException("MySQL connection failed") from exc
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Unexpected MySQL connection failure: {}", exc)
            raise DatabaseException("Unexpected MySQL connection failure") from exc

    async def close(self) -> None:
        """Dispose SQLAlchemy engine and release DB connections."""

        try:
            if self._engine is not None:
                await self._engine.dispose()
                log.info("MySQL connection closed")
        except SQLAlchemyError as exc:
            log.exception("Error while closing MySQL engine: {}", exc)
            raise DatabaseException("Failed to close MySQL engine") from exc
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Unexpected MySQL close failure: {}", exc)
            raise DatabaseException("Unexpected MySQL close failure") from exc

    async def ping(self) -> bool:
        """Return MySQL health state by opening a short session."""

        try:
            async with self.get_session() as _:
                return True
        except DatabaseException as exc:
            log.warning("MySQL ping failed: {}", exc)
            return False

    @asynccontextmanager
    async def get_session(self):
        """Provide a transaction-capable AsyncSession context manager."""

        if self._session_factory is None:
            raise DatabaseException("MySQL session factory is not initialized")

        session = self._session_factory()
        try:
            yield session
            await session.commit()
        except SQLAlchemyError as exc:
            await session.rollback()
            log.exception("MySQL session transaction failed: {}", exc)
            raise DatabaseException("Database transaction failed") from exc
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

    async def create_tables(self) -> None:
        """Create all model tables (useful for local setup scripts)."""

        if self._engine is None:
            raise DatabaseException("MySQL engine is not initialized")
        try:
            async with self._engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        except SQLAlchemyError as exc:
            log.exception("Failed to create tables: {}", exc)
            raise DatabaseException("Failed to create database tables") from exc
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Unexpected table creation failure: {}", exc)
            raise DatabaseException("Unexpected table creation failure") from exc

    # -------------------------
    # Patient operations
    # -------------------------
    async def create_patient(self, data: dict[str, Any]) -> Patient:
        """Create a new patient record."""

        try:
            async with self.get_session() as session:
                patient = Patient(**data)
                session.add(patient)
                await session.flush()
                await session.refresh(patient)
                return patient
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to create patient: {}", exc)
            raise DatabaseException("Failed to create patient") from exc

    async def get_patient_by_phone(self, phone: str) -> Patient | None:
        """Fetch patient by phone number."""

        try:
            async with self.get_session() as session:
                result = await session.execute(select(Patient).where(Patient.phone == phone))
                return result.scalar_one_or_none()
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch patient by phone {}: {}", phone, exc)
            raise DatabaseException("Failed to fetch patient by phone") from exc

    async def get_patient_by_id(self, id: int) -> Patient | None:
        """Fetch patient by primary key."""

        try:
            async with self.get_session() as session:
                return await session.get(Patient, id)
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch patient by id {}: {}", id, exc)
            raise DatabaseException("Failed to fetch patient by id") from exc

    async def update_patient(self, id: int, data: dict[str, Any]) -> Patient | None:
        """Update patient fields and return updated entity."""

        try:
            async with self.get_session() as session:
                patient = await session.get(Patient, id)
                if patient is None:
                    return None
                for key, value in data.items():
                    if hasattr(patient, key):
                        setattr(patient, key, value)
                patient.updated_at = datetime.utcnow()
                await session.flush()
                await session.refresh(patient)
                return patient
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to update patient {}: {}", id, exc)
            raise DatabaseException("Failed to update patient") from exc

    # -------------------------
    # Appointment operations
    # -------------------------
    async def create_appointment(self, data: dict[str, Any]) -> Appointment:
        """Create an appointment record."""

        try:
            async with self.get_session() as session:
                appointment = Appointment(**data)
                session.add(appointment)
                await session.flush()
                await session.refresh(appointment)
                return appointment
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to create appointment: {}", exc)
            raise DatabaseException("Failed to create appointment") from exc

    async def get_appointment_by_id(self, id: int) -> Appointment | None:
        """Fetch appointment by primary key."""

        try:
            async with self.get_session() as session:
                return await session.get(Appointment, id)
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch appointment by id {}: {}", id, exc)
            raise DatabaseException("Failed to fetch appointment by id") from exc

    async def get_appointments_by_patient(self, patient_id: int) -> list[Appointment]:
        """Fetch all appointments for a patient."""

        try:
            async with self.get_session() as session:
                result = await session.execute(
                    select(Appointment)
                    .where(Appointment.patient_id == patient_id)
                    .order_by(Appointment.appointment_datetime.desc())
                )
                return list(result.scalars().all())
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch appointments by patient {}: {}", patient_id, exc)
            raise DatabaseException("Failed to fetch appointments by patient") from exc

    async def update_appointment_status(self, id: int, status: str) -> Appointment | None:
        """Update appointment status and return updated record."""

        try:
            async with self.get_session() as session:
                appointment = await session.get(Appointment, id)
                if appointment is None:
                    return None
                appointment.status = status  # type: ignore[assignment]
                appointment.updated_at = datetime.utcnow()
                await session.flush()
                await session.refresh(appointment)
                return appointment
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to update appointment status for {}: {}", id, exc)
            raise DatabaseException("Failed to update appointment status") from exc

    async def get_upcoming_appointments(self, hours_ahead: int) -> list[Appointment]:
        """Fetch appointments in the upcoming time window for scheduler jobs."""

        start_time = datetime.utcnow()
        end_time = start_time + timedelta(hours=hours_ahead)
        upcoming_statuses = [
            AppointmentStatusEnum.BOOKED.value,
            AppointmentStatusEnum.CONFIRMED.value,
            AppointmentStatusEnum.RESCHEDULED.value,
        ]

        try:
            async with self.get_session() as session:
                result = await session.execute(
                    select(Appointment)
                    .where(Appointment.appointment_datetime >= start_time)
                    .where(Appointment.appointment_datetime <= end_time)
                    .where(Appointment.status.in_(upcoming_statuses))
                    .order_by(Appointment.appointment_datetime.asc())
                )
                return list(result.scalars().all())
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch upcoming appointments: {}", exc)
            raise DatabaseException("Failed to fetch upcoming appointments") from exc

    async def get_appointments_in_window(
        self,
        start_time: datetime,
        end_time: datetime,
        statuses: list[str],
    ) -> list[Appointment]:
        """Fetch appointments between two timestamps filtered by statuses."""

        try:
            async with self.get_session() as session:
                result = await session.execute(
                    select(Appointment)
                    .where(Appointment.appointment_datetime >= start_time)
                    .where(Appointment.appointment_datetime <= end_time)
                    .where(Appointment.status.in_(statuses))
                    .order_by(Appointment.appointment_datetime.asc())
                )
                return list(result.scalars().all())
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch appointments in window: {}", exc)
            raise DatabaseException("Failed to fetch appointments in window") from exc

    async def get_appointments_before(
        self,
        before_time: datetime,
        statuses: list[str],
    ) -> list[Appointment]:
        """Fetch appointments before a timestamp filtered by statuses."""

        try:
            async with self.get_session() as session:
                result = await session.execute(
                    select(Appointment)
                    .where(Appointment.appointment_datetime < before_time)
                    .where(Appointment.status.in_(statuses))
                    .order_by(Appointment.appointment_datetime.asc())
                )
                return list(result.scalars().all())
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch appointments before timestamp: {}", exc)
            raise DatabaseException("Failed to fetch appointments before timestamp") from exc

    async def get_appointments_without_chief_complaint(
        self,
        start_time: datetime,
        end_time: datetime,
        statuses: list[str],
    ) -> list[Appointment]:
        """Fetch appointments in window where no chief complaint exists yet."""

        try:
            async with self.get_session() as session:
                result = await session.execute(
                    select(Appointment)
                    .outerjoin(ChiefComplaint, ChiefComplaint.appointment_id == Appointment.id)
                    .where(Appointment.appointment_datetime >= start_time)
                    .where(Appointment.appointment_datetime <= end_time)
                    .where(Appointment.status.in_(statuses))
                    .where(ChiefComplaint.id.is_(None))
                    .order_by(Appointment.appointment_datetime.asc())
                )
                return list(result.scalars().all())
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch appointments without chief complaint: {}", exc)
            raise DatabaseException("Failed to fetch appointments without chief complaint") from exc

    async def get_missed_appointments(self) -> list[Appointment]:
        """Fetch past appointments that are not completed/cancelled/missed."""

        now = datetime.utcnow()
        completed_states = [
            AppointmentStatusEnum.CANCELLED.value,
            AppointmentStatusEnum.COMPLETED.value,
            AppointmentStatusEnum.MISSED.value,
        ]

        try:
            async with self.get_session() as session:
                result = await session.execute(
                    select(Appointment)
                    .where(Appointment.appointment_datetime < now)
                    .where(~Appointment.status.in_(completed_states))
                    .order_by(Appointment.appointment_datetime.asc())
                )
                return list(result.scalars().all())
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch missed appointments: {}", exc)
            raise DatabaseException("Failed to fetch missed appointments") from exc

    # -------------------------
    # Doctor/slot operations
    # -------------------------
    async def get_departments(self) -> list[Department]:
        """Fetch available departments."""

        try:
            async with self.get_session() as session:
                result = await session.execute(select(Department).order_by(Department.name.asc()))
                return list(result.scalars().all())
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch departments: {}", exc)
            raise DatabaseException("Failed to fetch departments") from exc

    async def get_doctors_by_department(self, dept: str) -> list[Doctor]:
        """Fetch available doctors for a department."""

        try:
            async with self.get_session() as session:
                result = await session.execute(
                    select(Doctor)
                    .where(Doctor.department == dept)
                    .where(Doctor.available.is_(True))
                    .order_by(Doctor.name.asc())
                )
                return list(result.scalars().all())
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch doctors for {}: {}", dept, exc)
            raise DatabaseException("Failed to fetch doctors by department") from exc

    async def get_available_slots(self, doctor_id: int) -> list[Slot]:
        """Fetch unbooked future slots for a doctor."""

        try:
            async with self.get_session() as session:
                result = await session.execute(
                    select(Slot)
                    .where(Slot.doctor_id == doctor_id)
                    .where(Slot.is_booked.is_(False))
                    .where(Slot.slot_datetime >= datetime.utcnow())
                    .order_by(Slot.slot_datetime.asc())
                )
                return list(result.scalars().all())
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch available slots for doctor {}: {}", doctor_id, exc)
            raise DatabaseException("Failed to fetch available slots") from exc

    async def book_slot(self, slot_id: int, appointment_id: int) -> Slot | None:
        """Mark a slot as booked and map it to an appointment."""

        try:
            async with self.get_session() as session:
                slot = await session.get(Slot, slot_id)
                if slot is None:
                    return None
                slot.is_booked = True
                slot.appointment_id = appointment_id
                await session.flush()
                await session.refresh(slot)
                return slot
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to book slot {}: {}", slot_id, exc)
            raise DatabaseException("Failed to book slot") from exc

    # -------------------------
    # Message log operations
    # -------------------------
    async def log_message(self, data: dict[str, Any] | None = None, **kwargs: Any) -> MessageLog:
        """Persist message event logs for inbound and outbound traffic."""

        payload = data or kwargs
        try:
            async with self.get_session() as session:
                row = MessageLog(**payload)
                session.add(row)
                await session.flush()
                await session.refresh(row)
                return row
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to log message: {}", exc)
            raise DatabaseException("Failed to persist message log") from exc

    async def update_message_status_by_wati_id(self, wati_message_id: str, status: str) -> MessageLog | None:
        """Update message delivery state using WATI message id."""

        try:
            async with self.get_session() as session:
                result = await session.execute(
                    select(MessageLog)
                    .where(MessageLog.wati_message_id == wati_message_id)
                    .order_by(MessageLog.id.desc())
                )
                row = result.scalars().first()
                if row is None:
                    return None
                row.status = status  # type: ignore[assignment]
                await session.flush()
                await session.refresh(row)
                return row
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to update message status for wati id {}: {}", wati_message_id, exc)
            raise DatabaseException("Failed to update message status") from exc

    async def update_message_status(self, wati_message_id: str, status: str) -> MessageLog | None:
        """Backward-compatible alias for message status update by WATI id."""

        return await self.update_message_status_by_wati_id(wati_message_id, status)

    async def has_template_log(
        self,
        phone: str,
        template_name: str,
        start_time: datetime,
        end_time: datetime,
        contains_text: str | None = None,
    ) -> bool:
        """Check if a template message log already exists in a time range."""

        try:
            async with self.get_session() as session:
                query = (
                    select(MessageLog)
                    .where(MessageLog.phone == phone)
                    .where(MessageLog.direction == "outbound")
                    .where(MessageLog.template_name == template_name)
                    .where(MessageLog.created_at >= start_time)
                    .where(MessageLog.created_at <= end_time)
                    .order_by(MessageLog.id.desc())
                )
                if contains_text:
                    query = query.where(MessageLog.message_body.contains(contains_text))
                result = await session.execute(query)
                return result.scalars().first() is not None
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to query template message log existence: {}", exc)
            raise DatabaseException("Failed to query template message log existence") from exc

    async def log_message_legacy(self, **kwargs: Any) -> MessageLog:
        """Backward-compatible keyword-based message logging."""

        return await self.log_message(kwargs)

    # -------------------------
    # Chief complaint operations
    # -------------------------
    async def save_chief_complaint(
        self,
        data: dict[str, Any] | int,
        complaint_text: str | None = None,
        appointment_id: int | None = None,
    ) -> ChiefComplaint:
        """Persist chief complaint entry."""

        payload = data
        if isinstance(data, int):
            payload = {
                "patient_id": data,
                "appointment_id": appointment_id,
                "complaint_text": complaint_text,
            }

        try:
            async with self.get_session() as session:
                complaint = ChiefComplaint(**payload)
                session.add(complaint)
                await session.flush()
                await session.refresh(complaint)
                return complaint
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to save chief complaint: {}", exc)
            raise DatabaseException("Failed to save chief complaint") from exc

    async def save_chief_complaint_legacy(
        self,
        patient_id: int,
        complaint_text: str,
        appointment_id: int | None = None,
    ) -> ChiefComplaint:
        """Backward-compatible complaint API used by existing conversation layer."""

        return await self.save_chief_complaint(
            {
                "patient_id": patient_id,
                "appointment_id": appointment_id,
                "complaint_text": complaint_text,
            }
        )

    # -------------------------
    # Waitlist operations
    # -------------------------
    async def add_to_waitlist(self, data: dict[str, Any]) -> Waitlist:
        """Create waitlist entry."""

        try:
            async with self.get_session() as session:
                entry = Waitlist(**data)
                session.add(entry)
                await session.flush()
                await session.refresh(entry)
                return entry
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to add waitlist entry: {}", exc)
            raise DatabaseException("Failed to add patient to waitlist") from exc

    async def update_waitlist_status(self, id: int, status: str) -> Waitlist | None:
        """Update waitlist status and return updated row."""

        try:
            async with self.get_session() as session:
                entry = await session.get(Waitlist, id)
                if entry is None:
                    return None
                entry.status = status  # type: ignore[assignment]
                await session.flush()
                await session.refresh(entry)
                return entry
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to update waitlist status for {}: {}", id, exc)
            raise DatabaseException("Failed to update waitlist status") from exc

    # -------------------------
    # Compatibility helpers
    # -------------------------
    async def upsert_patient(self, payload: dict[str, Any]) -> Patient:
        """Backward-compatible wrapper for existing flows."""

        try:
            existing = await self.get_patient_by_phone(str(payload.get("phone", "")))
            if existing is not None:
                updated = await self.update_patient(existing.id, payload)
                if updated is None:
                    raise DatabaseException("Patient update failed during upsert")
                return updated
            return await self.create_patient(payload)
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to upsert patient: {}", exc)
            raise DatabaseException("Failed to upsert patient") from exc

    async def list_departments(self) -> list[Department]:
        """Backward-compatible alias for get_departments."""

        return await self.get_departments()

    async def list_doctors_by_department(self, department: str) -> list[Doctor]:
        """Backward-compatible alias for get_doctors_by_department."""

        return await self.get_doctors_by_department(department)

    async def list_open_slots(self, doctor_id: int) -> list[Slot]:
        """Backward-compatible alias for get_available_slots."""

        return await self.get_available_slots(doctor_id)

    async def book_appointment(
        self,
        patient_id: int,
        doctor_name: str,
        department: str,
        hospital: str,
        slot_id: int,
    ) -> Appointment:
        """Backward-compatible booking helper used by current conversation layer."""

        try:
            appointment = await self.create_appointment(
                {
                    "patient_id": patient_id,
                    "doctor_name": doctor_name,
                    "department": department,
                    "hospital": hospital,
                    "appointment_datetime": (await self.get_slot_datetime(slot_id)),
                    "status": AppointmentStatusEnum.BOOKED.value,
                }
            )
            booked_slot = await self.book_slot(slot_id, appointment.id)
            if booked_slot is None:
                raise DatabaseException("Slot not found")
            return appointment
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to book appointment: {}", exc)
            raise DatabaseException("Failed to book appointment") from exc

    async def get_slot_datetime(self, slot_id: int) -> datetime:
        """Fetch slot datetime for backward-compatible booking helper."""

        try:
            async with self.get_session() as session:
                slot = await session.get(Slot, slot_id)
                if slot is None:
                    raise DatabaseException("Slot not found")
                return slot.slot_datetime
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch slot datetime: {}", exc)
            raise DatabaseException("Failed to fetch slot datetime") from exc

    async def get_session_doctor_id(self, slot_id: int) -> int:
        """Fetch slot doctor id for backward-compatible helper."""

        try:
            async with self.get_session() as session:
                slot = await session.get(Slot, slot_id)
                if slot is None:
                    raise DatabaseException("Slot not found")
                return int(slot.doctor_id)
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to fetch slot doctor id: {}", exc)
            raise DatabaseException("Failed to fetch slot doctor id") from exc


mysql_client = MySQLClient()
