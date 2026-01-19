"""State machine definitions."""
from enum import Enum


class RequestType(str, Enum):
    """Request type enumeration."""
    SYNC = "sync"
    ASYNC = "async"


class RequestStatus(str, Enum):
    """Request status enumeration."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    CALLBACK_PENDING = "callback_pending"
    CALLBACK_RETRYING = "callback_retrying"
    CALLBACK_DELIVERED = "callback_delivered"
    CALLBACK_FAILED = "callback_failed"
    FAILED = "failed"
