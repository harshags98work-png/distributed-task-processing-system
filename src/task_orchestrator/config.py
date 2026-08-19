from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Distributed Task Orchestrator"
    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite+aiosqlite:///./scheduler.db"
    worker_target: str = "localhost:50051"
    scheduler_poll_interval_seconds: float = 0.25
    scheduler_max_in_flight: int = 4
    retry_backoff_seconds: float = 1.0
    scheduler_enabled: bool = True

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
