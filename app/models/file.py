from typing import Optional


class File:
    def __init__(
        self,
        filename: str,
        transcription: Optional[str] = None
    ):
        self.filename = filename
        self.transcription = transcription


class AudioFile(File):
    def __init__(
        self,
        filename: str,
        transcription: Optional[str] = None
    ):
        super().__init__(filename, transcription)
