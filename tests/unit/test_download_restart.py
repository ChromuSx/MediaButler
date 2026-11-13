"""Regression test for stale active downloads after a bot restart."""

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

import core.database
import main
from models.download import DownloadInfo, DownloadStatus
from web.backend.routers.downloads import get_active_downloads


@pytest.fixture
async def download_db(tmp_path, monkeypatch):
    logger = logging.getLogger(__name__)
    monkeypatch.setattr(core.database, "get_config", lambda: SimpleNamespace(logger=logger))
    db = core.database.DatabaseManager(tmp_path / "downloads.db")
    await db.connect()
    yield db
    await db.close()


async def test_bot_restart_moves_interrupted_downloads_to_history(download_db, monkeypatch):
    active_statuses = {
        DownloadStatus.DOWNLOADING,
        DownloadStatus.QUEUED,
        DownloadStatus.WAITING_SPACE,
        DownloadStatus.PENDING,
    }
    interrupted_ids = set()
    terminal_records = {}

    for message_id, status in enumerate(DownloadStatus, start=1):
        download = DownloadInfo(
            message_id=message_id,
            user_id=1,
            filename="sample.mp4",
            original_filename="sample.mp4",
            size=100,
            status=status,
        )
        await download_db.add_download(download)
        if status in active_statuses:
            interrupted_ids.add(message_id)
        else:
            await download_db.update_download_status(message_id, status)
            terminal_records[message_id] = await download_db.get_download_by_message_id(message_id)

    admin = SimpleNamespace(is_admin=True)
    assert len(await get_active_downloads(db=download_db, current_user=admin)) == 4
    await download_db.close()

    async def check_before_accepting_downloads(**kwargs):
        assert await get_active_downloads(db=download_db, current_user=admin) == []

    bot = main.MediaButler.__new__(main.MediaButler)
    bot.logger = logging.getLogger(__name__)
    bot.config = SimpleNamespace(
        telegram=SimpleNamespace(bot_token="fake"),
        limits=SimpleNamespace(max_concurrent_downloads=1, min_free_space_gb=1),
    )
    bot.database_manager = download_db
    bot.tmdb_client = None
    bot.auth_manager = SimpleNamespace(initialize=AsyncMock(), authorized_users=[])
    bot.client = SimpleNamespace(
        start=AsyncMock(side_effect=check_before_accepting_downloads),
        run_until_disconnected=AsyncMock(),
    )
    bot.command_handlers = SimpleNamespace(register=Mock(), setup_bot_commands=AsyncMock())
    bot.callback_handlers = SimpleNamespace(register=Mock())
    bot.file_handlers = SimpleNamespace(register=Mock())
    bot.download_manager = SimpleNamespace(start_workers=AsyncMock())
    bot.stop = AsyncMock()
    monkeypatch.setattr(main, "set_database_manager", Mock())

    await bot.start()

    for message_id in interrupted_ids:
        row = await download_db.get_download_by_message_id(message_id)
        assert row["status"] == DownloadStatus.FAILED.value
        assert row["completed_at"] is not None
        assert "interrupted by a bot restart" in row["error_message"]
    for message_id, original in terminal_records.items():
        assert await download_db.get_download_by_message_id(message_id) == original
    assert await download_db.fail_interrupted_downloads() == 0
