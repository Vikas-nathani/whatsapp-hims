"""Internal service APIs for operations and manual messaging triggers."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db_session
from app.core.exceptions import DatabaseException, WATIException
from app.core.logger import get_logger
from app.services.mysql_client import mysql_client
from app.services.redis_client import redis_client
from app.services.wati import wati_client

router = APIRouter(tags=["internal"])
log = get_logger()


class AppointmentConfirmationRequest(BaseModel):
    """Request model for appointment confirmation template trigger."""

    phone: str = Field(min_length=8, max_length=20)
    name: str
    hospital: str
    datetime: str
    doctor: str
    dept: str
    apt_id: str


class DischargeSummaryRequest(BaseModel):
    """Request model for discharge summary template trigger."""

    phone: str = Field(min_length=8, max_length=20)
    name: str
    hospital: str
    discharge_date: str
    doctor: str
    dept: str
    apt_id: str


class LabReportReadyRequest(BaseModel):
    """Request model for lab report ready template trigger."""

    phone: str = Field(min_length=8, max_length=20)
    name: str
    test_name: str
    date: str
    hospital: str
    report_id: str


class BillingSummaryRequest(BaseModel):
    """Request model for billing summary template trigger."""

    phone: str = Field(min_length=8, max_length=20)
    name: str
    hospital: str
    bill_id: str
    amount: str
    date: str


class ReferralNotificationRequest(BaseModel):
    """Request model for referral notification template trigger."""

    phone: str = Field(min_length=8, max_length=20)
    name: str
    referred_by: str
    referred_to: str
    dept: str
    hospital: str
    visit_by: str


class WaitlistNotificationRequest(BaseModel):
    """Request model for waitlist notification template trigger."""

    phone: str = Field(min_length=8, max_length=20)
    name: str
    doctor: str
    slot: str
    hospital: str
    dept: str


@router.get("/health")
async def health() -> dict:
    """Return application and dependency health state."""

    try:
        redis_ok = await redis_client.ping()
        mysql_ok = await mysql_client.ping()
        overall = "ok" if redis_ok and mysql_ok else "degraded"

        return {
            "status": overall,
            "dependencies": {
                "redis": "ok" if redis_ok else "down",
                "mysql": "ok" if mysql_ok else "down",
            },
        }
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Health endpoint failed: {}", exc)
        return {
            "status": "down",
            "dependencies": {
                "redis": "unknown",
                "mysql": "unknown",
            },
        }


@router.post("/send/appointment-confirmation", status_code=status.HTTP_200_OK)
async def send_appointment_confirmation(
    body: AppointmentConfirmationRequest,
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    """Trigger appointment confirmation template manually."""

    _ = db
    try:
        response = await wati_client.send_appointment_confirmation(
            phone=body.phone,
            name=body.name,
            hospital=body.hospital,
            datetime=body.datetime,
            doctor=body.doctor,
            dept=body.dept,
            apt_id=body.apt_id,
        )
        return {"status": "sent", "response": response}
    except WATIException as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc


@router.post("/send/discharge-summary", status_code=status.HTTP_200_OK)
async def send_discharge_summary(
    body: DischargeSummaryRequest,
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    """Trigger discharge summary template manually."""

    _ = db
    try:
        response = await wati_client.send_discharge_summary(
            phone=body.phone,
            name=body.name,
            hospital=body.hospital,
            discharge_date=body.discharge_date,
            doctor=body.doctor,
            dept=body.dept,
            apt_id=body.apt_id,
        )
        return {"status": "sent", "response": response}
    except WATIException as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc


@router.post("/send/lab-report-ready", status_code=status.HTTP_200_OK)
async def send_lab_report_ready(
    body: LabReportReadyRequest,
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    """Trigger lab report ready template manually."""

    _ = db
    try:
        response = await wati_client.send_lab_report_ready(
            phone=body.phone,
            name=body.name,
            test_name=body.test_name,
            date=body.date,
            hospital=body.hospital,
            report_id=body.report_id,
        )
        return {"status": "sent", "response": response}
    except WATIException as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc


@router.post("/send/billing-summary", status_code=status.HTTP_200_OK)
async def send_billing_summary(
    body: BillingSummaryRequest,
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    """Trigger billing summary template manually."""

    _ = db
    try:
        response = await wati_client.send_billing_summary(
            phone=body.phone,
            name=body.name,
            hospital=body.hospital,
            bill_id=body.bill_id,
            amount=body.amount,
            date=body.date,
        )
        return {"status": "sent", "response": response}
    except WATIException as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc


@router.post("/send/referral-notification", status_code=status.HTTP_200_OK)
async def send_referral_notification(
    body: ReferralNotificationRequest,
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    """Trigger referral notification template manually."""

    _ = db
    try:
        response = await wati_client.send_referral_notification(
            phone=body.phone,
            name=body.name,
            referred_by=body.referred_by,
            referred_to=body.referred_to,
            dept=body.dept,
            hospital=body.hospital,
            visit_by=body.visit_by,
        )
        return {"status": "sent", "response": response}
    except WATIException as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc


@router.post("/send/waitlist-notification", status_code=status.HTTP_200_OK)
async def send_waitlist_notification(
    body: WaitlistNotificationRequest,
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    """Trigger waitlist notification template manually."""

    _ = db
    try:
        response = await wati_client.send_waitlist_notification(
            phone=body.phone,
            name=body.name,
            doctor=body.doctor,
            slot=body.slot,
            hospital=body.hospital,
            dept=body.dept,
        )
        return {"status": "sent", "response": response}
    except WATIException as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc


@router.get("/patients/{phone}", status_code=status.HTTP_200_OK)
async def get_patient(phone: str, db: AsyncSession = Depends(get_db_session)) -> dict:
    """Return patient details for the requested phone number."""

    _ = db
    try:
        patient = await mysql_client.get_patient_by_phone(phone)
        if patient is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

        return {
            "id": patient.id,
            "name": patient.name,
            "phone": patient.phone,
            "age": patient.age,
            "gender": patient.gender,
            "city": patient.city,
            "patient_ref_id": patient.patient_ref_id,
            "is_active": patient.is_active,
            "created_at": patient.created_at,
            "updated_at": patient.updated_at,
        }
    except HTTPException:
        raise
    except DatabaseException as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc


@router.get("/appointments/{phone}", status_code=status.HTTP_200_OK)
async def get_appointments(phone: str, db: AsyncSession = Depends(get_db_session)) -> dict:
    """Return all appointments for a patient by phone number."""

    _ = db
    try:
        patient = await mysql_client.get_patient_by_phone(phone)
        if patient is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

        appointments = await mysql_client.get_appointments_by_patient(patient.id)
        payload = [
            {
                "id": apt.id,
                "patient_id": apt.patient_id,
                "doctor_name": apt.doctor_name,
                "department": apt.department,
                "hospital": apt.hospital,
                "appointment_datetime": apt.appointment_datetime,
                "status": apt.status,
                "appointment_ref_id": apt.appointment_ref_id,
                "notes": apt.notes,
                "created_at": apt.created_at,
                "updated_at": apt.updated_at,
            }
            for apt in appointments
        ]
        return {"count": len(payload), "appointments": payload}
    except HTTPException:
        raise
    except DatabaseException as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
