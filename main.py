"""
Rental Agreement Red-Flag Scanner - Main Application Entry Point
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging
import uvicorn

from config import get_settings
from routes import (
    documents, analysis, benchmarks, legal, 
    negotiation, comparison, export, health
)
from models.database import db_manager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    # Startup
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info(f"AWS Region: {settings.AWS_REGION}")
    logger.info(f"S3 Bucket: {settings.S3_BUCKET_NAME}")
    
    # Initialize database tables (create if not exist)
    # This would be done via CloudFormation/CDK in production
    
    yield
    
    # Shutdown
    logger.info("Shutting down...")


# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered rental agreement risk analysis for Indian tenancy laws",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(health.router)
app.include_router(documents.router)
app.include_router(analysis.router)
app.include_router(benchmarks.router)
app.include_router(legal.router)
app.include_router(negotiation.router)
app.include_router(comparison.router)
app.include_router(export.router)


# Root endpoint
@app.get("/")
async def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "description": "Rental Agreement Red-Flag Scanner API",
        "documentation": "/docs",
        "health": "/health",
        "endpoints": {
            "documents": "/documents",
            "analysis": "/analysis",
            "benchmarks": "/benchmarks",
            "legal": "/legal",
            "negotiation": "/negotiation",
            "comparison": "/compare",
            "export": "/export"
        }
    }


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return {
        "error": "Internal server error",
        "detail": str(exc) if settings.DEBUG else "An unexpected error occurred"
    }


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level="info"
    )