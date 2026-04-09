from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    # PostgreSQL
    database_url: str = "postgresql+asyncpg://heartstamp:heartstamp@postgres:5432/heartstamp"

    # AI Worker
    ai_worker_url: str = "http://ai_worker:8001"
    ai_worker_timeout: float = 120.0  # seconds — model inference can be slow on CPU

    # Upload limits
    max_upload_size_mb: int = 10

    # CORS — allow the Next.js dev server
    cors_origins: list[str] = ["http://localhost:3000", "http://frontend:3000"]


settings = Settings()
