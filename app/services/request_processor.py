"""Core request handling service."""
import uuid
from datetime import datetime
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from app.models.request import Request
from app.models.state import RequestType, RequestStatus
from app.infrastructure.task_queue import default_queue
from app.tasks import process_async_request_task


class RequestProcessor:
    """Processes sync and async requests."""
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_request(
        self,
        request_type: RequestType,
        request_id: str,
        callback_url: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Request:
        """
        Create a new request record.
        
        Args:
            request_type: Type of request (sync or async)
            callback_url: Callback URL for async requests
            metadata: Additional request metadata
            
        Returns:
            Created request object
        """
        request = Request(
            id=request_id,
            type=request_type,
            status=RequestStatus.PENDING,
            callback_url=callback_url,
            result_data=metadata
        )
        self.db.add(request)
        self.db.commit()
        self.db.refresh(request)
        return request
    
    def process_sync_request(self, request_id: uuid.UUID) -> Dict[str, Any]:
        """
        Process a synchronous request.
        
        Args:
            request_id: Request ID
            
        Returns:
            Processing result
        """
        request = self.db.query(Request).filter_by(id=request_id).first()
        if not request:
            raise ValueError(f"Request {request_id} not found")
        
        try:
            # Simulate processing work
            request.status = RequestStatus.PROCESSING
            self.db.commit()
            
            # Simulate some work
            result = {
                "request_id": str(request_id),
                "processed_at": datetime.utcnow().isoformat(),
                "result": "success"
            }
            
            request.status = RequestStatus.COMPLETED
            request.processed_at = datetime.utcnow()
            request.result_data = result
            self.db.commit()
            
            return result
            
        except Exception as e:
            request.status = RequestStatus.FAILED
            request.error_message = str(e)
            self.db.commit()
            raise
    
    def enqueue_async_request(self, request_id: uuid.UUID) -> str:
        """
        Enqueue an async request for processing.
        
        Args:
            request_id: Request ID
            
        Returns:
            RQ job ID
        """
        request = self.db.query(Request).filter_by(id=request_id).first()
        if not request:
            raise ValueError(f"Request {request_id} not found")
        
        # Enqueue processing task
        job = default_queue.enqueue(
            process_async_request_task,
            str(request_id),
            job_id=f"process_{request_id}"
        )
        
        request.rq_job_id = job.id
        self.db.commit()
        
        return job.id
    
    def get_request(self, request_id: uuid.UUID) -> Optional[Request]:
        """Get request by ID."""
        return self.db.query(Request).filter_by(id=request_id).first()
