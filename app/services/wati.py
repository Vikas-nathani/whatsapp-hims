"""WATI API client wrappers for outbound messaging."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.exceptions import WATIException
from app.core.logger import get_logger
from app.services.mysql_client import mysql_client

log = get_logger()


class WATIClient:
    """Service class to send template and session messages via WATI."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def _base_url(self) -> str:
        """Return normalized WATI API endpoint."""

        return self.settings.wati_api_endpoint.rstrip("/")

    @property
    def _headers(self) -> dict[str, str]:
        """Return authenticated WATI request headers."""

        return {
            "Authorization": f"Bearer {self.settings.wati_access_token}",
            "Content-Type": "application/json",
        }

    async def _make_broadcast_name(self, template_name: str) -> str:
        """Generate unique broadcast name per request."""

        try:
            timestamp = datetime.now(tz=timezone.utc).strftime("%Y%m%d%H%M%S%f")
            return f"{template_name}_{timestamp}"
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to generate broadcast name for {}: {}", template_name, exc)
            raise WATIException("Failed to generate broadcast name") from exc

    async def _post_with_retry(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        """POST request with one retry on timeout or 5xx response."""

        last_exception: Exception | None = None

        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.post(endpoint, headers=self._headers, json=payload)

                if response.status_code >= 500 and attempt == 0:
                    log.warning(
                        "WATI server error {} on attempt {} for endpoint {}. Retrying once.",
                        response.status_code,
                        attempt + 1,
                        endpoint,
                    )
                    continue

                if response.status_code >= 400:
                    detail = response.text
                    raise WATIException(
                        f"WATI API error {response.status_code}: {detail}"
                    )

                try:
                    return response.json()
                except ValueError:
                    return {"raw_response": response.text}

            except httpx.TimeoutException as exc:
                last_exception = exc
                if attempt == 0:
                    log.warning("WATI timeout on attempt {} for endpoint {}. Retrying once.", attempt + 1, endpoint)
                    continue
                raise WATIException("WATI API timeout after retry") from exc
            except WATIException:
                raise
            except Exception as exc:  # pylint: disable=broad-except
                last_exception = exc
                if attempt == 0:
                    log.warning("WATI request failed on attempt {} for endpoint {}. Retrying once.", attempt + 1, endpoint)
                    continue
                raise WATIException("WATI API request failed") from exc

        raise WATIException("WATI API request failed") from last_exception

    async def _log_outgoing(
        self,
        phone: str,
        template_name: str | None,
        message_body: str,
        status: str,
        wati_message_id: str | None = None,
    ) -> None:
        """Write outbound message event into message_logs table."""

        try:
            await mysql_client.log_message(
                {
                    "phone": phone,
                    "direction": "outbound",
                    "template_name": template_name,
                    "message_body": message_body,
                    "status": status,
                    "wati_message_id": wati_message_id,
                }
            )
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to write outbound message log for {}: {}", phone, exc)

    async def _send_template(self, phone: str, template_name: str, parameters: list[dict[str, str]]) -> dict:
        """Send a template message to WATI and persist outbound message log."""

        payload = {
            "template_name": template_name,
            "broadcast_name": await self._make_broadcast_name(template_name),
            "parameters": parameters,
            "receivers": [{"whatsappNumber": phone}],
        }
        endpoint = f"{self._base_url}/api/v1/sendTemplateMessage"

        try:
            response_body = await self._post_with_retry(endpoint, payload)
            wati_message_id = str(
                response_body.get("messageId")
                or response_body.get("id")
                or response_body.get("result", {}).get("messageId", "")
            ).strip() or None
            await self._log_outgoing(
                phone=phone,
                template_name=template_name,
                message_body=json.dumps(payload),
                status="sent",
                wati_message_id=wati_message_id,
            )
            return response_body
        except WATIException as exc:
            await self._log_outgoing(
                phone=phone,
                template_name=template_name,
                message_body=json.dumps(payload),
                status="failed",
            )
            raise exc
        except Exception as exc:  # pylint: disable=broad-except
            await self._log_outgoing(
                phone=phone,
                template_name=template_name,
                message_body=json.dumps(payload),
                status="failed",
            )
            raise WATIException("Failed to send template message") from exc

    async def send_new_chat(self, phone: str, name: str) -> dict:
        """Send `new_chat_v1` auto-reply template."""

        try:
            return await self._send_template(phone, "new_chat_v1", [{"name": "1", "value": name}])
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send new chat template") from exc

    async def send_appointment_confirmation(
        self,
        phone: str,
        name: str,
        hospital: str,
        datetime: str,
        doctor: str,
        dept: str,
        apt_id: str,
    ) -> dict:
        """Send appointment confirmation template."""

        try:
            return await self._send_template(
                phone,
                "appointment_confirmation",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": hospital},
                    {"name": "3", "value": datetime},
                    {"name": "4", "value": doctor},
                    {"name": "5", "value": dept},
                    {"name": "6", "value": apt_id},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send appointment confirmation") from exc

    async def send_appointment_reminder(
        self,
        phone: str,
        name: str,
        hospital: str,
        datetime: str,
        doctor: str,
        dept: str,
        apt_id: str,
    ) -> dict:
        """Send appointment reminder template."""

        try:
            return await self._send_template(
                phone,
                "appointment_reminder",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": hospital},
                    {"name": "3", "value": datetime},
                    {"name": "4", "value": doctor},
                    {"name": "5", "value": dept},
                    {"name": "6", "value": apt_id},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send appointment reminder") from exc

    async def send_appointment_rescheduled(
        self,
        phone: str,
        name: str,
        hospital: str,
        new_datetime: str,
        doctor: str,
        dept: str,
        apt_id: str,
    ) -> dict:
        """Send appointment rescheduled template."""

        try:
            return await self._send_template(
                phone,
                "appointment_rescheduled",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": hospital},
                    {"name": "3", "value": new_datetime},
                    {"name": "4", "value": doctor},
                    {"name": "5", "value": dept},
                    {"name": "6", "value": apt_id},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send appointment rescheduled") from exc

    async def send_appointment_cancellation(
        self,
        phone: str,
        name: str,
        hospital: str,
        datetime: str,
        doctor: str,
        dept: str,
        apt_id: str,
    ) -> dict:
        """Send appointment cancellation template."""

        try:
            return await self._send_template(
                phone,
                "appointment_cancellation",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": hospital},
                    {"name": "3", "value": datetime},
                    {"name": "4", "value": doctor},
                    {"name": "5", "value": dept},
                    {"name": "6", "value": apt_id},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send appointment cancellation") from exc

    async def send_discharge_summary(
        self,
        phone: str,
        name: str,
        hospital: str,
        discharge_date: str,
        doctor: str,
        dept: str,
        apt_id: str,
    ) -> dict:
        """Send discharge summary template."""

        try:
            return await self._send_template(
                phone,
                "discharge_summary",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": hospital},
                    {"name": "3", "value": discharge_date},
                    {"name": "4", "value": doctor},
                    {"name": "5", "value": dept},
                    {"name": "6", "value": apt_id},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send discharge summary") from exc

    async def send_lab_report_ready(
        self,
        phone: str,
        name: str,
        test_name: str,
        date: str,
        hospital: str,
        report_id: str,
    ) -> dict:
        """Send lab report ready template."""

        try:
            return await self._send_template(
                phone,
                "lab_report_ready",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": test_name},
                    {"name": "3", "value": date},
                    {"name": "4", "value": hospital},
                    {"name": "5", "value": report_id},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send lab report ready") from exc

    async def send_billing_summary(
        self,
        phone: str,
        name: str,
        hospital: str,
        bill_id: str,
        amount: str,
        date: str,
    ) -> dict:
        """Send billing summary template."""

        try:
            return await self._send_template(
                phone,
                "billing_summary",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": hospital},
                    {"name": "3", "value": bill_id},
                    {"name": "4", "value": amount},
                    {"name": "5", "value": date},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send billing summary") from exc

    async def send_feedback_request(self, phone: str, name: str, doctor: str, hospital: str) -> dict:
        """Send feedback request template."""

        try:
            return await self._send_template(
                phone,
                "feedback_request",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": doctor},
                    {"name": "3", "value": hospital},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send feedback request") from exc

    async def send_missed_appointment(
        self,
        phone: str,
        name: str,
        doctor: str,
        apt_date: str,
        hospital: str,
        apt_id: str,
    ) -> dict:
        """Send missed appointment template."""

        try:
            return await self._send_template(
                phone,
                "missed_appointment",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": doctor},
                    {"name": "3", "value": apt_date},
                    {"name": "4", "value": hospital},
                    {"name": "5", "value": apt_id},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send missed appointment") from exc

    async def send_waitlist_notification(
        self,
        phone: str,
        name: str,
        doctor: str,
        slot: str,
        hospital: str,
        dept: str,
    ) -> dict:
        """Send waitlist notification template."""

        try:
            return await self._send_template(
                phone,
                "waitlist_notification",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": doctor},
                    {"name": "3", "value": slot},
                    {"name": "4", "value": hospital},
                    {"name": "5", "value": dept},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send waitlist notification") from exc

    async def send_referral_notification(
        self,
        phone: str,
        name: str,
        referred_by: str,
        referred_to: str,
        dept: str,
        hospital: str,
        visit_by: str,
    ) -> dict:
        """Send referral notification template."""

        try:
            return await self._send_template(
                phone,
                "referral_notification",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": referred_by},
                    {"name": "3", "value": referred_to},
                    {"name": "4", "value": dept},
                    {"name": "5", "value": hospital},
                    {"name": "6", "value": visit_by},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send referral notification") from exc

    async def send_pre_appointment_chief_complaint(
        self,
        phone: str,
        name: str,
        doctor: str,
        datetime: str,
    ) -> dict:
        """Send pre-appointment chief complaint template."""

        try:
            return await self._send_template(
                phone,
                "pre_appointment_chief_complaint",
                [
                    {"name": "1", "value": name},
                    {"name": "2", "value": doctor},
                    {"name": "3", "value": datetime},
                ],
            )
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send chief complaint prompt") from exc

    async def send_session_message(self, phone: str, message_text: str) -> dict:
        """Send plain text session message via WATI session endpoint."""

        payload = {"messageText": message_text}
        endpoint = f"{self._base_url}/api/v1/sendSessionMessage/{phone}"

        try:
            response_body = await self._post_with_retry(endpoint, payload)
            wati_message_id = str(
                response_body.get("messageId")
                or response_body.get("id")
                or response_body.get("result", {}).get("messageId", "")
            ).strip() or None
            await self._log_outgoing(
                phone=phone,
                template_name=None,
                message_body=message_text,
                status="sent",
                wati_message_id=wati_message_id,
            )
            return response_body
        except WATIException as exc:
            await self._log_outgoing(
                phone=phone,
                template_name=None,
                message_body=message_text,
                status="failed",
            )
            raise exc
        except Exception as exc:  # pylint: disable=broad-except
            await self._log_outgoing(
                phone=phone,
                template_name=None,
                message_body=message_text,
                status="failed",
            )
            raise WATIException("Failed to send session message") from exc

    # -------------------------
    # Backward-compatible aliases
    # -------------------------
    async def send_template_message(self, phone: str, template_name: str, parameters: list[str]) -> dict:
        """Legacy wrapper to support existing conversation code paths."""

        try:
            mapped_params = [{"name": str(index + 1), "value": value} for index, value in enumerate(parameters)]
            return await self._send_template(phone, template_name, mapped_params)
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException(f"Failed to send template message '{template_name}'") from exc

    async def send_text_message(self, phone: str, text: str) -> dict:
        """Legacy wrapper for existing code paths."""

        try:
            return await self.send_session_message(phone, text)
        except Exception as exc:  # pylint: disable=broad-except
            raise WATIException("Failed to send text message") from exc


wati_client = WATIClient()
