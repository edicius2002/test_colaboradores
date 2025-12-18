from pydantic import BaseSettings


class Settings(BaseSettings):
    OPENAI_API_KEY: str

    AUDIO_BASE_DIR: str = "app/resources/audios"
    RESULTS_BASE_DIR: str = "app/resources/results"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
