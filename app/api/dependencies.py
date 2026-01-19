"""Shared API dependencies."""
from fastapi import Depends
from sqlalchemy.orm import Session

from app.infrastructure.database import get_db


def get_database() -> Session:
    """Dependency to get database session."""
    return next(get_db())
