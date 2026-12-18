import os
from datetime import UTC, datetime

from dotenv import load_dotenv
from sqlalchemy import JSON, Float, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

load_dotenv()
url = os.getenv("DATABASE_URL") or "sqlite:///incidents.db"
engine = create_engine(url)
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[int] = mapped_column(primary_key=True)
    created: Mapped[str] = mapped_column(
        String, default=lambda: datetime.now(UTC).isoformat()
    )
    status: Mapped[str] = mapped_column(default="Open")
    data: Mapped[dict] = mapped_column(JSON)
    repo: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    history: Mapped[list] = mapped_column(JSON, default=list)
    stages: Mapped[list] = mapped_column(JSON, default=list)
    decision: Mapped[str] = mapped_column(default="Pending")
    seconds: Mapped[float] = mapped_column(Float, default=0.0)


class Study(Base):
    __tablename__ = "studies"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    data: Mapped[dict] = mapped_column(JSON)
