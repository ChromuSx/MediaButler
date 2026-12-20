from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.cloud_storage import CloudConfig
from core.config import LimitsConfig, PathsConfig, TMDBConfig
from web.backend.auth import get_current_user, require_admin
from web.backend.routers.settings import router


def test_settings_show_storage_and_reject_fake_save():
    app = FastAPI()
    cfg = SimpleNamespace(
        paths=PathsConfig(Path("/movies"), Path("/tv"), Path("/temp")),
        limits=LimitsConfig(), tmdb=TMDBConfig(api_key="not-to-be-exposed"),
        cloud=None,
    )
    app.state.config = cfg
    app.include_router(router, prefix="/settings")
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(is_admin=True)
    app.dependency_overrides[require_admin] = lambda: SimpleNamespace(is_admin=True)
    client = TestClient(app)
    original = client.get("/settings/").json()
    assert original["storage_mode"] == "local" and original["paths"]["movies_path"] == "/movies"
    assert "not-to-be-exposed" not in str(original)
    changed = {**original, "paths": {**original["paths"], "movies_path": "/elsewhere"}}
    response = client.patch("/settings/", json=changed)
    assert response.status_code == 409
    assert client.get("/settings/").json() == original
    cfg.cloud = CloudConfig("demo:Movies", "demo:Series", Path("/private/config"))
    observed = client.get("/settings/").json()
    assert observed["storage_mode"] == "cloud"
    assert observed["paths"] == {
        "movies_path": "demo:Movies", "tv_path": "demo:Series", "download_path": "/temp"}
    assert "/private/config" not in str(observed)
