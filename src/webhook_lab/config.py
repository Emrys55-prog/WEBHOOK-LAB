from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Daraja Webhook Lab"
    app_env: str = "development"
    database_path: str = "./data/webhook_lab.sqlite3"
    max_body_bytes: int = 262144
    replay_targets: str = "http://127.0.0.1:9000/hooks/test"
    sandbox_callback_token: str = ""
    live_callback_token: str = ""
    sandbox_consumer_key: str = ""
    sandbox_consumer_secret: str = ""
    sandbox_shortcode: str = ""
    sandbox_passkey: str = ""
    sandbox_callback_base_url: str = ""
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def allowed_replay_targets(self) -> list[str]:
        return [item.strip().rstrip("/") for item in self.replay_targets.split(",") if item.strip()]

    @property
    def database_file(self) -> Path:
        return Path(self.database_path)


@lru_cache
def get_settings() -> Settings:
    return Settings()
