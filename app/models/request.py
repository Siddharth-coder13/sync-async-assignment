"""Request domain model."""
import uuid
from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy import Column, String, DateTime, Integer, JSON, Enum as SQLEnum, TypeDecorator
from sqlalchemy.ext.declarative import declarative_base

from app.models.state import RequestType, RequestStatus

Base = declarative_base()


class GUID(TypeDecorator):
    """Platform-independent GUID type for SQLite compatibility.
    
    Stores UUID as string in SQLite, supports native UUID in PostgreSQL.
    """
    impl = String
    cache_ok = True
    
    def load_dialect_impl(self, dialect):
        if dialect.name == 'postgresql':
            from sqlalchemy.dialects.postgresql import UUID as PostgresUUID
            return dialect.type_descriptor(PostgresUUID())
        else:
            return dialect.type_descriptor(String(36))
    
    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        elif dialect.name == 'postgresql':
            return value
        else:
            if not isinstance(value, uuid.UUID):
                return str(value)
            return str(value)
    
    def process_result_value(self, value, dialect):
        if value is None:
            return value
        else:
            if not isinstance(value, uuid.UUID):
                return uuid.UUID(value)
            return value


class Request(Base):
    """Request model for tracking sync and async requests."""
    
    __tablename__ = 'requests'
    
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    type = Column(SQLEnum(RequestType), nullable=False)
    status = Column(SQLEnum(RequestStatus), nullable=False, default=RequestStatus.PENDING)
    
    callback_url = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    processed_at = Column(DateTime, nullable=True)
    
    callback_attempts = Column(Integer, default=0, nullable=False)
    last_callback_attempt = Column(DateTime, nullable=True)
    next_retry_at = Column(DateTime, nullable=True)
    
    result_data = Column(JSON, nullable=True)
    error_message = Column(String, nullable=True)
    rq_job_id = Column(String, nullable=True)  # Track RQ job ID
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert request to dictionary."""
        return {
            "id": str(self.id),
            "type": self.type.value,
            "status": self.status.value,
            "callback_url": self.callback_url,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "processed_at": self.processed_at.isoformat() if self.processed_at else None,
            "callback_attempts": self.callback_attempts,
            "last_callback_attempt": self.last_callback_attempt.isoformat() if self.last_callback_attempt else None,
            "next_retry_at": self.next_retry_at.isoformat() if self.next_retry_at else None,
            "result_data": self.result_data,
            "error_message": self.error_message,
            "rq_job_id": self.rq_job_id,
        }
