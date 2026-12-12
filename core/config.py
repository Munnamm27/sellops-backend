from typing import List, Literal, Optional

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    # hide_input_in_errors: a bad .env must not print secrets into logs
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    postgres_host: str = "localhost"
    postgres_port: int = 5527
    postgres_user: str = "postgres"
    postgres_password: str = ""
    postgres_db: str = "sellops"
    # overrides the POSTGRES_* values when set
    database_url: Optional[str] = None

    jwt_secret: str = Field(min_length=32)
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    cors_origins: List[str] = ["http://localhost:5173"]

    # Cloudflare R2, for product images
    r2_account_id: Optional[str] = None
    r2_bucket: Optional[str] = None
    r2_access_key_id: Optional[str] = None
    r2_secret_access_key: Optional[str] = None

    # image embeddings for product search
    replicate_api_token: Optional[str] = None

    # shared with sellops-ai: lets the AI agent act as a page's bot user
    bot_service_secret: Optional[str] = Field(default=None, min_length=32)
    # where sellops-ai runs, to make the agent forget a deleted chat
    ai_service_url: str = "http://localhost:8001"

    # dev unlocks what must never run in production, like the fake payment gateway
    env: Literal["dev", "production"] = "production"

    # online checkout, see modules/payment/gateway.py; fake_bkash works only with ENV=dev
    payment_gateway: Literal["fake_bkash"] = "fake_bkash"
    # the frontend page the customer pays on, and how long a payment link works
    payment_page_url: str = "http://localhost:5173/payment/gateway"
    payment_link_hours: int = 48

    superadmin_email: Optional[str] = None
    superadmin_password: Optional[str] = None

    @model_validator(mode="after")
    def build_database_url(self):
        if not self.database_url:
            # URL.create escapes special characters in the password
            self.database_url = URL.create(
                "postgresql",
                username=self.postgres_user,
                password=self.postgres_password or None,
                host=self.postgres_host,
                port=self.postgres_port,
                database=self.postgres_db,
            ).render_as_string(hide_password=False)
        return self


settings = Settings()
