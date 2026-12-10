from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str = Field(min_length=32)
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    cors_origins: List[str] = ["http://localhost:5173"]

    superadmin_email: Optional[str] = None
    superadmin_password: Optional[str] = None


settings = Settings()
