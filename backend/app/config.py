from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://app_user:app_password@localhost:5432/logistics"
    owner_database_url: str = "postgresql+psycopg://owner:owner_password@localhost:5432/logistics"
    jwt_secret: str  # required: no default, so a deployment cannot run with a public secret
    token_minutes: int = 15  # access token
    refresh_days: int = 7  # longest a sign-in lasts
    cookie_secure: bool = True  # set false only for local http
    cors_origins: str = "http://localhost:5173"

    extractor: str = "mock"  # "mock" (offline) or "claude"
    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-5-6"
    max_upload_bytes: int = 10 * 1024 * 1024


settings = Settings()
