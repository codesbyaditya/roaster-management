from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.models import Employee

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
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
    return {"status": "ok", "service": "rosteriq-api"}
