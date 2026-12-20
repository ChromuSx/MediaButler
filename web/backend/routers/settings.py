"""Display deployment settings without pretending to update the bot."""

from fastapi import APIRouter, Depends, HTTPException, Request

from core.config import Config
from web.backend.auth import AuthUser, get_current_user, require_admin
from web.backend.models import LimitSettings, PathSettings, SettingsResponse, TMDBSettings


router = APIRouter()


def get_config(request: Request) -> Config:
    return request.app.state.config


@router.get("/", response_model=SettingsResponse)
async def get_settings(
    config: Config = Depends(get_config),
    current_user: AuthUser = Depends(get_current_user),
):
    cloud = getattr(config, "cloud", None)
    return SettingsResponse(
        paths=PathSettings(
            movies_path=cloud.movies if cloud else str(config.paths.movies),
            tv_path=cloud.tv if cloud else str(config.paths.tv),
            download_path=str(config.paths.temp),
        ),
        limits=LimitSettings(
            max_concurrent_downloads=config.limits.max_concurrent_downloads,
            min_free_space_gb=config.limits.min_free_space_gb,
            max_file_size_gb=config.limits.max_file_size_gb,
        ),
        tmdb=TMDBSettings(
            enabled=config.tmdb.is_enabled,
            language=config.tmdb.language,
        ),
        storage_mode="cloud" if cloud else "local",
        jellyfin_updates=bool(cloud and cloud.jellyfin_url),
    )


@router.patch("/", response_model=SettingsResponse)
async def update_settings(current_user: AuthUser = Depends(require_admin)):
    raise HTTPException(
        status_code=409,
        detail="These settings are managed by the deployment. Update the environment and restart the bot and dashboard.",
    )
