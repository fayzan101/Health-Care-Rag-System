from datetime import datetime
from contextlib import asynccontextmanager
import asyncio
import logging

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import check_database_connection, init_database
from app.logging_config import setup_logging
from app.middleware.rate_limit import RateLimitMiddleware
from app.routers import auth, documents, organizations, rag, users
from app.services.rag_service import rag_service

logger = logging.getLogger("healthcare_rag")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging(settings.debug)
    logger.info("Starting Healthcare RAG System")

    init_database()
    logger.info("Database initialized")

    if settings.preload_models:
        logger.info("Preloading ML models in background thread...")
        await asyncio.to_thread(rag_service.warmup_models)
        logger.info("ML models preloaded")

    yield
    logger.info("Shutting down Healthcare RAG System")


app = FastAPI(
    title="Healthcare RAG System",
    description=(
        "A Retrieval-Augmented Generation system for healthcare document analysis "
        "and question answering with HIPAA-oriented controls"
    ),
    version="1.2.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(organizations.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(documents.router, prefix="/api/v1")
app.include_router(rag.router, prefix="/api/v1")


@app.get("/health", tags=["health"])
async def health_check():
    db_ok = check_database_connection()
    model_status = rag_service.health_status()

    overall = "healthy"
    if not db_ok:
        overall = "unhealthy"
    elif settings.preload_models and not model_status.get("models_ready"):
        overall = "degraded"

    return {
        "status": overall,
        "timestamp": datetime.utcnow(),
        "service": "Healthcare RAG System",
        "version": "1.2.0",
        "database": {"status": "healthy" if db_ok else "unhealthy"},
        "models": model_status,
        "compliance": {
            "encryption_enabled": settings.encryption_enabled,
            "rate_limit_enabled": settings.rate_limit_enabled,
        },
    }


@app.get("/health/ready", tags=["health"])
async def readiness_check():
    if not check_database_connection():
        return JSONResponse(
            status_code=503,
            content={"ready": False, "database": {"status": "unhealthy"}},
        )

    if settings.preload_models and not rag_service.health_status().get("models_ready"):
        await asyncio.to_thread(rag_service.warmup_models)

    return {"ready": True, "models": rag_service.health_status()}


@app.get("/", tags=["root"])
async def root():
    return {
        "message": "Welcome to Healthcare RAG System API",
        "version": "1.2.0",
        "docs": "/docs",
        "health": "/health",
        "endpoints": {
            "authentication": "/api/v1/auth",
            "organizations": "/api/v1/organizations",
            "users": "/api/v1/users",
            "documents": "/api/v1/documents",
            "rag": "/api/v1/rag",
        },
    }


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.exception("Unhandled error on %s", request.url.path)
    content = {
        "detail": "Internal server error",
        "timestamp": datetime.utcnow().isoformat(),
    }
    if settings.debug:
        content["message"] = str(exc)
    return JSONResponse(status_code=500, content=content)


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level="info",
    )
