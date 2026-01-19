"""Synchronous endpoint routes."""
from fastapi import APIRouter, Depends, HTTPException
from httpx import request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, Dict, Any
import uuid

from app.api.dependencies import get_database
from app.services.request_processor import RequestProcessor
from app.models.state import RequestType

router = APIRouter(prefix="/sync", tags=["sync"])


class SyncRequest(BaseModel):
    """Sync request model."""
    data: Optional[Dict[str, Any]] = None


class SyncResponse(BaseModel):
    """Sync response model."""
    request_id: str
    status: str
    result: Dict[str, Any]


@router.post("/", response_model=SyncResponse)
async def create_sync_request(
    request: SyncRequest,
    db: Session = Depends(get_database)
):
    """
    Create and process a synchronous request.
    
    Returns:
        Processing result immediately
    """
    processor = RequestProcessor(db)
    request_id = str(uuid.uuid4())
    try:
        # Create request
        request_obj = processor.create_request(
            request_type=RequestType.SYNC,
            metadata=request.data,
            request_id = request_id
        )
        
        # Process synchronously
        result = processor.process_sync_request(request_obj.id)
        
        return SyncResponse(
            request_id=request_id,
            status="completed",
            result=result
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{request_id}", response_model=SyncResponse)
async def get_sync_request(
    request_id: str,
    db: Session = Depends(get_database)
):
    """
    Get sync request status.
    
    Args:
        request_id: Request ID
    """
    import uuid
    processor = RequestProcessor(db)
    
    try:
        request_obj = processor.get_request(uuid.UUID(request_id))
        if not request_obj:
            raise HTTPException(status_code=404, detail="Request not found")
        
        return SyncResponse(
            request_id=str(request_obj.id),
            status=request_obj.status.value,
            result=request_obj.result_data or {}
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid request ID")
