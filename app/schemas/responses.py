from pydantic import BaseModel
from typing import List, Dict, Any


class TranscriptSegment(BaseModel):
    role: str
    content: str


class EvaluationPayload(BaseModel):
    audio: str
    transcription: List[TranscriptSegment]
    evaluations: Dict[str, Any]


class EvaluateOneResponse(BaseModel):
    audio: str
    status: str
    result: EvaluationPayload


class EvaluateAllItem(BaseModel):
    audio: str
    status: str
    result: Dict[str, Any] | None = None
    error: str | None = None


class EvaluateAllResponse(BaseModel):
    total: int
    processed: int
    errors: int
    results: List[EvaluateAllItem]
