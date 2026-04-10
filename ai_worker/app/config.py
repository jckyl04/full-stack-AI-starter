from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    clip_model_id: str = "openai/clip-vit-base-patch32"

    model_cache_dir: str = "/app/model_cache"

    zero_shot_labels: list[str] = [
        "a technical diagram",
        "an invoice or receipt",
        "a photograph or picture",
        "a chart or graph",
        "a document or form",
        "a medical image or scan",
        "a map or blueprint",
        "handwritten text or notes",
    ]


settings = Settings()
