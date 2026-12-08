"""Application settings loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Server-side configuration for SmartDocs backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    registry_mode: str = "memory"  # "memory" | "sqlite"
    sqlite_path: str = "./smartdocs_registry.db"
    enable_registry_reset: bool = False

    frontend_origin: str = "http://localhost:3000"

    max_upload_mb: int = 10
    max_pdf_pages: int = 10
    max_image_pixels: int = 25_000_000
    ocr_timeout_seconds: int = 30
    llm_timeout_seconds: int = 30
    processing_timeout_seconds: int = 60
    tesseract_cmd: str = ""

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


settings = Settings()
