"""Regression coverage for Telegram throttling without connecting to Telegram."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import pytest
from telethon.errors import FloodWaitError

import core.downloader as module
from models.download import DownloadInfo, DownloadStatus


@pytest.fixture
def job(tmp_path, monkeypatch):
    cfg = SimpleNamespace(paths=SimpleNamespace(temp=tmp_path), logger=Mock(),
                          extraction=SimpleNamespace(enabled=False))
    monkeypatch.setattr(module, "get_config", lambda: cfg)
    monkeypatch.setattr(module, "SubtitleManager", Mock())
    monkeypatch.setattr(module, "ArchiveExtractor", Mock())
    monkeypatch.setattr(module, "_database_manager", None)
    manager = module.DownloadManager(Mock(), Mock())
    manager._handle_subtitles_download = AsyncMock()
    manager._notify_completion = AsyncMock()
    manager._prepare_file_path = Mock(return_value=tmp_path / "final.mp4")
    item = DownloadInfo(12, 1, "test.mp4", "test.mp4", 4, is_movie=True, dest_path=tmp_path)
    item.emoji = 'TV'
    item.event = AsyncMock()
    return manager, item


async def test_edit_limit_does_not_abort_or_block_download(job, monkeypatch):
    manager, item = job
    clock = Mock(return_value=100)
    monkeypatch.setattr(module, "time", SimpleNamespace(monotonic=clock, time=module.time.time))
    item.event.edit.side_effect = FloodWaitError(None, capture=201)

    async def download(message, path, **kwargs):
        path.write_bytes(b"test")

    manager.client.download_media = AsyncMock(side_effect=download)
    await manager._download_file(item)
    assert item.status == DownloadStatus.COMPLETED
    assert item.final_path.read_bytes() == b"test"
    manager.client.download_media.assert_awaited_once()
    other = AsyncMock()
    clock.return_value = 300
    await manager.edit_status(other, "progress")
    other.edit.assert_not_awaited()
    clock.return_value = 301
    await manager.edit_status(other, "done")
    other.edit.assert_awaited_once_with("done")


async def test_transfer_limit_honors_each_wait_without_using_failure_budget(job, monkeypatch):
    manager, item = job
    sleep = AsyncMock()
    monkeypatch.setattr(module.asyncio, "sleep", sleep)
    waits = iter([107, 201, 60, 2])

    async def download(message, path, **kwargs):
        assert not item.final_path.exists()
        delay = next(waits, None)
        if delay:
            path.write_bytes(b"par")
            raise FloodWaitError(None, capture=delay)
        path.write_bytes(b"test")

    manager.client.download_media = download
    await manager._download_file(item)
    assert sleep.await_args_list == [call(107), call(201), call(60), call(2)]
    assert item.status == DownloadStatus.COMPLETED
    assert item.final_path.read_bytes() == b"test"


async def test_cancel_during_wait(job, monkeypatch):
    manager, item = job
    manager.client.download_media = AsyncMock(side_effect=FloodWaitError(None, capture=201))
    monkeypatch.setattr(module.asyncio, "sleep", AsyncMock(side_effect=asyncio.CancelledError))
    await manager._download_file(item)
    assert item.status == DownloadStatus.CANCELLED
    manager.client.download_media.assert_awaited_once()
    assert not item.final_path.exists()
