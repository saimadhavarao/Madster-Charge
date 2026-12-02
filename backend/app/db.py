import os
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, JSON, String, create_engine, text, update
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


class DemoSession(Base):
    __tablename__ = "demo_sessions"
    id = Column(String(64), primary_key=True)
    key_hash = Column(String(64), nullable=False)
    persona = Column(String(20), nullable=False)
    state = Column(JSON, nullable=False)
    version = Column(Integer, nullable=False, default=0)
    turns = Column(Integer, nullable=False, default=0)
    voice_calls = Column(Integer, nullable=False, default=0)


class Budget(Base):
    __tablename__ = "daily_budgets"
    key = Column(String(100), primary_key=True)
    count = Column(Integer, nullable=False)


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./madster.db")

if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
elif DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql+psycopg://", 1
    )

engine = create_engine(DATABASE_URL, pool_pre_ping=True)


def consume(key, limit):
    key = datetime.now(timezone.utc).date().isoformat() + ":" + key
    with Session(engine) as db, db.begin():
        result = db.execute(text(
            "INSERT INTO daily_budgets (key, count) VALUES (:key, 1) "
            "ON CONFLICT (key) DO UPDATE SET count = daily_budgets.count + 1 "
            "WHERE daily_budgets.count < :limit RETURNING count"
        ), {"key": key, "limit": limit}).scalar()
        return result is not None


def save(sid, version, state):
    with Session(engine) as db, db.begin():
        result = db.execute(update(DemoSession).where(
            DemoSession.id == sid, DemoSession.version == version
        ).values(state=state, version=version + 1))
        if result.rowcount != 1:
            raise RuntimeError("Concurrent change")
    return version + 1
