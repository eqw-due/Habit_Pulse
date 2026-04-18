from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from telegram.ext import Application, CallbackContext

from habitpulse.config import Settings
from habitpulse.database import Database
from habitpulse.keyboards import checkin_keyboard
from habitpulse.services.motivation import MotivationService


class NotificationService:
    def __init__(self, database: Database, settings: Settings) -> None:
        self.database = database
        self.settings = settings
        self.timezone = ZoneInfo(settings.timezone)
        self.motivation_service = MotivationService(database)

    def restore_jobs(self, application: Application) -> None:
        for habit in self.database.list_active_habits():
            self.schedule_habit_jobs(application, habit)

    def schedule_habit_jobs(self, application: Application, habit: dict) -> None:
        self.remove_habit_jobs(application, habit["id"])
        hour, minute = map(int, habit["reminder_time"].split(":"))
        morning = time(hour=self.settings.morning_hour, minute=0, tzinfo=self.timezone)
        evening = time(hour=hour, minute=minute, tzinfo=self.timezone)
        follow_up = self._offset_time(hour, minute, self.settings.reminder_delay_minutes)

        application.job_queue.run_daily(
            self.send_morning_plan,
            morning,
            name=f"habit:{habit['id']}:morning",
            data={"habit_id": habit["id"]},
        )
        application.job_queue.run_daily(
            self.send_evening_check,
            evening,
            name=f"habit:{habit['id']}:evening",
            data={"habit_id": habit["id"]},
        )
        application.job_queue.run_daily(
            self.send_follow_up,
            follow_up,
            name=f"habit:{habit['id']}:follow",
            data={"habit_id": habit["id"]},
        )

    def remove_habit_jobs(self, application: Application, habit_id: int) -> None:
        for suffix in ("morning", "evening", "follow"):
            for job in application.job_queue.get_jobs_by_name(f"habit:{habit_id}:{suffix}"):
                job.schedule_removal()

    def _offset_time(self, hour: int, minute: int, delay_minutes: int) -> time:
        shifted = datetime(2025, 1, 1, hour=hour, minute=minute) + timedelta(minutes=delay_minutes)
        return time(hour=shifted.hour, minute=shifted.minute, tzinfo=self.timezone)

    def _today_key(self) -> str:
        return datetime.now(self.timezone).date().isoformat()

    def _morning_prompt(self, habit: dict) -> str:
        title = str(habit["title"]).lower()
        at_time = habit["reminder_time"]
        rhythm = f"{habit['target_value']} {habit['target_period']}"

        if habit["kind"] == "build":
            if "вода" in title:
                return f"☀️ Доброе утро. Готов(а) в {at_time} держать ритм по воде: {rhythm}?"
            if "сон" in title:
                return f"☀️ Доброе утро. Готов(а) сегодня в {at_time} держать ритм по сну?"
            if "спорт" in title or "трен" in title:
                return f"☀️ Доброе утро. Готов(а) в {at_time} уделить время движению и держать ритм: {rhythm}?"
            if "чит" in title:
                return f"☀️ Доброе утро. Готов(а) в {at_time} найти время на чтение и держать ритм: {rhythm}?"
            if "уч" in title:
                return f"☀️ Доброе утро. Готов(а) в {at_time} вернуться к учёбе и держать ритм: {rhythm}?"
            if "гуля" in title:
                return f"☀️ Доброе утро. Готов(а) в {at_time} выбраться на прогулку и держать ритм: {rhythm}?"
            return f"☀️ Доброе утро. Готов(а) в {at_time} держать ритм по привычке «{habit['title']}»: {rhythm}?"

        if "соц" in title or "телефон" in title:
            return f"☀️ Доброе утро. Готов(а) сегодня меньше тянуться к телефону? Напомню в {at_time}."
        if "кур" in title:
            return f"☀️ Доброе утро. Готов(а) сегодня держаться без курения? Напомню в {at_time}."
        if "фаст" in title:
            return f"☀️ Доброе утро. Готов(а) сегодня спокойнее держать ритм без фастфуда? Напомню в {at_time}."
        if "мат" in title:
            return f"☀️ Доброе утро. Готов(а) сегодня внимательнее держать речь? Напомню в {at_time}."
        if "поздно" in title or "сон" in title:
            return f"☀️ Доброе утро. Готов(а) сегодня не затягивать со сном? Напомню в {at_time}."
        return f"☀️ Доброе утро. Готов(а) сегодня держать ритм по привычке «{habit['title']}»? Напомню в {at_time}."

    def _evening_prompt(self, habit: dict) -> str:
        title = str(habit["title"]).lower()
        if habit["kind"] == "build":
            if "вода" in title:
                return f"Как прошёл день по привычке «{habit['title']}»?\n\nУдалось сегодня держать ритм с водой?"
            if "сон" in title:
                return f"Как прошёл день по привычке «{habit['title']}»?\n\nПолучается сегодня держаться ближе к спокойному режиму сна?"
            if "спорт" in title or "трен" in title:
                return f"Как прошёл день по привычке «{habit['title']}»?\n\nУдалось сегодня уделить время движению?"
            if "чит" in title:
                return f"Как прошёл день по привычке «{habit['title']}»?\n\nНашлось сегодня время на чтение?"
            if "уч" in title:
                return f"Как прошёл день по привычке «{habit['title']}»?\n\nУдалось сегодня вернуться к учёбе в своём ритме?"
            return (
                f"Как прошёл день по привычке «{habit['title']}»?\n\n"
                "Отмечай честно и спокойно: успех помогает видеть рост, а пропуск — просто точка для нового старта."
            )

        if "соц" in title or "телефон" in title:
            return f"Как прошёл день по привычке «{habit['title']}»?\n\nУдалось сегодня меньше зависать в телефоне?"
        if "кур" in title:
            return f"Как прошёл день по привычке «{habit['title']}»?\n\nУдалось сегодня удержаться без курения?"
        return f"Как прошёл день по привычке «{habit['title']}»?\n\nУдалось удержаться в своём ритме?"

    def _follow_up_prompt(self, habit: dict) -> str:
        title = str(habit["title"]).lower()
        if habit["kind"] == "build":
            if "вода" in title:
                return f"Небольшое напоминание по привычке «{habit['title']}». Если уже получилось держать ритм с водой, просто отметь результат."
            if "уч" in title:
                return f"Небольшое напоминание по привычке «{habit['title']}». Если сегодня удалось вернуться к учёбе, просто отметь результат."
            if "чит" in title:
                return f"Небольшое напоминание по привычке «{habit['title']}». Если сегодня нашлось время на чтение, просто отметь результат."
            return f"Небольшое напоминание по привычке «{habit['title']}». Когда будет удобно, просто отметь результат дня."

        if "соц" in title or "телефон" in title:
            return f"Небольшое напоминание по привычке «{habit['title']}». Когда будет удобно, просто отметь, удалось ли сегодня меньше тянуться к телефону."
        return f"Небольшое напоминание по привычке «{habit['title']}». Когда будет удобно, просто отметь результат дня."

    async def send_morning_plan(self, context: CallbackContext) -> None:
        habit = self.database.get_habit(context.job.data["habit_id"])
        if not habit or habit["status"] != "active":
            return
        today = self._today_key()
        if self.database.notification_sent(habit["id"], "morning", today):
            return
        user = self.database.get_user_by_habit(habit["id"])
        if not user:
            return

        text = (
            f"{self._morning_prompt(habit)}\n\n"
            f"{self.motivation_service.morning_line(habit['id'])}"
        )
        if habit.get("why_text"):
            text += f"\n\nПочему это важно: {habit['why_text']}"
        await context.bot.send_message(chat_id=user["telegram_id"], text=text)
        self.database.mark_notification_sent(habit["id"], "morning", today)

    async def send_evening_check(self, context: CallbackContext) -> None:
        habit = self.database.get_habit(context.job.data["habit_id"])
        if not habit or habit["status"] != "active":
            return
        today = self._today_key()
        if self.database.notification_sent(habit["id"], "evening", today):
            return
        user = self.database.get_user_by_habit(habit["id"])
        if not user:
            return

        await context.bot.send_message(
            chat_id=user["telegram_id"],
            text=self._evening_prompt(habit),
            reply_markup=checkin_keyboard(habit["id"]),
        )
        self.database.mark_notification_sent(habit["id"], "evening", today)

    async def send_follow_up(self, context: CallbackContext) -> None:
        habit = self.database.get_habit(context.job.data["habit_id"])
        if not habit or habit["status"] != "active":
            return
        today = self._today_key()
        if self.database.log_exists(habit["id"], today):
            return
        if self.database.notification_sent(habit["id"], "follow", today):
            return
        user = self.database.get_user_by_habit(habit["id"])
        if not user:
            return

        await context.bot.send_message(
            chat_id=user["telegram_id"],
            text=(
                f"{self._follow_up_prompt(habit)}\n\n"
                f"{self.motivation_service.reminder_line(habit['id'])}"
            ),
            reply_markup=checkin_keyboard(habit["id"]),
        )
        self.database.mark_notification_sent(habit["id"], "follow", today)
