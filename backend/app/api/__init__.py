from fastapi import APIRouter

from app.api import (
    assignments,
    availability,
    brands,
    dashboard,
    employees,
    exports,
    notifications,
    pods,
    processes,
    roster,
)

api_router = APIRouter()
api_router.include_router(employees.router)
api_router.include_router(pods.router)
api_router.include_router(brands.router)
api_router.include_router(processes.router)
api_router.include_router(assignments.router)
api_router.include_router(availability.router)
api_router.include_router(roster.router)
api_router.include_router(dashboard.router)
api_router.include_router(notifications.router)
api_router.include_router(exports.router)
