from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Neon gives postgresql://...; we normalise to the psycopg3 driver in db/session.py
    database_url: str = "postgresql+psycopg://resource:resource@localhost:5432/resource"
    jwt_secret: str = "change-me-in-env"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 14
    frontend_origin: str = "http://localhost:5173"
    gemini_api_key: str = ""
    # Model names change often. Verify yours with:
    #   curl -H "x-goog-api-key: $GEMINI_API_KEY" https://generativelanguage.googleapis.com/v1beta/models
    gemini_embed_model: str = "gemini-embedding-001"
    gemini_vision_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = 20.0
    embedding_dim: int = 768

    environment: str = "development"  # set ENVIRONMENT=production on Render
    rate_limit_enabled: bool = True

    # Image storage: Cloudinary when configured, otherwise local disk (dev only; Render's disk is ephemeral)
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""
    media_dir: str = "media"
    public_base_url: str = "http://localhost:8000"
    max_images_per_listing: int = 5

    # Wanted-post matching: cosine similarity needed to notify. Tune on real embeddings.
    wanted_match_threshold: float = 0.6
    wanted_match_radius_km: float = 25.0

    # Adaptive ranking (P2). Off by default: the static weights stay in charge until you flip this.
    adaptive_ranking: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
