from pydantic import BaseModel
from typing import Optional, List, Dict, Any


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
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class EvaluateAllResponse(BaseModel):
    total: int
    processed: int
    errors: int
    results: List[EvaluateAllItem]
