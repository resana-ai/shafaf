from fastapi import APIRouter

from shafaf_api.api.v1 import companies, contributions, employer, moderation, public, salaries

router = APIRouter()
for module in (public, salaries, contributions, companies, moderation, employer):
    router.include_router(module.router)
