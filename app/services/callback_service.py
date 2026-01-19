"""Callback delivery service."""
import uuid
from datetime import datetime
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from rq.registry import StartedJobRegistry

from app.models.request import Request
from app.models.state import RequestStatus
from app.infrastructure.task_queue import callback_queue, RETRY_CONFIG
from app.infrastructure.http_client import http_client
from app.services.retry_manager import RetryManager
from app.config import settings


class CallbackService:
    """Service for delivering callbacks."""
    
    def __init__(self, db: Optional[Session] = None):
        self.db = db
        self.retry_manager = RetryManager(db) if db else None
    
    def enqueue_callback(
        self,
        request_id: uuid.UUID,
        callback_url: str,
        payload: Dict[str, Any]
    ) -> str:
        """
        Enqueue a callback for delivery.
        
        Args:
            request_id: Request ID
            callback_url: Callback URL
            payload: Payload to send
            
        Returns:
            RQ job ID
        """
        # Check circuit breaker if DB session available
        if self.retry_manager and not self.retry_manager.check_circuit_breaker(callback_url):
            # Circuit breaker is open - mark as failed
            if self.db:
                request = self.db.query(Request).filter_by(id=request_id).first()
                if request:
                    request.status = RequestStatus.CALLBACK_FAILED
                    request.error_message = "Circuit breaker open - too many failures"
                    self.db.commit()
            raise Exception("Circuit breaker open for callback URL")
        
        # Lazy import to avoid circular dependency
        from app.tasks import deliver_callback_task
        
        # Check rate limiting
        if self._should_rate_limit(callback_url):
            # Delay enqueue
            from datetime import timedelta
            job = callback_queue.enqueue_in(
                timedelta(seconds=60),
                deliver_callback_task,
                str(request_id),
                callback_url,
                payload,
                job_id=f"callback_{request_id}",
                retry=RETRY_CONFIG
            )
        else:
            # Immediate enqueue
            job = callback_queue.enqueue(
                deliver_callback_task,
                str(request_id),
                callback_url,
                payload,
                job_id=f"callback_{request_id}",
                retry=RETRY_CONFIG
            )
        
        # Update request state if DB session available
        if self.db:
            request = self.db.query(Request).filter_by(id=request_id).first()
            if request:
                request.status = RequestStatus.CALLBACK_PENDING
                request.rq_job_id = job.id
                self.db.commit()
        
        return job.id
    
    def _should_rate_limit(self, callback_url: str) -> bool:
        """Check if rate limiting should be applied."""
        active_registry = StartedJobRegistry(queue=callback_queue)
        active_job_ids = active_registry.get_job_ids()
        
        # Count active callbacks for this URL
        url_active_count = 0
        for job_id in active_job_ids:
            try:
                job = callback_queue.job_class.fetch(job_id, connection=callback_queue.connection)
                if job and len(job.args) >= 2 and job.args[1] == callback_url:
                    url_active_count += 1
            except Exception:
                continue
        
        return url_active_count >= settings.max_concurrent_callbacks_per_url
    
    def deliver_callback(
        self,
        request_id: str,
        callback_url: str,
        payload: Dict[str, Any]
    ) -> bool:
        """
        Deliver callback synchronously (called by RQ worker).
        
        Args:
            request_id: Request ID
            callback_url: Callback URL
            payload: Payload to send
            
        Returns:
            True if successful
            
        Raises:
            Exception: If delivery fails (will trigger RQ retry)
        """
        from app.infrastructure.database import get_db_session
        
        with get_db_session() as db:
            request = db.query(Request).filter_by(id=uuid.UUID(request_id)).first()
            if not request:
                raise ValueError(f"Request {request_id} not found")
            
            # Update attempt tracking before delivery
            request.callback_attempts += 1
            request.last_callback_attempt = datetime.utcnow()
            if request.status != RequestStatus.CALLBACK_PENDING:
                request.status = RequestStatus.CALLBACK_RETRYING
            db.commit()
            
            try:
                # Deliver callback
                response = http_client.post_callback(callback_url, payload)
                
                # Success - update in new session to ensure commit
                with get_db_session() as db2:
                    request2 = db2.query(Request).filter_by(id=uuid.UUID(request_id)).first()
                    if request2:
                        request2.status = RequestStatus.CALLBACK_DELIVERED
                        request2.processed_at = datetime.utcnow()
                        request2.error_message = None
                        db2.commit()
                
                return True
                
            except Exception as e:
                # Update error state - will trigger RQ retry
                with get_db_session() as db3:
                    request3 = db3.query(Request).filter_by(id=uuid.UUID(request_id)).first()
                    if request3:
                        request3.error_message = str(e)
                        db3.commit()
                
                # Re-raise to trigger RQ retry
                raise
