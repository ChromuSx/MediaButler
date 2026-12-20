"""Optional rclone delivery for files already downloaded into a private spool."""

import asyncio
import hashlib
import os
import re
import stat
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import aiohttp


class DeliveryError(RuntimeError):
    """A cloud operation failed; leave the spool intact for recovery."""


def _parts(value):
    parts = value.split("/")
    if any(part in ("", ".", "..") or "\\" in part or ":" in part
           or any(ord(c) < 32 or ord(c) == 127 for c in part) for part in parts):
        raise DeliveryError("Invalid media path")
    return parts


def _remote(value):
    name, colon, folder = value.partition(":")
    if not colon or not re.fullmatch(r"[A-Za-z0-9_. -]+", name) or name.startswith("-"):
        raise ValueError("Cloud destination must name a configured rclone remote")
    _parts(folder)
    return value


def filename_part(value):
    if len(_parts(value)) != 1:
        raise DeliveryError("Expected a single media name")
    return value


@dataclass(frozen=True)
class CloudConfig:
    movies: str
    tv: str
    rclone_config: Path
    jellyfin_url: str = ""
    jellyfin_key_file: Path | None = None
    jellyfin_movies: str = ""
    jellyfin_tv: str = ""
    movies_view: Path | None = None
    tv_view: Path | None = None
    timeout: int = 14400

    @classmethod
    def from_env(cls):
        movies = os.getenv("MEDIABUTLER_CLOUD_MOVIES", "").strip()
        tv = os.getenv("MEDIABUTLER_CLOUD_TV", "").strip()
        if not movies and not tv:
            return None
        config = os.environ.get("MEDIABUTLER_RCLONE_CONFIG")
        if not config:
            raise ValueError("MEDIABUTLER_RCLONE_CONFIG is required in cloud mode")
        url = os.getenv("MEDIABUTLER_JELLYFIN_URL", "").rstrip("/")
        key = os.getenv("MEDIABUTLER_JELLYFIN_KEY_FILE")
        jf_movies = os.getenv("MEDIABUTLER_JELLYFIN_MOVIES", "")
        jf_tv = os.getenv("MEDIABUTLER_JELLYFIN_TV", "")
        if any((url, key, jf_movies, jf_tv)):
            parsed = urlsplit(url)
            if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username
                    or parsed.password or parsed.query or parsed.fragment or not key
                    or not jf_movies.startswith("/") or not jf_tv.startswith("/")):
                raise ValueError("Configure Jellyfin URL, key file and both library paths together")
            _parts(jf_movies.lstrip("/"))
            _parts(jf_tv.lstrip("/"))
        movie_view = os.getenv("MEDIABUTLER_CLOUD_MOVIES_VIEW")
        tv_view = os.getenv("MEDIABUTLER_CLOUD_TV_VIEW")
        return cls(_remote(movies), _remote(tv), Path(config), url, Path(key) if key else None,
                   jf_movies, jf_tv, Path(movie_view) if movie_view else None,
                   Path(tv_view) if tv_view else None)


def fingerprint(path):
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or not st.st_size:
        raise DeliveryError("Expected a non-empty regular file in the download spool")
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def local_digest(path):
    before = fingerprint(path)
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").digest()
    if fingerprint(path) != before:
        raise DeliveryError("Temporary file changed during verification")
    return before, digest


class CloudStorage:
    def __init__(self, config):
        self.config = config
        # Two downloads can target the same title. Serialize delivery within the bot.
        self.lock = asyncio.Lock()

    async def _rclone(self, operation, *args, hash_output=False):
        cmd = ("rclone", "--config", str(self.config.rclone_config), "--disable-http2",
               "--contimeout", "15s", "--timeout", "2m", "--low-level-retries", "5",
               operation, *args)
        try:
            p = await asyncio.create_subprocess_exec(
                *cmd, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE if hash_output else asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
        except OSError as error:
            raise DeliveryError("Unable to start rclone") from error
        try:
            async with asyncio.timeout(self.config.timeout):
                if hash_output:
                    digest, size = hashlib.sha256(), 0
                    while chunk := await p.stdout.read(1024 * 1024):
                        digest.update(chunk)
                        size += len(chunk)
                code = await p.wait()
        except (asyncio.CancelledError, TimeoutError):
            if p.returncode is None:
                try:
                    p.kill()
                except ProcessLookupError:
                    pass
            await p.communicate()
            raise
        if code:
            raise DeliveryError(f"Cloud {operation} failed (rclone exit {code})")
        return (size, digest.digest()) if hash_output else None

    async def notify_jellyfin(self, relative, is_movie):
        if not self.config.jellyfin_url:
            return False
        assert self.config.jellyfin_key_file is not None
        token = self.config.jellyfin_key_file.read_text(encoding="utf-8-sig").strip()
        if not re.fullmatch(r"[A-Za-z0-9._~+/=-]+", token):
            raise DeliveryError("Jellyfin key file is invalid")
        root = self.config.jellyfin_movies if is_movie else self.config.jellyfin_tv
        payload = {"Updates": [{"Path": str(PurePosixPath(root, path)), "UpdateType": "Created"}
                               for path in relative]}
        auth = 'MediaBrowser Client="MediaButler", Device="Server", DeviceId="mediabutler", Version="1.0", Token="' + token + '"'
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
            async with session.post(self.config.jellyfin_url + "/Library/Media/Updated",
                                    json=payload, headers={"Authorization": auth},
                                    allow_redirects=False) as response:
                if response.status != 204:
                    raise DeliveryError(f"Jellyfin update failed (HTTP {response.status})")
        return True

    async def deliver(self, spool, jobs, is_movie):
        """Verify every destination before unlinking any source from this batch."""
        remote = self.config.movies if is_movie else self.config.tv
        view = self.config.movies_view if is_movie else self.config.tv_view
        spool = spool.resolve(strict=True)
        jobs = list(jobs)
        verified = {}
        targets = set()
        async with self.lock:
            for source, relative in jobs:
                parts = _parts(relative)
                target_key = unicodedata.normalize("NFC", relative).casefold()
                if (not source.is_relative_to(spool) or source.parent.resolve() != source.parent
                        or source in verified or target_key in targets):
                    raise DeliveryError("Unexpected or duplicate file in delivery batch")
                targets.add(target_key)
                before, digest = await asyncio.to_thread(local_digest, source)
                destination = remote + "/" + relative
                # Equal-size remote files are compared below. A different size is a conflict.
                await self._rclone("copyto", "--retries", "3", "--immutable", "--size-only",
                                   "--", str(source), destination)
                observed = await self._rclone("cat", "--retries", "1", "--",
                                               destination, hash_output=True)
                if observed != (before[2], digest) or fingerprint(source) != before:
                    raise DeliveryError("Cloud copy differs from the original; local file retained")
                verified[source] = before
            if not verified:
                raise DeliveryError("Empty delivery batch")
            if view:
                # Wait until the read-only library mount can see the verified files.
                for _ in range(22):
                    def visible():
                        try:
                            return all((view.joinpath(*_parts(rel))).stat().st_size == verified[src][2]
                                       for src, rel in jobs)
                        except OSError:
                            return False
                    if await asyncio.wait_for(asyncio.to_thread(visible), timeout=20):
                        break
                    await asyncio.sleep(3)
                else:
                    raise DeliveryError("Cloud copies verified but library mount cannot see them yet")
            # Notification failure preserves the spool. A retry can reuse verified remote files.
            refreshed = await self.notify_jellyfin([rel for _, rel in jobs], is_movie)
            if any(fingerprint(source) != before for source, before in verified.items()):
                raise DeliveryError("A local file changed after verification")
            for source in verified:
                source.unlink()
            return refreshed
