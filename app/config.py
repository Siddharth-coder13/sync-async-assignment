"""Configuration management."""
import os
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings."""
    
    # Redis/RQ Configuration
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    rq_queue_name: str = os.getenv("RQ_QUEUE_NAME", "default")
    
    # Retry Configuration
    max_retry_attempts: int = int(os.getenv("MAX_RETRY_ATTEMPTS", "5"))
    retry_base_delay: int = int(os.getenv("RETRY_BASE_DELAY", "1"))
    retry_max_delay: int = int(os.getenv("RETRY_MAX_DELAY", "60"))
    
    # SQLite Configuration
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./requests.db")
    
    # Circuit Breaker Configuration
    circuit_breaker_failure_threshold: float = float(os.getenv("CIRCUIT_BREAKER_THRESHOLD", "0.5"))
    circuit_breaker_cooldown_minutes: int = int(os.getenv("CIRCUIT_BREAKER_COOLDOWN", "5"))
    circuit_breaker_min_attempts: int = int(os.getenv("CIRCUIT_BREAKER_MIN_ATTEMPTS", "5"))
    
    # Rate Limiting
    max_concurrent_callbacks_per_url: int = int(os.getenv("MAX_CONCURRENT_CALLBACKS", "10"))
    queue_threshold: int = int(os.getenv("QUEUE_THRESHOLD", "1000"))
    
    # HTTP Client Configuration
    callback_timeout: int = int(os.getenv("CALLBACK_TIMEOUT", "10"))
    
    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
