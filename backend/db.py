import os
from collections.abc import AsyncGenerator
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, relationship


def _build_async_database_url() -> str:
    raw_url = os.getenv("DATABASE_URL", "").strip()
    if not raw_url:
        raise RuntimeError("DATABASE_URL is not set")
    if raw_url.startswith("postgres://"):
        raw_url = raw_url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif raw_url.startswith("postgresql://"):
        raw_url = raw_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return raw_url


engine = create_async_engine(
    _build_async_database_url(),
    pool_pre_ping=True,
    connect_args={"statement_cache_size": 0},
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


class Base(DeclarativeBase):
    pass


class Room(Base):
    __tablename__ = "rooms"

    id = Column(String(32), primary_key=True)
    password_hash = Column(String(255), nullable=False)
    creator_telegram_id = Column(BigInteger, nullable=False, index=True)
    max_participants = Column(Integer, nullable=False)
    total_cases = Column(Integer, nullable=False)
    queue_mode = Column(String(20), nullable=False, default="join_order")  # random | custom | join_order | first_x
    queue_first_x = Column(Integer, nullable=True)
    status = Column(String(20), nullable=False, default="lobby")  # lobby | active | finished
    current_turn_index = Column(Integer, nullable=False, default=0)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    participants = relationship(
        "RoomParticipant",
        back_populates="room",
        cascade="all, delete-orphan",
        order_by="RoomParticipant.queue_order",
    )
    cases = relationship(
        "RoomCase",
        back_populates="room",
        cascade="all, delete-orphan",
        order_by="RoomCase.case_number",
    )


class RoomParticipant(Base):
    __tablename__ = "room_participants"
    __table_args__ = (
        UniqueConstraint("room_id", "telegram_id", name="uq_room_participant_tg"),
        UniqueConstraint("room_id", "picked_case_number", name="uq_room_participant_case"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(
        String(32),
        ForeignKey("rooms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    telegram_id = Column(BigInteger, nullable=False, index=True)
    display_name = Column(String(120), nullable=False)
    queue_order = Column(Integer, nullable=False, default=0)
    picked_case_number = Column(Integer, nullable=True)
    joined_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    room = relationship("Room", back_populates="participants")


class RoomCase(Base):
    __tablename__ = "room_cases"
    __table_args__ = (
        UniqueConstraint("room_id", "case_number", name="uq_room_case_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(
        String(32),
        ForeignKey("rooms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_number = Column(Integer, nullable=False)
    has_prize = Column(Boolean, nullable=False, default=False)
    prize_title = Column(String(160), nullable=True)
    prize_description = Column(Text, nullable=True)
    is_opened = Column(Boolean, nullable=False, default=False)
    opened_by_telegram_id = Column(BigInteger, nullable=True)
    opened_at = Column(DateTime(timezone=True), nullable=True)

    room = relationship("Room", back_populates="cases")


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session
