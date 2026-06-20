"""WATI webhook API endpoints."""

import json

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import PlainTextResponse

from app.conversation.engine import handle_message
from app.core.config import get_settings
from app.core.logger import get_logger
from app.services.mysql_client import mysql_client

router = APIRouter(tags=["webhook"])
log = get_logger()


def _truncate(value: str, limit: int = 1000) -> str:
    """Trim long user-facing payload snippets for safe processing/logging."""

    return (value or "")[:limit]


@router.get("/wati")
async def verify_webhook(
    verify_token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge"),
) -> PlainTextResponse:
    """Verify WATI webhook using configured verification token."""

    try:
        settings = get_settings()
        if verify_token == settings.webhook_verify_token:
            return PlainTextResponse(content=challenge, status_code=status.HTTP_200_OK)
        return PlainTextResponse(content="forbidden", status_code=status.HTTP_403_FORBIDDEN)
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Webhook verification failed: {}", exc)
        return PlainTextResponse(content="forbidden", status_code=status.HTTP_403_FORBIDDEN)


@router.post("/wati", status_code=status.HTTP_200_OK)
async def receive_wati_webhook(request: Request) -> dict:
    """Handle WATI webhook safely and always return HTTP 200."""

    try:
        payload = await request.json()
        if not isinstance(payload, dict):
            log.warning("Invalid webhook payload type")
            return {"status": "accepted"}

        payload_preview = {
            "id": payload.get("id"),
            "waId": payload.get("waId"),
            "type": payload.get("type"),
            "status": payload.get("status"),
            "timestamp": payload.get("timestamp"),
        }
        log.info("Incoming WATI webhook payload: {}", json.dumps(payload_preview))

        event_type = str(payload.get("type") or "").strip().lower()
        wa_id = str(payload.get("waId") or "").strip()
        message_id = str(payload.get("id") or "").strip()

        # Status update payload does not contain waId and should only update message logs.
        if payload.get("status") and not wa_id:
            status_value = str(payload.get("status") or "").strip().lower()
            if message_id and status_value:
                await mysql_client.update_message_status(message_id, status_value)
            return {"status": "accepted"}

        if not wa_id:
            log.warning("Webhook payload missing waId")
            return {"status": "accepted"}

        if event_type == "interactive":
            button_title = str(
                (payload.get("interactive") or {}).get("button_reply", {}).get("title")
                or payload.get("buttonText")
                or ""
            ).strip()

            if button_title:
                await mysql_client.log_message(
                    {
                        "phone": wa_id,
                        "direction": "inbound",
                        "template_name": None,
                        "message_body": _truncate(button_title),
                        "status": "received",
                        "wati_message_id": message_id or None,
                    }
                )
                await handle_message(phone=wa_id, message="", button_reply=button_title, log_inbound=False)
            return {"status": "accepted"}

        if event_type == "text":
            text_body = str((payload.get("text") or {}).get("body") or "").strip()
            if text_body:
                await mysql_client.log_message(
                    {
                        "phone": wa_id,
                        "direction": "inbound",
                        "template_name": None,
                        "message_body": _truncate(text_body),
                        "status": "received",
                        "wati_message_id": message_id or None,
                    }
                )
                await handle_message(phone=wa_id, message=text_body, button_reply=None, log_inbound=False)
            return {"status": "accepted"}

        # Fallback: treat unknown type as text-like content where possible.
        fallback_message = str(payload.get("message") or "").strip()
        if fallback_message:
            await mysql_client.log_message(
                {
                    "phone": wa_id,
                    "direction": "inbound",
                    "template_name": None,
                    "message_body": _truncate(fallback_message),
                    "status": "received",
                    "wati_message_id": message_id or None,
                }
            )
            await handle_message(phone=wa_id, message=fallback_message, button_reply=None, log_inbound=False)
        return {"status": "accepted"}
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Webhook processing failed: {}", exc)
        return {"status": "accepted"}
