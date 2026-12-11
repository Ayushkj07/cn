from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    APP_ENV: str = "development"
    APP_BASE_URL: str = "http://localhost:5173"
    BACKEND_BASE_URL: str = "http://localhost:8000"
    CORS_ORIGINS: str = "http://localhost:5173"

    # Supabase & Database
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_STORAGE_BUCKET: str = "contextdrop-files"
    DATABASE_URL: str = ""

    # AI Provider
    AI_PROVIDER: str = "gemini"  # "gemini" or "openai"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Upload Limits
    MAX_FILE_SIZE_MB: int = 25
    MAX_FILES_PER_WORKSPACE: int = 20

    # Google OAuth 2.0 (Gmail & Calendar)
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/integrations/google/callback"
    TOKEN_ENCRYPTION_KEY: str = ""

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def max_file_size_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    @property
    def effective_database_url(self) -> str:
        url = self.DATABASE_URL.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        return url

    @property
    def is_database_configured(self) -> bool:
        url = self.DATABASE_URL.strip()
        return bool(
            url
            and "your-password" not in url.lower()
            and "[your-database-password]" not in url.lower()
            and "[your-password]" not in url.lower()
        )

    @property
    def is_supabase_auth_configured(self) -> bool:
        return bool(
            self.SUPABASE_URL
            and "your-project-ref" not in self.SUPABASE_URL
            and (self.SUPABASE_ANON_KEY or self.SUPABASE_JWT_SECRET)
        )

    @property
    def is_supabase_storage_configured(self) -> bool:
        return bool(
            self.SUPABASE_URL
            and "your-project-ref" not in self.SUPABASE_URL
            and self.SUPABASE_SERVICE_ROLE_KEY
            and "your-supabase" not in self.SUPABASE_SERVICE_ROLE_KEY
        )

    @property
    def is_ai_configured(self) -> bool:
        provider = self.AI_PROVIDER.lower()
        if provider == "gemini":
            return bool(self.GEMINI_API_KEY and "your-gemini" not in self.GEMINI_API_KEY)
        if provider == "openai":
            return bool(self.OPENAI_API_KEY and "your-openai" not in self.OPENAI_API_KEY)
        return False

    @property
    def is_google_oauth_configured(self) -> bool:
        return bool(
            self.GOOGLE_CLIENT_ID
            and "your-google" not in self.GOOGLE_CLIENT_ID
            and self.GOOGLE_CLIENT_SECRET
            and "your-google" not in self.GOOGLE_CLIENT_SECRET
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
