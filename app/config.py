from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM (OpenAI, or Groq via GROQ_API_KEY + the Groq base URL below)
    OPENAI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    MODEL: str = "gpt-4o-mini"
    VISION_MODEL: str = "gpt-4o-mini"

    # Perception
    USE_VISION: bool = True
    FRAME_INTERVAL_SEC: int = 5
    MAX_FRAMES: int = 24
    WHISPER_MODEL: str = "base"
    WHISPER_DEVICE: str = "cpu"
    WHISPER_COMPUTE: str = "int8"

    # Jira
    JIRA_MOCK: bool = True
    JIRA_URL: str = ""
    JIRA_EMAIL: str = ""
    JIRA_TOKEN: str = ""
    JIRA_PROJECT_KEY: str = "DEV"
    JIRA_DONE_TRANSITION_ID: str = "31"

    # Slack
    SLACK_MOCK: bool = True
    SLACK_BOT_TOKEN: str = ""
    SLACK_CHANNEL: str = "#general"

    # Email
    EMAIL_MOCK: bool = True
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = ""

    # Behaviour
    AUTO_APPROVE_LOW_RISK: bool = False
    MATCH_THRESHOLD: float = 0.72
    CORS_ORIGINS: str = "*"

    # Paths
    DATA_DIR: str = str(BASE_DIR / "data")

    @property
    def data_path(self) -> Path:
        return Path(self.DATA_DIR)

    @property
    def llm_key(self) -> str:
        return self.OPENAI_API_KEY or self.GROQ_API_KEY

    @property
    def has_llm(self) -> bool:
        return (
            bool(self.llm_key)
            or "localhost" in self.OPENAI_BASE_URL
            or "127.0.0.1" in self.OPENAI_BASE_URL
        )


settings = Settings()
