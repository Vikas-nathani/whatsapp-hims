"""APScheduler jobs for reminders and follow-up workflows."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.core.logger import get_logger
from app.services.mysql_client import mysql_client
from app.services.redis_client import redis_client
from app.services.wati import wati_client

log = get_logger()
scheduler: AsyncIOScheduler | None = None


def _utc_now() -> datetime:
    """Return current UTC time as timezone-aware datetime."""

    return datetime.now(tz=timezone.utc)


def _start_of_day(base: datetime) -> datetime:
    """Return UTC day start for provided datetime."""

    return datetime.combine(base.date(), time.min, tzinfo=timezone.utc)


def _end_of_day(base: datetime) -> datetime:
    """Return UTC day end for provided datetime."""

    return datetime.combine(base.date(), time.max, tzinfo=timezone.utc)


async def appointment_reminder_job() -> None:
    """Send reminders for appointments scheduled roughly 24 hours ahead."""

    started_at = _utc_now()
    processed = 0
    sent = 0
    failed = 0
    log.info("appointment_reminder_job started at {}", started_at.isoformat())

    try:
        window_start = started_at + timedelta(hours=23)
        window_end = started_at + timedelta(hours=25)
        appointments = await mysql_client.get_appointments_in_window(
            start_time=window_start.replace(tzinfo=None),
            end_time=window_end.replace(tzinfo=None),
            statuses=["booked", "confirmed"],
        )

        day_start = _start_of_day(started_at).replace(tzinfo=None)
        day_end = _end_of_day(started_at).replace(tzinfo=None)

        for appointment in appointments:
            processed += 1
            try:
                patient = await mysql_client.get_patient_by_id(appointment.patient_id)
                if patient is None:
                    log.warning("Skipping reminder for appointment {}: patient not found", appointment.id)
                    continue

                already_sent = await mysql_client.has_template_log(
                    phone=patient.phone,
                    template_name="appointment_reminder",
                    start_time=day_start,
                    end_time=day_end,
                    contains_text=f'"value": "{appointment.id}"',
                )
                if already_sent:
                    continue

                await wati_client.send_appointment_reminder(
                    phone=patient.phone,
                    name=patient.name,
                    hospital=appointment.hospital,
                    datetime=appointment.appointment_datetime.strftime("%d-%b-%Y %I:%M %p"),
                    doctor=appointment.doctor_name,
                    dept=appointment.department,
                    apt_id=str(appointment.id),
                )
                sent += 1
            except Exception as exc:  # pylint: disable=broad-except
                failed += 1
                log.exception(
                    "appointment_reminder_job failed for appointment {}: {}",
                    appointment.id,
                    exc,
                )
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("appointment_reminder_job failed to execute: {}", exc)
    finally:
        log.info(
            "appointment_reminder_job finished: processed={} sent={} failed={}",
            processed,
            sent,
            failed,
        )


async def missed_appointment_job() -> None:
    """Mark past booked appointments as missed and notify patients."""

    started_at = _utc_now()
    processed = 0
    sent = 0
    failed = 0
    log.info("missed_appointment_job started at {}", started_at.isoformat())

    try:
        today_start = _start_of_day(started_at)
        appointments = await mysql_client.get_appointments_in_window(
            start_time=today_start.replace(tzinfo=None),
            end_time=started_at.replace(tzinfo=None),
            statuses=["booked"],
        )

        day_start = _start_of_day(started_at).replace(tzinfo=None)
        day_end = _end_of_day(started_at).replace(tzinfo=None)

        for appointment in appointments:
            processed += 1
            try:
                updated = await mysql_client.update_appointment_status(appointment.id, "missed")
                if updated is None:
                    continue

                patient = await mysql_client.get_patient_by_id(appointment.patient_id)
                if patient is None:
                    log.warning("Skipping missed notification for appointment {}: patient not found", appointment.id)
                    continue

                already_sent = await mysql_client.has_template_log(
                    phone=patient.phone,
                    template_name="missed_appointment",
                    start_time=day_start,
                    end_time=day_end,
                    contains_text=f'"value": "{appointment.id}"',
                )
                if already_sent:
                    continue

                await wati_client.send_missed_appointment(
                    phone=patient.phone,
                    name=patient.name,
                    doctor=appointment.doctor_name,
                    apt_date=appointment.appointment_datetime.strftime("%d-%b-%Y %I:%M %p"),
                    hospital=appointment.hospital,
                    apt_id=str(appointment.id),
                )
                sent += 1
            except Exception as exc:  # pylint: disable=broad-except
                failed += 1
                log.exception("missed_appointment_job failed for appointment {}: {}", appointment.id, exc)
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("missed_appointment_job failed to execute: {}", exc)
    finally:
        log.info(
            "missed_appointment_job finished: processed={} sent={} failed={}",
            processed,
            sent,
            failed,
        )


async def pre_appointment_chief_complaint_job() -> None:
    """Prompt for chief complaint one day before appointment and set conversation state."""

    started_at = _utc_now()
    processed = 0
    sent = 0
    failed = 0
    log.info("pre_appointment_chief_complaint_job started at {}", started_at.isoformat())

    try:
        tomorrow = started_at + timedelta(days=1)
        tomorrow_start = _start_of_day(tomorrow)
        tomorrow_end = _end_of_day(tomorrow)

        appointments = await mysql_client.get_appointments_without_chief_complaint(
            start_time=tomorrow_start.replace(tzinfo=None),
            end_time=tomorrow_end.replace(tzinfo=None),
            statuses=["booked", "confirmed"],
        )

        day_start = _start_of_day(started_at).replace(tzinfo=None)
        day_end = _end_of_day(started_at).replace(tzinfo=None)

        for appointment in appointments:
            processed += 1
            try:
                patient = await mysql_client.get_patient_by_id(appointment.patient_id)
                if patient is None:
                    log.warning("Skipping chief complaint prompt for appointment {}: patient not found", appointment.id)
                    continue

                already_sent = await mysql_client.has_template_log(
                    phone=patient.phone,
                    template_name="pre_appointment_chief_complaint",
                    start_time=day_start,
                    end_time=day_end,
                    contains_text=f'"value": "{appointment.appointment_datetime.strftime("%d-%b-%Y %I:%M %p")}"',
                )
                if already_sent:
                    continue

                await wati_client.send_pre_appointment_chief_complaint(
                    phone=patient.phone,
                    name=patient.name,
                    doctor=appointment.doctor_name,
                    datetime=appointment.appointment_datetime.strftime("%d-%b-%Y %I:%M %p"),
                )

                await redis_client.update_session(
                    phone=patient.phone,
                    state="CC_AWAITING_COMPLAINT",
                    flow="CHIEF_COMPLAINT",
                    data={"appointment_id": appointment.id},
                )
                sent += 1
            except Exception as exc:  # pylint: disable=broad-except
                failed += 1
                log.exception(
                    "pre_appointment_chief_complaint_job failed for appointment {}: {}",
                    appointment.id,
                    exc,
                )
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("pre_appointment_chief_complaint_job failed to execute: {}", exc)
    finally:
        log.info(
            "pre_appointment_chief_complaint_job finished: processed={} sent={} failed={}",
            processed,
            sent,
            failed,
        )


async def feedback_request_job() -> None:
    """Send feedback request to patients who visited yesterday."""

    started_at = _utc_now()
    processed = 0
    sent = 0
    failed = 0
    log.info("feedback_request_job started at {}", started_at.isoformat())

    try:
        today_start = _start_of_day(started_at)
        yesterday_start = today_start - timedelta(days=1)

        appointments = await mysql_client.get_appointments_in_window(
            start_time=yesterday_start.replace(tzinfo=None),
            end_time=today_start.replace(tzinfo=None),
            statuses=["completed", "confirmed"],
        )

        day_start = _start_of_day(started_at).replace(tzinfo=None)
        day_end = _end_of_day(started_at).replace(tzinfo=None)

        for appointment in appointments:
            processed += 1
            try:
                patient = await mysql_client.get_patient_by_id(appointment.patient_id)
                if patient is None:
                    log.warning("Skipping feedback request for appointment {}: patient not found", appointment.id)
                    continue

                already_sent = await mysql_client.has_template_log(
                    phone=patient.phone,
                    template_name="feedback_request",
                    start_time=day_start,
                    end_time=day_end,
                    contains_text=f'"value": "{appointment.doctor_name}"',
                )
                if already_sent:
                    continue

                await wati_client.send_feedback_request(
                    phone=patient.phone,
                    name=patient.name,
                    doctor=appointment.doctor_name,
                    hospital=appointment.hospital,
                )
                sent += 1
            except Exception as exc:  # pylint: disable=broad-except
                failed += 1
                log.exception("feedback_request_job failed for appointment {}: {}", appointment.id, exc)
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("feedback_request_job failed to execute: {}", exc)
    finally:
        log.info(
            "feedback_request_job finished: processed={} sent={} failed={}",
            processed,
            sent,
            failed,
        )


async def session_cleanup_job() -> None:
    """Log cleanup check and optionally report orphaned sessions."""

    log.info("session_cleanup_job started at {}", _utc_now().isoformat())
    try:
        orphaned_count = await redis_client.count_orphaned_sessions(older_than_seconds=7200)
        log.info(
            "Session cleanup check - Redis handles TTL expiry (orphaned_sessions_older_than_2h={})",
            orphaned_count,
        )
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("session_cleanup_job failed: {}", exc)


async def start_scheduler() -> AsyncIOScheduler:
    """Create, register, and start scheduler jobs."""

    global scheduler  # pylint: disable=global-statement

    if scheduler is not None and scheduler.running:
        return scheduler

    scheduler = AsyncIOScheduler(timezone="UTC")

    scheduler.add_job(appointment_reminder_job, "cron", hour=8, minute=0, id="appointment_reminder_job")
    scheduler.add_job(pre_appointment_chief_complaint_job, "cron", hour=18, minute=0, id="pre_appointment_chief_complaint_job")
    scheduler.add_job(missed_appointment_job, "cron", hour=19, minute=0, id="missed_appointment_job")
    scheduler.add_job(feedback_request_job, "cron", hour=20, minute=0, id="feedback_request_job")
    scheduler.add_job(session_cleanup_job, "cron", minute=0, id="session_cleanup_job")

    scheduler.start()
    for job in scheduler.get_jobs():
        log.info("Registered scheduler job id={} trigger={}", job.id, job.trigger)
    log.info("Scheduler started")
    return scheduler


def stop_scheduler() -> None:
    """Shutdown scheduler gracefully."""

    global scheduler  # pylint: disable=global-statement

    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
        log.info("Scheduler stopped")
