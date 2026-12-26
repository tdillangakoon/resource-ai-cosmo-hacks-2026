from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai.router import router as ai_router
from app.auth.router import router as auth_router
from app.communities.router import router as communities_router
from app.core.config import get_settings
from app.exchanges.router import router as exchanges_router
from app.impact.router import router as impact_router
from app.learning.router import router as learning_router
from app.listings.router import router as listings_router
from app.moderation.router import router as moderation_router
from app.notifications.router import router as notifications_router
from app.search.router import router as search_router
from app.users.router import router as users_router
from app.wanted.router import router as wanted_router

settings = get_settings()
if settings.environment == "production" and settings.jwt_secret == "change-me-in-env":
    raise RuntimeError("Refusing to start in production with the default JWT_SECRET")

app = FastAPI(title="RE:SOURCE API", version="0.1.0", docs_url="/docs", openapi_url="/openapi.json")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.frontend_origin.split(",") if o.strip()],  # comma-separated
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "Retry-After"
    ],  # browsers hide it from cross-origin JS unless exposed; the UI shows the countdown
)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


API_PREFIX = "/api/v1"
app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(ai_router, prefix=API_PREFIX)
app.include_router(users_router, prefix=API_PREFIX)
app.include_router(communities_router, prefix=API_PREFIX)
app.include_router(listings_router, prefix=API_PREFIX)
app.include_router(search_router, prefix=API_PREFIX)
app.include_router(exchanges_router, prefix=API_PREFIX)
app.include_router(wanted_router, prefix=API_PREFIX)
app.include_router(moderation_router, prefix=API_PREFIX)
app.include_router(impact_router, prefix=API_PREFIX)
app.include_router(learning_router, prefix=API_PREFIX)
app.include_router(notifications_router, prefix=API_PREFIX)
# Add new module routers here: communities, listings, exchanges, search, ...


if settings.environment != "production":  # dev only; production uses Cloudinary
    from pathlib import Path

    from fastapi.staticfiles import StaticFiles

    Path(settings.media_dir).mkdir(exist_ok=True)
    app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")
