"""
Main FastAPI application for CI/CD for Prompts API.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.database import init_db, engine
from app.models import prompt_template, prompt_history, shadow_mode, shadow_logs
from app.api import prompts

# Initialize database
init_db()

# Create FastAPI app
app = FastAPI(
    title="CI/CD for Prompts API",
    description="A system for versioning, evaluating, and self-optimizing prompt templates",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(prompts.router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "CI/CD for Prompts API",
        "version": "1.0.0",
        "endpoints": {
            "POST /prompts": "Register a new base prompt",
            "GET /prompts/{slug}": "Get production version by slug",
            "GET /generate/{slug}": "Execute production prompt",
            "POST /prompts/{id}/optimize": "Trigger optimization",
            "GET /prompts/{id}/diff": "Compare candidate vs production",
            "GET /prompts": "List all prompts",
            "GET /prompts/shadow-mode/comparisons": "Get shadow mode comparisons",
            "GET /prompts/shadow-mode/statistics": "Get shadow mode statistics",
            "GET /prompts/{slug}/shadow-mode/candidate": "Get shadow mode candidate",
            "GET /prompts/shadow-deployment/logs": "Get shadow deployment logs",
            "GET /prompts/shadow-deployment/statistics": "Get shadow deployment statistics"
        }
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy"}

