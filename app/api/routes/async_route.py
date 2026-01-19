"""Asynchronous endpoint routes."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, HttpUrl
from typing import Optional, Dict, Any
import uuid

from app.api.dependencies import get_database
from app.services.request_processor import RequestProcessor
from app.models.state import RequestType

router = APIRouter(prefix="/async", tags=["async"])


class AsyncRequest(BaseModel):
    """Async request model."""
    callback_url: HttpUrl
    data: Optional[Dict[str, Any]] = None
    request_id: str


class AsyncResponse(BaseModel):
    """Async response model."""
    request_id: str
    status: str
    message: str


@router.post("/", response_model=AsyncResponse)
async def create_async_request(
    request: AsyncRequest,
    db: Session = Depends(get_database)
):
    """
    Create an asynchronous request.
    
    Returns:
        202 Accepted with request ID
    """
    processor = RequestProcessor(db)
    
    try:
        # Create request
        request_obj = processor.create_request(
            request_type=RequestType.ASYNC,
            callback_url=str(request.callback_url),
            metadata=request.data,
            request_id=request.request_id
        )
        
        # Enqueue for processing
        job_id = processor.enqueue_async_request(request_obj.id)
        
        return AsyncResponse(
            request_id=request.request_id,
            status="accepted",
            message=f"Request queued for processing. Job ID: {job_id}"
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{request_id}")
async def get_async_request(
    request_id: str,
    db: Session = Depends(get_database)
):
    """
    Get async request status.
    
    Args:
        request_id: Request ID
    """
    processor = RequestProcessor(db)
    
    try:
        request_obj = processor.get_request(uuid.UUID(request_id))
        if not request_obj:
            raise HTTPException(status_code=404, detail="Request not found")
        
        return {
            "request_id": str(request_obj.id),
            "status": request_obj.status.value,
            "callback_url": request_obj.callback_url,
            "callback_attempts": request_obj.callback_attempts,
            "created_at": request_obj.created_at.isoformat() if request_obj.created_at else None,
            "processed_at": request_obj.processed_at.isoformat() if request_obj.processed_at else None,
            "error_message": request_obj.error_message,
        }
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid request ID")
