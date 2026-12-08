import logging

from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from bot.config import get_bot_settings
from bot.handlers import callback_handler, start_command, text_handler, users_command

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)


def main() -> None:
    """Start the F&L Fee Manager Telegram bot using long polling."""
    settings = get_bot_settings()
    if not settings.telegram_bot_token.strip():
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required.")
    if not settings.admin_api_key.strip():
        raise RuntimeError("ADMIN_API_KEY is required.")

    app = Application.builder().token(settings.telegram_bot_token.strip()).build()
    app.add_handler(CommandHandler(["start", "menu"], start_command))
    app.add_handler(CommandHandler("users", users_command))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
