from pathlib import Path
from datetime import datetime
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.db import AudioFileDB, TranscriptionDB, EvaluationDB


def save_audio_evaluation(audio_path: Path, result: dict) -> None:
    """
    Persiste audio, transcripción y evaluaciones en la base de datos.
    Actualiza el registro de audio si el filename ya existe.
    """
    db: Session = SessionLocal()

    try:
        stmt = insert(AudioFileDB).values(
            filename=audio_path.name,
            path=str(audio_path),
            created_at=datetime.now()
        ).on_conflict_do_update(
            index_elements=[AudioFileDB.filename],
            set_={
                "path": str(audio_path),
                "created_at": datetime.now()
            }
        )

        result_audio = db.execute(stmt)
        db.commit()

        # Obtener el ID del audio
        audio_db = db.query(AudioFileDB).filter_by(filename=audio_path.name).first()

        # --------------------------------------
        # Transcripción
        # --------------------------------------
        db.add(
            TranscriptionDB(
                audio_id=audio_db.id,
                content=result["transcription"]
            )
        )

        # --------------------------------------
        # Evaluaciones
        # --------------------------------------
        for eval_type, eval_data in result["evaluations"].items():
            db.add(
                EvaluationDB(
                    audio_id=audio_db.id,
                    type=eval_type,
                    result=eval_data
                )
            )

        db.commit()

    finally:
        db.close()
