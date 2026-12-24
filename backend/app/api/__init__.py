from fastapi import APIRouter, Depends

from app.api import (
    assignments,
    auth,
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
from app.utils.security import get_current_user

api_router = APIRouter()
api_router.include_router(auth.router)

protected_deps = [Depends(get_current_user)]
api_router.include_router(employees.router, dependencies=protected_deps)
api_router.include_router(pods.router, dependencies=protected_deps)
api_router.include_router(brands.router, dependencies=protected_deps)
api_router.include_router(processes.router, dependencies=protected_deps)
api_router.include_router(assignments.router, dependencies=protected_deps)
api_router.include_router(availability.router, dependencies=protected_deps)
api_router.include_router(roster.router, dependencies=protected_deps)
api_router.include_router(dashboard.router, dependencies=protected_deps)
api_router.include_router(notifications.router, dependencies=protected_deps)
api_router.include_router(exports.router, dependencies=protected_deps)
