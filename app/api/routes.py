import json
from pathlib import Path
from typing import List, Dict

from fastapi import APIRouter, HTTPException

from app.services.llm_client import LLMClient
from app.core.config import settings
from app.models.file import AudioFile
from app.db.repository import save_audio_evaluation
from app.core.logging import logger  # Importa tu logger central

router = APIRouter(prefix="/v1")

# =========================================================
# Configuración de carpetas (variables de entorno)
# =========================================================
AUDIO_DIR = Path(settings.AUDIO_BASE_DIR)
RESULTS_DIR = Path(settings.RESULTS_BASE_DIR)

AUDIO_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


# =========================================================
# Helpers
# =========================================================
def get_client() -> LLMClient:
    """Inicializa el cliente de evaluación."""
    return LLMClient(api_key=settings.OPENAI_API_KEY)


def resolve_audio_path(audio_name: str) -> Path:
    """Valida la existencia y extensión del archivo de audio."""
    safe_name = Path(audio_name).name  # evita path traversal
    audio_path = AUDIO_DIR / safe_name

    if not audio_path.exists():
        logger.warning(f"Audio no encontrado: {safe_name}")
        raise HTTPException(status_code=404, detail=f"Audio no encontrado: {safe_name}")

    if audio_path.suffix.lower() not in {".mp3", ".wav"}:
        logger.warning(f"Formato de audio no soportado: {safe_name}")
        raise HTTPException(status_code=400, detail="Formato de audio no soportado")

    return audio_path


def save_result_json(audio_path: Path, result: Dict) -> None:
    """Guarda el resultado de la evaluación en formato JSON."""
    output_path = RESULTS_DIR / f"{audio_path.stem}.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    logger.info(f"Resultado guardado en {output_path}")


def process_audio(audio_path: Path, client: LLMClient) -> Dict:
    """Procesa un audio: genera transcripción, evaluación y persiste resultados."""
    logger.info(f"Iniciando procesamiento del audio: {audio_path.name}")

    try:
        result = client.generate_text(file=AudioFile(filename=str(audio_path)))
        save_audio_evaluation(audio_path, result)
        save_result_json(audio_path, result)
        logger.info(f"Procesamiento completado: {audio_path.name}")
        return result
    except Exception as exc:
        logger.exception(f"Error procesando audio {audio_path.name}")
        raise exc


# =========================================================
# Evaluar UN audio
# =========================================================
@router.post(
    "/evaluate",
    summary="Evaluate one audio file",
    description="Evaluate a single audio file located in the configured audio directory.",
)
def evaluate_one(audio_name: str) -> Dict:
    """
    Evalúa un audio específico.

    Ejemplo:
    POST /v1/evaluate?audio_name=promesa-de-pago-1.mp3
    """
    audio_path = resolve_audio_path(audio_name)
    client = get_client()

    try:
        result = process_audio(audio_path, client)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Error procesando audio {audio_name}: {str(exc)}"
        )

    return {
        "audio": audio_name,
        "status": "ok",
        "result": result
    }


# =========================================================
# Evaluar TODOS los audios de la carpeta
# =========================================================
@router.post(
    "/evaluate_all",
    summary="Evaluate all audio files",
    description="Evaluate all audio files located in the configured audio directory.",
)
def evaluate_all() -> Dict:
    """Evalúa todos los archivos .mp3 y .wav presentes en la carpeta configurada."""
    audio_files: List[Path] = list(AUDIO_DIR.glob("*.mp3")) + list(AUDIO_DIR.glob("*.wav"))

    if not audio_files:
        logger.warning("No se encontraron audios para evaluar")
        raise HTTPException(status_code=404, detail="No se encontraron audios para evaluar")

    client = get_client()
    results: List[Dict] = []

    for audio_path in audio_files:
        try:
            result = process_audio(audio_path, client)
            results.append({"audio": audio_path.name, "status": "ok", "result": result})
        except Exception as exc:
            results.append({"audio": audio_path.name, "status": "error", "error": str(exc)})

    total = len(results)
    processed = len([r for r in results if r["status"] == "ok"])
    errors = len([r for r in results if r["status"] == "error"])

    logger.info(f"Evaluación completada: {processed}/{total} procesados, {errors} errores")

    return {
        "total": total,
        "processed": processed,
        "errors": errors,
        "results": results
    }
