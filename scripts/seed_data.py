"""Seed script for departments, doctors, and sample slots."""

import asyncio
from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, select

from app.core.config import get_settings
from app.core.exceptions import DatabaseException
from app.core.logger import configure_logger, get_logger
from app.models.appointment import Department, Doctor, Slot
from app.services.mysql_client import mysql_client

configure_logger()
log = get_logger()


async def _get_or_create_department(session, name: str, hospital: str) -> Department:
    """Return existing department or create a new one."""

    try:
        result = await session.execute(
            select(Department).where(and_(Department.name == name, Department.hospital == hospital))
        )
        department = result.scalar_one_or_none()
        if department is not None:
            return department

        department = Department(name=name, hospital=hospital)
        session.add(department)
        await session.flush()
        return department
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Failed to get/create department {}: {}", name, exc)
        raise DatabaseException("Failed to seed department") from exc


async def _get_or_create_doctor(session, name: str, department: str, hospital: str, qualification: str) -> Doctor:
    """Return existing doctor or create a new one."""

    try:
        result = await session.execute(select(Doctor).where(Doctor.name == name))
        doctor = result.scalar_one_or_none()
        if doctor is not None:
            return doctor

        doctor = Doctor(
            name=name,
            department=department,
            hospital=hospital,
            qualification=qualification,
            available=True,
        )
        session.add(doctor)
        await session.flush()
        return doctor
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Failed to get/create doctor {}: {}", name, exc)
        raise DatabaseException("Failed to seed doctor") from exc


async def _create_slots_for_doctor(session, doctor_id: int) -> None:
    """Create 7 days of slots at fixed times if missing."""

    slot_times = [time(10, 0), time(11, 0), time(12, 0), time(14, 0), time(15, 0)]
    today = date.today()

    try:
        for day_offset in range(7):
            day = today + timedelta(days=day_offset)
            for slot_time in slot_times:
                slot_dt = datetime.combine(day, slot_time)
                result = await session.execute(
                    select(Slot).where(and_(Slot.doctor_id == doctor_id, Slot.slot_datetime == slot_dt))
                )
                if result.scalar_one_or_none() is None:
                    session.add(Slot(doctor_id=doctor_id, slot_datetime=slot_dt, is_booked=False))
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Failed to create slots for doctor {}: {}", doctor_id, exc)
        raise DatabaseException("Failed to seed doctor slots") from exc


async def main() -> None:
    """Insert required departments, doctors, and next-7-day slots."""

    settings = get_settings()
    seed_map = {
        "Orthopaedics": [
            ("Dr. Arjun Menon", "MS Orthopaedics"),
            ("Dr. Priya Nair", "DNB Orthopaedics"),
        ],
        "Cardiology": [
            ("Dr. Rahul Iyer", "DM Cardiology"),
            ("Dr. Sneha Rao", "MD, DM Cardiology"),
        ],
        "General Medicine": [
            ("Dr. Karthik Anand", "MD General Medicine"),
            ("Dr. Meera Joseph", "MD Internal Medicine"),
        ],
    }

    try:
        await mysql_client.connect()
        async with mysql_client.get_session() as session:
            for department_name, doctors in seed_map.items():
                await _get_or_create_department(session, department_name, settings.hospital_name)

                for doctor_name, qualification in doctors:
                    doctor = await _get_or_create_doctor(
                        session,
                        doctor_name,
                        department_name,
                        settings.hospital_name,
                        qualification,
                    )
                    await _create_slots_for_doctor(session, doctor.id)

        log.info("Seed data applied successfully")
    except DatabaseException:
        raise
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Seed data insertion failed: {}", exc)
        raise DatabaseException("Seed data insertion failed") from exc
    finally:
        await mysql_client.close()


if __name__ == "__main__":
    asyncio.run(main())
