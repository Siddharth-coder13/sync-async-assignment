"""Retry logic manager."""
from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy.orm import Session

from app.config import settings
from app.models.request import Request
from app.models.state import RequestStatus


class CircuitBreaker:
    """Circuit breaker to prevent retrying callbacks to failing URLs."""
    
    def __init__(self, db: Optional[Session]):
        self.db = db
        self.failure_threshold = settings.circuit_breaker_failure_threshold
        self.cooldown_period = timedelta(minutes=settings.circuit_breaker_cooldown_minutes)
        self.min_attempts = settings.circuit_breaker_min_attempts
    
    def should_retry(self, callback_url: str) -> bool:
        """
        Check if callback URL should be retried.
        
        Args:
            callback_url: The callback URL to check
            
        Returns:
            True if retry should proceed, False if circuit is open
        """
        if not self.db:
            return True  # Allow if no DB available
    
    def should_retry(self, callback_url: str) -> bool:
        """
        Check if callback URL should be retried.
        
        Args:
            callback_url: The callback URL to check
            
        Returns:
            True if retry should proceed, False if circuit is open
        """
        # Query SQLite for recent attempts
        cutoff_time = datetime.utcnow() - timedelta(minutes=settings.circuit_breaker_cooldown_minutes)
        
        recent_attempts = self.db.query(Request).filter(
            Request.callback_url == callback_url,
            Request.last_callback_attempt > cutoff_time
        ).all()
        
        if len(recent_attempts) < self.min_attempts:
            return True
        
        failures = sum(
            1 for r in recent_attempts 
            if r.status == RequestStatus.CALLBACK_FAILED
        )
        failure_rate = failures / len(recent_attempts)
        
        return failure_rate < self.failure_threshold


class RetryManager:
    """Manages retry logic and circuit breaker."""
    
    def __init__(self, db: Optional[Session]):
        self.db = db
        self.circuit_breaker = CircuitBreaker(db) if db else None
    
    def check_circuit_breaker(self, callback_url: str) -> bool:
        """Check if circuit breaker allows retry."""
        if not self.circuit_breaker:
            return True  # Allow if no circuit breaker available
        return self.circuit_breaker.should_retry(callback_url)
    
    def update_retry_state(
        self,
        request_id: str,
        attempt_number: int,
        error_message: Optional[str] = None
    ):
        """Update request state for retry attempt."""
        request = self.db.query(Request).filter_by(id=request_id).first()
        if request:
            request.callback_attempts = attempt_number
            request.last_callback_attempt = datetime.utcnow()
            request.status = RequestStatus.CALLBACK_RETRYING
            if error_message:
                request.error_message = error_message
            self.db.commit()
