from fastapi import APIRouter

from api.v1.auth.route import auth_router

v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(auth_router)
