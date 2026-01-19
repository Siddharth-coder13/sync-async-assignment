"""FastAPI application entry point."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import sync, async_route
from app.infrastructure.database import init_db

# Initialize database
init_db()

# Create FastAPI app
app = FastAPI(
    title="Sync/Async Callback Demo API",
    description="Demo API for sync and async request processing with callbacks",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(sync.router)
app.include_router(async_route.router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Sync/Async Callback Demo API",
        "docs": "/docs",
        "health": "/health"
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy"}
