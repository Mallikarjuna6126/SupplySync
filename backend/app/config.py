"""Configuration settings for SupplySync AI backend."""

from __future__ import annotations

import os
from typing import List


class Settings:
    """Application settings loaded from environment variables with safe defaults."""

    APP_NAME: str = "SupplySync AI"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

    # Database configuration (SQLite with configurable path for persistent disks)
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./supplysync.db")

    # CORS configuration (comma-separated origins)
    CORS_ORIGINS: List[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
        ).split(",")
        if origin.strip()
    ]

    # Default negotiation parameters
    DEFAULT_MAX_ROUNDS: int = int(os.getenv("DEFAULT_MAX_ROUNDS", "8"))


settings = Settings()
