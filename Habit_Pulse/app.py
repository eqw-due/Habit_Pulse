import atexit
import logging
import os
from pathlib import Path
import subprocess
import warnings

from dotenv import load_dotenv
from telegram.error import Conflict, Forbidden, NetworkError
from telegram.ext import Application, ContextTypes
from telegram.warnings import PTBUserWarning

from habitpulse.config import Settings
from habitpulse.database import Database
from habitpulse.handlers.creation import build_creation_conversation
from habitpulse.handlers.menu import register_menu_handlers
from habitpulse.services.notifications import NotificationService


LOCK_FILE = Path(".bot.lock")
logger = logging.getLogger(__name__)
BROKEN_PROXY_VALUES = {"http://127.0.0.1:9", "https://127.0.0.1:9"}


def process_exists(pid: int) -> bool:
    if pid <= 0:
        return False

    if os.name == "nt":
        try:
            result = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return False
        output = (result.stdout or "").strip()
        return bool(output) and "No tasks are running" not in output

    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def acquire_lock() -> None:
    if LOCK_FILE.exists():
        try:
            existing_pid = int(LOCK_FILE.read_text(encoding="utf-8").strip())
        except (ValueError, OSError):
            existing_pid = None

        # Keep the local lock best-effort only. Telegram Conflict handling is
        # more reliable than blocking startup because of a stale lock or an
        # unrelated Python PID on Windows.
        _ = existing_pid and process_exists(existing_pid)
        LOCK_FILE.unlink(missing_ok=True)

    LOCK_FILE.write_text(str(os.getpid()), encoding="utf-8")


def release_lock() -> None:
    if LOCK_FILE.exists():
        LOCK_FILE.unlink()


async def error_handler(_update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    error = context.error
    if isinstance(error, Conflict):
        logger.error(
            "Telegram conflict: this bot token is already being used by another running bot instance."
        )
        return
    if isinstance(error, Forbidden):
        logger.warning("Telegram rejected a message because the bot was blocked by that user.")
        return
    if isinstance(error, NetworkError):
        logger.warning("Temporary Telegram network issue: %s", error)
        return
    logger.exception("Unhandled bot error", exc_info=error)


def clear_broken_proxy_env() -> None:
    proxy_keys = (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
    )
    for key in proxy_keys:
        value = os.getenv(key, "").strip()
        if value in BROKEN_PROXY_VALUES:
            os.environ.pop(key, None)
            logger.warning("Ignored broken proxy setting from environment: %s", key)


def main() -> None:
    warnings.filterwarnings(
        "ignore",
        message=r"If 'per_message=False', 'CallbackQueryHandler' will not be tracked for every message\..*",
        category=PTBUserWarning,
    )
    acquire_lock()
    atexit.register(release_lock)
    load_dotenv(Path(".env"))
    clear_broken_proxy_env()
    settings = Settings.from_env()
    database = Database(settings.database_path)
    database.init_db()

    application = Application.builder().token(settings.bot_token).build()
    application.bot_data["settings"] = settings
    application.bot_data["db"] = database
    application.bot_data["notifications"] = NotificationService(database, settings)

    application.add_handler(build_creation_conversation())
    register_menu_handlers(application)
    application.add_error_handler(error_handler)

    notification_service: NotificationService = application.bot_data["notifications"]
    notification_service.restore_jobs(application)
    try:
        application.run_polling(drop_pending_updates=False)
    except Conflict as error:
        raise RuntimeError(
            "Telegram отклонил запуск, потому что этот бот уже работает где-то ещё. "
            "Останови другой экземпляр бота и запусти снова."
        ) from error
    finally:
        release_lock()


if __name__ == "__main__":
    main()
