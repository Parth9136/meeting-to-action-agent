from sqlalchemy import Column, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

settings.data_path.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    f"sqlite:///{settings.data_path / 'meeting_agent.db'}",
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


class Meeting(Base):
    __tablename__ = "meetings"

    id = Column(Text, primary_key=True)
    title = Column(Text, default="Untitled meeting")
    status = Column(Text, default="queued")
    created_at = Column(Text)
    transcript = Column(Text, default="")
    summary = Column(Text, default="")
    participants = Column(Text, default="[]")
    audio_path = Column(Text, nullable=True)
    video_path = Column(Text, nullable=True)
    frame_dir = Column(Text, nullable=True)
    error = Column(Text, nullable=True)


class Item(Base):
    __tablename__ = "items"

    id = Column(Text, primary_key=True)
    meeting_id = Column(Text, index=True)
    kind = Column(Text)
    payload = Column(Text)  # JSON of the enriched item
    status = Column(Text, default="proposed")
    jira_key = Column(Text, nullable=True)


class Event(Base):
    __tablename__ = "events"

    id = Column(Text, primary_key=True)
    meeting_id = Column(Text, index=True)
    step = Column(Text)
    message = Column(Text)
    created_at = Column(Text)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
