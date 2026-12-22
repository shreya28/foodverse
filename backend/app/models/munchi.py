"""Munchi, the site companion (schema `agents`): conversations, messages and runtime settings.

Conversations belong to one student and are only ever read through queries filtered by user_id.
Clearing a conversation deletes it (messages cascade). Message meta holds which agents ran, the
sources used and the provider that answered: never anything from the student's account.
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class MunchiConversation(Base):
    __tablename__ = "munchi_conversations"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="Chat with Munchi")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
                                                 nullable=False)
    messages: Mapped[list["MunchiMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="MunchiMessage.created_at")
    __table_args__ = (Index("ix_munchi_conv_user", "user_id", "updated_at"), {"schema": "agents"})


class MunchiMessage(Base):
    __tablename__ = "munchi_messages"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.munchi_conversations.id", ondelete="CASCADE"),
                                                       nullable=False)
    role: Mapped[str] = mapped_column(String(12), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    meta: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    conversation: Mapped[MunchiConversation] = relationship(back_populates="messages")
    __table_args__ = (
        CheckConstraint("role IN ('user','assistant')", name="ck_munchi_message_role"),
        Index("ix_munchi_msg_conv", "conversation_id", "created_at"),
        {"schema": "agents"},
    )


class MunchiSetting(Base):
    """Small key-value store for settings an admin changes at runtime (e.g. provider priority)."""

    __tablename__ = "munchi_settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
                                                 nullable=False)
    __table_args__ = ({"schema": "agents"},)
