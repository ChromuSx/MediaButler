import asyncio
import hashlib
import shutil
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from aiohttp import web

from core.cloud_storage import CloudConfig, CloudStorage, DeliveryError, filename_part
from core.downloader import DownloadManager
from models.download import DownloadInfo, DownloadStatus


@pytest.fixture
def delivery(tmp_path):
    root = tmp_path / "spool"
    movie = root / "Film prova (2026)" / "Video prova.mp4"
    movie.parent.mkdir(parents=True)
    movie.write_bytes(b"known video content")
    sub = movie.with_suffix(".it.srt")
    sub.write_bytes(b"known subtitles")
    jobs = [(p, p.relative_to(root).as_posix()) for p in (movie, sub)]
    config = CloudConfig("demo:Movies", "demo:TV Shows", tmp_path / "rclone.conf")
    return root, movie, sub, jobs, CloudStorage(config)


def hashed(data):
    return (len(data), hashlib.sha256(data).digest())


@pytest.mark.asyncio
async def test_verified_batch_notifies_then_deletes(delivery):
    root, movie, sub, jobs, cloud = delivery
    contents = {rel: p.read_bytes() for p, rel in jobs}

    async def rclone(op, *args, **kw):
        if op == "cat":
            return hashed(contents[args[-1].removeprefix("demo:TV Shows/")])
        assert args[-1].startswith("demo:TV Shows/")
        assert "--immutable" in args

    async def notify(paths, is_movie):
        assert not is_movie
        assert paths == list(contents)
        assert movie.is_file() and sub.is_file()
        return True

    cloud._rclone = rclone
    cloud.notify_jellyfin = notify
    assert await cloud.deliver(root, jobs, False)
    assert not movie.exists() and not sub.exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["corrupt", "upload", "notification", "cancel"])
async def test_failure_keeps_every_original(delivery, failure):
    root, movie, sub, jobs, cloud = delivery
    contents = {rel: p.read_bytes() for p, rel in jobs}

    async def rclone(op, *args, **kw):
        path = args[-1].removeprefix("demo:Movies/")
        if path.endswith(".srt"):
            if failure == "upload":
                raise DeliveryError("upload failed")
            if failure == "cancel":
                raise asyncio.CancelledError
            if failure == "corrupt" and op == "cat":
                return hashed(b"x" * len(contents[path]))
        if op == "cat":
            return hashed(contents[path])

    async def notify(paths, is_movie):
        assert failure == "notification"
        raise DeliveryError("Jellyfin unavailable")

    cloud._rclone = rclone
    cloud.notify_jellyfin = notify
    with pytest.raises(asyncio.CancelledError if failure == "cancel" else DeliveryError):
        await cloud.deliver(root, jobs, True)
    assert all(p.read_bytes() == contents[rel] for p, rel in jobs)


@pytest.mark.parametrize("bad", ["../video.mp4", "/tmp/video", "a/b", r"a\b", "remote:file", ".."])
def test_untrusted_filename_cannot_escape_spool(bad):
    with pytest.raises(DeliveryError):
        filename_part(bad)


@pytest.mark.asyncio
async def test_jellyfin_event_targets_container_path(tmp_path):
    key = tmp_path / "key"
    key.write_text("test-key\n", encoding="utf-8")
    seen = []

    async def updated(request):
        assert 'Token="test-key"' in request.headers["Authorization"]
        seen.extend((await request.json())["Updates"])
        return web.Response(status=204)

    app = web.Application()
    app.router.add_post("/Library/Media/Updated", updated)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = runner.addresses[0][1]
        cloud = CloudStorage(CloudConfig("demo:Movies", "demo:TV", tmp_path / "rclone",
                                         f"http://127.0.0.1:{port}", key, "/movies", "/tv"))
        assert await cloud.notify_jellyfin(["Serie/Season 01/Episodio.mp4"], False)
        assert seen == [{"Path": "/tv/Serie/Season 01/Episodio.mp4", "UpdateType": "Created"}]
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
@pytest.mark.skipif(not shutil.which("rclone"), reason="rclone not installed")
async def test_real_rclone_preserves_conflicting_remote(delivery, tmp_path):
    root, movie, sub, jobs, _ = delivery
    config = tmp_path / "rclone.conf"
    config.write_text("[localtest]\ntype = local\n", encoding="utf-8")
    remote = tmp_path / "published"
    cloud = CloudStorage(CloudConfig("localtest:" + remote.as_posix(),
                                     "localtest:" + remote.as_posix(), config))
    published = remote / jobs[0][1]
    published.parent.mkdir(parents=True)
    conflict = b"x" * movie.stat().st_size
    published.write_bytes(conflict)
    with pytest.raises(DeliveryError, match="differs"):
        await cloud.deliver(root, jobs, True)
    assert movie.exists() and published.read_bytes() == conflict


@pytest.mark.asyncio
@pytest.mark.parametrize("fails", [False, True])
async def test_download_manager_uses_private_spool_and_reports_cloud_location(
        tmp_path, monkeypatch, fails):
    import core.downloader as module

    tmp = tmp_path / "temp"
    tmp.mkdir()
    movies = tmp_path / "movies"
    movies.mkdir()
    settings = SimpleNamespace(
        paths=SimpleNamespace(temp=tmp, movies=movies),
        extraction=SimpleNamespace(enabled=False),
        logger=Mock(),
    )
    manager = DownloadManager.__new__(DownloadManager)
    manager.config = settings
    manager.logger = settings.logger
    manager.client = Mock()
    manager.space_manager = Mock()
    manager.download_tasks = {}
    manager.active_downloads = {}
    manager.cancelled_downloads = set()
    manager._handle_subtitles_download = AsyncMock()
    manager._notify_completion = AsyncMock()
    manager.cloud = Mock()
    manager.cloud.config = CloudConfig("demo:Movies", "demo:TV", tmp_path / "conf")
    data = b"test download"
    spool_dirs = []

    async def telegram(message, path, **kw):
        path.write_bytes(data)
        return str(path)

    async def deliver(spool, jobs, is_movie):
        assert spool.parent == tmp
        assert is_movie
        assert [(p.read_bytes(), rel) for p, rel in jobs] == [(data, "Film prova/Video.mp4")]
        spool_dirs.append(spool)
        if fails:
            raise DeliveryError("Test upload failure")
        for p, rel in jobs:
            p.unlink()
        return True

    manager.client.download_media = telegram
    manager.cloud.deliver = deliver
    db = SimpleNamespace(add_download=AsyncMock(), update_download_status=AsyncMock(),
                         complete_download=AsyncMock(), update_user_stats=AsyncMock(),
                         increment_failed_downloads=AsyncMock(), get_user_setting=AsyncMock(return_value=True))
    monkeypatch.setattr(module, "_database_manager", db)
    monkeypatch.setattr(module, "get_user_config_for_download", AsyncMock(return_value=None))
    item = DownloadInfo(10, 1, "Video.mp4", "Video.mp4", len(data), is_movie=True,
                        movie_folder="Film prova", dest_path=movies)
    await manager._download_file(item)
    assert not list(movies.iterdir())
    if fails:
        assert item.status == DownloadStatus.FAILED
        assert (spool_dirs[0] / "Film prova" / "Video.mp4").read_bytes() == data
        db.complete_download.assert_not_awaited()
    else:
        assert item.status == DownloadStatus.COMPLETED and not spool_dirs[0].exists()
        assert db.complete_download.await_args.args[1] == "demo:Movies/Film prova/Video.mp4"
        assert manager._notify_completion.await_args.kwargs["refreshed"] is True
