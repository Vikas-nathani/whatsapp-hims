"""Redis session store adapter for conversation state management."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from redis.asyncio import ConnectionPool, Redis

from app.core.exceptions import DatabaseException, SessionNotFoundException
from app.core.logger import get_logger
from app.core.config import get_settings

log = get_logger()

SESSION_KEY_PREFIX = "whatsapp:session"
SESSION_TTL_SECONDS = 1800

VALID_STATES = {
    # General
    "IDLE",
    "MAIN_MENU",
    # Registration flow
    "REG_AWAITING_NAME",
    "REG_AWAITING_AGE",
    "REG_AWAITING_GENDER",
    "REG_AWAITING_CITY",
    "REG_COMPLETE",
    # Appointment flow
    "APT_AWAITING_DEPT",
    "APT_AWAITING_DOCTOR",
    "APT_AWAITING_SLOT",
    "APT_COMPLETE",
    # Chief complaint flow
    "CC_AWAITING_COMPLAINT",
    "CC_COMPLETE",
    # Reschedule flow
    "RESCHEDULE_AWAITING_SLOT",
}

VALID_FLOWS = {
    "REGISTRATION",
    "APPOINTMENT",
    "CHIEF_COMPLAINT",
    "RESCHEDULE",
    None,
}


class RedisClient:
    """Encapsulates all Redis session CRUD operations for conversations."""

    def __init__(self) -> None:
        self._client: Redis | None = None
        self._pool: ConnectionPool | None = None

    def _session_key(self, phone: str) -> str:
        """Build a namespaced Redis key for a patient phone number."""

        return f"{SESSION_KEY_PREFIX}:{phone}"

    def _utc_now_iso(self) -> str:
        """Return UTC timestamp in ISO-8601 string format."""

        return datetime.now(tz=timezone.utc).isoformat()

    def _validate_state(self, state: str) -> None:
        """Validate session state value against allowed states."""

        if state not in VALID_STATES:
            raise DatabaseException(f"Invalid session state: {state}")

    def _validate_flow(self, flow: str | None) -> None:
        """Validate flow value against allowed flows."""

        if flow not in VALID_FLOWS:
            raise DatabaseException(f"Invalid session flow: {flow}")

    def _ensure_client(self) -> Redis:
        """Return initialized Redis client or raise a controlled exception."""

        if self._client is None:
            raise DatabaseException("Redis client is not initialized")
        return self._client

    async def connect(self) -> None:
        """Create pooled Redis connection and verify connectivity."""

        settings = get_settings()
        try:
            self._pool = ConnectionPool(
                host=settings.redis_host,
                port=settings.redis_port,
                password=settings.redis_password or None,
                decode_responses=True,
                max_connections=50,
            )
            self._client = Redis(connection_pool=self._pool)
            await self._client.ping()
            log.info("Connected to Redis at {}:{}", settings.redis_host, settings.redis_port)
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Redis connection failed: {}", exc)
            raise DatabaseException("Redis connection failed") from exc

    async def close(self) -> None:
        """Close Redis client and disconnect pool gracefully."""

        try:
            if self._client is not None:
                await self._client.aclose()
            if self._pool is not None:
                await self._pool.disconnect(inuse_connections=True)
            log.info("Redis connection closed")
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Error while closing Redis connection: {}", exc)
            raise DatabaseException("Failed to close Redis connection") from exc

    async def ping(self) -> bool:
        """Return Redis health check status."""

        try:
            if self._client is None:
                return False
            return bool(await self._client.ping())
        except Exception as exc:  # pylint: disable=broad-except
            log.warning("Redis ping failed: {}", exc)
            return False

    async def get_session(self, phone: str) -> dict | None:
        """Get session for phone number, or None when not found."""

        try:
            client = self._ensure_client()
            raw_value = await client.get(self._session_key(phone))
            return json.loads(raw_value) if raw_value else None
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to get session for {}: {}", phone, exc)
            raise DatabaseException("Failed to get session") from exc

    async def create_session(self, phone: str) -> dict:
        """Create a new default IDLE session for a patient phone number."""

        try:
            client = self._ensure_client()
            payload = {
                "phone": phone,
                "state": "IDLE",
                "flow": None,
                "data": {},
                "last_updated": self._utc_now_iso(),
            }
            await client.set(self._session_key(phone), json.dumps(payload), ex=SESSION_TTL_SECONDS)
            return payload
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to create session for {}: {}", phone, exc)
            raise DatabaseException("Failed to create session") from exc

    async def update_session(
        self,
        phone: str,
        state: str,
        flow: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> dict:
        """Update state/flow and merge data while resetting session TTL."""

        try:
            client = self._ensure_client()
            self._validate_state(state)
            self._validate_flow(flow)

            session = await self.get_or_create_session(phone)
            merged_data = dict(session.get("data", {}))
            if data:
                merged_data.update(data)

            session["state"] = state
            session["flow"] = flow
            session["data"] = merged_data
            session["last_updated"] = self._utc_now_iso()

            await client.set(self._session_key(phone), json.dumps(session), ex=SESSION_TTL_SECONDS)
            return session
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to update session for {}: {}", phone, exc)
            raise DatabaseException("Failed to update session") from exc

    async def update_session_data(self, phone: str, key: str, value: Any) -> dict:
        """Update a single key in session data and refresh TTL."""

        try:
            client = self._ensure_client()
            session = await self.get_or_create_session(phone)

            data = dict(session.get("data", {}))
            data[key] = value
            session["data"] = data
            session["last_updated"] = self._utc_now_iso()

            await client.set(self._session_key(phone), json.dumps(session), ex=SESSION_TTL_SECONDS)
            return session
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to update session data for {}: {}", phone, exc)
            raise DatabaseException("Failed to update session data") from exc

    async def delete_session(self, phone: str) -> bool:
        """Delete session and return True when a key was removed."""

        try:
            client = self._ensure_client()
            deleted_count = await client.delete(self._session_key(phone))
            return bool(deleted_count)
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to delete session for {}: {}", phone, exc)
            raise DatabaseException("Failed to delete session") from exc

    async def get_or_create_session(self, phone: str) -> dict:
        """Fetch existing session or create a new default IDLE session."""

        try:
            session = await self.get_session(phone)
            if session is not None:
                return session
            return await self.create_session(phone)
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to get or create session for {}: {}", phone, exc)
            raise DatabaseException("Failed to get or create session") from exc

    async def extend_session_ttl(self, phone: str) -> bool:
        """Extend session TTL by resetting expiry to 30 minutes."""

        try:
            client = self._ensure_client()
            key = self._session_key(phone)
            exists = await client.exists(key)
            if not exists:
                return False
            updated = await client.expire(key, SESSION_TTL_SECONDS)
            return bool(updated)
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to extend session TTL for {}: {}", phone, exc)
            raise DatabaseException("Failed to extend session TTL") from exc

    async def set_session_flow(self, phone: str, flow: str | None, initial_state: str) -> dict:
        """Start a new flow, reset data, and assign the flow's initial state."""

        try:
            client = self._ensure_client()
            self._validate_state(initial_state)
            self._validate_flow(flow)

            session = await self.get_or_create_session(phone)
            session["state"] = initial_state
            session["flow"] = flow
            session["data"] = {}
            session["last_updated"] = self._utc_now_iso()

            await client.set(self._session_key(phone), json.dumps(session), ex=SESSION_TTL_SECONDS)
            return session
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to set session flow for {}: {}", phone, exc)
            raise DatabaseException("Failed to set session flow") from exc

    # -------------------------
    # Backward-compatible helpers
    # -------------------------
    async def get_required_session(self, phone: str) -> dict:
        """Fetch session and raise SessionNotFoundException when absent."""

        try:
            session = await self.get_session(phone)
            if session is None:
                raise SessionNotFoundException(f"Session not found for phone {phone}")
            return session
        except SessionNotFoundException:
            raise
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to get required session for {}: {}", phone, exc)
            raise DatabaseException("Failed to get required session") from exc

    async def set_session(self, phone: str, payload: dict, expiry_seconds: int = SESSION_TTL_SECONDS) -> None:
        """Legacy helper used by existing flows to write complete payload."""

        try:
            client = self._ensure_client()
            payload = dict(payload)
            payload.setdefault("phone", phone)
            payload.setdefault("state", "IDLE")
            payload.setdefault("flow", None)
            payload.setdefault("data", {})
            payload["last_updated"] = self._utc_now_iso()
            await client.set(self._session_key(phone), json.dumps(payload), ex=expiry_seconds)
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to set session for {}: {}", phone, exc)
            raise DatabaseException("Failed to set session") from exc

    async def count_orphaned_sessions(self, older_than_seconds: int = 7200) -> int:
        """Count sessions with last_updated older than a given age threshold."""

        try:
            client = self._ensure_client()
            cutoff = datetime.now(tz=timezone.utc).timestamp() - float(older_than_seconds)
            count = 0
            async for key in client.scan_iter(match=f"{SESSION_KEY_PREFIX}:*"):
                raw_value = await client.get(key)
                if not raw_value:
                    continue
                try:
                    payload = json.loads(raw_value)
                    last_updated = str(payload.get("last_updated") or "")
                    if not last_updated:
                        continue
                    updated_dt = datetime.fromisoformat(last_updated)
                    if updated_dt.timestamp() < cutoff:
                        count += 1
                except Exception:
                    # Ignore malformed payloads and keep counting healthy entries.
                    continue
            return count
        except DatabaseException:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            log.exception("Failed to count orphaned sessions: {}", exc)
            raise DatabaseException("Failed to count orphaned sessions") from exc


redis_client = RedisClient()
