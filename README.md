# 🎬 MediaButler - Telegram Media Organizer Bot

<div align="center">
  <img src="logo.png" alt="MediaButler" width="200">
</div>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11+-blue?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/docker-ready-brightgreen?style=for-the-badge&logo=docker&logoColor=white" alt="Docker Ready">
  <img src="https://img.shields.io/badge/license-MIT-green?style=for-the-badge" alt="MIT License">
  <img src="https://img.shields.io/badge/telegram-bot-blue?style=for-the-badge&logo=telegram&logoColor=white" alt="Telegram Bot">
</p>

<p align="center">
  <a href="https://github.com/sponsors/ChromuSx"><img src="https://img.shields.io/badge/Sponsor-GitHub-EA4AAA?style=for-the-badge&logo=github-sponsors&logoColor=white" alt="GitHub Sponsors"></a>
  <a href="https://ko-fi.com/chromus"><img src="https://img.shields.io/badge/Support-Ko--fi-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
  <a href="https://buymeacoffee.com/chromus"><img src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-FFDD00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black" alt="Buy Me a Coffee"></a>
  <a href="https://www.paypal.com/paypalme/giovanniguarino1999"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="PayPal"></a>
</p>

<p align="center">
  <strong>Modular Telegram bot for automatic organization of your media library</strong>
</p>

MediaButler saves videos sent or forwarded to a Telegram bot, organizes movies and TV episodes, and tracks downloads in SQLite. Files stay local by default. You can also [deliver verified copies to cloud storage](CLOUD_STORAGE.md) and notify Jellyfin.

## 🚀 Quick start

You'll need a Telegram API ID and hash from [my.telegram.org](https://my.telegram.org), a bot token from [@BotFather](https://t.me/botfather), and your numeric Telegram user ID.

```bash
git clone https://github.com/ChromuSx/MediaButler.git
cd MediaButler
cp .env.example .env
```

Open `.env` and fill in `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, and `TELEGRAM_BOT_TOKEN`. Set `AUTHORIZED_USERS` to a comma-separated list of numeric IDs, with the administrator first.

> **First launch** — With an empty allowlist and no saved users, the first person to contact the bot becomes administrator.

### Docker Compose

Set `MOVIES_PATH`, `TV_PATH`, and `TEMP_PATH` to writable **host directories**. Compose mounts them at `/media/movies`, `/media/tv`, and `/media/temp` inside the container. The image runs as UID 1000. Make sure that user can also write to `./session` and `./data`.

Start just the bot and follow its logs.

```bash
docker compose up -d --build mediabutler-bot
docker compose logs -f mediabutler-bot
```

The [Compose file](docker-compose.yml) lists the environment variables each service receives. For optional settings such as `OPENAI_*`, `SUBTITLE_*`, `EXTRACTION_*`, or `MEDIABUTLER_*`, add the variables you need to the service's `environment` section. Editing `.env` alone only affects variables referenced by Compose. Run `docker compose up -d mediabutler-bot` again to apply changes.

### Local Python installation

Use Python 3.11 or later. Set the three storage paths to writable local directories and change `SESSION_PATH` to `./session/bot_session`. From the repository root, create a virtual environment and activate it with the command for your shell.

```bash
python -m venv .venv
source .venv/bin/activate
```

In Windows PowerShell, use `.\.venv\Scripts\Activate.ps1` for activation. Then run the following in either shell.

```bash
python -m pip install -r requirements.txt
python main.py
```

## 🎬 Your first download

1. Open the bot in Telegram and send `/start`. Use `/space` to check storage.
2. Send or forward a video. A caption such as `Breaking Bad S01E01` helps when the filename is generic. The bot looks for a useful title in the caption before falling back to the filename.
3. Review the match. If prompted, choose movie or TV series and supply the season. When a duplicate warning appears, **Download Again** takes you through recognition again. The bot checks that a previous local file still exists before warning you.
4. Follow progress with `/status`. Downloads queue when all slots are busy. Use `/waiting` to see files held for disk space.
5. Check `/history` for the outcome. Movies get their own folders under `MOVIES_PATH`. Episodes are grouped by show and season under `TV_PATH`.

**After a restart**, the bot marks interrupted downloads as failed in SQLite. Resend the file to retry. For a failed cloud delivery, check the local staging directory first.

## ⚙️ Optional features

See [`.env.example`](.env.example) for settings and sample values.

| Feature | Configuration and behavior |
| --- | --- |
| Metadata | Set `TMDB_API_KEY` for title matching and metadata. The example uses `TMDB_LANGUAGE=it-IT`. |
| AI recognition | Set `OPENAI_ENABLED=true` and `OPENAI_API_KEY`. When available, OpenAI receives the filename or caption-derived title for the first parsing pass. The bot checks suggested titles against TMDB when configured. |
| Queue and disk space | The defaults allow 3 simultaneous downloads, reserve 5 GB, warn at 10 GB, and recheck space every 30 seconds. Adjust `MAX_CONCURRENT_DOWNLOADS`, `MIN_FREE_SPACE_GB`, `WARNING_THRESHOLD_GB`, and `SPACE_CHECK_INTERVAL`. |
| History and preferences | SQLite is enabled by default at `data/mediabutler.db`. Keep the data and Telegram session directories across deployments. |
| Archives | ZIP, RAR, and 7z extraction is enabled by default. Set `EXTRACTION_ENABLED=false` to disable it or `EXTRACTION_DELETE_AFTER=false` to keep archives after successful extraction. RAR files may require an external extractor. |
| Subtitles | Set `SUBTITLE_ENABLED=true` and choose `SUBTITLE_LANGUAGES` (for example, `it,en`). Enable `SUBTITLE_AUTO_DOWNLOAD` to request subtitles automatically. |

### Cloud storage and Jellyfin

Configure both `MEDIABUTLER_CLOUD_MOVIES` and `MEDIABUTLER_CLOUD_TV` with rclone destinations. Follow the [cloud setup guide](CLOUD_STORAGE.md) for credentials, optional mount checks, and Jellyfin notifications.

Keep `TEMP_PATH` on persistent local storage. MediaButler reads each upload back in full to verify its size and SHA-256. It removes the staged files only after the whole batch and any configured checks and notifications succeed. If delivery fails, inspect `TEMP_PATH/cloud-*` before retrying. Delivery does not resume automatically.

### Web dashboard and API

The React dashboard shows downloads, statistics, users, and deployment settings. The Docker image includes a built frontend served by FastAPI, so the separate Vite service is optional.

> **Access warning** — The [login handler](web/backend/routers/auth.py) includes the fixed credentials `admin` / `admin`. Changing `JWT_SECRET_KEY` does not change this password. The supplied Compose file publishes ports on all interfaces. Keep the dashboard and API private.

For local access, set a unique `JWT_SECRET_KEY` in `.env` and change the `mediabutler-api` port mapping in [docker-compose.yml](docker-compose.yml) to `"127.0.0.1:8000:8000"`. Then start the API alongside the bot.

```bash
docker compose up -d --build mediabutler-api
```

Open the [dashboard](http://127.0.0.1:8000/) or check [API health](http://127.0.0.1:8000/api/health). The **Settings** page displays deployment values. Apply changes through the environment and recreate the affected services.

## 💬 Telegram commands

All commands require authorization. Only the administrator can use the last two.

| Commands | Purpose |
| --- | --- |
| `/start`, `/menu`, `/help` | Open the welcome screen, interactive menu, or command guide. |
| `/status`, `/downloads` | Check the queue and inspect active downloads. |
| `/space`, `/waiting` | Check disk space and files waiting for room. |
| `/cancel`, `/cancel_all` | Select one active download or confirm cancellation of all downloads, including queued and waiting files. |
| `/settings`, `/mysettings` | View bot settings and manage personal preferences. |
| `/subtitles`, `/sub_toggle`, `/sub_auto` | View subtitle settings, toggle subtitles, or toggle automatic downloads. |
| `/stats`, `/history` | View statistics and download history with SQLite enabled. |
| `/users`, `/stop` | List authorized users or request bot shutdown (admin only). |

## 🔧 Development

[main.py](main.py) starts the Telegram client. [handlers/](handlers/) handles commands, callbacks, and incoming files. [core/](core/) contains recognition, downloads, storage, and persistence. The dashboard lives in [web/backend/](web/backend/) and [web/frontend/](web/frontend/).

Run the suite from the repository root after installing the Python dependencies. [pytest.ini](pytest.ini) enables coverage reports by default.

```bash
python -m pytest tests/
```

Contributions are welcome. Open a pull request with a description of the change and the checks you ran.

## 💖 Support the Project

This project is completely free and open source. If you find it useful and would like to support its continued development and updates, consider making a donation. Your support helps keep the project alive and motivates me to add new features and improvements!

<div align="center">
  <a href="https://github.com/sponsors/ChromuSx"><img src="https://img.shields.io/badge/Sponsor-GitHub-EA4AAA?style=for-the-badge&logo=github-sponsors&logoColor=white" alt="GitHub Sponsors"></a>
  <a href="https://ko-fi.com/chromus"><img src="https://img.shields.io/badge/Support-Ko--fi-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
  <a href="https://buymeacoffee.com/chromus"><img src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-FFDD00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black" alt="Buy Me a Coffee"></a>
  <a href="https://www.paypal.com/paypalme/giovanniguarino1999"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="PayPal"></a>
</div>

Every contribution, no matter how small, is greatly appreciated! ❤️

## 📝 License

Distributed under the MIT License. See [LICENSE](LICENSE) for details.

## 🙏 Acknowledgements

- [Telethon](https://github.com/LonamiWebs/Telethon) - Telegram MTProto client
- [TMDB](https://www.themoviedb.org) - Metadata database
- [aiohttp](https://github.com/aio-libs/aiohttp) - Asynchronous HTTP client
- Self-hosted community ❤️

## ⚠️ Disclaimer

Bot for personal use. Respect copyright laws and only download content you have rights to.

---

<div align="center">
  <sub>Made with ❤️ by <a href="https://github.com/ChromuSx">Giovanni Guarino</a></sub>
</div>
