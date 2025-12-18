from pydantic import BaseModel
from typing import Optional


class EvaluateOneRequest(BaseModel):
    """
    Request lógico (documental).
    El archivo se envía como multipart/form-data.
    """
    pass


class EvaluateAllRequest(BaseModel):
    """
    Evalúa todos los audios de la carpeta configurada.
    """
    pass
