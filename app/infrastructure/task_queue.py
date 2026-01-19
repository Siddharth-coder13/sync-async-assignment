"""Task queue abstraction."""
import random
from rq import Queue, Retry
from redis import Redis
from typing import Optional

from app.config import settings


def calculate_backoff_intervals(max_retries: int = 5, base_delay: int = 1, max_delay: int = 60) -> list[int]:
    """Calculate exponential backoff intervals with jitter."""
    intervals = []
    for i in range(max_retries):
        delay = min(base_delay * (2 ** i), max_delay)
        # Add ±20% jitter to prevent thundering herd
        jitter = delay * 0.2 * (random.random() * 2 - 1)
        intervals.append(int(delay + jitter))
    return intervals


# Redis connection
redis_conn = Redis.from_url(settings.redis_url)

# Retry configuration
RETRY_CONFIG = Retry(
    max=settings.max_retry_attempts,
    interval=calculate_backoff_intervals(
        max_retries=settings.max_retry_attempts,
        base_delay=settings.retry_base_delay,
        max_delay=settings.retry_max_delay
    )
)

# Queue instances
default_queue = Queue(settings.rq_queue_name, connection=redis_conn)
callback_queue = Queue("callbacks", connection=redis_conn)


def get_queue(queue_name: Optional[str] = None) -> Queue:
    """Get queue by name."""
    if queue_name == "callbacks":
        return callback_queue
    return default_queue
