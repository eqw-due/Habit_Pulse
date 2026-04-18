import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class Settings:
    bot_token: str
    database_path: Path
    timezone: str
    morning_hour: int
    reminder_delay_minutes: int

    @classmethod
    def from_env(cls) -> "Settings":
        bot_token = os.getenv("BOT_TOKEN", "").strip()
        if not bot_token:
            raise RuntimeError("BOT_TOKEN is missing in .env")

        return cls(
            bot_token=bot_token,
            database_path=Path(os.getenv("DATABASE_PATH", "habitpulse.db")),
            timezone=os.getenv("BOT_TIMEZONE", "Europe/Moscow"),
            morning_hour=int(os.getenv("MORNING_PLAN_HOUR", "9")),
            reminder_delay_minutes=int(os.getenv("REMINDER_DELAY_MINUTES", "60")),
        )
