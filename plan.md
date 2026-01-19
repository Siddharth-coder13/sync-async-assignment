# FastAPI + RQ + SQLite Architecture Plan

## Technology Stack Selection: Why FastAPI + RQ + SQLite?

### Decision Rationale

**FastAPI** - Modern, fast Python web framework

- Built-in async support
- Automatic API documentation (OpenAPI/Swagger)
- Type validation with Pydantic
- High performance (comparable to Node.js/Go)
- Easy to demonstrate and understand

**RQ (Redis Queue)** - Lightweight task queue

- **Simpler than Celery**: Less configuration, easier to understand
- **Built-in retry mechanisms**: Automatic retries with exponential backoff
- **Persistent queue**: Tasks survive restarts (unlike BackgroundTasks)
- **Distributed workers**: Can scale horizontally for load testing
- **Redis dependency**: Single external service (vs Celery's complexity)
- **Good for demos**: Production-like behavior without production complexity
- **Handles load testing volume**: Can process thousands of requests/second with multiple workers

**SQLite** - Embedded database

- **Zero setup**: No separate database server needed
- **File-based**: Easy to inspect and debug
- **Sufficient for demos**: Handles moderate to high volume (1,000-5,000 RPS)
- **ACID compliance**: Reliable state tracking
- **Easy to demonstrate**: Can show database state directly

### Why Not Other Options?

| Option | Why Not Chosen |

|--------|----------------|

| **FastAPI BackgroundTasks** | No persistence, lost on restart, limited concurrency, can't handle load testing volume |

| **asyncio Tasks** | In-memory only, complex retry logic, lost on restart, manual state management |

| **Celery** | Overkill for demo, complex setup, more moving parts, harder to explain |

| **PostgreSQL** | Requires separate database server, more setup complexity, unnecessary for demo |

### Capacity Expectations

- **Sync requests**: 1,000-3,000 RPS (single FastAPI instance)
- **Async requests**: 2,000-5,000 RPS (with RQ workers)
- **Callback delivery**: 1,000-2,000 concurrent callbacks (with multiple RQ workers)
- **Load testing**: Can demonstrate "thousands of requests/second" with proper worker scaling

## Architecture Overview

### System Architecture

```mermaid
graph TB
    subgraph "FastAPI Application"
        API[FastAPI API Server]
        Routes[API Routes<br/>sync.py, async.py]
    end
    
    subgraph "Service Layer"
        Processor[RequestProcessor]
        CallbackSvc[CallbackService]
        RetryMgr[RetryManager]
    end
    
    subgraph "RQ Infrastructure"
        Redis[(Redis Queue)]
        Worker1[RQ Worker 1]
        Worker2[RQ Worker 2]
        WorkerN[RQ Worker N]
    end
    
    subgraph "Data Layer"
        SQLite[(SQLite Database)]
    end
    
    subgraph "External"
        Client[HTTP Client]
        CallbackURL[Callback URLs]
    end
    
    Client -->|HTTP Request| API
    API --> Routes
    Routes --> Processor
    Processor --> SQLite
    Processor --> Redis
    Redis --> Worker1
    Redis --> Worker2
    Redis --> WorkerN
    Worker1 --> CallbackSvc
    Worker2 --> CallbackSvc
    WorkerN --> CallbackSvc
    CallbackSvc --> RetryMgr
    CallbackSvc --> SQLite
    CallbackSvc -->|HTTP POST| CallbackURL
    RetryMgr --> Redis
```

### Component Responsibilities

**FastAPI Application**

- Receives HTTP requests (sync and async)
- Validates request data
- Returns immediate responses
- Enqueues async tasks to RQ

**RQ Workers**

- Process async requests in background
- Deliver callbacks with retry logic
- Handle retry scheduling automatically
- Scale horizontally (multiple workers)

**SQLite Database**

- Stores request state and metadata
- Tracks callback attempts and timestamps
- Provides observability and metrics
- Survives application restarts

**Redis Queue**

- Persistent task queue
- Job deduplication (via job_id)
- Retry scheduling
- Dead letter queue (FailedJobRegistry)

## Request Lifecycle with RQ

### State Machine

```mermaid
stateDiagram-v2
    [*] --> Pending: Create Request
    Pending --> Processing: RQ Worker Starts
    Processing --> Completed: Success (Sync)
    Processing --> CallbackPending: Success (Async)
    CallbackPending --> CallbackDelivered: Callback Success
    CallbackPending --> CallbackRetrying: Callback Failed (RQ Retry)
    CallbackRetrying --> CallbackDelivered: Retry Success
    CallbackRetrying --> CallbackFailed: Max Retries (RQ)
    Processing --> Failed: Processing Error
    Completed --> [*]
    CallbackDelivered --> [*]
    CallbackFailed --> [*]
```

### Request Flow Sequence

```mermaid
sequenceDiagram
    participant Client
    participant FastAPI
    participant SQLite
    participant Redis
    participant RQWorker
    participant CallbackURL

    Client->>FastAPI: POST /async (callback_url)
    FastAPI->>SQLite: Create request record (status: pending)
    FastAPI->>Redis: Enqueue process_task(request_id)
    FastAPI->>Client: 202 Accepted (request_id)
    
    Redis->>RQWorker: Dequeue process_task
    RQWorker->>RQWorker: Execute business logic
    RQWorker->>SQLite: Update status: processing
    
    RQWorker->>SQLite: Update status: callback_pending
    RQWorker->>Redis: Enqueue callback_task(request_id, callback_url)
    
    Redis->>RQWorker: Dequeue callback_task
    RQWorker->>CallbackURL: POST callback payload
    
    alt Callback Success
        CallbackURL-->>RQWorker: 200 OK
        RQWorker->>SQLite: Update status: callback_delivered
    else Callback Failure
        CallbackURL-->>RQWorker: 500/Timeout
        RQWorker->>SQLite: Update callback_attempts
        RQWorker->>Redis: RQ automatically retries (exponential backoff)
        Redis->>RQWorker: Retry callback_task (after delay)
    end
```

## RQ Retry Mechanisms

### Built-in Retry Configuration

RQ provides automatic retry handling with configurable backoff:

```python
from rq import Queue
from rq.job import Retry
import random

def calculate_backoff_intervals(max_retries=5, base_delay=1, max_delay=60):
    """Calculate exponential backoff with jitter"""
    intervals = []
    for i in range(max_retries):
        delay = min(base_delay * (2 ** i), max_delay)
        # Add ±20% jitter to prevent thundering herd
        jitter = delay * 0.2 * (random.random() * 2 - 1)
        intervals.append(int(delay + jitter))
    return intervals

# Retry configuration
RETRY_CONFIG = Retry(
    max=5,  # Maximum retry attempts
    interval=calculate_backoff_intervals(max_retries=5)  # [1, 2, 4, 8, 16] seconds
)
```

### Retry Features

1. **Automatic Retries**: RQ handles retry execution automatically
2. **Exponential Backoff**: Configurable delay intervals
3. **Job Persistence**: Retries survive worker restarts
4. **Dead Letter Queue**: Failed jobs moved to FailedJobRegistry
5. **Job Deduplication**: Use `job_id` to prevent duplicate processing
6. **Custom Exception Handling**: `exc_handler` for custom retry logic

### Integration with SQLite State Tracking

RQ handles retry execution; SQLite tracks state:

```python
# RQ job with retry + SQLite state tracking
def deliver_callback_task(request_id, callback_url, payload):
    """RQ task that delivers callback with automatic retries"""
    try:
        # Update SQLite: track attempt
        request = db.query(Request).filter_by(id=request_id).first()
        request.callback_attempts += 1
        request.last_callback_attempt = datetime.utcnow()
        request.status = 'callback_retrying'
        db.commit()
        
        # Deliver callback
        response = httpx.post(callback_url, json=payload, timeout=10)
        response.raise_for_status()
        
        # Success: update SQLite
        request.status = 'callback_delivered'
        request.processed_at = datetime.utcnow()
        db.commit()
        
        return True
        
    except Exception as e:
        # RQ will automatically retry based on configuration
        # Update SQLite with error info
        request = db.query(Request).filter_by(id=request_id).first()
        request.error_message = str(e)
        db.commit()
        
        raise  # Re-raise to trigger RQ retry
```

## Request Storm Prevention

### 1. Job Deduplication (RQ Built-in)

```python
# Use request_id as job_id to prevent duplicate callbacks
queue.enqueue(
    deliver_callback_task,
    request_id,
    callback_url,
    payload,
    job_id=f"callback_{request_id}",  # Prevents duplicates
    retry=RETRY_CONFIG
)
```

### 2. Circuit Breaker (Custom with SQLite)

```python
class CircuitBreaker:
    """Prevents retrying callbacks to failing URLs"""
    
    def should_retry(self, callback_url: str) -> bool:
        """Check if callback URL should be retried"""
        # Query SQLite for recent failure rate
        recent_attempts = db.query(Request).filter(
            Request.callback_url == callback_url,
            Request.last_callback_attempt > datetime.utcnow() - timedelta(minutes=5)
        ).all()
        
        if len(recent_attempts) < 5:
            return True
        
        failures = sum(1 for r in recent_attempts 
                      if r.status == 'callback_failed')
        failure_rate = failures / len(recent_attempts)
        
        return failure_rate < 0.5  # 50% threshold
```

### 3. Rate Limiting per Callback URL

```python
from rq.registry import StartedJobRegistry

def enqueue_with_rate_limit(queue, callback_url, task_func, *args):
    """Limit concurrent callbacks per URL"""
    active_registry = StartedJobRegistry(queue=queue)
    active_jobs = active_registry.get_job_ids()
    
    # Count active callbacks for this URL
    url_active_count = sum(1 for job_id in active_jobs 
                          if callback_url in queue.job_class.fetch(job_id).args)
    
    if url_active_count >= MAX_CONCURRENT_PER_URL:
        # Delay enqueue instead of immediate retry
        queue.enqueue_in(
            timedelta(seconds=60),
            task_func,
            *args,
            retry=RETRY_CONFIG
        )
    else:
        queue.enqueue(task_func, *args, retry=RETRY_CONFIG)
```

### 4. Queue Depth Monitoring

```python
def check_queue_health(queue):
    """Monitor queue depth for backpressure"""
    queue_length = len(queue)
    
    if queue_length > QUEUE_THRESHOLD:
        # Slow down new async requests
        return False
    
    return True
```

## Implementation Details

### Directory Structure (Same as Original)

```
app/
├── api/
│   ├── routes/
│   │   ├── sync.py          # Synchronous endpoint
│   │   └── async.py          # Asynchronous endpoint
│   └── dependencies.py       # Shared dependencies (RQ queue, DB session)
├── services/
│   ├── request_processor.py  # Core request handling
│   ├── callback_service.py   # Callback delivery (RQ integration)
│   └── retry_manager.py      # Retry logic + circuit breaker
├── models/
│   ├── request.py            # Request domain model (SQLAlchemy)
│   └── state.py              # State machine enums
├── infrastructure/
│   ├── database.py           # SQLite connection/session
│   ├── task_queue.py         # RQ queue initialization
│   └── http_client.py        # HTTP client for callbacks (httpx)
├── config.py                 # Configuration (RQ, Redis, SQLite)
├── tasks.py                  # RQ task definitions
└── main.py                   # FastAPI app entry point

load_tester/
├── generator.py              # Load generation logic
├── metrics.py                # Metrics collection
└── reporter.py               # Results reporting
```

### Key Files Implementation

**app/infrastructure/task_queue.py**

- Initialize RQ connection to Redis
- Create queue instances (default, callbacks, retries)
- Configure retry settings

**app/tasks.py** (New file)

- RQ task definitions
- `process_async_request_task(request_id)`
- `deliver_callback_task(request_id, callback_url, payload)`
- Retry handlers and exception handling

**app/services/callback_service.py**

- Enqueue callback tasks to RQ
- Integrate with SQLite for state tracking
- Circuit breaker checks
- Rate limiting logic

**app/config.py**

- Redis connection settings
- RQ retry configuration
- SQLite database path
- Circuit breaker thresholds

## Database Schema (SQLite)

```python
from sqlalchemy import Column, String, DateTime, Integer, JSON, Enum
from sqlalchemy.dialects.sqlite import UUID
import uuid

class Request(Base):
    __tablename__ = 'requests'
    
    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    type = Column(Enum('sync', 'async'), nullable=False)
    status = Column(Enum(
        'pending', 'processing', 'completed',
        'callback_pending', 'callback_retrying',
        'callback_delivered', 'callback_failed', 'failed'
    ), nullable=False, default='pending')
    
    callback_url = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    processed_at = Column(DateTime, nullable=True)
    
    callback_attempts = Column(Integer, default=0)
    last_callback_attempt = Column(DateTime, nullable=True)
    next_retry_at = Column(DateTime, nullable=True)
    
    result_data = Column(JSON, nullable=True)
    error_message = Column(String, nullable=True)
    rq_job_id = Column(String, nullable=True)  # Track RQ job ID
```

## Load Testing with RQ

### Worker Scaling

For load testing, run multiple RQ workers:

```bash
# Terminal 1: FastAPI server
uvicorn app.main:app --reload

# Terminal 2-5: RQ workers (scale as needed)
rq worker --url redis://localhost:6379
rq worker --url redis://localhost:6379
rq worker --url redis://localhost:6379
rq worker --url redis://localhost:6379
```

### Expected Performance

- **Single RQ worker**: ~500-1,000 callbacks/second
- **4 RQ workers**: ~2,000-4,000 callbacks/second
- **8 RQ workers**: ~4,000-8,000 callbacks/second

### Monitoring RQ

```python
from rq import Queue
from rq.registry import FailedJobRegistry, StartedJobRegistry

# Check queue length
queue = Queue('callbacks', connection=redis_conn)
queue_length = len(queue)

# Check failed jobs (dead letter queue)
failed_registry = FailedJobRegistry(queue=queue)
failed_count = len(failed_registry)

# Check active jobs
started_registry = StartedJobRegistry(queue=queue)
active_count = len(started_registry)
```

## Dependencies

### Core Dependencies

```txt
fastapi>=0.104.0
uvicorn[standard]>=0.24.0
rq>=1.15.0
redis>=5.0.0
sqlalchemy>=2.0.0
httpx>=0.25.0
pydantic>=2.0.0
python-multipart>=0.0.6
```

### Development Dependencies

```txt
pytest>=7.4.0
pytest-asyncio>=0.21.0
```

## Setup Instructions

1. **Install Redis**:
   ```bash
   # macOS
   brew install redis
   redis-server
   
   # Or use Docker
   docker run -d -p 6379:6379 redis:alpine
   ```

2. **Install Python dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Initialize SQLite database**:
   ```bash
   python -m app.infrastructure.database init_db
   ```

4. **Start FastAPI server**:
   ```bash
   uvicorn app.main:app --reload
   ```

5. **Start RQ workers** (in separate terminals):
   ```bash
   rq worker --url redis://localhost:6379
   ```


## Key Advantages of This Stack

1. **Demo-Friendly**: Simple setup, easy to explain
2. **Production-Like**: Real retry mechanisms, persistent queues
3. **Scalable**: Can handle load testing volumes with worker scaling
4. **Observable**: SQLite for state, RQ registries for queue monitoring
5. **Maintainable**: Clean separation of concerns, standard patterns
6. **Educational**: Shows real-world async patterns without complexity overhead

## Tradeoffs

### Advantages

- Simpler than Celery (easier to understand and demo)
- Built-in retry mechanisms (less custom code)
- Persistent queue (survives restarts)
- Can scale horizontally (multiple workers)
- Single external dependency (Redis)

### Limitations

- Requires Redis (additional service)
- Less feature-rich than Celery (no scheduled tasks, no complex workflows)
- SQLite write contention at very high volumes (>5,000 RPS)
- Single Redis instance (no high availability without setup)

### Mitigations

- Redis is lightweight and easy to run locally
- For demo purposes, RQ features are sufficient
- SQLite handles demo volumes adequately
- Can add Redis Sentinel/Cluster if needed (not required for demo)