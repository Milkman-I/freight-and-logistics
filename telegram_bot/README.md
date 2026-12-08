# F&L Fee Admin Telegram Bot

Simple Telegram bot for viewing all users and updating per-user developer fees via the F&L Admin API.

## Access Control
Only Telegram user IDs listed in `TELEGRAM_ALLOWED_USER_IDS` can interact with the bot (default: `286806475,8409672611,5922700968,1467849910`).

## Setup
```bash
cp .env.example .env
# Fill in TELEGRAM_BOT_TOKEN and ADMIN_API_KEY
uv sync
uv run python -m bot.main
```

## Tests
```bash
uv sync --extra dev
uv run pytest
```
