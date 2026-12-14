"""Duplicate warnings require a local file, not just a history entry."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from core.database import DatabaseManager


@pytest.fixture
async def db(tmp_path, monkeypatch):
    monkeypatch.setattr("core.database.get_config", Mock())
    database = DatabaseManager(tmp_path / "downloads.db")
    await database.connect()
    try:
        yield database
    finally:
        await database.close()


async def record(db, path, user=123, status="completed"):
    await db._connection.execute(
        """
        INSERT INTO downloads
        (message_id, user_id, filename, original_filename, size_bytes, media_type, status, final_path)
        VALUES (1, ?, 'episode.mp4', 'original.mp4', 100, 'video', ?, ?)
        """,
        (user, status, str(path) if path is not None else None),
    )


async def test_deleted_file_and_invalid_destinations_do_not_warn(db, tmp_path):
    path = tmp_path / "Show [ITA].mp4"
    path.touch()
    await record(db, path)
    assert await db.check_duplicate_file("episode.mp4", 123)
    path.unlink()
    for destination in (None, "", tmp_path):
        await record(db, destination)
    assert await db.check_duplicate_file("episode.mp4", 123) is None
    path.touch()
    assert await db.check_duplicate_file("original.mp4", 123)


async def test_older_existing_match_and_user_filter(db, tmp_path):
    first = tmp_path / "first.mp4"
    second = tmp_path / "second.mp4"
    first.touch()
    second.touch()
    await record(db, first)
    await record(db, second, user=456)
    await record(db, second, status="failed")
    await record(db, tmp_path / "missing.mp4")
    assert (await db.check_duplicate_file("episode.mp4", 123))["final_path"] == str(first)
    assert (await db.check_duplicate_file("episode.mp4"))["final_path"] == str(second)
    assert await db.check_duplicate_file("episode.mp4", 789) is None


async def test_inaccessible_file_does_not_warn(db, tmp_path, monkeypatch):
    await record(db, tmp_path / "private.mp4")
    monkeypatch.setattr(Path, "is_file", Mock(side_effect=PermissionError()))
    assert await db.check_duplicate_file("episode.mp4", 123) is None
