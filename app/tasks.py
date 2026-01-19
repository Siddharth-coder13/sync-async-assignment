"""RQ task definitions."""
import uuid
from typing import Dict, Any
from rq import get_current_job

from app.infrastructure.database import get_db_session
from app.models.request import Request
from app.models.state import RequestStatus
from app.services.callback_service import CallbackService


def process_async_request_task(request_id: str):
    """
    Process an async request (RQ task).
    
    Args:
        request_id: Request ID as string
    """
    with get_db_session() as db:
        request = db.query(Request).filter_by(id=uuid.UUID(request_id)).first()
        if not request:
            raise ValueError(f"Request {request_id} not found")
        
        try:
            # Update status to processing
            request.status = RequestStatus.PROCESSING
            db.commit()
            
            # Simulate processing work
            # In a real scenario, this would do actual work
            result = {
                "request_id": request_id,
                "processed_at": str(uuid.uuid4()),  # Simulated result
                "result": "success"
            }
            
            # Update request with result
            request.result_data = result
            request.status = RequestStatus.CALLBACK_PENDING
            db.commit()
            
            # Enqueue callback delivery
            if request.callback_url:
                callback_service = CallbackService(db)
                callback_service.enqueue_callback(
                    request.id,
                    request.callback_url,
                    {
                        "request_id": request_id,
                        "status": "completed",
                        "result": result
                    }
                )
            else:
                # No callback URL - mark as completed
                request.status = RequestStatus.COMPLETED
                db.commit()
                
        except Exception as e:
            request.status = RequestStatus.FAILED
            request.error_message = str(e)
            db.commit()
            raise


def deliver_callback_task(request_id: str, callback_url: str, payload: Dict[str, Any]):
    """
    Deliver callback (RQ task with automatic retries).
    
    Args:
        request_id: Request ID as string
        callback_url: Callback URL
        payload: Payload to send
    """
    callback_service = CallbackService(None)  # Will use its own DB session
    callback_service.deliver_callback(request_id, callback_url, payload)
