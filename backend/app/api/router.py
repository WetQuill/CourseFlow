from fastapi import APIRouter

from app.api import courses


api_router = APIRouter(prefix="/api")
api_router.include_router(courses.router)
