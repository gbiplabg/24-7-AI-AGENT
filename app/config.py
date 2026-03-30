"""
Centralised configuration loaded from environment / .env file.
"""
from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent   # backend/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Email credentials
    email_address: str = ""
    email_password: str = ""
    imap_server: str = "imap.gmail.com"
    imap_port: int = 993

    # Notification email
    notify_email: str = ""
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587

    # Telegram
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Redis / Celery
    redis_url: str = "redis://redis:6379/0"

    # App
    app_env: str = "development"
    log_level: str = "INFO"
    poll_interval_seconds: int = 70

    # Storage paths
    data_dir: Path = BASE_DIR / "data"
    logs_dir: Path = BASE_DIR / "logs"
    reports_dir: Path = BASE_DIR / "data" / "reports"
    emails_file: Path = BASE_DIR / "data" / "emails.json"
    finance_file: Path = BASE_DIR / "data" / "finance.json"
    log_file: Path = BASE_DIR / "logs" / "app.log"
    file_registry_path: str = "data/expected_files.txt"

    def ensure_dirs(self) -> None:
        for d in [self.data_dir, self.logs_dir, self.reports_dir]:
            d.mkdir(parents=True, exist_ok=True)
        for f in [self.emails_file, self.finance_file]:
            if not f.exists():
                f.write_text("[]")


settings = Settings()
settings.ensure_dirs()
