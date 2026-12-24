from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import api_router
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.models import Employee, User

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        if settings.APP_ENV != "production":
            Base.metadata.create_all(bind=engine)
        # Auto-seed only when database is completely empty on first startup
        db = SessionLocal()
        try:
            if db.query(Employee).count() == 0:
                from seed.seed_data import reset_and_seed

                reset_and_seed(db=db, generate_initial_roster=True)
        finally:
            db.close()
    except Exception:
        logger.exception("Database startup initialization failed")
    yield


app = FastAPI(
    title="RosterIQ API",
    description="Intelligent Workforce & Monthly Roster Management API",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")


@app.get("/health")
@app.get("/api/health")
def health_check():
    db_kind = "sqlite" if settings.sqlalchemy_database_url.startswith("sqlite") else "postgresql"
    db_connected = False
    tables_ready = False
    users_count = None
    db_error = None
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        db_connected = True
        users_count = db.query(User).count()
        tables_ready = True
    except Exception as exc:
        db_error = type(exc).__name__
        logger.exception("Health check DB error")
    finally:
        db.close()
    return {
        "status": "ok" if (db_connected and tables_ready) else "degraded",
        "service": "rosteriq-api",
        "database": db_kind,
        "db_connected": db_connected,
        "tables_ready": tables_ready,
        "users_count": users_count,
        "db_error": db_error,
    }
