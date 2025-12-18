from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()


class AudioFileDB(Base):
    __tablename__ = "audio_files"

    id = Column(Integer, primary_key=True)
    filename = Column(String, unique=True, nullable=False)
    path = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    transcription = relationship("TranscriptionDB", back_populates="audio", uselist=False)
    evaluations = relationship("EvaluationDB", back_populates="audio")


class TranscriptionDB(Base):
    __tablename__ = "transcriptions"

    id = Column(Integer, primary_key=True)
    audio_id = Column(Integer, ForeignKey("audio_files.id"))
    content = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    audio = relationship("AudioFileDB", back_populates="transcription")


class EvaluationDB(Base):
    __tablename__ = "evaluations"

    id = Column(Integer, primary_key=True)
    audio_id = Column(Integer, ForeignKey("audio_files.id"))
    type = Column(String, nullable=False)
    result = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    audio = relationship("AudioFileDB", back_populates="evaluations")
