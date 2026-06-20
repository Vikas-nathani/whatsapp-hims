"""Message log ORM model."""

from datetime import datetime
from enum import Enum

from sqlalchemy import DateTime, Enum as SAEnum, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class MessageDirectionEnum(str, Enum):
    """Allowed message direction values."""

    INBOUND = "inbound"
    OUTBOUND = "outbound"


class MessageStatusEnum(str, Enum):
    """Allowed message delivery status values."""

    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
    RECEIVED = "received"


class MessageLog(Base):
    """Inbound and outbound WhatsApp message audit trail."""

    __tablename__ = "message_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phone: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    direction: Mapped[MessageDirectionEnum] = mapped_column(
        SAEnum(MessageDirectionEnum, name="message_direction_enum", values_callable=lambda enum_cls: [item.value for item in enum_cls]),
        nullable=False,
    )
    template_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[MessageStatusEnum] = mapped_column(
        SAEnum(MessageStatusEnum, name="message_status_enum", values_callable=lambda enum_cls: [item.value for item in enum_cls]),
        default=MessageStatusEnum.SENT,
        nullable=False,
    )
    wati_message_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
